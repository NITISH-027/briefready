#!/usr/bin/env python3
"""Measure what the deployed product actually does on the real brief set.

The agreement runner needs hand labels before it can print a rate. This script
needs nothing but the deployment: it runs all 52 real client briefs through the
live endpoint and counts what came back. Four things are published from it.

  1. Coverage. Every brief produced a full checklist run, or the failure is
     listed with its HTTP status.
  2. The split. How many decisions came back Confirmed, Unclear and Missing.
     A product that marks everything Missing, or everything Confirmed, would
     show up here immediately.
  3. Evidence. Every Confirmed row must carry a span, and that span must appear
     verbatim in the brief at the offset the row reports. A Confirmed row with
     no evidence is a broken promise, so the count of them is printed and must
     be zero.
  4. Self-consistency. With --repeat 2 the same briefs are run twice and the
     two status vectors are compared, which is the only way to see model
     variance without hand labels.

    python scripts/live_audit.py --base-url https://briefready.onrender.com
    python scripts/live_audit.py --base-url URL --repeat 2 --out data/live_audit.json
    python scripts/live_audit.py --base-url URL --classify   # the kind detector alone

It prints no figure it did not compute: a failed request is counted as a
failure, never skipped.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agreement  # noqa: E402  (the runner already knows how to post one brief)

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SET = ROOT / "data" / "real_set.json"
STATUSES = ("Confirmed", "Unclear", "Missing")


def audit_one(base_url: str, request: dict, project_type: str, api_key: str | None,
              timeout: float, max_wait: float = 900.0) -> dict:
    """One brief through the live endpoint, reduced to what gets published.

    The check endpoint is rate limited on purpose, so an audit of fifty-two
    briefs has to wait for the window rather than call the limit a failure.
    """
    entry = {"id": request["id"], "project_type": project_type}
    for attempt in range(4):
        try:
            payload = agreement.post_check(base_url, request["text"], project_type, api_key, timeout)
            break
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt < 3:
                wait = float(exc.headers.get("retry-after") or 60)
                if wait <= max_wait:
                    print(f"  rate limited, waiting {wait:.0f}s", file=sys.stderr)
                    time.sleep(wait)
                    continue
            detail = exc.read().decode("utf-8", "replace")[:200]
            return {**entry, "ok": False, "error": f"HTTP {exc.code}: {detail}"}
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            return {**entry, "ok": False, "error": f"{exc.__class__.__name__}: {exc}"}
    else:
        return {**entry, "ok": False, "error": "rate limited on every attempt"}

    run = payload.get("run") or {}
    rows = run.get("rows")
    if not isinstance(rows, list) or not rows:
        return {**entry, "ok": False, "error": "the response had no run.rows"}

    statuses = {}
    spanless = 0
    wrong_span = 0
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            continue
        status = str(row.get("status"))
        statuses[row["id"]] = status
        if status != "Confirmed":
            continue
        span = row.get("span")
        start = row.get("span_start")
        if not span:
            spanless += 1
            continue
        if not isinstance(start, int) or request["text"][start:start + len(span)] != span:
            wrong_span += 1

    counts = run.get("counts") or {}
    return {
        **entry,
        "ok": True,
        "items": len(statuses),
        "statuses": statuses,
        "confirmed": counts.get("confirmed", sum(1 for s in statuses.values() if s == "Confirmed")),
        "unclear": counts.get("unclear", sum(1 for s in statuses.values() if s == "Unclear")),
        "missing": counts.get("missing", sum(1 for s in statuses.values() if s == "Missing")),
        "questions": len(run.get("questions") or []),
        "spanless_confirmed": spanless,
        "span_off_text": wrong_span,
        "latency_ms": run.get("latency_ms"),
        "model": run.get("model"),
    }


def classify_one(base_url: str, text: str, api_key: str | None, timeout: float,
                 max_wait: float = 120.0) -> dict:
    """Ask the deployment which kind of work one message is."""
    body = json.dumps({"text": text}).encode("utf-8")
    headers = {"content-type": "application/json"}
    if api_key:
        headers["authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(
        base_url.rstrip("/") + "/api/classify", data=body, headers=headers, method="POST"
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt < 2:
                wait = float(exc.headers.get("retry-after") or 30)
                if wait <= max_wait:
                    print(f"  rate limited, waiting {wait:.0f}s", file=sys.stderr)
                    time.sleep(wait)
                    continue
            return {"kind": None, "error": f"HTTP {exc.code}"}
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            return {"kind": None, "error": f"{exc.__class__.__name__}: {exc}"}
    return {"kind": None, "error": "gave up after retries"}


def classify_audit(base_url: str, requests: list[dict], api_key: str | None, timeout: float,
                   max_wait: float = 120.0) -> dict:
    """How often the kind detector names the checklist the brief belongs to.

    The expected kind is the one the brief was mapped to when the set was built,
    by reading it; that mapping is the only ground truth available for a question
    this cheap, and it is stated as such wherever the number is published.
    """
    right = 0
    answered = 0
    misses = []
    for index, request in enumerate(requests, start=1):
        expected = request.get("project_type")
        result = classify_one(base_url, request["text"], api_key, timeout, max_wait)
        print(f"{index:>2}/{len(requests)}  {request['id']:<7} {result.get('kind') or '-'}", file=sys.stderr)
        kind = result.get("kind")
        if kind:
            answered += 1
            if kind == expected:
                right += 1
                continue
        misses.append({"id": request["id"], "expected": expected, "got": kind,
                       "error": result.get("error") or result.get("note")})
    return {
        "briefs": len(requests),
        "answered": answered,
        "right": right,
        "accuracy_pct": round(100.0 * right / len(requests), 1) if requests else 0.0,
        "accuracy_when_answered_pct": round(100.0 * right / answered, 1) if answered else 0.0,
        "misses": misses,
    }


def print_classify(summary: dict) -> None:
    print(f"Briefs                {summary['briefs']}")
    print(f"Named a kind          {summary['answered']}")
    print(f"Right kind            {summary['right']}  ({summary['accuracy_pct']}% of all briefs)")
    print(f"Right when it answered {summary['accuracy_when_answered_pct']}%")
    for miss in summary["misses"][:20]:
        why = f"  ({miss['error']})" if miss.get("error") else ""
        print(f"  miss  {miss['id']:<7} wanted {miss['expected']:<14} got {miss['got']}{why}")


def summarise(entries: list[dict], second: list[dict] | None) -> dict:
    ok = [e for e in entries if e["ok"]]
    failed = [e for e in entries if not e["ok"]]
    total = sum(e["items"] for e in ok)
    out = {
        "briefs": len(entries),
        "briefs_ok": len(ok),
        "failures": [{"id": e["id"], "error": e["error"]} for e in failed],
        "decisions": total,
        "confirmed": sum(e["confirmed"] for e in ok),
        "unclear": sum(e["unclear"] for e in ok),
        "missing": sum(e["missing"] for e in ok),
        "questions": sum(e["questions"] for e in ok),
        "spanless_confirmed": sum(e["spanless_confirmed"] for e in ok),
        "span_off_text": sum(e["span_off_text"] for e in ok),
        "latency_ms_median": int(statistics.median([e["latency_ms"] for e in ok if e.get("latency_ms")])) if any(e.get("latency_ms") for e in ok) else None,
        "latency_ms_max": max([e["latency_ms"] for e in ok if e.get("latency_ms")], default=None),
        "models": sorted({e.get("model") for e in ok if e.get("model")}),
    }
    for name, key in (("confirmed", "confirmed"), ("unclear", "unclear"), ("missing", "missing")):
        out[f"{name}_pct"] = round(100.0 * out[key] / total, 1) if total else 0.0

    if second is not None:
        by_id = {e["id"]: e for e in second if e["ok"]}
        pairs = 0
        same = 0
        for entry in ok:
            other = by_id.get(entry["id"])
            if not other:
                continue
            for item, status in entry["statuses"].items():
                if item in other["statuses"]:
                    pairs += 1
                    same += 1 if other["statuses"][item] == status else 0
        out["repeat"] = {
            "briefs": len(by_id),
            "decisions_compared": pairs,
            "identical": same,
            "agreement_pct": round(100.0 * same / pairs, 1) if pairs else 0.0,
        }
    return out


def print_report(summary: dict) -> None:
    print(f"Briefs run            {summary['briefs_ok']} of {summary['briefs']}")
    for failure in summary["failures"]:
        print(f"  failed  {failure['id']}  {failure['error']}")
    print(f"Decisions             {summary['decisions']}")
    print(f"  Confirmed           {summary['confirmed']}  ({summary['confirmed_pct']}%)")
    print(f"  Unclear             {summary['unclear']}  ({summary['unclear_pct']}%)")
    print(f"  Missing             {summary['missing']}  ({summary['missing_pct']}%)")
    print(f"Questions to ask      {summary['questions']}")
    print(f"Confirmed with no evidence   {summary['spanless_confirmed']}")
    print(f"Evidence not at its offset   {summary['span_off_text']}")
    if summary.get("latency_ms_median"):
        print(f"Latency               median {summary['latency_ms_median']} ms, "
              f"max {summary['latency_ms_max']} ms")
    if summary.get("models"):
        print(f"Models used           {', '.join(summary['models'])}")
    if summary.get("repeat"):
        repeat = summary["repeat"]
        print(f"Second pass           {repeat['decisions_compared']} decisions compared, "
              f"{repeat['identical']} identical ({repeat['agreement_pct']}%)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit a live BriefReady deployment on the real briefs.")
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--set", default=str(DEFAULT_SET))
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--repeat", type=int, default=1, help="run the set this many times (2 gives self-consistency)")
    parser.add_argument("--pause", type=float, default=0.0)
    parser.add_argument("--max-wait", type=float, default=120.0,
                        help="longest wait when the server says it is rate limited")
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--out", default=None)
    parser.add_argument("--classify", action="store_true",
                        help="measure the kind detector alone, against the set's own mapping")
    args = parser.parse_args(argv)

    data = json.loads(Path(args.set).read_text(encoding="utf-8"))
    requests = data["requests"][: args.limit] if args.limit else data["requests"]

    if args.classify:
        summary = classify_audit(args.base_url, requests, args.api_key, args.timeout, args.max_wait)
        print_classify(summary)
        if args.out:
            Path(args.out).write_text(json.dumps({"base_url": args.base_url, "classify": summary}, indent=2),
                                      encoding="utf-8")
            print(f"written to {args.out}")
        return 0

    passes: list[list[dict]] = []
    for attempt in range(max(1, args.repeat)):
        if attempt:
            print(f"second pass, {len(requests)} briefs", file=sys.stderr)
        entries = []
        for index, request in enumerate(requests, start=1):
            project_type = request.get("project_type") or data.get("project_type") or "website"
            entry = audit_one(args.base_url, request, project_type, args.api_key, args.timeout, args.max_wait)
            entries.append(entry)
            print(f"{index:>2}/{len(requests)}  {request['id']:<7} {project_type:<14} "
                  f"{'ok' if entry['ok'] else entry['error'][:60]}", file=sys.stderr)
            if args.pause:
                import time
                time.sleep(args.pause)
        passes.append(entries)

    summary = summarise(passes[0], passes[1] if len(passes) > 1 else None)
    print_report(summary)

    if args.out:
        Path(args.out).write_text(
            json.dumps({"base_url": args.base_url, "summary": summary, "passes": passes}, indent=2),
            encoding="utf-8",
        )
        print(f"written to {args.out}")

    return 0 if not summary["failures"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
