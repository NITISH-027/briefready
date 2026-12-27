#!/usr/bin/env python3
"""Lint a checklist against the real briefs it is meant for.

A checklist is data, so it cannot fail a test the way code can. What it can do
is ask for decisions no client ever answers, or ask for ones every client
answers by accident. Both look fine in the file and both make the product look
stupid on a real request, so this script measures them.

    python scripts/checklist_lint.py
    python scripts/checklist_lint.py --checklist video_editing --verbose

For every item it runs that item's own `settles` patterns against each real
brief mapped to the checklist, and reports the count, with one flag:

    NEVER   no brief in the category fires the item's rule at all

That flag is the one thing this can prove offline: a rule that never fires
anywhere is a broken pattern, a typo, or a decision nobody ever answers, and
all three are worth fixing before a judge finds them. The high end of the range
is not a defect. A long brief mentions many things, so a rule matching most of
them is expected; whether the system then marks the row correctly is a question
only a real run can answer, which is what scripts/agreement.py does against a
deployment. This script is the cheap pass before that one.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api import status_engine  # noqa: E402

CHECKLIST_DIR = ROOT / "api" / "checklists"
BRIEFS = ROOT / "data" / "real_briefs.json"

# Which kind of work each category in the freelancer's inbox asks for. The map
# is the product's own claim about what it covers, so it lives in one place.
CATEGORY_TO_CHECKLIST = {
    "Web Design": "website",
    "Web Development": "website",
    "E-commerce": "website",
    "Landing Page": "website",
    "WordPress": "website",
    "Mobile App": "mobile_app",
    "App Development": "mobile_app",
    "Software": "web_app",
    "Automation": "automation",
    "Integration": "automation",
    "Email Marketing": "automation",
    "Video Editing": "video_editing",
    "Branding": "branding",
    "Graphic Design": "graphic_design",
    "Copywriting": "copywriting",
    "Content": "copywriting",
    "Photography": "photography",
    "SEO": "seo",
    "UI/UX": "ui_ux",
    "UX Research": "ui_ux",
    "Print Design": "print_design",
    "Presentation Design": "presentation",
    "Data": "data_analysis",
    "Analytics": "data_analysis",
    "AI / Data": "data_analysis",
    "Cybersecurity": "security_review",
    "Maintenance": "maintenance",
    "Performance": "performance",
    "AI Integration": "ai_assistant",
}


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def briefs_by_checklist() -> dict[str, list[dict]]:
    data = load(BRIEFS)
    out: dict[str, list[dict]] = {}
    for brief in data["briefs"]:
        target = CATEGORY_TO_CHECKLIST.get(brief["category"])
        if target:
            out.setdefault(target, []).append(brief)
    return out


def lint_one(checklist: dict, briefs: list[dict], verbose: bool) -> dict:
    rows = []
    for item in checklist["items"]:
        spec = item.get("settles")
        fired = [
            brief["id"] for brief in briefs
            if status_engine.settles(brief["text"], brief["text"], spec)
        ]
        rate = round(len(fired) / len(briefs), 3) if briefs else 0.0
        rows.append({
            "item": item["id"],
            "decision": item["decision"],
            "fired": len(fired),
            "of": len(briefs),
            "rate": rate,
            "never": len(fired) == 0,
            "always": bool(briefs) and len(fired) == len(briefs),
            "briefs": fired,
        })
    return {
        "checklist": checklist["id"],
        "label": checklist.get("label", ""),
        "items": len(checklist["items"]),
        "briefs": len(briefs),
        "rows": rows,
    }


def format_report(result: dict, verbose: bool) -> str:
    lines = [f"{result['checklist']}  ({result['label']})  items {result['items']}, briefs {result['briefs']}"]
    if not result["briefs"]:
        lines.append("  no real briefs mapped to this checklist yet")
        return "\n".join(lines)
    for row in result["rows"]:
        flag = "  NEVER" if row["never"] else ""
        lines.append(f"  {row['item']:<4} {row['fired']:>2}/{row['of']:<2} {row['rate']:>6.0%}  {row['decision'][:58]}{flag}")
        if verbose and row["briefs"]:
            lines.append(f"       {', '.join(row['briefs'])}")
    never = [row["item"] for row in result["rows"] if row["never"]]
    lines.append(f"  rules that never fire: {', '.join(never) if never else 'none'}")
    lines.append("  (a rule that fires on most briefs is normal; only a rule that fires on none is broken)")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lint checklists against the real briefs.")
    parser.add_argument("--checklist", default=None, help="one checklist id; default is every file")
    parser.add_argument("--verbose", action="store_true", help="list the brief ids behind each count")
    parser.add_argument("--json", dest="as_json", action="store_true")
    args = parser.parse_args(argv)

    mapped = briefs_by_checklist()
    paths = sorted(CHECKLIST_DIR.glob("*.json"))
    if args.checklist:
        paths = [path for path in paths if path.stem == args.checklist]
        if not paths:
            print(f"no checklist called {args.checklist}", file=sys.stderr)
            return 2

    results = []
    for path in paths:
        checklist = load(path)
        result = lint_one(checklist, mapped.get(checklist["id"], []), args.verbose)
        results.append(result)
        if not args.as_json:
            print(format_report(result, args.verbose))
            print()

    if args.as_json:
        print(json.dumps(results, indent=2))

    unmapped = [checklist["id"] for checklist in (load(path) for path in paths)
                if checklist["id"] not in mapped]
    if unmapped and not args.as_json:
        print(f"checklists with no real briefs to lint against: {', '.join(unmapped)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
