"""End-to-end journey test across all four stations in real Chromium."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURE_PATH = Path(__file__).resolve().parent.parent.parent / "api" / "fixtures" / "recorded_website.json"
SAMPLE_BRIEF = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))["source_text"]


@pytest.mark.e2e
def test_full_journey_paste_to_send(base_url, desktop_page):
    page = desktop_page
    console_errors: list[str] = []
    failed_requests: list[str] = []

    page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
    page.on(
        "response",
        lambda res: failed_requests.append(f"{res.status} {res.url}") if res.status >= 400 else None,
    )

    page.goto(f"{base_url}/app", wait_until="networkidle")

    # 01 PASTE
    textarea = page.locator("#client-message")
    textarea.fill(SAMPLE_BRIEF)
    page.get_by_role("button", name="Check this request").click()

    # 02 ANNOTATE
    page.locator(".stage-annotate").wait_for(timeout=15000)
    assert page.locator(".letter-span, .letter-wash").count() >= 1
    assert page.locator(".mnote, .budget-card, .dcard").count() >= 1
    tally_cells = page.locator(".tally-cell")
    assert tally_cells.count() >= 3

    # 03 RESOLVE
    page.get_by_role("button", name="Resolve open items").click()
    page.locator(".stage-resolve").wait_for(timeout=10000)

    # Answer one open row by hand
    first_open = page.locator('.mnote[data-mark="unclear"], .mnote[data-mark="missing"], .dcard[data-mark="unclear"], .dcard[data-mark="missing"]').first
    first_open.click()
    write_btn = page.get_by_role("button", name="Write my own")
    if write_btn.count() == 0:
        cards = page.locator(".mnote, .dcard")
        for i in range(cards.count()):
            cards.nth(i).click()
            if page.get_by_role("button", name="Write my own").count() > 0:
                break
    page.get_by_role("button", name="Write my own").click()
    page.locator(".card-form input").fill("Custom confirmed answer by reviewer")
    page.get_by_role("button", name="Save").click()

    # Fill author attribution if prompted
    sign_input = page.locator(".foot-sign input")
    if sign_input.count() > 0:
        sign_input.fill("QA Tester")

    # Assert row shows assumed mark and attribution
    assert page.locator('.stamp[data-mark="assumed"]').count() >= 1
    assert "ASSUMED" in page.locator(".tally").inner_text().upper()
    assert "QA TESTER" in page.locator(".stage-resolve").inner_text().upper()

    # 04 SEND
    page.get_by_role("button", name="Continue to send").click()
    page.locator(".stage-send").wait_for(timeout=10000)
    send_text = page.locator(".stage-send").inner_text()
    assert "confirmed decisions" in send_text.lower()
    assert "not said" in send_text.lower()

    # Override scope guard before copying the quote brief
    override_btn = page.get_by_role("button", name="Override & quote anyway")
    if override_btn.count() > 0:
        override_btn.click()

    # Copy button writes text to clipboard
    page.get_by_role("button", name="Copy", exact=True).click()
    page.wait_for_timeout(300)
    clipboard_text = page.evaluate("() => navigator.clipboard.readText()")
    assert len(clipboard_text.strip()) > 0

    assert not console_errors, f"Console errors: {console_errors}"
    assert not failed_requests, f"Failed requests: {failed_requests}"
