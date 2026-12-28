#!/usr/bin/env python3
"""Create a deterministic stratified 26/26 split of data/real_set.json
and evaluate tuning vs held-out agreement & spread from committed run files.

    python scripts/eval_split.py --make-split
    python scripts/eval_split.py
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import subprocess
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REAL_SET = ROOT / "data" / "real_set.json"
SPLIT_PATH = ROOT / "data" / "split_52.json"
RUNS_DIR = ROOT / "data" / "runs"
REPORT_PATH = ROOT / "data" / "split_report.json"

SEED = 20261228
STATUSES = ("Confirmed", "Unclear", "Missing")


def make_stratified_split(real_set: dict, seed: int = SEED) -> dict:
    by_type: dict[str, list[str]] = defaultdict(list)
    for req in real_set["requests"]:
        by_type[req.get("project_type", "website")].append(req["id"])

    rng = random.Random(seed)
    tuning: list[str] = []
    held_out: list[str] = []

    for ptype in sorted(by_type):
        ids = sorted(by_type[ptype])
        rng.shuffle(ids)
        for idx, rid in enumerate(ids):
            if len(tuning) < len(held_out):
                tuning.append(rid)
            elif len(held_out) < len(tuning):
                held_out.append(rid)
            elif idx % 2 == 0:
                tuning.append(rid)
            else:
                held_out.append(rid)

    total = len(tuning) + len(held_out)
    assert total == 52, f"Expected 52 briefs, got {total}"
    assert len(tuning) == 26 and len(held_out) == 26
    return {
        "seed": seed,
        "strategy": "deterministic stratified round-robin by project_type",
        "total": total,
        "tuning_count": len(tuning),
        "held_out_count": len(held_out),
        "tuning_ids": sorted(tuning),
        "held_out_ids": sorted(held_out),
    }


def score_subset(run_data: dict, subset_ids: set[str]) -> dict:
    agree = 0
    total = 0
    per_status = {s: {"tp": 0, "fp": 0, "fn": 0} for s in STATUSES}

    for rec in run_data.get("results", []):
        if rec.get("id") not in subset_ids:
            continue
        for row in rec.get("rows", []):
            expected = row["expected"]
            got = row["got"]
            total += 1
            if expected == got:
                agree += 1
                if expected in per_status:
                    per_status[expected]["tp"] += 1
            else:
                if got in per_status:
                    per_status[got]["fp"] += 1
                if expected in per_status:
                    per_status[expected]["fn"] += 1

    rate = round(agree / total, 4) if total else 0.0
    status_metrics = {}
    for s in STATUSES:
        tp, fp, fn = per_status[s]["tp"], per_status[s]["fp"], per_status[s]["fn"]
        prec = round(tp / (tp + fp), 4) if (tp + fp) else 0.0
        rec = round(tp / (tp + fn), 4) if (tp + fn) else 0.0
        status_metrics[s] = {"precision": prec, "recall": rec, "tp": tp, "fp": fp, "fn": fn}

    return {
        "requests": sum(1 for r in run_data.get("results", []) if r.get("id") in subset_ids),
        "rows": total,
        "agree": agree,
        "rate": rate,
        "by_status": status_metrics,
    }


def compute_spread(run_datas: list[dict], subset_ids: set[str]) -> dict:
    per_run = [score_subset(rd, subset_ids) for rd in run_datas]
    rates = [r["rate"] for r in per_run]
    # Track decision flips across runs
    verdicts_by_key: dict[tuple[str, str], list[str]] = defaultdict(list)
    for rd in run_datas:
        for rec in rd.get("results", []):
            if rec.get("id") not in subset_ids:
                continue
            for row in rec.get("rows", []):
                verdicts_by_key[(rec["id"], row["item"])].append(row["got"])

    flips = sum(1 for vs in verdicts_by_key.values() if len(set(vs)) > 1)
    total_decisions = len(verdicts_by_key)
    return {
        "runs": len(per_run),
        "min_rate": min(rates) if rates else 0.0,
        "max_rate": max(rates) if rates else 0.0,
        "mean_rate": round(statistics.mean(rates), 4) if rates else 0.0,
        "stdev_rate": round(statistics.stdev(rates), 4) if len(rates) > 1 else 0.0,
        "flips": flips,
        "total_decisions": total_decisions,
        "flip_rate": round(flips / total_decisions, 4) if total_decisions else 0.0,
        "per_run": per_run,
    }


def git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--make-split", action="store_true", help="Write data/split_52.json")
    parser.add_argument("--runs", nargs="*", help="Run JSON files (default: data/runs/run_*.json)")
    args = parser.parse_args()

    real_set = json.loads(REAL_SET.read_text(encoding="utf-8"))
    if args.make_split or not SPLIT_PATH.is_file():
        split = make_stratified_split(real_set)
        SPLIT_PATH.write_text(json.dumps(split, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {SPLIT_PATH} ({split['tuning_count']} tuning / {split['held_out_count']} held-out)")
        if args.make_split and not args.runs:
            return 0
    else:
        split = json.loads(SPLIT_PATH.read_text(encoding="utf-8"))

    run_paths = [Path(p) for p in args.runs] if args.runs else sorted(RUNS_DIR.glob("run_*.json"))
    if not run_paths:
        raise SystemExit("No run JSON files found in data/runs/.")
    run_datas = [json.loads(p.read_text(encoding="utf-8")) for p in run_paths]

    tuning_ids = set(split["tuning_ids"])
    held_out_ids = set(split["held_out_ids"])
    all_ids = tuning_ids | held_out_ids

    report = {
        "rules_commit": git_sha(),
        "split_file": "data/split_52.json",
        "split_seed": split["seed"],
        "run_files": [str(p.relative_to(ROOT)).replace("\\", "/") for p in run_paths],
        "overall": compute_spread(run_datas, all_ids),
        "tuning_26": compute_spread(run_datas, tuning_ids),
        "held_out_26": compute_spread(run_datas, held_out_ids),
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")
    print(f"  Overall mean:  {report['overall']['mean_rate']*100:.1f}% (min {report['overall']['min_rate']*100:.1f}%, max {report['overall']['max_rate']*100:.1f}%)")
    print(f"  Tuning (26):   {report['tuning_26']['mean_rate']*100:.1f}%")
    print(f"  Held-out (26): {report['held_out_26']['mean_rate']*100:.1f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
