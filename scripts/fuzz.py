"""Fuzz the BriefReady API from its own OpenAPI schema using Schemathesis.

Starts a local recorded server (BRIEFREADY_RECORDED=1, no API key required),
runs Schemathesis against /openapi.json, prints every failure found, and shuts
the server down cleanly.

Usage:
    python scripts/fuzz.py
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import schemathesis

ROOT = Path(__file__).resolve().parent.parent
PORT = 8124
BASE_URL = f"http://127.0.0.1:{PORT}"


def wait_for_health(url: str, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    last_err: Exception | None = None
    while time.monotonic() < deadline:
        try:
            r = httpx.get(f"{url}/api/health", timeout=2.0)
            if r.status_code == 200 and r.json().get("recorded") is True:
                return
        except Exception as exc:  # noqa: BLE001
            last_err = exc
        time.sleep(0.25)
    raise RuntimeError(f"Recorded server failed to start at {url}: {last_err}")


def main() -> int:
    env = os.environ.copy()
    env["BRIEFREADY_RECORDED"] = "1"
    env["BRIEFREADY_NO_DOTENV"] = "1"
    env["GEMINI_API_KEY"] = ""
    env["GROQ_API_KEY"] = ""
    env["RATE_LIMIT"] = "10000"
    env["CLASSIFY_RATE_LIMIT"] = "10000"
    env.pop("BRIEFREADY_TOKEN", None)

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "api.main:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        wait_for_health(BASE_URL)
        print(f"Fuzzing {BASE_URL}/openapi.json ...")

        schema = schemathesis.openapi.from_url(f"{BASE_URL}/openapi.json")
        total = 0
        failures: list[str] = []

        for result in schema.get_all_operations():
            operation = result.ok()
            if not operation.path.startswith("/api/"):
                continue

            print(f"  -> {operation.method.upper()} {operation.path}", flush=True)
            # Run a focused fuzz batch against each /api/ endpoint.
            strategy = operation.as_strategy()
            from hypothesis import HealthCheck, Phase, given, settings

            @settings(
                max_examples=12,
                deadline=None,
                phases=[Phase.explicit, Phase.generate],
                suppress_health_check=list(HealthCheck),
            )
            @given(case=strategy)
            def run_case(case):
                nonlocal total
                total += 1
                try:
                    response = case.call(base_url=BASE_URL, timeout=10.0)
                    if response.status_code >= 500:
                        failures.append(
                            f"5xx {operation.method.upper()} {operation.path} -> "
                            f"{response.status_code} | body={response.text[:200]!r}"
                        )
                except Exception as exc:  # noqa: BLE001
                    failures.append(
                        f"ERR {operation.method.upper()} {operation.path} -> {type(exc).__name__}: {exc}"
                    )

            try:
                run_case()
            except Exception as exc:  # noqa: BLE001
                failures.append(f"RUNNER ERR {operation.method.upper()} {operation.path}: {exc}")

        print(f"\nFuzzed {total} requests across /api/ endpoints.")
        if failures:
            print(f"Found {len(failures)} failure(s):")
            for item in failures:
                print("  -", item)
            return 1
        print("Zero 5xx errors or crashes found.")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
