"""The three things a finished brief has to do without an account: print as
paper, leave as a mail draft the person sends themselves, and travel in a link
that stores nothing.

All of it runs in real Chromium against the recorded server, so no test here
needs a model key or a network call.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

FIXTURE_PATH = Path(__file__).resolve().parent.parent.parent / "api" / "fixtures" / "recorded_website.json"
SAMPLE_BRIEF = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))["source_text"]
# A phrase that appears in the brief and nowhere in a URL that carries it.
MARKER = SAMPLE_BRIEF.split(".")[0][:40].strip()
MAIL_SUBJECT = "The questions from BriefReady on this brief"


def open_the_brief(page, base_url: str) -> None:
    """Paste, check, and walk to 04 SEND without editing a single row."""
    page.goto(f"{base_url}/app", wait_until="networkidle")
    page.locator("#client-message").fill(SAMPLE_BRIEF)
    page.get_by_role("button", name="Check this request").click()
    page.locator(".stage-annotate").wait_for(timeout=15000)
    page.get_by_role("button", name="Resolve open items").click()
    page.locator(".stage-resolve").wait_for(timeout=10000)
    page.get_by_role("button", name="Continue to send").click()
    page.locator(".stage-send").wait_for(timeout=10000)


@pytest.mark.e2e
def test_print_shows_the_brief_and_nothing_else(base_url, desktop_page):
    page = desktop_page
    open_the_brief(page, base_url)

    # On screen: the print button is there, and so is the desk around the sheet.
    assert page.get_by_role("button", name="Print or save as PDF").is_visible()
    assert page.locator(".stations").is_visible()
    assert page.locator(".returned-actions").is_visible()

    page.emulate_media(media="print")

    # On paper: the brief survives, the desk does not.
    assert page.locator(".brief-sheet").is_visible()
    assert page.locator(".brief-headline").is_visible()
    assert page.locator(".brief-notsaid").is_visible()
    assert page.locator(".stations").is_hidden()
    assert page.locator(".clerk-mark").is_hidden()
    assert page.locator(".returned-actions").is_hidden()
    assert page.locator(".returned-hint").is_hidden()
    assert page.locator(".slip").is_hidden()
    assert page.locator(".mascot-wrap").is_hidden()
    # Each open question keeps its default on paper, and only on paper.
    assert page.locator(".ns-default").first.is_visible()

    # A brief with twenty decisions still prints on one or two sheets.
    pdf = page.pdf(format="A4")
    printed_pages = len(re.findall(rb"/Type\s*/Page[^s]", pdf))
    assert 1 <= printed_pages <= 2, f"printed {printed_pages} pages"

    page.emulate_media(media="screen")
    assert page.locator(".stations").is_visible()
    assert page.locator(".returned-actions").is_visible()
    assert page.locator(".ns-default").first.is_hidden()


@pytest.mark.e2e
def test_email_opens_every_open_question_in_their_own_mail(base_url, desktop_page):
    page = desktop_page
    open_the_brief(page, base_url)

    links = page.locator('a.slip-key[href^="mailto:"]')
    assert links.count() >= 1
    hrefs = [links.nth(index).get_attribute("href") for index in range(links.count())]
    assert all(href.startswith("mailto:") for href in hrefs)
    assert f"subject={MAIL_SUBJECT.replace(' ', '%20')}" in hrefs[0]

    bodies = []
    for href in hrefs:
        body = parse_qs(urlparse(href).query)["body"][0]
        assert len(body) <= 2000, f"one part is {len(body)} characters"
        bodies.append(body)
    body = "\n\n".join(bodies)

    assert "This brief came from BriefReady." in body

    not_said = page.locator(".brief-notsaid").inner_text()
    decisions = [part.strip() for part in re.split(r"\d+\)\s*", not_said) if part.strip()]
    assert len(decisions) >= 10
    for decision in decisions:
        assert decision in body, f"missing from the draft: {decision}"

    assert body.count("question:") >= len(decisions)
    assert body.count("default:") >= len(decisions)


@pytest.mark.e2e
def test_share_link_round_trips_the_brief_and_never_reaches_the_server(
    base_url, desktop_page, browser_instance
):
    page = desktop_page
    open_the_brief(page, base_url)
    tally = page.locator(".brief-notsaid").inner_text()

    override_btn = page.get_by_role("button", name="Override & quote anyway")
    if override_btn.count() > 0:
        override_btn.click()

    page.get_by_role("button", name="Copy link").click()
    page.wait_for_timeout(400)
    link = page.evaluate("() => navigator.clipboard.readText()")

    assert link.startswith("http"), link
    assert "#b=" in link, link
    assert len(link) <= 8000, f"the link is {len(link)} characters"
    # The brief rides in the fragment, which a browser never sends to a server.
    assert MARKER not in link.split("#", 1)[0]

    seen: list[str] = []
    context = browser_instance.new_context(viewport={"width": 1440, "height": 900})
    fresh = context.new_page()
    fresh.on("request", lambda request: seen.append(f"{request.url} {request.post_data or ''}"))
    try:
        fresh.goto(link, wait_until="networkidle")
        fresh.locator(".stage-send").wait_for(timeout=15000)
        assert fresh.locator(".brief-sheet").is_visible()
        assert fresh.get_by_text("Opened from a shared link").is_visible()
        assert fresh.locator(".brief-notsaid").inner_text() == tally
    finally:
        context.close()

    leaked = [
        entry
        for entry in seen
        if MARKER in entry and "#b=" not in entry.split(" ", 1)[0]
    ]
    assert leaked == [], f"the brief reached the server in: {leaked}"
