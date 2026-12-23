#!/usr/bin/env python3
"""Measure how often the system's statuses agree with the hand labels.

Runs the real pipeline against a deployed instance, one request at a time, and
compares every checklist row with the label written by hand in
`data/agreement_set.json`.

    python scripts/agreement.py --base-url https://briefready.onrender.com

Optional:
    --api-key TOKEN     sent as `Authorization: Bearer TOKEN`. Only needed when
                        the server sets BRIEFREADY_TOKEN; it is not the Gemini
                        key, which stays on the server.
    --set PATH          another label file
    --project-type      checklist to run (default: the set's own type)
    --out PATH          write the full result as JSON
    --limit N           run only the first N requests
    --pause SECONDS     wait between requests (default 0)
    --max-wait SECONDS  longest wait when the server says it is rate limited

The script prints, per checklist item and overall, the agreement rate between
the hand labels and the system's statuses, and every case where they disagree.
It never prints a number it did not compute: if the run fails, it says so and
exits non-zero.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SET = ROOT / "data" / "agreement_set.json"

STATUSES = ("Confirmed", "Unclear", "Missing")


# --------------------------------------------------------------------------
# reading the label set
# --------------------------------------------------------------------------
def load_set(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    problems = validate_set(data)
    if problems:
        raise ValueError("; ".join(problems))
    return data


def validate_set(data: dict) -> list[str]:
    """Every request must label every checklist item, with one of the three words."""
    problems: list[str] = []
    items = data.get("items") or []
    if not items:
        problems.append("the set names no checklist items")
    requests = data.get("requests") or []
    if not requests:
        problems.append("the set has no requests")
    seen_ids: set[str] = set()
    for request in requests:
        rid = request.get("id", "?")
        if rid in seen_ids:
            problems.append(f"duplicate request id {rid}")
        seen_ids.add(rid)
        if not str(request.get("text", "")).strip():
            problems.append(f"{rid} has no text")
        labels = request.get("labels") or {}
        missing = [item for item in items if item not in labels]
        extra = [key for key in labels if key not in items]
        if missing:
            problems.append(f"{rid} is missing labels for {', '.join(missing)}")
        if extra:
            problems.append(f"{rid} labels unknown items {', '.join(extra)}")
        for item, value in labels.items():
            if value not in STATUSES:
                problems.append(f"{rid} labels {item} as {value!r}")
    return problems


# --------------------------------------------------------------------------
# talking to the service
# --------------------------------------------------------------------------
def post_check(base_url: str, text: str, project_type: str, api_key: str | None, timeout: float) -> dict:
    url = base_url.rstrip("/") + "/api/check"
    body = json.dumps({"text": text, "project_type": project_type}).encode("utf-8")
    headers = {"content-type": "application/json"}
    if api_key:
        headers["authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def statuses_from_run(payload: dict) -> dict[str, str]:
    """Pull {item id: status} out of an /api/check response."""
    run = payload.get("run") or {}
    rows = run.get("rows")
    if not isinstance(rows, list):
        raise ValueError("the response had no run.rows")
    out: dict[str, str] = {}
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get("id"), str):
            out[row["id"]] = str(row.get("status"))
    return out


# --------------------------------------------------------------------------
# comparing
# --------------------------------------------------------------------------
def compare(request: dict, system: dict[str, str], items: list[str]) -> dict:
    rows = []
    for item in items:
        hand = request["labels"][item]
        got = system.get(item)
        rows.append({
            "item": item,
            "hand": hand,
            "system": got,
            "agree": got == hand,
        })
    agree = sum(1 for row in rows if row["agree"])
    return {
        "id": request["id"],
        "agree": agree,
        "total": len(rows),
        "rows": rows,
        "disagreements": [row for row in rows if not row["agree"]],
    }


def summarise(results: list[dict], items: list[str]) -> dict:
    """Overall and per-item agreement, plus the disagreement list."""
    total_agree = sum(result["agree"] for result in results)
    total_rows = sum(result["total"] for result in results)
    per_item = []
    for item in items:
        agree = 0
        for result in results:
            row = next((entry for entry in result["rows"] if entry["item"] == item), None)
            if row and row["agree"]:
                agree += 1
        per_item.append({
            "item": item,
            "agree": agree,
            "total": len(results),
            "rate": round(agree / len(results), 4) if results else 0.0,
        })
    return {
        "requests": len(results),
        "rows": total_rows,
        "agree": total_agree,
        "rate": round(total_agree / total_rows, 4) if total_rows else 0.0,
        "per_item": per_item,
        "disagreements": [
            {"request": result["id"], **row}
            for result in results
            for row in result["disagreements"]
        ],
    }


# --------------------------------------------------------------------------
# printing
# --------------------------------------------------------------------------
def format_report(summary: dict) -> str:
    lines = ["Agreement with the hand labels", ""]
    lines.append(f"  requests {summary['requests']}, comparisons {summary['rows']}, "
                 f"agree {summary['agree']} ({summary['rate']:.1%})")
    lines.append("")
    lines.append("Per item (agreement across the requests that carry it):")
    for entry in summary["per_item"]:
        lines.append(f"  {entry['item']:<4} {entry['agree']:>3}/{entry['total']:<3} {entry['rate']:>6.1%}")
    lines.append("")
    if summary["disagreements"]:
        lines.append(f"Disagreements ({len(summary['disagreements'])}):")
        for row in summary["disagreements"]:
            lines.append(f"  {row['request']}  {row['item']:<4} hand {row['hand']:<9} system {row['system']}")
    else:
        lines.append("Disagreements: none.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agreement run against a live BriefReady instance.")
    parser.add_argument("--base-url", required=True, help="e.g. https://briefready.onrender.com")
    parser.add_argument("--api-key", default=None, help="bearer token, when the server sets BRIEFREADY_TOKEN")
    parser.add_argument("--set", default=str(DEFAULT_SET))
    parser.add_argument("--project-type", default=None)
    parser.add_argument("--out", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--pause", type=float, default=0.0)
    parser.add_argument("--max-wait", type=float, default=900.0)
    parser.add_argument("--timeout", type=float, default=120.0)
    args = parser.parse_args(argv)

    data = load_set(Path(args.set))
    items = data["items"]
    project_type = args.project_type or data.get("project_type", "website")
    requests = data["requests"][: args.limit] if args.limit else data["requests"]

    results = []
    for index, request in enumerate(requests, start=1):
        attempt = 0
        while True:
            attempt += 1
            try:
                payload = post_check(args.base_url, request["text"], project_type, args.api_key, args.timeout)
                break
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:300]
                if exc.code == 429 and attempt <= 3:
                    wait = float(exc.headers.get("retry-after") or 60)
                    if wait > args.max_wait:
                        print(f"{request['id']}: rate limited, retry-after {wait:.0f}s is over "
                              f"--max-wait {args.max_wait:.0f}s. Stop.", file=sys.stderr)
                        return 2
                    print(f"{request['id']}: rate limited, waiting {wait:.0f}s", file=sys.stderr)
                    time.sleep(wait)
                    continue
                print(f"{request['id']}: HTTP {exc.code} {detail}", file=sys.stderr)
                return 2
            except (urllib.error.URLError, TimeoutError, ValueError) as exc:
                print(f"{request['id']}: {exc.__class__.__name__}: {exc}", file=sys.stderr)
                return 2
        try:
            statuses = statuses_from_run(payload)
        except ValueError as exc:
            print(f"{request['id']}: {exc}", file=sys.stderr)
            return 2
        result = compare(request, statuses, items)
        results.append(result)
        print(f"  [{index}/{len(requests)}] {request['id']}: {result['agree']}/{result['total']}", file=sys.stderr)
        if args.pause:
            time.sleep(args.pause)

    summary = summarise(results, items)
    print(format_report(summary))
    if args.out:
        Path(args.out).write_text(
            json.dumps({"base_url": args.base_url, "project_type": project_type,
                        "summary": summary, "results": results}, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"\nwritten to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
