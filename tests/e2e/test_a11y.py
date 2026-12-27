"""Accessibility audit across all four stations using axe-core."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

AXE_PATH = Path(__file__).resolve().parent.parent.parent / "web" / "node_modules" / "axe-core" / "axe.min.js"
REPORT_PATH = Path(__file__).resolve().parent / "a11y_report.json"


def run_axe(page, station: str) -> list[dict]:
    page.wait_for_timeout(300)
    page.add_script_tag(path=str(AXE_PATH))
    result = page.evaluate("() => axe.run()")
    return [
        {
            "station": station,
            "id": v["id"],
            "impact": v.get("impact"),
            "description": v.get("description"),
            "help": v.get("help"),
            "helpUrl": v.get("helpUrl"),
            "nodes": [n.get("target") for n in v.get("nodes", [])],
        }
        for v in result.get("violations", [])
    ]


@pytest.mark.e2e
def test_a11y_all_four_stations(base_url, desktop_page):
    assert AXE_PATH.is_file(), f"axe-core not found at {AXE_PATH}"
    page = desktop_page
    all_violations: list[dict] = []

    page.goto(f"{base_url}/app", wait_until="networkidle")
    all_violations.extend(run_axe(page, "paste"))

    page.locator("#client-message").fill(
        "Need a website for my bakery with Home, About, Contact. Budget around ₹50,000, within 3 weeks."
    )
    page.get_by_role("button", name="Check this request").click()
    page.locator(".stage-annotate").wait_for(timeout=15000)
    all_violations.extend(run_axe(page, "annotate"))

    page.get_by_role("button", name="Resolve open items").click()
    page.locator(".stage-resolve").wait_for(timeout=10000)
    all_violations.extend(run_axe(page, "resolve"))

    page.get_by_role("button", name="Continue to send").click()
    page.locator(".stage-send").wait_for(timeout=10000)
    all_violations.extend(run_axe(page, "send"))

    REPORT_PATH.write_text(json.dumps(all_violations, indent=2) + "\n", encoding="utf-8")

    severe = [v for v in all_violations if v.get("impact") in ("serious", "critical")]
    assert not severe, (
        f"Found {len(severe)} serious/critical axe violation(s): "
        + "; ".join(f"[{v['station']}] {v['impact']} {v['id']}" for v in severe)
    )
