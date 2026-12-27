"""Tests for BRIEFREADY_RECORDED=1 offline mode."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from api import gemini, main, status_engine

client = TestClient(main.app)

FIXTURE = json.loads(
    (Path(__file__).resolve().parent.parent / "api" / "fixtures" / "recorded_website.json").read_text(
        encoding="utf-8"
    )
)


def test_health_reports_recorded_flag(monkeypatch):
    monkeypatch.setenv("BRIEFREADY_RECORDED", "1")
    assert client.get("/api/health").json()["recorded"] is True

    monkeypatch.delenv("BRIEFREADY_RECORDED", raising=False)
    assert client.get("/api/health").json()["recorded"] is False


def test_recorded_check_returns_fixture_rows_without_network(monkeypatch):
    monkeypatch.setenv("BRIEFREADY_RECORDED", "1")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    async def boom(*args, **kwargs):
        raise AssertionError("gemini.generate must not be called in recorded mode")

    monkeypatch.setattr(gemini, "generate", boom)

    response = client.post(
        "/api/check",
        json={"text": "Need a simple business website with contact page.", "project_type": "website"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["project_type"] == "website"
    assert body["run"]["recorded"] is True
    assert body["run"]["attempts"] == 0

    checklist = main.load_checklists()["website"]
    expected = status_engine.evaluate(FIXTURE["source_text"], checklist, FIXTURE["items"])
    assert body["run"]["rows"] == expected["rows"]
    assert body["run"]["counts"] == expected["counts"]


def test_recorded_classify_returns_website_without_network(monkeypatch):
    monkeypatch.setenv("BRIEFREADY_RECORDED", "1")

    async def boom(*args, **kwargs):
        raise AssertionError("gemini.classify_kind must not be called in recorded mode")

    monkeypatch.setattr(gemini, "classify_kind", boom)

    response = client.post("/api/classify", json={"text": "Need a website for my cafe"})
    assert response.status_code == 200
    assert response.json()["kind"] == "website"


def test_flag_off_uses_normal_check_path(monkeypatch):
    monkeypatch.delenv("BRIEFREADY_RECORDED", raising=False)
    called = []

    async def fake_generate(checklist, source_text, api_key=None):
        called.append(checklist["id"])
        return {
            "items": [{"id": "A1", "span": "my bakery", "vague": False, "relevant": True}],
            "model": "fake-model",
            "attempts": 1,
            "latency_ms": 5,
        }

    monkeypatch.setattr(gemini, "generate", fake_generate)

    response = client.post(
        "/api/check",
        json={"text": "Hi, need a website for my bakery.", "project_type": "website"},
    )
    assert response.status_code == 200
    assert called == ["website"]
    assert response.json()["run"]["recorded"] is False
    assert response.json()["run"]["model"] == "fake-model"
