"""Shared fixtures for Playwright E2E and accessibility tests.

Starts a dedicated copy of the app with BRIEFREADY_RECORDED=1 on port 8123 so
it never collides with a dev server on 8001, polls /api/health until ready,
and shuts the subprocess down cleanly even when tests fail.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent.parent
E2E_PORT = 8123
E2E_BASE_URL = f"http://127.0.0.1:{E2E_PORT}"


def start_server(port: int, extra_env: dict[str, str] | None = None) -> tuple[subprocess.Popen, str]:
    env = os.environ.copy()
    env["BRIEFREADY_RECORDED"] = "1"
    env["RATE_LIMIT"] = "100"
    env.pop("BRIEFREADY_TOKEN", None)
    if extra_env:
        for key, value in extra_env.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value

    url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    deadline = time.monotonic() + 25.0
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            r = httpx.get(f"{url}/api/health", timeout=2.0)
            if r.status_code == 200:
                return proc, url
        except Exception as exc:  # noqa: BLE001
            last_err = exc
        time.sleep(0.25)

    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
    raise RuntimeError(f"Server failed to start on {url}: {last_err}")


def stop_server(proc: subprocess.Popen) -> None:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


@pytest.fixture(scope="session")
def base_url() -> str:
    proc, url = start_server(E2E_PORT)
    try:
        yield url
    finally:
        stop_server(proc)


@pytest.fixture(scope="session")
def browser_instance():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def desktop_page(browser_instance):
    context = browser_instance.new_context(
        viewport={"width": 1440, "height": 900},
        permissions=["clipboard-read", "clipboard-write"],
    )
    page = context.new_page()
    try:
        yield page
    finally:
        context.close()


@pytest.fixture
def mobile_page(browser_instance):
    context = browser_instance.new_context(
        viewport={"width": 390, "height": 844},
        permissions=["clipboard-read", "clipboard-write"],
    )
    page = context.new_page()
    try:
        yield page
    finally:
        context.close()
