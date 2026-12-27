"""The recorded sample, held against the engine that marks a live run.

`src/lib/demo-run.json` is what the four stations open on. It stores the spans
and the model's two flags, exactly as a recorded model response would, and the
rows the engine computed from them. This file re-runs the engine over the same
spans and fails if a single status, count or label has drifted, so the sample
cannot show a marking rule the product no longer uses.

It also holds the one property the user asked for by name: annotate and resolve
read the same run, so they cannot disagree about the same decision.
"""

import json
from pathlib import Path

import pytest

from api import status_engine as engine
from api.main import load_checklists, select_shown

ROOT = Path(__file__).resolve().parent.parent
_CANDIDATES = (ROOT / "web" / "src" / "lib" / "demo-run.json", ROOT / "src" / "lib" / "demo-run.json")
DEMO = next((path for path in _CANDIDATES if path.exists()), _CANDIDATES[0])


@pytest.fixture(scope="module")
def demo():
    return json.loads(DEMO.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def run(demo):
    return engine.evaluate(demo["source_text"], load_checklists()[demo["project_type"]], demo["items"])


def test_the_sample_carries_the_real_checklist(demo):
    """The sample used to invent its own twenty decisions. It has to be the
    twenty the product actually asks, or the demo is showing a different app."""
    checklist = load_checklists()[demo["project_type"]]
    assert [item["id"] for item in demo["rows"]] == [item["id"] for item in checklist["items"]]
    assert [item["id"] for item in demo["items"]] == [item["id"] for item in checklist["items"]]


def test_every_stored_status_is_what_the_engine_says(demo, run):
    stored = {row["id"]: row["status"] for row in demo["rows"]}
    computed = {row["id"]: row["status"] for row in run["rows"]}
    assert stored == computed


def test_every_stored_span_is_the_client_s_own_words(demo, run):
    stored = {row["id"]: row["span"] for row in demo["rows"]}
    computed = {row["id"]: row["span"] for row in run["rows"]}
    assert stored == computed


def test_the_stored_tally_is_the_counted_tally(demo, run):
    assert demo["counts"] == run["counts"]


def test_the_tally_adds_up_to_the_rows(demo):
    counts = demo["counts"]
    assert counts["confirmed"] + counts["unclear"] + counts["missing"] == counts["total"]
    assert counts["total"] == len(demo["rows"])


def test_the_sample_never_marks_a_quoted_decision_not_said(demo):
    """The complaint in one assertion: if the sample carries the client's words
    for a decision, that decision is not Missing."""
    for row in demo["rows"]:
        if row["span"]:
            assert row["status"] != engine.MISSING, row["id"]


def test_every_row_carries_a_margin_label(demo):
    for row in demo["rows"]:
        assert row["label"].strip(), row["id"]
        assert len(row["label"]) <= 14, row["id"]


def test_the_sheet_shows_every_decision_the_letter_touches(demo, run):
    """Annotate and resolve print `shown`. Every row with words behind it has to
    be in it, so the notes on the sheet and the tally above them agree."""
    shown = set(demo["shown"])
    assert shown == set(select_shown(run["rows"], demo["items"]))
    for row in run["rows"]:
        if row["status"] in (engine.CONFIRMED, engine.UNCLEAR):
            assert row["id"] in shown, row["id"]


def test_the_sample_opens_on_a_row_that_is_still_open(demo):
    active = demo["demo"]["active"]
    row = next(entry for entry in demo["rows"] if entry["id"] == active)
    assert row["status"] == engine.UNCLEAR
