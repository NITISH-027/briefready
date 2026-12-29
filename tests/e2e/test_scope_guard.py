"""E2E tests for the Scope Guard on 04 SEND."""

from __future__ import annotations

import pytest


@pytest.mark.e2e
def test_scope_guard_blocks_quote_until_overridden(base_url, desktop_page):
    page = desktop_page
    page.goto(f"{base_url}/app", wait_until="networkidle")
    page.locator("#client-message").fill(
        "Need a website for my bakery with Home, About, Contact. Budget around ₹50,000, within 3 weeks."
    )
    page.get_by_role("button", name="Check this request").click()
    page.locator(".stage-annotate").wait_for(timeout=15000)

    page.get_by_role("button", name="Resolve open items").click()
    page.locator(".stage-resolve").wait_for(timeout=10000)

    page.get_by_role("button", name="Continue to send").click()
    page.locator(".stage-send").wait_for(timeout=10000)

    # Guard banner must appear while open items remain
    guard = page.locator(".scope-guard")
    guard.wait_for(timeout=5000)
    assert "Quote blocked" in guard.inner_text()

    # Quote export controls are disabled; question email links stay active
    assert page.get_by_role("button", name="Copy", exact=True).is_disabled()
    assert page.get_by_role("button", name="Print or save as PDF").is_disabled()
    assert page.get_by_role("button", name="Copy link").is_disabled()
    # Slip body shows waiting state and hides character count while blocked
    assert "waiting for the open decisions to be resolved." in page.locator(".slip-text").inner_text().lower()
    assert page.locator(".slip-count").count() == 0

    # Override unlocks the quote cleanly so demos never dead-end
    page.get_by_role("button", name="Override & quote anyway").click()
    assert "Override active" in guard.inner_text()
    assert not page.get_by_role("button", name="Copy", exact=True).is_disabled()
    assert not page.get_by_role("button", name="Print or save as PDF").is_disabled()
    assert not page.get_by_role("button", name="Copy link").is_disabled()
    assert "waiting for the open decisions to be resolved." not in page.locator(".slip-text").inner_text().lower()
    assert page.locator(".slip-count").count() == 1
