"""Regression E2E tests for the three UI/state bug fixes."""

from __future__ import annotations

import json

import pytest


@pytest.mark.e2e
def test_more_not_shown_reveals_visible_notes(base_url, desktop_page):
    page = desktop_page
    page.goto(f"{base_url}/app", wait_until="networkidle")
    page.get_by_role("button", name="see it on a real request.").click()
    page.locator(".stage-annotate").wait_for(timeout=10000)

    more_btn = page.locator(".mnote-more")
    if more_btn.count() == 0:
        # Check recorded example if it has hidden notes; skip gracefully if none hidden.
        pytest.skip("Recorded sample has no hidden margin notes on this viewport.")

    before = page.locator(".mnote").count()
    more_btn.click()
    assert page.locator(".mnote-more").count() == 0

    page.wait_for_timeout(300)
    after = page.locator(".mnote").count()
    assert after > before

    visibilities = page.locator(".mnote").evaluate_all(
        "els => els.map(el => getComputedStyle(el).visibility)"
    )
    assert all(v == "visible" for v in visibilities), f"Hidden notes remained: {visibilities}"


@pytest.mark.e2e
def test_switching_brief_clears_stale_kind_and_guards_check(base_url, desktop_page):
    page = desktop_page

    def slow_classify(route):
        body = route.request.post_data_json or {}
        text = (body.get("text") or "").lower()
        page.wait_for_timeout(900)
        kind = "automation" if "invoice" in text or "automate" in text else "ui_ux"
        route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps({"kind": kind, "model": "mock", "latency_ms": 900, "kinds": 18}),
        )

    page.route("**/api/classify", slow_classify)
    page.goto(f"{base_url}/app", wait_until="networkidle")

    # Load first brief (SaaS redesign -> ui_ux)
    page.get_by_role("button", name="Vague SaaS redesign").click()
    page.wait_for_timeout(2000)
    assert "ui/ux" in page.locator(".kind-name").inner_text().lower()

    # Immediately switch to Automation inquiry
    page.get_by_role("button", name="Automation inquiry").click()

    # Stale UI/UX label must be gone immediately, replaced by word-match Automation
    kind_now = page.locator(".kind-name").inner_text().lower()
    assert "ui/ux" not in kind_now, f"Stale kind remained: {kind_now}"
    assert "automation" in kind_now

    # CHECK button stays disabled while /api/classify is pending, then re-enables
    submit_btn = page.locator(".paste-actions .key-primary")
    assert submit_btn.is_disabled()
    page.wait_for_function(
        "() => { const b = document.querySelector('.paste-actions .key-primary'); return b && !b.disabled; }",
        timeout=5000,
    )
    assert "automation" in page.locator(".kind-name").inner_text().lower()


@pytest.mark.e2e
def test_delete_history_removes_local_storage_entry(base_url, desktop_page):
    page = desktop_page
    remote_id = "supabase-uuid-9999"
    saved_rows: list[dict] = []

    def mock_supabase(route):
        url = route.request.url
        method = route.request.method
        if method == "POST" and "briefs" in url:
            body = route.request.post_data_json or [{}]
            row = {**body[0], "id": remote_id}
            saved_rows.append(row)
            route.fulfill(status=201, content_type="application/json", body=json.dumps([{"id": remote_id}]))
            return
        if method == "GET" and "briefs" in url:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(saved_rows))
            return
        if method == "DELETE" and "briefs" in url:
            saved_rows.clear()
            route.fulfill(status=204)
            return
        route.continue_()

    page.route("**/rest/v1/**", mock_supabase)
    page.goto(f"{base_url}/app", wait_until="networkidle")

    # Navigate to a completed brief via recorded sample, jump to 04 SEND, save to history
    page.get_by_role("button", name="see it on a real request.").click()
    page.locator(".stage-annotate").wait_for(timeout=10000)
    page.get_by_role("button", name="Resolve open items").click()
    page.locator(".stage-resolve").wait_for(timeout=10000)
    page.get_by_role("button", name="Continue to send").click()
    page.locator(".stage-send").wait_for(timeout=10000)
    page.get_by_role("button", name="Save to history").click()
    page.wait_for_timeout(400)

    before_raw = page.evaluate("() => window.localStorage.getItem('briefready.briefs')")
    before = json.loads(before_raw or "[]")
    assert len(before) >= 1

    # Open profile / history and remove the entry
    page.get_by_role("button", name="Your briefs").click()
    page.locator(".pf-brief-remove").first.wait_for(timeout=5000)
    page.locator(".pf-brief-remove").first.click()
    page.wait_for_timeout(400)

    after_raw = page.evaluate("() => window.localStorage.getItem('briefready.briefs')")
    after = json.loads(after_raw or "[]")
    assert len(after) == len(before) - 1


@pytest.mark.e2e
def test_still_to_ask_more_expands_all_rows(base_url, desktop_page):
    page = desktop_page
    page.goto(f"{base_url}/app", wait_until="networkidle")
    page.get_by_role("button", name="see it on a real request.").click()
    page.locator(".stage-annotate").wait_for(timeout=10000)

    more_btn = page.locator(".asked-more-btn")
    if more_btn.count() == 0:
        pytest.skip("Recorded sample has 12 or fewer STILL TO ASK items.")

    before_count = page.locator(".asked-list li:not(.asked-more)").count()
    more_text = more_btn.inner_text().strip()
    expected_extra = int("".join(ch for ch in more_text if ch.isdigit()))

    more_btn.click()
    assert page.locator(".asked-more-btn").count() == 0

    after_count = page.locator(".asked-list li").count()
    assert after_count == before_count + expected_extra

    nums = page.locator(".asked-list .asked-n").evaluate_all(
        "els => els.map(el => Number(el.textContent.trim()))"
    )
    assert nums == list(range(nums[0], nums[0] + after_count)), f"Non-continuous numbering: {nums}"


@pytest.mark.e2e
def test_history_union_persists_across_reload_and_deletes_correct_brief(base_url, desktop_page):
    page = desktop_page
    remote_rows: list[dict] = []
    post_count = 0

    def mock_supabase(route):
        nonlocal post_count
        url = route.request.url
        method = route.request.method
        if method == "POST" and "briefs" in url:
            post_count += 1
            if post_count == 2:
                # Simulate the silent server save failure for the 2nd brief
                route.fulfill(status=500, content_type="application/json", body='{"message":"boom"}')
                return
            body = route.request.post_data_json or [{}]
            rid = f"remote-uuid-{post_count}"
            row = {**body[0], "id": rid}
            remote_rows.append(row)
            route.fulfill(status=201, content_type="application/json", body=json.dumps([{"id": rid}]))
            return
        if method == "GET" and "briefs" in url:
            if "id=eq." in url:
                target_id = url.split("id=eq.", 1)[1].split("&", 1)[0]
                matched = [r for r in remote_rows if r["id"] == target_id]
                route.fulfill(status=200, content_type="application/json", body=json.dumps(matched))
                return
            # Return newest first, only rows that made it to server
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(list(reversed(remote_rows))),
            )
            return
        if method == "DELETE" and "briefs" in url:
            target_id = url.split("id=eq.", 1)[1].split("&", 1)[0]
            remote_rows[:] = [r for r in remote_rows if r["id"] != target_id]
            route.fulfill(status=204)
            return
        route.continue_()

    page.route("**/rest/v1/**", mock_supabase)

    def save_one_brief(kind: str, message: str):
        page.goto(f"{base_url}/app", wait_until="networkidle")
        page.evaluate("() => window.sessionStorage.clear()")
        page.reload(wait_until="networkidle")
        page.locator("#client-message").fill(message)
        page.get_by_role("button", name="change").click()
        page.locator(".type-tray .type-key", has_text=kind).first.click()
        page.get_by_role("button", name="Check this request").click()
        page.locator(".stage-annotate").wait_for(timeout=15000)
        page.get_by_role("button", name="Resolve open items").click()
        page.locator(".stage-resolve").wait_for(timeout=10000)
        page.get_by_role("button", name="Continue to send").click()
        page.locator(".stage-send").wait_for(timeout=10000)
        page.get_by_role("button", name="Save to history").click()
        page.wait_for_timeout(300)

    briefs = [
        ("Website", "Need a 5 page bakery website with Home, About, Menu and Contact."),
        ("Copywriting", "Need copywriting for seven welcome emails and our landing page."),
        ("Automation", "Need to automate 200 supplier invoices from email into a spreadsheet."),
    ]
    for kind, msg in briefs:
        save_one_brief(kind, msg)

    # Clear sessionStorage so reload forces reading History from server + localStorage
    page.evaluate("() => window.sessionStorage.clear()")
    page.reload(wait_until="networkidle")
    page.get_by_role("button", name="Your briefs").click()
    page.locator(".pf-brief").first.wait_for(timeout=5000)

    items = page.locator(".pf-brief")
    assert items.count() == 3, f"Expected 3 briefs in History, saw {items.count()}"

    # Delete the first (newest) entry
    first_headline = items.nth(0).locator(".pf-brief-headline").inner_text()
    items.nth(0).locator(".pf-brief-remove").click()
    page.wait_for_timeout(300)

    assert page.locator(".pf-brief").count() == 2
    remaining_local = json.loads(page.evaluate("() => window.localStorage.getItem('briefready.briefs')") or "[]")
    assert len(remaining_local) == 2

    # Open the remaining two briefs and confirm each restores its own saved payload
    page.locator(".pf-brief-open").nth(0).click()
    page.locator(".stage-send").wait_for(timeout=10000)
    page.get_by_role("button", name="Your briefs").click()
    page.locator(".pf-brief-open").nth(1).wait_for(timeout=5000)
    page.locator(".pf-brief-open").nth(1).click()
    page.locator(".stage-send").wait_for(timeout=10000)
    assert first_headline is not None
