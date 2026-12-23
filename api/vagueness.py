"""The trained vagueness classifier, at runtime, in plain Python.

The classifier is a linear model over character n-grams and word features. Its
weights live in `api/model/vagueness_model.json`, written offline by
`scripts/train_classifier.py`. Nothing is downloaded, nothing is fitted here,
and there is no new runtime dependency: the whole scorer is the arithmetic
below.

The classifier is a **signal**, never a status. `api/status_engine.py` asks it
one question about one span ("is this wording too loose to build from?") and
still decides the status itself. If the weights file is missing, unreadable or
the wrong shape, `is_vague()` returns None and the engine falls back to the
fixed lexicon it used before the classifier existed. That fallback is the
reason the three statuses work on a machine where the file was never shipped.
"""

from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path
from typing import Any

MODEL_VERSION = 1

# Below this share of known features the model abstains. Chosen from the
# training set: unseen contact strings and names fall under it, ordinary
# client wording sits well above it. See CLASSIFIER.md.
MIN_COVERAGE = 0.5

DEFAULT_MODEL_PATH = Path(__file__).resolve().parent / "model" / "vagueness_model.json"

# Environment override, used by the tests to point at a missing file and by an
# operator who wants to swap in a retrained model without a redeploy.
MODEL_PATH_ENV = "BRIEFREADY_VAGUE_MODEL"

_WORD = re.compile(r"[a-z0-9][a-z0-9'@._+-]*")

_CACHE: dict[str, Any] = {"path": None, "model": None, "reason": None}


# --------------------------------------------------------------------------
# features: the same function the trainer uses, so scoring cannot drift from
# training.
# --------------------------------------------------------------------------
def prepare(text: str) -> str:
    """Lower-case and collapse whitespace. Keeps digits, @, . and # in words."""
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def raw_features(text: str) -> dict[str, float]:
    """Character 2-grams and 5-grams, plus word unigrams and bigrams.

    The n-gram sizes were picked on the validation slice: 2- and 5-grams did
    better there than 3- and 4-grams, or than all four, and they keep the
    exported file small (about a thousand features). CLASSIFIER.md records the
    comparison.
    

    Presence only: a feature counts once however often it repeats, which keeps
    a long span from drowning a short one. Boundaries are marked with '<' and
    '>' so a word ending is visible to the model.
    """
    prepared = prepare(text)
    if not prepared:
        return {}
    out: dict[str, float] = {}

    padded = f"<{prepared}>"
    for n in (2, 5):
        for i in range(len(padded) - n + 1):
            out[f"c{n}:{padded[i:i + n]}"] = 1.0

    words = _WORD.findall(prepared)
    for word in words:
        out[f"w:{word}"] = 1.0
    for first, second in zip(words, words[1:]):
        out[f"b:{first} {second}"] = 1.0

    if any(ch.isdigit() for ch in prepared):
        out["has:digit"] = 1.0
    if any(ch in prepared for ch in "@#"):
        out["has:at_or_hash"] = 1.0
    return out


def features(text: str) -> dict[str, float]:
    """The raw features, scaled to unit length.

    Scaling matters: without it one feature that happens to be common in the
    training set (a digit, say) can outvote everything else in the span. With
    it, every span contributes the same total evidence and the weights stay
    comparable across short and long spans.
    """
    raw = raw_features(text)
    if not raw:
        return {}
    norm = math.sqrt(sum(value * value for value in raw.values()))
    return {name: value / norm for name, value in raw.items()}


# --------------------------------------------------------------------------
# loading
# --------------------------------------------------------------------------
def model_path() -> Path:
    override = os.environ.get(MODEL_PATH_ENV, "").strip()
    return Path(override) if override else DEFAULT_MODEL_PATH


class Model:
    """Weights, bias and threshold, read from JSON."""

    def __init__(self, data: dict):
        self.version = data.get("version")
        self.created = data.get("created", "")
        self.threshold = float(data["threshold"])
        self.bias = float(data["bias"])
        self.weights: dict[str, float] = {k: float(v) for k, v in data["weights"].items()}
        self.training = data.get("training", {})
        self.metrics = data.get("metrics", {})

    def score(self, text: str) -> float:
        """Probability that the wording is vague, 0 to 1."""
        total = self.bias
        for name, value in features(text).items():
            weight = self.weights.get(name)
            if weight is not None:
                total += weight * value
        return _sigmoid(total)

    def coverage(self, text: str) -> float:
        """What share of the span's features the model has ever seen.

        A bag of character n-grams has no opinion about text it was never
        trained on. Below MIN_COVERAGE the model abstains instead of guessing
        from its bias, and the engine uses the lexicon for that span.
        """
        vector = features(text)
        if not vector:
            return 0.0
        seen = sum(1 for name in vector if name in self.weights)
        return seen / len(vector)

    def is_vague(self, text: str) -> bool:
        return self.score(text) >= self.threshold


def _sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    ex = math.exp(x)
    return ex / (1.0 + ex)


def _read(path: Path) -> tuple[Model | None, str | None]:
    if not path.is_file():
        return None, "no model file"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"unreadable model file ({exc.__class__.__name__})"
    if not isinstance(data, dict) or data.get("version") != MODEL_VERSION:
        return None, "model file is not a version 1 model"
    try:
        model = Model(data)
    except (KeyError, TypeError, ValueError):
        return None, "model file is missing weights, bias or threshold"
    if not model.weights:
        return None, "model file has no weights"
    return model, None


def load(force: bool = False) -> Model | None:
    """The loaded model, or None when the file is absent or unusable.

    Cached after the first call; the path is part of the cache key so a test
    can point the environment at another file without clearing anything.
    """
    path = model_path()
    if not force and _CACHE["path"] == str(path) and _CACHE["loaded"]:
        return _CACHE["model"]
    model, reason = _read(path)
    _CACHE.update({"path": str(path), "model": model, "reason": reason, "loaded": True})
    return model


def reset() -> None:
    """Forget the cache. Used by the tests after changing the environment."""
    _CACHE.update({"path": None, "model": None, "reason": None, "loaded": False})


def is_vague(text: str) -> bool | None:
    """True or False from the classifier, or None when it has no opinion.

    None is not "specific". It means the caller must use its own fallback, so
    a missing model, or a span whose wording the model has never seen, can
    never quietly mark everything Confirmed.
    """
    model = load()
    if model is None:
        return None
    if model.coverage(text) < MIN_COVERAGE:
        return None
    return model.is_vague(text)


def status() -> dict:
    """What the process actually loaded, for /api/health and the README."""
    model = load()
    return {
        "loaded": model is not None,
        "path": str(model_path()),
        "reason": _CACHE.get("reason"),
        "version": getattr(model, "version", None),
        "threshold": getattr(model, "threshold", None),
        "weights": len(model.weights) if model else 0,
        "held_out_accuracy": (model.metrics or {}).get("test", {}).get("accuracy") if model else None,
        "min_coverage": MIN_COVERAGE,
    }
