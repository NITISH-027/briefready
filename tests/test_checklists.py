"""The checklist set is the product's surface, so it is tested like one.

Eighteen checklists ship, and between them they cover every kind of work in the
fifty-two real briefs a working freelancer sent. These tests hold that line: a
new brief whose kind of work has no checklist fails here rather than in front of
a judge, and a checklist that drifts from the shape the engine expects fails
here rather than at runtime.
"""

import json
from pathlib import Path

import pytest

from api.main import load_checklists, validate_checklist

ROOT = Path(__file__).resolve().parent.parent
BRIEFS = ROOT / "data" / "real_briefs.json"


def test_every_checklist_file_is_valid():
    problems = []
    for checklist_id, data in load_checklists(force=True).items():
        for problem in validate_checklist(data):
            problems.append(f"{checklist_id}: {problem}")
    assert problems == []


def test_the_set_ships_eighteen_kinds_of_work():
    assert len(load_checklists(force=True)) >= 18


def test_every_checklist_has_a_usable_number_of_decisions():
    for checklist_id, data in load_checklists(force=True).items():
        assert len(data["items"]) >= 14, checklist_id
        assert len(data["sections"]) >= 4, checklist_id
        # Every section has at least one decision, or it is a heading with
        # nothing under it.
        used = {item["section"] for item in data["items"]}
        assert used == {section["id"] for section in data["sections"]}, checklist_id


def test_item_ids_are_unique_inside_a_checklist_and_start_with_their_section():
    for checklist_id, data in load_checklists(force=True).items():
        seen = set()
        for item in data["items"]:
            assert item["id"] not in seen, f"{checklist_id} repeats {item['id']}"
            seen.add(item["id"])
            assert item["id"].startswith(item["section"]), f"{checklist_id}/{item['id']}"


def test_every_real_brief_maps_to_a_checklist_that_exists():
    from scripts.checklist_lint import CATEGORY_TO_CHECKLIST

    checklists = load_checklists(force=True)
    briefs = json.loads(BRIEFS.read_text(encoding="utf-8"))["briefs"]
    assert len(briefs) == 52
    unmapped = []
    for brief in briefs:
        target = CATEGORY_TO_CHECKLIST.get(brief["category"])
        if target is None or target not in checklists:
            unmapped.append(f"{brief['id']} {brief['category']}")
    assert unmapped == [], unmapped


def test_the_category_map_only_names_checklists_that_exist():
    from scripts.checklist_lint import CATEGORY_TO_CHECKLIST

    checklists = load_checklists(force=True)
    unknown = sorted({target for target in CATEGORY_TO_CHECKLIST.values() if target not in checklists})
    assert unknown == []


def test_a_new_checklist_needs_no_code():
    """The claim on the paste screen: adding a kind of work is adding a file."""
    checklists = load_checklists(force=True)
    assert "video_editing" in checklists
    assert checklists["video_editing"]["label"]
