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
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    response = client.post("/api/check", json={"text": BAKERY, "project_type": "website"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "missing_key"
    assert "GEMINI_API_KEY" in response.json()["error"]["message"]


def test_groq_only_fallback_returns_200(monkeypatch):
    import json
    import httpx

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_fake_key")

    called_urls = []

    async def fake_post(self, url, **kwargs):
        called_urls.append(str(url))
        payload = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "items": [
                                    {"id": "A1", "span": "my bakery", "vague": False, "relevant": True}
                                ]
                            }
                        )
                    }
                }
            ]
        }
        return httpx.Response(200, json=payload, request=httpx.Request("POST", str(url)))

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    response = client.post("/api/check", json={"text": BAKERY, "project_type": "website"})
    assert response.status_code == 200
    body = response.json()
    assert body["run"]["model"].startswith("groq/")
    assert called_urls and all("api.groq.com" in u for u in called_urls)
    rows = {row["id"]: row for row in body["run"]["rows"]}
    assert rows["A1"]["status"] == "Confirmed"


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


# --------------------------------------------------------------------------
# which decisions the screens show
# --------------------------------------------------------------------------
def test_select_shown_keeps_every_row_the_client_said_something_about():
    from api.main import select_shown

    rows = [
        {"id": "A1", "status": "Confirmed"},
        {"id": "A2", "status": "Unclear"},
        {"id": "A3", "status": "Missing"},
        {"id": "A4", "status": "Missing"},
    ]
    items = [{"id": "A3", "relevant": True}, {"id": "A4", "relevant": False}]
    assert select_shown(rows, items) == ["A1", "A2", "A3"]


def test_select_shown_stops_at_the_cap():
    from api.main import SHOWN_MAX, select_shown

    # the cap only limits silent decisions pulled in on top of the ones the
    # client spoke about, so the fixture is built from the constant itself
    count = SHOWN_MAX + 5
    rows = [{"id": f"X{i}", "status": "Missing"} for i in range(count)]
    items = [{"id": f"X{i}", "relevant": True} for i in range(count)]
    assert len(select_shown(rows, items)) == SHOWN_MAX


def test_select_shown_falls_back_to_every_row_without_relevance():
    from api.main import select_shown

    rows = [{"id": f"X{i}", "status": "Missing"} for i in range(4)]
    assert select_shown(rows, [{"id": "X0", "span": None}]) == ["X0", "X1", "X2", "X3"]
    assert select_shown(rows, None) == ["X0", "X1", "X2", "X3"]


def test_the_recorded_run_carries_the_shown_list():
    body = client.post("/api/check/recorded", json={"project_type": "website"}).json()
    run = body["run"]
    shown = run["shown"]
    # every row the client's own words sit behind is on screen
    evidence = [row["id"] for row in run["rows"] if row["span"]]
    assert set(evidence) <= set(shown)
    assert len(shown) == len(set(shown))
    assert 0 < len(shown) < len(run["rows"])


# --------------------------------------------------------------------------
# the .env file
# --------------------------------------------------------------------------
def test_env_file_is_read_and_never_overrides_a_real_variable(tmp_path, monkeypatch):
    from api import load_env

    env_file = tmp_path / ".env"
    env_file.write_text(
        "# a comment\n\nGEMINI_API_KEY=from-the-file\nALREADY_SET=from-the-file\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("ALREADY_SET", "from-the-shell")
    load_env(env_file)
    import os

    assert os.environ["GEMINI_API_KEY"] == "from-the-file"
    assert os.environ["ALREADY_SET"] == "from-the-shell"


def test_a_missing_env_file_is_not_an_error(tmp_path):
    from api import load_env

    load_env(tmp_path / "nothing-here.env")


def test_a_message_with_no_request_is_refused_not_scored(monkeypatch):
    """A weather line is not a brief. Twenty misses would read as a broken tool."""

    async def fake_generate(checklist, source_text, api_key=None):
        items = [
            {"id": "A1", "span": "a website", "vague": False},
            {"id": "A2", "span": "contact me at 9876543210", "vague": False},
        ]
        return {"items": items, "model": "fake-flash", "attempts": 1, "latency_ms": 9}

    monkeypatch.setattr(gemini, "generate", fake_generate)
    body = client.post(
        "/api/check", json={"text": "what's the weather in chennai today", "project_type": "website"}
    ).json()
    assert body["run"]["no_request"] is True
    assert "no project request" in body["run"]["no_request_message"].lower()
    assert body["run"]["counts"]["confirmed"] == 0
    assert body["run"]["counts"]["unclear"] == 0


def test_a_real_request_is_not_refused(monkeypatch):
    async def fake_generate(checklist, source_text, api_key=None):
        items = [{"id": "A1", "span": "my bakery", "vague": False}]
        return {"items": items, "model": "fake-flash", "attempts": 1, "latency_ms": 9}

    monkeypatch.setattr(gemini, "generate", fake_generate)
    body = client.post("/api/check", json={"text": BAKERY, "project_type": "website"}).json()
    assert body["run"]["no_request"] is False
    assert "no_request_message" not in body["run"]


def test_a_signature_block_is_refused_even_when_the_model_quotes_it(monkeypatch):
    """A name, a number and a link are not a brief, however quotable they are."""

    async def fake_generate(checklist, source_text, api_key=None):
        items = [
            {"id": "A1", "span": "Ravi", "vague": False},
            {"id": "A2", "span": "9876543210", "vague": False},
        ]
        return {"items": items, "model": "fake-flash", "attempts": 1, "latency_ms": 9}

    monkeypatch.setattr(gemini, "generate", fake_generate)
    body = client.post(
        "/api/check",
        json={"text": "Thanks, Ravi — 9876543210 — www.ravisite.com", "project_type": "website"},
    ).json()
    assert body["run"]["no_request"] is True


def test_a_thin_but_real_brief_is_not_refused(monkeypatch):
    async def fake_generate(checklist, source_text, api_key=None):
        items = [{"id": "A3", "span": "5 pages", "vague": False}]
        return {"items": items, "model": "fake-flash", "attempts": 1, "latency_ms": 9}

    monkeypatch.setattr(gemini, "generate", fake_generate)
    body = client.post(
        "/api/check", json={"text": "bakery website 5 pages", "project_type": "website"}
    ).json()
    assert body["run"]["no_request"] is False


@pytest.mark.parametrize(
    "text",
    [
        "hi hello vanakkam",
        "namaste good morning sir",
        "foo bar baz",
        "one two three four",
        "ok thanks bye",
    ],
)
def test_greetings_and_arbitrary_words_refuse_without_calling_model(monkeypatch, text):
    called = False

    async def fail_generate(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("model must not be called for non-request text")

    monkeypatch.setattr(gemini, "generate", fail_generate)
    resp = client.post("/api/check", json={"text": text, "project_type": "website"})
    assert resp.status_code == 200
    body = resp.json()
    assert called is False
    assert body["run"]["no_request"] is True
    assert "no project request" in body["run"]["no_request_message"].lower()
    assert body["run"]["rows"] == []
    assert body["run"]["counts"]["total"] == 0


def test_a_new_kind_of_work_runs_with_no_code_change(monkeypatch):
    """Pick a checklist that shipped as a data file and run a real brief through
    it. The engine, the endpoint and the response shape are all the same ones
    the website checklist uses."""

    async def fake_generate(checklist, source_text, api_key=None):
        return {
            "items": [
                {"id": "A1", "span": "YouTube", "vague": False},
                {"id": "A3", "span": "20 to 30 minutes", "vague": False},
                {"id": "B5", "span": "the raw footage on Drive", "vague": False},
            ],
            "model": "fake-flash",
            "attempts": 1,
            "latency_ms": 9,
        }

    monkeypatch.setattr(gemini, "generate", fake_generate)

    body = client.post(
        "/api/check",
        json={
            "text": ("I make tech videos for YouTube. I will send you the raw footage on Drive. "
                     "Need someone to edit 12 videos every month, each around 20 to 30 minutes."),
            "project_type": "video_editing",
        },
    ).json()

    assert body["checklist"]["id"] == "video_editing"
    assert body["run"]["counts"]["total"] == 18
    rows = {row["id"]: row for row in body["run"]["rows"]}
    assert rows["A1"]["status"] == "Confirmed"
    assert rows["B5"]["status"] == "Confirmed"


def test_every_checklist_answers_the_endpoint(monkeypatch):
    """No checklist may 500 or come back empty, whichever one a judge picks."""

    async def fake_generate(checklist, source_text, api_key=None):
        return {"items": [], "model": "fake-flash", "attempts": 1, "latency_ms": 1}

    monkeypatch.setattr(gemini, "generate", fake_generate)
    for entry in client.get("/api/checklists").json()["checklists"]:
        # The rate limit is per client and this loop is one client, so it is
        # cleared between calls the same way the fixture clears it between tests.
        main._hits.clear()
        response = client.post(
            "/api/check",
            json={"text": "Please build me a thing.", "project_type": entry["id"]},
        )
        assert response.status_code == 200, entry["id"]
        assert response.json()["run"]["counts"]["total"] == entry["item_count"]


def test_classify_names_the_kind_of_work_from_the_message(monkeypatch):
    """The paste screen asks the model which kind of work a message is, so the
    person does not have to pick from a tray of eighteen."""

    async def fake_classify(text, kinds, api_key=None):
        assert "mobile app" in text
        assert any(kind["id"] == "mobile_app" for kind in kinds)
        return {"kind": "mobile_app", "model": "fake-flash", "latency_ms": 12}

    monkeypatch.setattr(gemini, "classify_kind", fake_classify)
    body = client.post("/api/classify", json={"text": "Need a mobile app for my gym, both stores."}).json()
    assert body["kind"] == "mobile_app"
    assert body["kinds"] == len(main.load_checklists())


def test_classify_never_costs_a_run_when_the_model_is_down(monkeypatch):
    """A classification that fails has to come back as a quiet null, because the
    screen has its own word matching and then asks. It must never be an error a
    person has to read."""

    async def dead_classify(text, kinds, api_key=None):
        return {"kind": None, "model": None, "latency_ms": 0}

    monkeypatch.setattr(gemini, "classify_kind", dead_classify)
    response = client.post("/api/classify", json={"text": "Something unclear about a project."})
    assert response.status_code == 200
    assert response.json()["kind"] is None


def test_classify_on_an_empty_paste_answers_without_calling_the_model(monkeypatch):
    async def should_not_run(text, kinds, api_key=None):
        raise AssertionError("the model must not be called for an empty paste")

    monkeypatch.setattr(gemini, "classify_kind", should_not_run)
    body = client.post("/api/classify", json={"text": "   "}).json()
    assert body["kind"] is None
    assert body["latency_ms"] == 0


def test_classify_has_its_own_budget(monkeypatch):
    """The kind lookup is one small call the paste screen makes while a person
    types, so it must not be spent out of the same ten-per-window budget as a
    run. Sharing it made the fifty-second brief of an audit come back as "no
    kind" instead of an answer."""

    async def fake_classify(text, kinds, api_key=None):
        return {"kind": "website", "model": "fake-flash", "latency_ms": 1}

    monkeypatch.setattr(gemini, "classify_kind", fake_classify)
    for _ in range(main.CLASSIFY_RATE_LIMIT if main.CLASSIFY_RATE_LIMIT < 15 else 12):
        response = client.post("/api/classify", json={"text": "a website for my bakery"})
        assert response.status_code == 200
        assert response.json()["kind"] == "website"
