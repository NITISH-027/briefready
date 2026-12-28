"""Tests for POST /api/extract-image (screenshot paste with vision fallback)."""

from __future__ import annotations

import io
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from api import main


def _fake_png() -> bytes:
    return b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"\x00" * 64


def test_extract_image_rejects_unsupported_mime(monkeypatch):
    main._hits.clear()
    client = TestClient(main.app)
    r = client.post(
        "/api/extract-image",
        files={"file": ("note.txt", io.BytesIO(b"hello"), "text/plain")},
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "unsupported_image"


def test_extract_image_recorded_mode(monkeypatch):
    main._hits.clear()
    monkeypatch.setenv("BRIEFREADY_RECORDED", "1")
    client = TestClient(main.app)
    r = client.post(
        "/api/extract-image",
        files={"file": ("shot.png", io.BytesIO(_fake_png()), "image/png")},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["readable"] is True
    assert len(body["text"]) > 10


def test_extract_image_vision_and_unreadable_fallback(monkeypatch):
    main._hits.clear()
    monkeypatch.delenv("BRIEFREADY_RECORDED", raising=False)
    client = TestClient(main.app)

    ok_mock = AsyncMock(return_value={
        "text": "Need a bakery website, budget 30k.",
        "readable": True,
        "model": "gemini-3.5-flash-lite",
        "latency_ms": 210,
        "reason": "",
    })
    with patch("api.main.gemini.extract_text_from_image", ok_mock):
        r1 = client.post(
            "/api/extract-image",
            files={"file": ("chat.png", io.BytesIO(_fake_png()), "image/png")},
        )
        assert r1.status_code == 200
        assert r1.json()["readable"] is True
        assert "bakery website" in r1.json()["text"]

    bad_mock = AsyncMock(return_value={
        "text": "",
        "readable": False,
        "model": "gemini-3.5-flash-lite",
        "latency_ms": 180,
        "reason": "No readable client message was found in that image.",
    })
    with patch("api.main.gemini.extract_text_from_image", bad_mock):
        r2 = client.post(
            "/api/extract-image",
            files={"file": ("blurry.png", io.BytesIO(_fake_png()), "image/png")},
        )
        assert r2.status_code == 200
        assert r2.json()["readable"] is False
        assert r2.json()["text"] == ""
