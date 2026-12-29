"""The Round 3 brief's own reliability list, as tests.

"Bad input, an empty state, a refresh, the same action twice - a judge will do
all of it. Nothing should break or hang." These are those four, run against the
real application with the model faked, so a failure here is a failure a judge
would have seen.
"""

import json

import pytest
from fastapi.testclient import TestClient

from api import gemini, main

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def clean_limits():
    main._hits.clear()
    yield
    main._hits.clear()


@pytest.fixture
def fake_model(monkeypatch):
    async def fake_generate(checklist, source_text, api_key=None):
        return {
            "items": [{"id": "A1", "span": "a bakery", "vague": False}],
            "model": "fake-flash",
            "attempts": 1,
            "latency_ms": 5,
        }

    monkeypatch.setattr(gemini, "generate", fake_generate)


# --------------------------------------------------------------- bad input
@pytest.mark.parametrize(
    "text,code",
    [
        ("", 400),
        ("    ", 400),
        ("\n\n\t", 400),
        ("x" * (main.MAX_PASTE_CHARS + 1), 413),
    ],
)
def test_bad_paste_is_refused_with_a_usable_message(fake_model, text, code):
    response = client.post("/api/check", json={"text": text, "project_type": "website"})
    assert response.status_code == code
    body = response.json()
    assert body["error"]["message"].strip()
    assert len(body["error"]["message"]) > 20


def test_unknown_project_type_is_refused_not_guessed(fake_model):
    response = client.post("/api/check", json={"text": "build me a thing", "project_type": "spaceship"})
    assert response.status_code == 400
    assert "spaceship" in response.json()["error"]["message"]


def test_a_missing_project_type_falls_back_to_the_default(fake_model):
    response = client.post("/api/check", json={"text": "need a website for my bakery"})
    assert response.status_code == 200
    assert response.json()["project_type"] == "website"


@pytest.mark.parametrize(
    "text",
    [
        "🥟🥟🥟",
        "<script>alert(1)</script>",
        "'; DROP TABLE users; --",
        "நான் ஒரு இணையதளம் வேண்டும்",
        "a " * 4000,
        "line one\n\nline two\n\tline three",
    ],
)
def test_awkward_text_never_crashes_the_endpoint(fake_model, text):
    response = client.post("/api/check", json={"text": text[:main.MAX_PASTE_CHARS], "project_type": "website"})
    assert response.status_code == 200
    body = response.json()
    if body["run"].get("no_request") and body["run"].get("model") is None:
        assert body["run"]["rows"] == []
        assert body["run"]["counts"]["total"] == 0
    else:
        assert body["run"]["counts"]["total"] == 20


def test_malformed_json_is_a_422_not_a_crash(fake_model):
    response = client.post(
        "/api/check",
        content=b"{not json",
        headers={"content-type": "application/json"},
    )
    assert response.status_code == 422


def test_the_same_check_twice_gives_the_same_shape(fake_model):
    payload = {"text": "need a website for my bakery", "project_type": "website"}
    first = client.post("/api/check", json=payload).json()
    second = client.post("/api/check", json=payload).json()
    assert first["run"]["counts"] == second["run"]["counts"]
    assert [r["id"] for r in first["run"]["rows"]] == [r["id"] for r in second["run"]["rows"]]


def test_the_rate_limit_answers_with_a_retry_time(fake_model, monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 3)
    for _ in range(3):
        assert client.post("/api/check", json={"text": "a bakery site", "project_type": "website"}).status_code == 200
    blocked = client.post("/api/check", json={"text": "a bakery site", "project_type": "website"})
    assert blocked.status_code == 429
    assert blocked.headers.get("retry-after")


# --------------------------------------------------------------- the merge
def test_merge_refuses_an_empty_reply(fake_model):
    rows = [{"id": "A1", "status": "Unclear", "span": "a few pages"}]
    response = client.post("/api/merge", json={"reply": "   ", "project_type": "website", "rows": rows})
    assert response.status_code == 400


def test_merge_refuses_no_rows(fake_model):
    response = client.post("/api/merge", json={"reply": "four pages", "project_type": "website", "rows": []})
    assert response.status_code == 400


def test_merge_survives_rows_it_does_not_recognise(fake_model):
    rows = [
        {"id": "A1", "status": "Unclear", "span": "a few pages"},
        {"id": "ZZZ", "status": "Confirmed", "span": "not a real item"},
    ]
    response = client.post(
        "/api/merge",
        json={"reply": "four pages", "project_type": "website", "rows": rows},
    )
    assert response.status_code == 200
    ids = [row["id"] for row in response.json()["run"]["rows"]]
    assert ids == ["A1", "ZZZ"]


def test_merge_never_loses_a_confirmed_row(fake_model):
    rows = [{"id": "A1", "status": "Confirmed", "span": "a bakery"}]
    body = client.post(
        "/api/merge",
        json={"reply": "still thinking about it", "project_type": "website", "rows": rows},
    ).json()
    assert body["run"]["rows"][0]["status"] == "Confirmed"
    assert body["run"]["changes"] == []


# ------------------------------------------------------- empty state and pages
def test_the_app_and_landing_pages_are_served():
    for path in ("/", "/app"):
        response = client.get(path)
        assert response.status_code == 200
        assert "<" in response.text


def test_health_names_every_checklist_and_the_cap():
    body = client.get("/api/health").json()
    assert body["ok"] is True
    assert len(body["checklists"]) >= 18
    assert body["max_paste_chars"] == main.MAX_PASTE_CHARS


def test_an_unknown_checklist_detail_is_a_404_not_a_500():
    assert client.get("/api/checklists/spaceship").status_code == 404


def test_a_checklist_detail_carries_what_the_screen_prints():
    body = client.get("/api/checklists/video_editing").json()
    assert len(body["checklist"]["items"]) == 18
    assert body["checklist"]["sections"]
    for item in body["checklist"]["items"]:
        assert item["default"] and item["question"].endswith("?")
