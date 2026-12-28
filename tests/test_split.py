"""Tests for deterministic 26/26 split and spread/flip-rate computation."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.eval_split import compute_spread, make_stratified_split

ROOT = Path(__file__).resolve().parent.parent


def test_stratified_split_is_balanced_and_deterministic():
    real_set = json.loads((ROOT / "data" / "real_set.json").read_text(encoding="utf-8"))
    s1 = make_stratified_split(real_set, seed=20261228)
    s2 = make_stratified_split(real_set, seed=20261228)
    assert s1 == s2
    t, h = set(s1["tuning_ids"]), set(s1["held_out_ids"])
    assert len(t) == 26
    assert len(h) == 26
    assert not (t & h)
    assert t | h == {r["id"] for r in real_set["requests"]}


def test_compute_spread_and_flips():
    runs = [
        {"results": [{"id": "r1", "rows": [{"item": "A1", "expected": "Confirmed", "got": "Confirmed"}, {"item": "A2", "expected": "Missing", "got": "Missing"}]}]},
        {"results": [{"id": "r1", "rows": [{"item": "A1", "expected": "Confirmed", "got": "Unclear"}, {"item": "A2", "expected": "Missing", "got": "Missing"}]}]},
        {"results": [{"id": "r1", "rows": [{"item": "A1", "expected": "Confirmed", "got": "Confirmed"}, {"item": "A2", "expected": "Missing", "got": "Missing"}]}]},
    ]
    sp = compute_spread(runs, {"r1"})
    assert sp["runs"] == 3
    assert sp["min_rate"] == 0.5
    assert sp["max_rate"] == 1.0
    assert sp["flips"] == 1
    assert sp["total_decisions"] == 2
    assert sp["flip_rate"] == 0.5
