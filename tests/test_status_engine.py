"""Tests for the status engine and the checklist files.

The claim under test is the plan's: a status is computed in code from a span
and a vague flag, and the model has no path to a status.
"""

import json
from pathlib import Path

import pytest

from api import status_engine as engine
from api.main import load_checklists, validate_checklist

BAKERY = "Hi, need a website for my bakery\n\n3 or 4 pages, modern look\n\nquickly, budget friendly"

CHECKLISTS = Path(__file__).resolve().parent.parent / "api" / "checklists"


def item(id_="A1", section="A", decision="What the business is"):
    return {
        "id": id_,
        "section": section,
        "decision": decision,
        "default": "A default",
        "question": "A question?",
        "deliverable": "A deliverable",
    }


def one(source, span, vague):
    checklist = {"id": "t", "label": "T", "sections": [{"id": "A", "title": "A"}], "items": [item()]}
    run = engine.evaluate(source, checklist, [{"id": "A1", "span": span, "vague": vague}])
    return run["rows"][0]


# ---------------------------------------------------------------- three statuses

def test_span_plus_specific_is_confirmed():
    row = one(BAKERY, "my bakery", False)
    assert row["status"] == engine.CONFIRMED
    assert row["span"] == "my bakery"


def test_span_plus_vague_flag_is_unclear():
    row = one(BAKERY, "3 or 4 pages", True)
    assert row["status"] == engine.UNCLEAR


def test_no_span_is_missing():
    row = one(BAKERY, None, False)
    assert row["status"] == engine.MISSING
    assert row["span"] is None


# ------------------------------------------------- the model cannot invent a quote

def test_span_not_in_the_text_is_rejected():
    row = one(BAKERY, "they want an online shop with card payments", False)
    assert row["status"] == engine.MISSING
    assert row["span"] is None


def test_rejected_span_is_recorded_as_a_discarded_case():
    checklist = {"id": "t", "label": "T", "sections": [{"id": "A", "title": "A"}], "items": [item()]}
    run = engine.evaluate(BAKERY, checklist, [{"id": "A1", "span": "an online shop", "vague": False}])
    assert run["discarded"] == [{"id": "A1", "span": "an online shop", "reason": "not_in_text"}]


def test_span_over_the_length_cap_is_rejected():
    long_span = BAKERY * 20
    row = one(BAKERY, long_span, False)
    assert row["status"] == engine.MISSING


def test_empty_and_whitespace_spans_are_missing():
    assert one(BAKERY, "", False)["status"] == engine.MISSING
    assert one(BAKERY, "   \n  ", False)["status"] == engine.MISSING
    assert one(BAKERY, None, True)["status"] == engine.MISSING


def test_unknown_item_id_in_model_output_is_ignored():
    checklist = {"id": "t", "label": "T", "sections": [{"id": "A", "title": "A"}], "items": [item()]}
    run = engine.evaluate(BAKERY, checklist, [{"id": "Z9", "span": "my bakery", "vague": False}])
    assert run["rows"][0]["status"] == engine.MISSING


# ------------------------------------------------------- case and whitespace tolerance

def test_case_tolerance():
    row = one(BAKERY, "My Bakery", False)
    assert row["status"] == engine.CONFIRMED
    # the quote shown is the client's own casing, not the model's
    assert row["span"] == "my bakery"


def test_whitespace_tolerance_across_a_line_break():
    row = one(BAKERY, "3 or 4 pages,   modern look", True)
    assert row["span"] is not None
    assert row["status"] == engine.UNCLEAR
    assert row["span"] == "3 or 4 pages, modern look"


def test_offsets_point_into_the_original_text():
    row = one(BAKERY, "budget friendly", False)
    start, end = row["span_start"], row["span_end"]
    assert BAKERY[start:end] == "budget friendly"


def test_span_survives_a_newline_inside_the_quote():
    source = "scope: 3 pages\nbudget friendly"
    row = one(source, "3 pages budget friendly", True)
    assert row["span"] == "3 pages\nbudget friendly"


# ------------------------------------------------------- the code's own vague reading

@pytest.mark.parametrize("span", ["modern", "quickly", "budget friendly", "3 or 4 pages", "nice and clean"])
def test_vague_wording_is_unclear_even_when_the_model_says_specific(span):
    row = one(BAKERY + " nice and clean", span, False)
    assert row["status"] == engine.UNCLEAR


@pytest.mark.parametrize("span", ["my bakery", "two pages", "30 days", "john@example.com"])
def test_specific_wording_stays_confirmed(span):
    row = one("my bakery two pages 30 days john@example.com", span, False)
    assert row["status"] == engine.CONFIRMED


# --------------------------------------------------------------- counts and the guard

def test_counts_and_settled_number():
    checklist = load_checklists()["website"]
    fixture = json.loads((Path(__file__).resolve().parent.parent / "api" / "fixtures" / "recorded_website.json").read_text())
    run = engine.evaluate(fixture["source_text"], checklist, fixture["items"])
    assert run["counts"] == {
        "total": 20,
        "confirmed": 1,
        "unclear": 4,
        "missing": 15,
        "settled": 1,
        "unsettled": 19,
    }
    assert run["suspect"] is False
    assert [row["id"] for row in run["rows"] if row["status"] == engine.CONFIRMED] == ["A1"]
    assert [row["id"] for row in run["rows"] if row["status"] == engine.UNCLEAR] == ["A3", "A4", "C8", "D11"]


def test_all_missing_marks_the_run_as_suspect():
    checklist = load_checklists()["website"]
    run = engine.evaluate(BAKERY, checklist, [])
    assert run["counts"]["missing"] == 20
    assert run["suspect"] is True


def test_one_confirmed_line_is_enough_to_stop_the_suspect_flag():
    checklist = load_checklists()["website"]
    run = engine.evaluate(BAKERY, checklist, [{"id": "A1", "span": "my bakery", "vague": False}])
    assert run["suspect"] is False


# ------------------------------------------------------------- the checklist as data

def test_every_checklist_file_is_valid_and_ids_are_unique():
    files = sorted(CHECKLISTS.glob("*.json"))
    assert len(files) >= 2, "a second project type must ship as a file"
    for path in files:
        data = json.loads(path.read_text())
        assert validate_checklist(data) == [], path.name


def test_website_checklist_has_twenty_items_in_six_sections():
    data = load_checklists()["website"]
    assert len(data["items"]) == 20
    assert len(data["sections"]) == 6
    section_counts = {}
    for row in data["items"]:
        section_counts[row["section"]] = section_counts.get(row["section"], 0) + 1
    assert section_counts == {"A": 4, "B": 3, "C": 3, "D": 5, "E": 2, "F": 3}


def test_every_item_carries_a_default_and_a_question():
    for data in load_checklists().values():
        for row in data["items"]:
            assert row["default"].strip()
            assert row["question"].strip().endswith("?")
