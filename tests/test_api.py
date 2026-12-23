"""API tests. The model call is faked, so these run with no key and no network."""

import pytest
from fastapi.testclient import TestClient

from api import gemini, main

client = TestClient(main.app)

BAKERY = "Hi, need a website for my bakery\n\n3 or 4 pages, modern look\n\nquickly, budget friendly"


@pytest.fixture(autouse=True)
def clean_limits():
    main._hits.clear()
    yield
    main._hits.clear()


def test_health_reports_model_and_checklists():
    body = client.get("/api/health").json()
    assert body["ok"] is True
    assert "website" in body["checklists"]
    assert body["max_paste_chars"] == main.MAX_PASTE_CHARS


def test_checklists_list_is_served_from_files():
    body = client.get("/api/checklists").json()
    ids = [entry["id"] for entry in body["checklists"]]
    assert "website" in ids and len(ids) >= 2
    website = next(entry for entry in body["checklists"] if entry["id"] == "website")
    assert website["item_count"] == 20


def test_checklist_detail_includes_defaults_and_questions():
    body = client.get("/api/checklists/website").json()
    first = body["checklist"]["items"][0]
    assert first["id"] == "A1"
    assert first["default"] and first["question"]


def test_recorded_run_reproduces_the_plan_table():
    response = client.post("/api/check/recorded", json={"project_type": "website"})
    assert response.status_code == 200
    body = response.json()
    assert body["run"]["counts"]["confirmed"] == 1
    assert body["run"]["counts"]["unclear"] == 4
    assert body["run"]["counts"]["missing"] == 15
    assert body["run"]["recorded"] is True


def test_empty_paste_is_refused():
    response = client.post("/api/check", json={"text": "   ", "project_type": "website"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "empty_paste"


def test_unknown_project_type_is_refused():
    response = client.post("/api/check", json={"text": BAKERY, "project_type": "podcast"})
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "unknown_checklist"


def test_paste_over_the_cap_is_refused_with_the_limit_in_the_message(monkeypatch):
    monkeypatch.setattr(main, "MAX_PASTE_CHARS", 50)
    response = client.post("/api/check", json={"text": "x" * 51, "project_type": "website"})
    assert response.status_code == 413
    assert "50" in response.json()["error"]["message"]


def test_rate_limit_stops_the_eleventh_call(monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 2)

    async def fake_generate(checklist, source_text, api_key=None):
        return {"items": [], "model": "fake", "attempts": 1, "latency_ms": 1}

    monkeypatch.setattr(gemini, "generate", fake_generate)
    assert client.post("/api/check", json={"text": BAKERY, "project_type": "website"}).status_code == 200
    assert client.post("/api/check", json={"text": BAKERY, "project_type": "website"}).status_code == 200
    third = client.post("/api/check", json={"text": BAKERY, "project_type": "website"})
    assert third.status_code == 429
    assert third.json()["error"]["code"] == "rate_limited"


def test_check_uses_the_engine_not_the_model_for_status(monkeypatch):
    """The model says everything is confirmed. The engine disagrees where it can."""

    async def fake_generate(checklist, source_text, api_key=None):
        items = [
            {"id": "A1", "span": "my bakery", "vague": False},
            {"id": "A2", "span": "an online shop with card payments", "vague": False},  # invented
            {"id": "A3", "span": "3 or 4 pages", "vague": False},                       # vague anyway
            {"id": "A4", "span": "modern look", "vague": False},                        # vague anyway
        ]
        return {"items": items, "model": "fake-flash", "attempts": 1, "latency_ms": 12}

    monkeypatch.setattr(gemini, "generate", fake_generate)
    body = client.post("/api/check", json={"text": BAKERY, "project_type": "website"}).json()
    rows = {row["id"]: row for row in body["run"]["rows"]}
    assert rows["A1"]["status"] == "Confirmed"
    assert rows["A2"]["status"] == "Missing"
    assert rows["A3"]["status"] == "Unclear"
    assert rows["A4"]["status"] == "Unclear"
    assert body["run"]["counts"]["confirmed"] == 1
    assert body["run"]["counts"]["total"] == 20


def test_missing_key_is_a_clear_error_not_a_crash(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    response = client.post("/api/check", json={"text": BAKERY, "project_type": "website"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "missing_key"
    assert "GEMINI_API_KEY" in response.json()["error"]["message"]


def test_an_optional_token_guards_the_paid_endpoint(monkeypatch):
    monkeypatch.setattr(main, "BRIEFREADY_TOKEN", "s3cret")

    async def fake_generate(checklist, source_text, api_key=None):
        return {"items": [], "model": "fake", "attempts": 1, "latency_ms": 1}

    monkeypatch.setattr(gemini, "generate", fake_generate)
    blocked = client.post("/api/check", json={"text": BAKERY, "project_type": "website"})
    assert blocked.status_code == 401
    allowed = client.post("/api/check", json={"text": BAKERY, "project_type": "website"},
                          headers={"authorization": "Bearer s3cret"})
    assert allowed.status_code == 200
