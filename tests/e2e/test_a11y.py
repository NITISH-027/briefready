"""Accessibility audit across landing, desktop /app, mobile /app, and print using axe-core."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest

AXE_PATH = Path(__file__).resolve().parent.parent.parent / "web" / "node_modules" / "axe-core" / "axe.min.js"
REPORT_PATH = Path(__file__).resolve().parent / "a11y_report.json"


def run_axe(page, context_name: str) -> dict:
    page.wait_for_timeout(250)
    page.add_script_tag(path=str(AXE_PATH))
    result = page.evaluate("() => axe.run()")
    violations = [
        {
            "context": context_name,
            "id": v["id"],
            "impact": v.get("impact"),
            "description": v.get("description"),
            "help": v.get("help"),
            "helpUrl": v.get("helpUrl"),
            "nodes": [n.get("target") for n in v.get("nodes", [])],
        }
        for v in result.get("violations", [])
    ]
    return {
        "context": context_name,
        "axe_version": result.get("testEngine", {}).get("version", "unknown"),
        "passes": len(result.get("passes", [])),
        "incomplete": len(result.get("incomplete", [])),
        "violations": violations,
    }


def walk_four_stations(page, base_url: str, prefix: str) -> list[dict]:
    entries: list[dict] = []
    page.goto(f"{base_url}/app", wait_until="networkidle")
    entries.append(run_axe(page, f"{prefix}:paste"))

    page.locator("#client-message").fill(
        "Need a website for my bakery with Home, About, Contact. Budget around ₹50,000, within 3 weeks."
    )
    page.get_by_role("button", name="Check this request").click()
    page.locator(".stage-annotate").wait_for(timeout=15000)
    entries.append(run_axe(page, f"{prefix}:annotate"))

    page.get_by_role("button", name="Resolve open items").click()
    page.locator(".stage-resolve").wait_for(timeout=10000)
    entries.append(run_axe(page, f"{prefix}:resolve"))

    page.get_by_role("button", name="Continue to send").click()
    page.locator(".stage-send").wait_for(timeout=10000)
    entries.append(run_axe(page, f"{prefix}:send"))
    return entries


@pytest.mark.e2e
def test_a11y_all_four_stations(base_url, desktop_page, mobile_page):
    assert AXE_PATH.is_file(), f"axe-core not found at {AXE_PATH}"
    results: list[dict] = []

    # 1. Landing page — desktop & mobile
    desktop_page.goto(f"{base_url}/", wait_until="networkidle")
    results.append(run_axe(desktop_page, "landing-desktop"))

    mobile_page.goto(f"{base_url}/", wait_until="networkidle")
    results.append(run_axe(mobile_page, "landing-mobile"))

    # 2. All four /app stations — desktop & mobile
    results.extend(walk_four_stations(desktop_page, base_url, "desktop"))
    results.extend(walk_four_stations(mobile_page, base_url, "mobile"))

    # 3. Print media on /app send view
    desktop_page.emulate_media(media="print")
    results.append(run_axe(desktop_page, "print:send"))
    desktop_page.emulate_media(media="screen")

    all_violations = [v for r in results for v in r["violations"]]
    report = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "axe_version": results[0]["axe_version"] if results else "unknown",
        "contexts_audited": [
            {
                "context": r["context"],
                "passes": r["passes"],
                "incomplete": r["incomplete"],
                "violations": len(r["violations"]),
            }
            for r in results
        ],
        "totals": {
            "contexts": len(results),
            "passes": sum(r["passes"] for r in results),
            "incomplete": sum(r["incomplete"] for r in results),
            "violations": len(all_violations),
        },
        "violations": all_violations,
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    severe = [v for v in all_violations if v.get("impact") in ("serious", "critical")]
    assert not severe, (
        f"Found {len(severe)} serious/critical axe violation(s): "
        + "; ".join(f"[{v['context']}] {v['impact']} {v['id']}" for v in severe)
    )
