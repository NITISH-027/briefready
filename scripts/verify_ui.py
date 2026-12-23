"""Browser verification for BriefReady.

Walks all four screens against a running server using the recorded run, so it
needs no API key. Writes screenshots and prints a JSON report of what it saw.

    pip install playwright && playwright install chrome
    BRIEFREADY_URL=http://127.0.0.1:8000 python scripts/verify_ui.py
"""

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("BRIEFREADY_URL", "http://127.0.0.1:8000")
OUT = Path(os.environ.get("BRIEFREADY_SHOTS", "screenshots"))
OUT.mkdir(parents=True, exist_ok=True)

report = {}


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=2)
        page.goto(BASE, wait_until="networkidle")
        page.wait_for_selector("#client-message")

        report["paste_heading"] = page.inner_text("h1").replace("\n", " / ")
        report["chips"] = page.eval_on_selector_all(
            ".chip", "els => els.map(e => e.textContent.trim())"
        )
        report["limits_on_paste"] = page.eval_on_selector_all(
            ".limits dt", "els => els.map(e => e.textContent.trim())"
        )
        page.screenshot(path=str(OUT / "01-paste.png"), full_page=True)

        # ---- recorded run -> review
        page.get_by_role("button", name="Run the recorded example").click()
        page.wait_for_selector(".counts", timeout=15000)
        report["counts_text"] = page.inner_text(".counts").replace("\n", " | ")
        report["run_meta"] = page.inner_text(".run-meta")
        report["row_count"] = page.eval_on_selector_all(".row", "els => els.length")
        report["statuses"] = page.eval_on_selector_all(
            ".pill", "els => els.map(e => e.textContent.trim())"
        )
        report["highlight_count"] = page.eval_on_selector_all(".hl", "els => els.length")
        report["focusable_rows"] = page.eval_on_selector_all(
            ".row", "els => els.filter(e => e.tabIndex === 0).length"
        )
        report["section_titles"] = page.eval_on_selector_all(
            ".group-title", "els => els.map(e => e.textContent.trim())"
        )
        page.screenshot(path=str(OUT / "02-review.png"), full_page=True)
        page.screenshot(path=str(OUT / "02b-review-fold.png"))

        # keyboard: tab into a row and check the focus ring is drawn
        page.focus(".row")
        page.keyboard.press("Tab")
        focused = page.evaluate("() => document.activeElement && document.activeElement.className")
        report["focus_after_tab"] = focused

        # ---- brief
        page.get_by_role("button", name="Build the brief").click()
        page.wait_for_selector(".brief-doc")
        report["brief_tbc_count"] = page.eval_on_selector_all(
            ".brief-tbc", "els => els.length"
        )
        report["brief_inputs"] = page.eval_on_selector_all(
            ".brief-input", "els => els.map(e => e.value)"
        )
        report["deliverables"] = page.eval_on_selector_all(
            ".deliverable", "els => els.map(e => e.textContent.trim())"
        )
        page.screenshot(path=str(OUT / "03-brief.png"), full_page=True)

        # demotion: edit the one confirmed line
        first = page.locator(".brief-input").first
        first.click()
        first.fill("What the business is and what it sells: my bakery and custom cakes")
        page.wait_for_timeout(300)
        report["after_edit_tag"] = page.eval_on_selector_all(
            ".tag-assumed", "els => els.map(e => e.textContent.trim())"
        )
        report["after_edit_classes"] = page.eval_on_selector_all(
            ".brief-row", "els => els.slice(0,2).map(e => e.className)"
        )
        page.screenshot(path=str(OUT / "04-brief-edited.png"), full_page=True)

        # reset it back
        page.get_by_role("button", name="reset").first.click()
        page.wait_for_timeout(200)
        report["after_reset_inputs"] = page.eval_on_selector_all(
            ".brief-input", "els => els.map(e => e.value)"
        )

        # ---- questions
        page.get_by_role("button", name="Build the question lists").click()
        page.wait_for_selector(".questions-grid")
        report["clarify_count"] = page.eval_on_selector_all(
            ".question-clarify .question-item", "els => els.length"
        )
        report["decide_count"] = page.eval_on_selector_all(
            ".question-decide .question-item", "els => els.length"
        )
        report["clarify_first"] = page.inner_text(".question-clarify .question-item")
        page.screenshot(path=str(OUT / "05-questions.png"), full_page=True)

        # ---- clipboard: click a copy button and read it back
        context = page.context
        context.grant_permissions(["clipboard-read", "clipboard-write"])
        page.get_by_role("button", name="Copy both lists").click()
        page.wait_for_timeout(400)
        clip = page.evaluate("() => navigator.clipboard.readText()")
        report["clipboard_starts"] = clip[:90]
        report["clipboard_length"] = len(clip)

        # ---- missing key path, with the real endpoint
        page2 = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=2)
        page2.goto(BASE, wait_until="networkidle")
        page2.fill("#client-message", "Hi, need a website for my bakery. 3 or 4 pages, modern look.")
        page2.get_by_role("button", name="Review this request").click()
        page2.wait_for_selector(".note-error", timeout=20000)
        report["missing_key_note"] = page2.inner_text(".note-error")
        page2.screenshot(path=str(OUT / "06-no-key-error.png"), full_page=True)

        # ---- mobile
        mobile = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        mobile.goto(BASE, wait_until="networkidle")
        mobile.screenshot(path=str(OUT / "07-mobile-paste.png"), full_page=True)
        mobile.get_by_role("button", name="Run the recorded example").click()
        mobile.wait_for_selector(".counts", timeout=15000)
        mobile.screenshot(path=str(OUT / "08-mobile-review.png"), full_page=True)

        browser.close()


main()
print(json.dumps(report, indent=2, ensure_ascii=False))
