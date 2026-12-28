#!/usr/bin/env python3
"""Run all 52 real briefs in data/real_set.json N times (default 3) with cache
bypassed, saving each run's raw model output beside its computed statuses.

    python scripts/run_repeats.py --runs 3
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import os
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api import gemini, main as api_main, status_engine  # noqa: E402

REAL_SET = ROOT / "data" / "real_set.json"
RUNS_DIR = ROOT / "data" / "runs"
SPREAD_PATH = RUNS_DIR / "spread_summary.json"
STATUSES = ("Confirmed", "Unclear", "Missing")


async def run_once(run_num: int, requests: list[dict], checklists: dict[str, dict], pause: float, temperature: float) -> dict:
    results = []
    total_agree = 0
    total_rows = 0
    models_seen: dict[str, int] = defaultdict(int)

    for idx, req in enumerate(requests, start=1):
        ptype = req.get("project_type") or "website"
        checklist = checklists[ptype]
        text = req["text"]
        labels = req["labels"]

        try:
            gen = await gemini.generate(checklist, text, temperature=temperature)
        except gemini.ModelError as exc:
            print(f"  [run {run_num}] {idx}/{len(requests)} {req['id']} ERROR: {exc.message}", file=sys.stderr)
            raise

        model_name = str(gen.get("model") or gemini.DEFAULT_MODEL)
        models_seen[model_name] += 1
        evaluated = status_engine.evaluate(text, checklist, gen["items"])
        raw_by_id = {
            str(e.get("id", "")).strip().upper(): e
            for e in (gen.get("raw_items") or gen["items"])
            if isinstance(e, dict)
        }

        rows_out = []
        req_agree = 0
        for row in evaluated["rows"]:
            iid = str(row["id"])
            if iid not in labels:
                continue
            expected = labels[iid]
            got = row["status"]
            total_rows += 1
            if got == expected:
                total_agree += 1
                req_agree += 1
            raw = raw_by_id.get(iid.upper(), {})
            rows_out.append({
                "item": iid,
                "expected": expected,
                "got": got,
                "agree": got == expected,
                "raw_span": raw.get("span"),
                "raw_vague": raw.get("vague"),
                "raw_relevant": raw.get("relevant"),
                "signal": row.get("signal"),
            })

        results.append({
            "id": req["id"],
            "project_type": ptype,
            "model": model_name,
            "temperature": temperature,
            "latency_ms": gen.get("latency_ms", 0),
            "agree": req_agree,
            "total": len(rows_out),
            "rows": rows_out,
        })
        print(f"  [run {run_num}] {idx}/{len(requests)} {req['id']} ({ptype}): {req_agree}/{len(rows_out)} via {model_name}", flush=True)
        if pause:
            await asyncio.sleep(pause)

    rate = round(total_agree / total_rows, 4) if total_rows else 0.0
    return {
        "run": run_num,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "temperature": temperature,
        "models_used": dict(sorted(models_seen.items())),
        "summary": {
            "requests": len(results),
            "rows": total_rows,
            "agree": total_agree,
            "rate": rate,
        },
        "results": results,
    }


def build_spread(run_datas: list[dict]) -> dict:
    rates = [rd["summary"]["rate"] for rd in run_datas]
    agrees = [rd["summary"]["agree"] for rd in run_datas]
    rows_total = run_datas[0]["summary"]["rows"] if run_datas else 0

    verdicts: dict[tuple[str, str], list[str]] = defaultdict(list)
    for rd in run_datas:
        for rec in rd["results"]:
            for row in rec["rows"]:
                verdicts[(rec["id"], row["item"])].append(row["got"])

    flips = sum(1 for vs in verdicts.values() if len(set(vs)) > 1)
    total_decisions = len(verdicts)

    return {
        "runs": len(run_datas),
        "temperature": run_datas[0]["temperature"] if run_datas else None,
        "rows_per_run": rows_total,
        "agrees": agrees,
        "rates": rates,
        "min_rate": min(rates) if rates else 0.0,
        "max_rate": max(rates) if rates else 0.0,
        "mean_rate": round(statistics.mean(rates), 4) if rates else 0.0,
        "stdev_rate": round(statistics.stdev(rates), 4) if len(rates) > 1 else 0.0,
        "decision_flips": flips,
        "total_decisions": total_decisions,
        "flip_rate": round(flips / total_decisions, 4) if total_decisions else 0.0,
        "models_per_run": [rd["models_used"] for rd in run_datas],
    }


async def main_async(args: argparse.Namespace) -> int:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    real_set = json.loads(REAL_SET.read_text(encoding="utf-8"))
    checklists = api_main.load_checklists()
    requests = real_set["requests"][: args.limit] if args.limit else real_set["requests"]

    run_datas = []
    for r in range(1, args.runs + 1):
        out_path = RUNS_DIR / f"run_{r}.json"
        if args.resume and out_path.is_file():
            print(f"Skipping run {r} (resuming from {out_path})")
            run_datas.append(json.loads(out_path.read_text(encoding="utf-8")))
            continue
        print(f"Starting repeat run {r}/{args.runs} ({len(requests)} briefs, temp={args.temperature})...")
        rd = await run_once(r, requests, checklists, args.pause, args.temperature)
        out_path.write_text(json.dumps(rd, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Saved {out_path}: {rd['summary']['agree']}/{rd['summary']['rows']} ({rd['summary']['rate']*100:.1f}%)")
        run_datas.append(rd)

    spread = build_spread(run_datas)
    SPREAD_PATH.write_text(json.dumps(spread, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved {SPREAD_PATH}")
    print(f"  Mean: {spread['mean_rate']*100:.1f}%  Min: {spread['min_rate']*100:.1f}%  Max: {spread['max_rate']*100:.1f}%  Stdev: {spread['stdev_rate']*100:.2f}%")
    print(f"  Flips: {spread['decision_flips']}/{spread['total_decisions']} ({spread['flip_rate']*100:.1f}%)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--pause", type=float, default=0.3)
    parser.add_argument("--temperature", type=float, default=gemini.MODEL_TEMPERATURE)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
