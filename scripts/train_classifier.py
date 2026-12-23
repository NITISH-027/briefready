#!/usr/bin/env python3
"""Train the vagueness classifier and export its weights to JSON.

Offline only. Nothing here ships to the server: the runtime scorer
(`api/vagueness.py`) reads the exported weights and does the arithmetic in
plain Python, so the deployed service needs no scikit-learn, no numpy and no
model download.

    python scripts/train_classifier.py

Reads  data/vagueness_phrases.json
Writes api/model/vagueness_model.json

The split is stratified by label, seeded, and fixed, so the held-out score in
CLASSIFIER.md can be reproduced exactly by running this again. The threshold is
chosen on a validation slice that is neither the training data nor the test
data, which is why the test number is a held-out number and not a training one.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api.vagueness import MIN_COVERAGE, MODEL_VERSION, features, prepare  # noqa: E402

DEFAULT_PHRASES = ROOT / "data" / "vagueness_phrases.json"
DEFAULT_OUT = ROOT / "api" / "model" / "vagueness_model.json"

SEED = 20261222
TRAIN_SHARE = 0.6
VAL_SHARE = 0.2
MIN_DOC_FREQUENCY = 3
EPOCHS = 100
LEARNING_RATE = 0.2
L2 = 0.01

# What a mistake costs, used to pick the threshold on the validation slice.
# Calling a specific span vague only adds a question; calling a vague span
# specific prints a Confirmed line the client never agreed to, which is the
# product's whole claim. So a false "specific" costs three times a false
# "vague".
FALSE_SPECIFIC_COST = 3
FALSE_VAGUE_COST = 1


def load_phrases(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    phrases = data["phrases"]
    seen: dict[str, str] = {}
    clean: list[dict] = []
    for entry in phrases:
        text = str(entry["text"]).strip()
        label = str(entry["label"]).strip()
        if label not in ("vague", "specific"):
            raise SystemExit(f"unknown label {label!r} on {text!r}")
        key = prepare(text)
        if key in seen:
            if seen[key] != label:
                raise SystemExit(f"{text!r} is labelled both {seen[key]} and {label}")
            continue
        seen[key] = label
        clean.append({"text": text, "label": label, "category": entry.get("category", "")})
    return clean


def split(phrases: list[dict], seed: int) -> tuple[list[dict], list[dict], list[dict]]:
    """Stratified by label so each slice carries both classes."""
    rng = random.Random(seed)
    train: list[dict] = []
    val: list[dict] = []
    test: list[dict] = []
    for label in ("vague", "specific"):
        group = [p for p in phrases if p["label"] == label]
        rng.shuffle(group)
        n = len(group)
        n_train = int(round(n * TRAIN_SHARE))
        n_val = int(round(n * VAL_SHARE))
        train.extend(group[:n_train])
        val.extend(group[n_train:n_train + n_val])
        test.extend(group[n_train + n_val:])
    rng.shuffle(train)
    rng.shuffle(val)
    rng.shuffle(test)
    return train, val, test


def build_vocabulary(train: list[dict]) -> set[str]:
    counts: dict[str, int] = {}
    for entry in train:
        for name in features(entry["text"]):
            counts[name] = counts.get(name, 0) + 1
    return {name for name, count in counts.items() if count >= MIN_DOC_FREQUENCY}


def vectorise(entry: dict, vocabulary: set[str]) -> dict[str, float]:
    return {name: value for name, value in features(entry["text"]).items() if name in vocabulary}


def sigmoid(x: float) -> float:
    if x >= 0:
        return 1.0 / (1.0 + math.exp(-x))
    ex = math.exp(x)
    return ex / (1.0 + ex)


def dot(weights: dict[str, float], bias: float, vector: dict[str, float]) -> float:
    total = bias
    for name, value in vector.items():
        total += weights.get(name, 0.0) * value
    return total


def train_model(train: list[dict], vocabulary: set[str], epochs: int, lr: float, l2: float, seed: int):
    """Logistic regression by stochastic gradient descent, sparse and seeded."""
    rng = random.Random(seed + 1)
    weights: dict[str, float] = {}
    bias = 0.0
    rows = [(vectorise(entry, vocabulary), 1.0 if entry["label"] == "vague" else 0.0) for entry in train]

    for epoch in range(epochs):
        rng.shuffle(rows)
        step = lr / (1.0 + epoch * 0.01)
        for vector, target in rows:
            probability = sigmoid(dot(weights, bias, vector))
            error = probability - target
            for name in vector:
                weights[name] = weights.get(name, 0.0) - step * (error + l2 * weights.get(name, 0.0))
            bias -= step * error
    return weights, bias


def calibrate(rows: list[dict], weights: dict[str, float], bias: float) -> float:
    """Shift the intercept so the average prediction equals the class balance.

    Without this the intercept absorbs the weight mass (most weights end up
    slightly negative), and a span made of features the model has never seen
    falls to "vague" by default. After calibration such a span lands at the
    base rate, which is the honest answer for text the model has no evidence
    about. The shift is monotone, so the ranking of spans never changes.
    """
    base = sum(1.0 for entry in rows if entry["label"] == "vague") / len(rows)
    logits = [dot(weights, 0.0, vectorise(entry, set(weights))) for entry in rows]

    def mean_probability(shift: float) -> float:
        return sum(sigmoid(value + shift) for value in logits) / len(logits)

    low, high = -12.0, 12.0
    for _ in range(80):
        middle = (low + high) / 2
        if mean_probability(middle) > base:
            high = middle
        else:
            low = middle
    return bias + (low + high) / 2


def evaluate(rows: list[dict], weights: dict[str, float], bias: float, threshold: float) -> dict:
    tp = fp = tn = fn = 0
    for entry in rows:
        probability = sigmoid(dot(weights, bias, vectorise(entry, set(weights))))
        predicted = probability >= threshold
        actual = entry["label"] == "vague"
        if predicted and actual:
            tp += 1
        elif predicted and not actual:
            fp += 1
        elif not predicted and actual:
            fn += 1
        else:
            tn += 1
    total = tp + fp + tn + fn
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    return {
        "n": total,
        "accuracy": round((tp + tn) / total, 4) if total else 0.0,
        "precision_vague": round(precision, 4),
        "recall_vague": round(recall, 4),
        "f1_vague": round(2 * precision * recall / (precision + recall), 4) if (precision + recall) else 0.0,
        "false_positive_rate_on_specific": round(fp / (fp + tn), 4) if (fp + tn) else 0.0,
        "confusion": {"true_vague": tp, "false_vague": fp, "true_specific": tn, "false_specific": fn},
    }


def weighted_cost(result: dict) -> int:
    confusion = result["confusion"]
    return (FALSE_SPECIFIC_COST * confusion["false_specific"]
            + FALSE_VAGUE_COST * confusion["false_vague"])


def choose_threshold(val: list[dict], weights, bias) -> tuple[float, dict]:
    """Pick the cut on the validation slice by what each mistake costs.

    The floor is 0.5, so a span the model has no evidence about, which sits at
    the calibrated base rate, is never called vague.
    """
    best = None
    for step in range(50, 96):
        threshold = step / 100
        result = evaluate(val, weights, bias, threshold)
        key = (weighted_cost(result), -result["accuracy"], -threshold)
        if best is None or key < best[0]:
            best = (key, threshold, result)
    return best[1], best[2]


def main() -> int:
    parser = argparse.ArgumentParser(description="Train the vagueness classifier and export weights.")
    parser.add_argument("--phrases", default=str(DEFAULT_PHRASES))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--epochs", type=int, default=EPOCHS)
    parser.add_argument("--lr", type=float, default=LEARNING_RATE)
    parser.add_argument("--l2", type=float, default=L2)
    args = parser.parse_args()

    phrases = load_phrases(Path(args.phrases))
    train, val, test = split(phrases, args.seed)
    vocabulary = build_vocabulary(train)
    weights, bias = train_model(train, vocabulary, args.epochs, args.lr, args.l2, args.seed)
    bias = calibrate(train, weights, bias)
    threshold, val_metrics = choose_threshold(val, weights, bias)
    # A span the model has no evidence about must not be called vague: vague
    # needs positive evidence, otherwise a Confirmed line is demoted for
    # nothing.
    threshold = max(threshold, 0.5)
    test_metrics = evaluate(test, weights, bias, threshold)
    train_metrics = evaluate(train, weights, bias, threshold)

    # How often the classifier is the signal that decides, and how often the
    # coverage guard hands the span to the lexicon instead.
    def coverage_of(text: str) -> float:
        vector = features(text)
        if not vector:
            return 0.0
        return sum(1 for name in vector if name in weights) / len(vector)

    decided = {
        "validation": sum(1 for entry in val if coverage_of(entry["text"]) >= MIN_COVERAGE),
        "test": sum(1 for entry in test if coverage_of(entry["text"]) >= MIN_COVERAGE),
        "min_coverage": MIN_COVERAGE,
    }

    counts = {
        "phrases_total": len(phrases),
        "vague_total": sum(1 for p in phrases if p["label"] == "vague"),
        "specific_total": sum(1 for p in phrases if p["label"] == "specific"),
        "train": len(train),
        "validation": len(val),
        "test": len(test),
        "features_kept": len(vocabulary),
    }

    model = {
        "version": MODEL_VERSION,
        "calibrated": True,
        "created": "2026-12-22",
        "kind": "logistic regression on character 3-5 grams and word 1-2 grams",
        "threshold": round(threshold, 4),
        "bias": round(bias, 6),
        "weights": {name: round(value, 6) for name, value in sorted(weights.items())},
        "training": {
            "seed": args.seed,
            "split": "stratified 60/20/20 by label",
            "epochs": args.epochs,
            "learning_rate": args.lr,
            "l2": args.l2,
            "min_document_frequency": MIN_DOC_FREQUENCY,
            "phrases_file": Path(args.phrases).name,
            **counts,
        },
        "metrics": {
            "train": train_metrics,
            "validation": val_metrics,
            "test": test_metrics,
            "coverage": decided,
        },
    }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(model, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    print(json.dumps({
        "phrases": counts,
        "threshold": model["threshold"],
        "train": train_metrics,
        "validation": val_metrics,
        "test": test_metrics,
        "weights_file": str(out),
        "weights_bytes": out.stat().st_size,
    }, indent=2))

    # Read the file back through the runtime loader, so what is printed is what
    # the server will actually do, not what the training code thinks it did.
    from api import vagueness
    reloaded = vagueness.load(force=True)
    print(f"\nreloaded model: {reloaded is not None}, threshold {reloaded.threshold}, "
          f"{len(reloaded.weights)} weights, min coverage {vagueness.MIN_COVERAGE}")
    probes = ["modern", "quickly", "budget friendly", "nice and clean", "my bakery",
              "two pages", "30 days", "john@example.com", "3 or 4 pages",
              "clean like Apple", "under 20k", "in two weeks", "and some extras",
              "Chrome and Safari only", "Home, Shop, Cart, Checkout"]
    print("probes (engine verdict shown for a span with no model vague flag):")
    for text in probes:
        verdict = reloaded.is_vague(text)
        coverage = reloaded.coverage(text)
        used = "classifier" if coverage >= vagueness.MIN_COVERAGE else "lexicon (low coverage)"
        print(f"  score {reloaded.score(text):0.3f}  coverage {coverage:0.2f}  "
              f"{'vague    ' if verdict else 'specific '}  {used:<22} {text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
