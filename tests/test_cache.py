"""Tests for api/cache.py and /api/check verdict caching."""

from __future__ import annotations

import os
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from api import cache, main


def test_cache_key_sensitivity():
    k_base = cache.make_key(
        project_type="website", text="Need a website", model="gemini-3.5-flash-lite", temperature=0.15, chash="abc"
    )
    k_ws = cache.make_key(
        project_type="website", text="  Need   a\nwebsite ", model="gemini-3.5-flash-lite", temperature=0.15, chash="abc"
    )
    k_temp = cache.make_key(
        project_type="website", text="Need a website", model="gemini-3.5-flash-lite", temperature=0.5, chash="abc"
    )
    k_model = cache.make_key(
        project_type="website", text="Need a website", model="gemini-3.6-flash", temperature=0.15, chash="abc"
    )
    k_type = cache.make_key(
        project_type="web_app", text="Need a website", model="gemini-3.5-flash-lite", temperature=0.15, chash="abc"
    )
    assert k_base == k_ws
    assert k_base != k_temp
    assert k_base != k_model
    assert k_base != k_type


def test_check_endpoint_returns_cached_verdicts_without_second_model_call(monkeypatch):
    cache.clear()
    main._hits.clear()
    monkeypatch.delenv("BRIEFREADY_RECORDED", raising=False)
    monkeypatch.delenv("BRIEFREADY_TOKEN", raising=False)

    fake_result = {
        "items": [{"id": "A1", "span": "bakery", "vague": False, "relevant": True}],
        "raw_items": [{"id": "A1", "span": "bakery", "vague": False, "relevant": True}],
        "model": "gemini-3.5-flash-lite",
        "temperature": 0.15,
        "attempts": 1,
        "latency_ms": 120,
    }
    mock_gen = AsyncMock(return_value=fake_result)
    with patch("api.main.gemini.generate", mock_gen):
        client = TestClient(main.app)
        body = {"text": "Need a website for my bakery with Home and Contact.", "project_type": "website"}

        r1 = client.post("/api/check", json=body)
        assert r1.status_code == 200
        assert r1.headers.get("x-cache") == "MISS"
        d1 = r1.json()
        assert d1["run"]["cached"] is False
        assert mock_gen.await_count == 1

        r2 = client.post("/api/check", json=body)
        assert r2.status_code == 200
        assert r2.headers.get("x-cache") == "HIT"
        d2 = r2.json()
        assert d2["run"]["cached"] is True
        assert d2["run"]["counts"] == d1["run"]["counts"]
        assert mock_gen.await_count == 1

        # Different temperature must miss the cache
        r3 = client.post("/api/check", json={**body, "temperature": 0.4})
        assert r3.status_code == 200
        assert r3.headers.get("x-cache") == "MISS"
        assert mock_gen.await_count == 2

        # no_cache=True bypasses cache
        r4 = client.post("/api/check", json={**body, "no_cache": True})
        assert r4.status_code == 200
        assert r4.headers.get("x-cache") == "MISS"
        assert mock_gen.await_count == 3


def test_cache_disk_persistence(tmp_path, monkeypatch):
    cache.clear()
    monkeypatch.setenv("BRIEFREADY_CACHE_DIR", str(tmp_path))
    cache.set("k1", {"run": {"counts": {"confirmed": 1}}})
    cache.clear()
    loaded = cache.get("k1")
    assert loaded == {"run": {"counts": {"confirmed": 1}}}
    monkeypatch.delenv("BRIEFREADY_CACHE_DIR", raising=False)
