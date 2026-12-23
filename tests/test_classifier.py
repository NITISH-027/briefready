"""Tests for the trained vagueness classifier and the engine's use of it.

The claim under test: the classifier is a signal, the engine still decides, and
the three statuses keep working when the weights file is missing.
"""

import json
from pathlib import Path

import pytest

from api import status_engine as engine
from api import vagueness

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "api" / "model" / "vagueness_model.json"
PHRASES = ROOT / "data" / "vagueness_phrases.json"
BAKERY = "Hi, need a website for my bakery\n\n3 or 4 pages, modern look\n\nquickly, budget friendly"


def item(id_="A1"):
    return {"id": id_, "section": "A", "decision": "d", "default": "a default",
            "question": "a question?", "deliverable": "x"}


def one(source, span, vague):
    checklist = {"id": "t", "label": "T", "sections": [{"id": "A", "title": "A"}], "items": [item()]}
    return engine.evaluate(source, checklist, [{"id": "A1", "span": span, "vague": vague}])["rows"][0]


@pytest.fixture(autouse=True)
def clean_cache():
    vagueness.reset()
    yield
    vagueness.reset()


# ------------------------------------------------------------------ loading

def test_the_shipped_model_loads():
    model = vagueness.load()
    assert model is not None
    assert model.weights
    assert 0 < model.threshold < 1
    status = vagueness.status()
    assert status["loaded"] is True
    assert status["reason"] is None
    assert status["held_out_accuracy"] == model.metrics["test"]["accuracy"]


def test_scoring_matches_a_hand_computed_dot_product():
    """The runtime score is the arithmetic in the file, nothing else."""
    data = json.loads(MODEL.read_text())
    model = vagueness.load()
    text = "modern look"
    total = data["bias"]
    for name, value in vagueness.features(text).items():
        total += data["weights"].get(name, 0.0) * value
    expected = 1.0 / (1.0 + pow(2.718281828459045, -total))
    assert model.score(text) == pytest.approx(expected, abs=1e-9)


def test_the_weights_file_carries_its_own_reproducible_metrics():
    """Every number in the README can be recomputed from what ships."""
    import scripts.train_classifier as trainer

    data = json.loads(MODEL.read_text())
    phrases = trainer.load_phrases(PHRASES)
    train, val, test = trainer.split(phrases, data["training"]["seed"])
    weights = data["weights"]
    bias = data["bias"]
    threshold = data["threshold"]

    recomputed = trainer.evaluate(test, weights, bias, threshold)
    assert recomputed == data["metrics"]["test"]
    assert data["training"]["test"] == len(test)
    assert data["training"]["phrases_total"] == len(phrases)


# ------------------------------------------------------------------ the model as a signal

def test_the_classifier_catches_wording_the_lexicon_does_not_know():
    # "test it properly" is not in the fixed lexicon, so before the classifier
    # this row came back Confirmed. The classifier is the primary signal now.
    assert not any(pattern.search("test it properly") for pattern in engine._VAGUE_PATTERNS)
    row = one("please test it properly before launch", "test it properly", False)
    assert row["status"] == engine.UNCLEAR
    assert row["vague_signal"] == "classifier"


def test_the_classifier_keeps_specific_wording_confirmed():
    row = one("brand colours #0A5C36 and #F2F2F2", "#0A5C36 and #F2F2F2", False)
    assert row["status"] == engine.CONFIRMED


def test_a_span_the_model_has_never_seen_abstains():
    assert vagueness.is_vague("john@example.com") is None
    assert vagueness.load().coverage("john@example.com") < vagueness.MIN_COVERAGE


# ------------------------------------------------------------------ fallbacks

def test_missing_file_falls_back_to_the_lexicon(monkeypatch):
    monkeypatch.setenv(vagueness.MODEL_PATH_ENV, "/tmp/no-such-model-file.json")
    vagueness.reset()
    assert vagueness.load() is None
    assert vagueness.is_vague("modern") is None
    status = vagueness.status()
    assert status["loaded"] is False
    assert status["reason"] == "no model file"

    # The three statuses still work, decided by the lexicon.
    assert one(BAKERY, "modern", False)["status"] == engine.UNCLEAR
    assert one(BAKERY, "my bakery", False)["status"] == engine.CONFIRMED
    assert one(BAKERY, None, False)["status"] == engine.MISSING

    checklist = {"id": "t", "label": "T", "sections": [{"id": "A", "title": "A"}],
                 "items": [item()]}
    run = engine.evaluate(BAKERY, checklist, [{"id": "A1", "span": "quickly", "vague": False}])
    assert run["rows"][0]["status"] == engine.UNCLEAR
    assert run["rows"][0]["vague_signal"] == "lexicon"
    assert run["second_signal"]["classifier_loaded"] is False


def test_the_plan_table_is_unchanged_without_the_model(monkeypatch):
    from api.main import load_checklists

    fixture = json.loads((ROOT / "api" / "fixtures" / "recorded_website.json").read_text())
    checklist = load_checklists()["website"]
    with_model = engine.evaluate(fixture["source_text"], checklist, fixture["items"])

    monkeypatch.setenv(vagueness.MODEL_PATH_ENV, "/tmp/no-such-model-file.json")
    vagueness.reset()
    without = engine.evaluate(fixture["source_text"], checklist, fixture["items"])

    assert with_model["counts"] == without["counts"] == {
        "total": 20, "confirmed": 1, "unclear": 4, "missing": 15, "settled": 1, "unsettled": 19,
    }


@pytest.mark.parametrize("payload", [
    "not json at all",
    json.dumps({"version": 99, "threshold": 0.5, "bias": 0, "weights": {"a": 1}}),
    json.dumps({"version": 1, "weights": {"a": 1}}),
    json.dumps({"version": 1, "threshold": 0.5, "bias": 0, "weights": {}}),
])
def test_a_broken_model_file_is_treated_as_missing(monkeypatch, tmp_path, payload):
    path = tmp_path / "broken.json"
    path.write_text(payload)
    monkeypatch.setenv(vagueness.MODEL_PATH_ENV, str(path))
    vagueness.reset()
    assert vagueness.load() is None
    assert vagueness.is_vague("modern") is None
    assert vagueness.status()["reason"] is not None


# ------------------------------------------------------------------ reporting

def test_the_run_reports_which_signal_decided():
    from api.main import load_checklists

    fixture = json.loads((ROOT / "api" / "fixtures" / "recorded_website.json").read_text())
    run = engine.evaluate(fixture["source_text"], load_checklists()["website"], fixture["items"])
    signals = run["second_signal"]
    assert signals["classifier_loaded"] is True
    assert signals["numeric_alternative"] == 1          # "3 or 4 pages"
    assert signals["classifier"] + signals["lexicon"] + signals["numeric_alternative"] == 4
    assert sum(1 for row in run["rows"] if row["status"] == engine.UNCLEAR) == 4
