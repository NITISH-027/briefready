"""Mobile viewport (390x844) smoke test across all four stations."""

from __future__ import annotations

import pytest


@pytest.mark.e2e
def test_mobile_stations_no_horizontal_scroll(base_url, mobile_page):
    page = mobile_page
    page.goto(f"{base_url}/app", wait_until="networkidle")

    def assert_no_overflow(label: str):
        overflow = page.evaluate(
            "() => document.documentElement.scrollWidth > document.documentElement.clientWidth + 1"
        )
        assert not overflow, f"Horizontal overflow detected on {label}"

    # 01 PASTE
    assert_no_overflow("paste")
    assert page.get_by_role("button", name="Check this request").is_visible()

    page.locator("#client-message").fill("Need a website for my bakery with Home and Contact pages.")
    page.get_by_role("button", name="Check this request").click()

    # 02 ANNOTATE
    page.locator(".stage-annotate").wait_for(timeout=15000)
    assert_no_overflow("annotate")
    assert page.get_by_role("button", name="Check this request").is_visible()

    # 03 RESOLVE
    page.get_by_role("button", name="Check this request").click()
    page.locator(".stage-resolve").wait_for(timeout=10000)
    assert_no_overflow("resolve")
    assert page.get_by_role("button", name="Continue to send").is_visible()

    # 04 SEND
    page.get_by_role("button", name="Continue to send").click()
    page.locator(".stage-send").wait_for(timeout=10000)
    assert_no_overflow("send")
    assert page.get_by_role("button", name="Copy", exact=True).is_visible()
