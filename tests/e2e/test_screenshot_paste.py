"""E2E test for screenshot upload/paste feeding the same #client-message pipeline."""

from __future__ import annotations

import base64
from pathlib import Path

import pytest

# Minimal valid 1x1 PNG
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


@pytest.mark.e2e
def test_screenshot_upload_populates_message_and_checks(base_url, desktop_page, tmp_path: Path):
    shot = tmp_path / "client_msg.png"
    shot.write_bytes(TINY_PNG)

    page = desktop_page
    page.goto(f"{base_url}/app", wait_until="networkidle")
    page.locator("#screenshot-upload").set_input_files(str(shot))

    page.wait_for_function(
        "() => document.querySelector('#client-message').value.trim().length > 10",
        timeout=10000,
    )
    page.get_by_role("button", name="Check this request").click()
    page.locator(".stage-annotate").wait_for(timeout=15000)
