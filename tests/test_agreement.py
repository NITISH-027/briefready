"""Tests for the agreement run: the label set, the parsing, and the script.

The last test starts a small local server that answers /api/check with canned
rows, so the whole script (arguments, HTTP, comparison, report) runs here
without a Gemini key. That proves the machinery, not the product's accuracy:
no agreement rate is claimed anywhere in this file.
"""

import io
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

import pytest

from scripts import agreement

ROOT = Path(__file__).resolve().parent.parent
SET = ROOT / "data" / "agreement_set.json"


def test_the_shipped_set_is_valid_and_complete():
    data = agreement.load_set(SET)
    assert len(data["requests"]) == 25
    assert len(data["items"]) == 20
    assert agreement.validate_set(data) == []
    for request in data["requests"]:
        assert set(request["labels"]) == set(data["items"])


def test_the_shipped_set_carries_all_three_labels():
    data = agreement.load_set(SET)
    values = {value for request in data["requests"] for value in request["labels"].values()}
    assert values == {"Confirmed", "Unclear", "Missing"}


@pytest.mark.parametrize("mutate,expected", [
    (lambda d: d["requests"][0]["labels"].pop("A1"), "missing labels for A1"),
    (lambda d: d["requests"][0]["labels"].update({"A1": "Maybe"}), "labels A1 as 'Maybe'"),
    (lambda d: d["requests"][0]["labels"].update({"Z9": "Confirmed"}), "unknown items Z9"),
    (lambda d: d["requests"].append(dict(d["requests"][0])), "duplicate request id"),
    (lambda d: d["requests"][1].update({"text": "   "}), "has no text"),
])
def test_a_broken_set_is_refused(mutate, expected):
    data = json.loads(SET.read_text())
    mutate(data)
    problems = agreement.validate_set(data)
    assert any(expected in problem for problem in problems), problems


def test_statuses_are_read_out_of_a_check_response():
    payload = {"run": {"rows": [
        {"id": "A1", "status": "Confirmed"},
        {"id": "A2", "status": "Missing"},
        {"nope": True},
    ]}}
    assert agreement.statuses_from_run(payload) == {"A1": "Confirmed", "A2": "Missing"}


def test_a_response_without_rows_is_an_error():
    with pytest.raises(ValueError):
        agreement.statuses_from_run({"run": {}})


def test_comparison_and_summary_maths():
    request = {"id": "R01", "labels": {"A1": "Confirmed", "A2": "Missing", "A3": "Unclear"}}
    system = {"A1": "Confirmed", "A2": "Confirmed", "A3": "Unclear"}
    result = agreement.compare(request, system, ["A1", "A2", "A3"])
    assert result["agree"] == 2 and result["total"] == 3
    assert result["disagreements"] == [{"item": "A2", "hand": "Missing", "system": "Confirmed", "agree": False}]

    summary = agreement.summarise([result], ["A1", "A2", "A3"])
    assert summary["agree"] == 2 and summary["rows"] == 3
    assert summary["rate"] == pytest.approx(2 / 3, abs=1e-4)
    assert summary["per_item"][1] == {
        "item": "A2", "project_type": None, "agree": 0, "total": 1, "rate": 0.0,
    }
    report = agreement.format_report(summary)
    assert "Disagreements (1)" in report and "R01  A2" in report


def test_a_missing_system_status_counts_as_a_disagreement():
    request = {"id": "R01", "labels": {"A1": "Confirmed"}}
    result = agreement.compare(request, {}, ["A1"])
    assert result["agree"] == 0
    assert result["rows"][0]["system"] is None


# ------------------------------------------------------------ end to end, local

class StubHandler(BaseHTTPRequestHandler):
    """Answers /api/check: A1 Confirmed, A3 Unclear, everything else Missing."""

    seen_texts: list[str] = []

    def do_POST(self):  # noqa: N802 - the name is the HTTP method
        length = int(self.headers.get("content-length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        StubHandler.seen_texts.append(body.get("text", ""))
        rows = [{"id": item, "status": "Missing"} for item in agreement.load_set(SET)["items"]]
        by_id = {row["id"]: row for row in rows}
        by_id["A1"]["status"] = "Confirmed"
        by_id["A3"]["status"] = "Unclear"
        payload = json.dumps({"run": {"rows": rows}}).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):  # keep the test output clean
        pass


@pytest.fixture
def stub_server():
    StubHandler.seen_texts = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_the_script_runs_against_a_live_endpoint(stub_server):
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(io.StringIO()):
        code = agreement.main(["--base-url", stub_server, "--limit", "2"])
    assert code == 0
    report = out.getvalue()
    assert "requests 2, comparisons 40" in report
    assert "Per item" in report
    assert len(StubHandler.seen_texts) == 2
    assert "Anand Bakery" in StubHandler.seen_texts[0]


def test_the_script_writes_json_when_asked(stub_server, tmp_path):
    target = tmp_path / "run.json"
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        code = agreement.main(["--base-url", stub_server, "--limit", "1", "--out", str(target)])
    assert code == 0
    written = json.loads(target.read_text())
    assert written["summary"]["requests"] == 1
    assert len(written["results"][0]["rows"]) == 20


def test_a_dead_endpoint_fails_loudly():
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = agreement.main(["--base-url", "http://127.0.0.1:9", "--limit", "1", "--timeout", "2"])
    assert code == 2
    assert "Agreement with the hand labels" not in out.getvalue()


def test_the_api_key_is_sent_as_a_bearer_token(stub_server):
    from scripts import agreement as mod

    seen = {}
    original = mod.post_check

    def spy(base_url, text, project_type, api_key, timeout):
        seen["key"] = api_key
        return original(base_url, text, project_type, api_key, timeout)

    mod.post_check = spy
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            assert mod.main(["--base-url", stub_server, "--limit", "1", "--api-key", "s3cret"]) == 0
    finally:
        mod.post_check = original
    assert seen["key"] == "s3cret"


def test_a_set_can_mix_checklists_and_each_item_is_counted_in_its_own():
    """Real client work is not all one kind, so a set may carry a checklist per
    request. The same item id means different decisions in each, and the report
    must not merge them."""

    data = {
        "version": "1.0",
        "written": "2026-12-27",
        "project_type": "website",
        "label_rules": {"Confirmed": "x", "Unclear": "y", "Missing": "z"},
        "items": [],
        "requests": [
            {"id": "R1", "text": "a website", "project_type": "website", "items": ["A1", "A2"],
             "labels": {"A1": "Confirmed", "A2": "Missing"}},
            {"id": "R2", "text": "a mobile app", "project_type": "mobile_app", "items": ["A1", "A2"],
             "labels": {"A1": "Unclear", "A2": "Missing"}},
        ],
    }
    assert agreement.validate_set(data) == []

    first = agreement.compare(data["requests"][0], {"A1": "Confirmed", "A2": "Missing"},
                              ["A1", "A2"], "website")
    second = agreement.compare(data["requests"][1], {"A1": "Unclear", "A2": "Missing"},
                               ["A1", "A2"], "mobile_app")
    summary = agreement.summarise([first, second], ["A1", "A2"])

    a1 = [entry for entry in summary["per_item"] if entry["item"] == "A1"]
    assert {entry["project_type"] for entry in a1} == {"website", "mobile_app"}
    assert all(entry["total"] == 1 for entry in a1)
    assert summary["rate"] == 1.0


def test_a_request_without_labels_for_its_own_items_is_refused():
    data = {
        "version": "1.0", "written": "2026-12-27", "project_type": "website",
        "label_rules": {"Confirmed": "x", "Unclear": "y", "Missing": "z"},
        "requests": [
            {"id": "R1", "text": "a website", "project_type": "website", "items": ["A1", "A2"],
             "labels": {"A1": "Confirmed"}},
        ],
    }
    problems = agreement.validate_set(data)
    assert any("missing labels for A2" in problem for problem in problems)
