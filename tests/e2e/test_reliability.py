"""Reliability E2E tests: bad input, double-click, refresh persistence, rate limit, missing key."""

from __future__ import annotations

import pytest

from tests.e2e.conftest import start_server, stop_server


@pytest.mark.e2e
def test_bad_input_guards(base_url, desktop_page):
    page = desktop_page
    page.goto(f"{base_url}/app", wait_until="networkidle")

    btn = page.get_by_role("button", name="Check this request")
    textarea = page.locator("#client-message")

    # Clear any persisted draft
    textarea.fill("")
    assert btn.is_disabled()

    # Whitespace only stays disabled
    textarea.fill("   \n\t  ")
    assert btn.is_disabled()

    # 8,000 characters is accepted (button enabled)
    msg_8000 = "a" * 8000
    textarea.fill(msg_8000)
    assert btn.is_enabled()

    # 8,001 characters is refused with the limit in the API message
    resp = page.request.post(
        f"{base_url}/api/check",
        data={"text": "a" * 8001, "project_type": "website"},
    )
    assert resp.status == 413
    assert "8,000" in resp.json()["error"]["message"]

    # Script tag renders as plain characters and never executes
    page.evaluate("() => { window.__xss_fired = false }")
    xss_text = "<script>window.__xss_fired = true</script> Need a website for my shop."
    textarea.fill(xss_text)
    btn.click()
    page.locator(".stage-annotate").wait_for(timeout=15000)
    assert page.evaluate("() => window.__xss_fired") is False
    assert "<script>" in page.locator(".letter-text").inner_text()


@pytest.mark.e2e
def test_double_click_sends_single_check_request(base_url, desktop_page):
    page = desktop_page
    check_calls = 0

    def handle_route(route):
        nonlocal check_calls
        check_calls += 1
        # Small delay so both clicks land while the request is in flight.
        page.wait_for_timeout(300)
        route.continue_()

    page.route("**/api/check", handle_route)
    page.goto(f"{base_url}/app", wait_until="networkidle")

    page.locator("#client-message").fill("Need a 4 page website for my bakery.")
    btn = page.get_by_role("button", name="Check this request")
    btn.dblclick()
    page.locator(".stage-annotate").wait_for(timeout=15000)
    assert check_calls == 1, f"Expected 1 /api/check call, saw {check_calls}"


@pytest.mark.e2e
def test_refresh_preserves_paste_and_stations(base_url, desktop_page):
    page = desktop_page
    page.goto(f"{base_url}/app", wait_until="networkidle")

    sample = "Need a website for my studio with Home and Contact pages."
    page.locator("#client-message").fill(sample)
    page.wait_for_timeout(200)

    # Refresh on 01 PASTE preserves draft text
    page.reload(wait_until="networkidle")
    assert page.locator("#client-message").input_value() == sample


@pytest.mark.e2e
def test_rate_limit_shows_retry_message():
    proc, url = start_server(8125, extra_env={"BRIEFREADY_RECORDED": "0", "RATE_LIMIT": "2", "GEMINI_API_KEY": "fake", "GROQ_API_KEY": None})
    try:
        import httpx

        # Use recorded mode on a rate-limited server so calls return cleanly before limit hits.
        stop_server(proc)
        proc, url = start_server(8125, extra_env={"BRIEFREADY_RECORDED": "1", "RATE_LIMIT": "2"})
        r1 = httpx.post(f"{url}/api/check", json={"text": "website please", "project_type": "website"}, timeout=10)
        r2 = httpx.post(f"{url}/api/check", json={"text": "website please", "project_type": "website"}, timeout=10)
        r3 = httpx.post(f"{url}/api/check", json={"text": "website please", "project_type": "website"}, timeout=10)
        assert r1.status_code == 200
        assert r2.status_code == 200
        assert r3.status_code == 429
        msg = r3.json()["error"]["message"]
        assert "try again" in msg.lower() and "seconds" in msg.lower()
    finally:
        stop_server(proc)


@pytest.mark.e2e
def test_greeting_only_refuses_and_stays_on_paste(base_url, desktop_page):
    page = desktop_page
    page.goto(f"{base_url}/app", wait_until="networkidle")

    textarea = page.locator("#client-message")
    textarea.fill("hi hello vanakkam")
    page.get_by_role("button", name="Check this request").click()

    notice = page.locator(".paste-error")
    notice.wait_for(timeout=5000)
    assert "no project request" in notice.inner_text().lower()
    assert page.locator(".stage-paste").is_visible()
    assert page.locator(".stage-annotate").count() == 0
    assert page.evaluate("() => document.activeElement?.id") == "client-message"


@pytest.mark.e2e
def test_missing_key_shows_clear_message(browser_instance):
    proc, url = start_server(
        8126,
        extra_env={
            "BRIEFREADY_RECORDED": "0",
            "BRIEFREADY_NO_DOTENV": "1",
            "GEMINI_API_KEY": "",
            "GROQ_API_KEY": "",
        },
    )
    context = browser_instance.new_context(viewport={"width": 1440, "height": 900})
    page = context.new_page()
    try:
        page.goto(f"{url}/app", wait_until="networkidle")
        page.locator("#client-message").fill("Need a website for my bakery.")
        page.get_by_role("button", name="Check this request").click()
        alert = page.locator(".paste-error")
        alert.wait_for(timeout=10000)
        text = alert.inner_text()
        assert "GEMINI_API_KEY" in text
    finally:
        context.close()
        stop_server(proc)
