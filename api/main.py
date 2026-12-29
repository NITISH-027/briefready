"""BriefReady API.

One service: this app holds the Gemini key, runs the checklist, computes the
statuses in code, and serves the built React front end from the same origin.

Nothing is stored. The paste arrives in the request body, goes out once for the
model call, and is not written anywhere.
"""

from __future__ import annotations

import json
import os
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api import cache, gemini, merge, status_engine, vagueness

BASE_DIR = Path(__file__).resolve().parent
CHECKLIST_DIR = BASE_DIR / "checklists"
FIXTURE_DIR = BASE_DIR / "fixtures"
DIST_DIR = BASE_DIR.parent / "web" / "dist"

MAX_PASTE_CHARS = int(os.environ.get("MAX_PASTE_CHARS", "8000"))

# Optional. When set, /api/check also requires `Authorization: Bearer <token>`.
# scripts/agreement.py sends it as --api-key. Unset means no token is asked
# for, which is the default and how the public demo runs. This is a guard for
# the paid model endpoint, not the Gemini key: that one never leaves the server.
BRIEFREADY_TOKEN = os.environ.get("BRIEFREADY_TOKEN", "").strip()
RATE_LIMIT = int(os.environ.get("RATE_LIMIT", "10"))
RATE_WINDOW_SECONDS = int(os.environ.get("RATE_WINDOW_SECONDS", "600"))
# Naming the kind of work is one small call that the paste screen makes while a
# person types, so it gets its own, much larger budget. Sharing the check limit
# meant the fifty-second real brief of an audit came back as "no kind".
CLASSIFY_RATE_LIMIT = int(os.environ.get("CLASSIFY_RATE_LIMIT", "300"))

app = FastAPI(title="BriefReady", version="1.0.0")

_origins = [o.strip() for o in os.environ.get(
    "ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
).split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["content-type"],
)

_hits: dict[str, deque[float]] = defaultdict(deque)
_classify_hits: dict[str, deque[float]] = defaultdict(deque)


# --------------------------------------------------------------------------
# checklists: every .json file in the folder is a project type. Adding a file
# is the whole change; no code is touched.
# --------------------------------------------------------------------------
_checklist_cache: dict[str, dict] | None = None


def load_checklists(force: bool = False) -> dict[str, dict]:
    global _checklist_cache
    if _checklist_cache is not None and not force:
        return _checklist_cache
    found: dict[str, dict] = {}
    loaded: list[dict] = []
    for path in sorted(CHECKLIST_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        problems = validate_checklist(data)
        if problems:
            raise ValueError(f"{path.name}: {'; '.join(problems)}")
        loaded.append(data)
    for data in sorted(loaded, key=lambda entry: (entry.get("order", 99), entry["id"])):
        found[data["id"]] = data
    _checklist_cache = found
    return found


def validate_checklist(data: dict) -> list[str]:
    problems: list[str] = []
    for key in ("id", "label", "sections", "items"):
        if key not in data:
            problems.append(f"missing {key}")
    if problems:
        return problems
    section_ids = {section["id"] for section in data["sections"]}
    seen: set[str] = set()
    for item in data["items"]:
        for key in ("id", "section", "decision", "default", "question"):
            if not item.get(key):
                problems.append(f"item {item.get('id', '?')} has no {key}")
        if item.get("section") not in section_ids:
            problems.append(f"item {item.get('id', '?')} points at unknown section {item.get('section')}")
        if item.get("id") in seen:
            problems.append(f"duplicate id {item.get('id')}")
        seen.add(item.get("id"))
        for problem in status_engine.validate_settles(item.get("settles")):
            problems.append(f"item {item.get('id', '?')}: {problem}")
        for problem in status_engine.validate_attribute(item.get("attribute")):
            problems.append(f"item {item.get('id', '?')}: {problem}")
        for problem in status_engine.validate_recover(item.get("recover")):
            problems.append(f"item {item.get('id', '?')}: {problem}")
    return problems


def checklist_summary(data: dict) -> dict:
    return {
        "id": data["id"],
        "label": data["label"],
        "description": data.get("description", ""),
        "item_count": len(data["items"]),
        "sections": data["sections"],
    }


# --------------------------------------------------------------------------
# rate limit: in memory, per client, small numbers
# --------------------------------------------------------------------------
def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def classify_limited(ip: str) -> tuple[bool, int]:
    """The classify budget: same shape, far more room."""
    now = time.monotonic()
    window = _classify_hits[ip]
    while window and now - window[0] > RATE_WINDOW_SECONDS:
        window.popleft()
    if len(window) >= CLASSIFY_RATE_LIMIT:
        retry_after = int(RATE_WINDOW_SECONDS - (now - window[0])) + 1
        return True, max(retry_after, 1)
    window.append(now)
    return False, 0


def rate_limited(ip: str) -> tuple[bool, int]:
    now = time.monotonic()
    window = _hits[ip]
    while window and now - window[0] > RATE_WINDOW_SECONDS:
        window.popleft()
    if len(window) >= RATE_LIMIT:
        retry_after = int(RATE_WINDOW_SECONDS - (now - window[0])) + 1
        return True, max(retry_after, 1)
    window.append(now)
    return False, 0


# --------------------------------------------------------------------------
# request bodies
# --------------------------------------------------------------------------
class CheckRequest(BaseModel):
    text: str = Field(default="")
    project_type: str = Field(default="website")
    temperature: float | None = Field(default=None)
    no_cache: bool = Field(default=False)


class ClassifyRequest(BaseModel):
    """The message, for the one question the paste screen asks the model:
    which kind of work is this."""

    text: str = Field(default="")


class MergeRequest(BaseModel):
    """The client's reply, merged into the run the freelancer already has.

    `rows` is the run as the browser holds it. Nothing is stored on this
    service, so the previous run travels with the request; the merge trusts it,
    which is safe here because it is the freelancer's own screen state and no
    score, price or permission is computed from it.
    """

    reply: str = Field(default="")
    project_type: str = Field(default="website")
    rows: list[dict] = Field(default_factory=list)


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def _recorded_mode() -> bool:
    return os.environ.get("BRIEFREADY_RECORDED", "").strip() == "1"


def _load_recorded_fixture() -> tuple[dict, dict]:
    fixture_path = FIXTURE_DIR / "recorded_website.json"
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    checklists = load_checklists()
    checklist = checklists.get(fixture["project_type"])
    return fixture, checklist


# --------------------------------------------------------------------------
# routes
# --------------------------------------------------------------------------
@app.get("/api/health")
async def health() -> dict:
    checklists = load_checklists()
    return {
        "ok": True,
        "version": app.version,
        "model": gemini.DEFAULT_MODEL,
        "key_configured": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
        "recorded": _recorded_mode(),
        "checklists": sorted(checklists),
        "max_paste_chars": MAX_PASTE_CHARS,
        "vagueness": vagueness.status(),
    }


@app.get("/api/checklists")
async def list_checklists() -> dict:
    checklists = load_checklists()
    return {
        "checklists": [checklist_summary(data) for data in checklists.values()],
        "max_paste_chars": MAX_PASTE_CHARS,
        "rate_limit": {"requests": RATE_LIMIT, "window_seconds": RATE_WINDOW_SECONDS},
    }


def _classify_decisions(data: dict, per_section: int = 1, most: int = 4) -> list[str]:
    """One decision from each of the first sections of a checklist."""
    picked: list[str] = []
    seen_sections: list[str] = []
    for item in data.get("items", []):
        section = item.get("section")
        if section in seen_sections:
            continue
        seen_sections.append(section)
        if item.get("decision"):
            picked.append(item["decision"])
        if len(picked) >= most * per_section:
            break
    return picked[: most * per_section]


@app.post("/api/classify")
async def classify(body: ClassifyRequest, request: Request) -> JSONResponse:
    """Name the kind of work, so the paste screen does not make the person pick.

    Best effort on purpose. A missing key, a model that answers nonsense or a
    timeout all return `kind: null` with HTTP 200, because the screen has its own
    word matching and then asks; a classification that fails costs a click, and
    nothing here can cost a run.
    """
    if BRIEFREADY_TOKEN and request.headers.get("authorization", "") != f"Bearer {BRIEFREADY_TOKEN}":
        return error(401, "bad_token", "This instance requires an Authorization: Bearer token.")
    text = (body.text or "").strip()
    if not text:
        return JSONResponse({"kind": None, "model": None, "latency_ms": 0, "kinds": len(load_checklists())})
    if len(body.text) > MAX_PASTE_CHARS:
        return error(
            413,
            "paste_too_long",
            f"That paste is {len(body.text):,} characters. The limit is {MAX_PASTE_CHARS:,}.",
        )
    limited, retry_after = classify_limited(client_ip(request))
    if limited:
        response = error(
            429,
            "rate_limited",
            f"That is {CLASSIFY_RATE_LIMIT} kind lookups in under {RATE_WINDOW_SECONDS // 60} minutes. "
            f"Try again in {retry_after} seconds.",
        )
        response.headers["retry-after"] = str(retry_after)
        return response

    if _recorded_mode():
        return JSONResponse({
            "kind": "website",
            "model": "recorded",
            "latency_ms": 0,
            "kinds": len(load_checklists()),
        })

    kinds = [
        {
            "id": data["id"],
            "label": data["label"],
            "description": data.get("description", ""),
            # Four decisions, one from each of the first sections: enough for the
            # model to tell a video edit from a motion-graphics job, small enough
            # that the call stays cheaper than the run it saves.
            "decisions": _classify_decisions(data),
        }
        for data in load_checklists().values()
    ]
    result = await gemini.classify_kind(text, kinds)
    return JSONResponse({**result, "kinds": len(kinds)})


@app.get("/api/checklists/{checklist_id}")
async def get_checklist(checklist_id: str) -> JSONResponse:
    checklists = load_checklists()
    data = checklists.get(checklist_id)
    if data is None:
        return error(404, "unknown_checklist", f"No checklist called '{checklist_id}'.")
    return JSONResponse(content={"checklist": data})



# --------------------------------------------------------------------------
# which decisions this message actually needs
# --------------------------------------------------------------------------
# Every row the client said something about is shown. The cap only limits how
# many silent decisions are pulled in on top of those, so the tally and the
# notes on the sheet always agree.
SHOWN_MAX = 12


def select_shown(rows: list[dict], items: list[dict] | None) -> list[str]:
    """The decisions the review puts in front of the user for this message.

    Every row the client said something about is always shown: those are the
    words the review is built on, and hiding one would lose a fact the client
    actually gave. The rest are filled from the items the model marked
    relevant, in checklist order, up to SHOWN_MAX.

    The engine still scores every item in the checklist, so the counts, the
    agreement set and the full run are untouched; this only decides what the
    four screens print. If the model returned no relevance at all, every row is
    shown, which is exactly the behaviour before this layer existed.
    """
    relevance: dict[str, bool] = {}
    for entry in items or []:
        if isinstance(entry, dict) and isinstance(entry.get("id"), str) and "relevant" in entry:
            relevance[entry["id"].strip().upper()] = bool(entry.get("relevant"))
    if not relevance:
        return [row["id"] for row in rows]

    shown = [row["id"] for row in rows if row["status"] in (status_engine.CONFIRMED, status_engine.UNCLEAR)]
    if len(shown) >= SHOWN_MAX:
        return shown[:SHOWN_MAX]
    for row in rows:
        if len(shown) >= SHOWN_MAX:
            break
        if row["id"] in shown:
            continue
        if relevance.get(str(row["id"]).strip().upper()):
            shown.append(row["id"])
    return shown


@app.post("/api/check")
async def check(body: CheckRequest, request: Request) -> JSONResponse:
    if BRIEFREADY_TOKEN and request.headers.get("authorization", "") != f"Bearer {BRIEFREADY_TOKEN}":
        return error(401, "bad_token", "This instance requires an Authorization: Bearer token.")
    checklists = load_checklists()
    checklist = checklists.get(body.project_type)
    if checklist is None:
        return error(400, "unknown_checklist", f"No checklist called '{body.project_type}'.")

    text = (body.text or "").strip()
    if not text:
        return error(400, "empty_paste", "Paste the client's message first.")

    if len(body.text) > MAX_PASTE_CHARS:
        return error(
            413,
            "paste_too_long",
            f"That paste is {len(body.text):,} characters. The limit is {MAX_PASTE_CHARS:,}. "
            "Trim it to the messages that carry the scope, or split the request.",
        )

    limited, retry_after = rate_limited(client_ip(request))
    if limited:
        response = error(
            429,
            "rate_limited",
            f"That is {RATE_LIMIT} checks in under {RATE_WINDOW_SECONDS // 60} minutes. "
            f"Try again in {retry_after} seconds.",
        )
        response.headers["retry-after"] = str(retry_after)
        return response

    temp = gemini.MODEL_TEMPERATURE if body.temperature is None else float(body.temperature)
    bypass_cache = bool(body.no_cache) or request.headers.get("x-briefready-no-cache", "") == "1"
    chash = cache.checklist_hash(checklist)
    configured_model = gemini.DEFAULT_MODEL
    cache_key = cache.make_key(
        project_type=checklist["id"],
        text=text,
        model=configured_model,
        temperature=temp,
        chash=chash,
    )

    if not status_engine.has_request(text):
        return JSONResponse(content={
            "project_type": checklist["id"],
            "checklist": checklist_summary(checklist),
            "run": {
                "rows": [],
                "shown": [],
                "counts": {
                    "total": 0,
                    "confirmed": 0,
                    "unclear": 0,
                    "missing": 0,
                    "settled": 0,
                    "unsettled": 0,
                },
                "no_request": True,
                "no_request_message": (
                    "There is no project request in this message. Paste what the client sent you, "
                    "the message that asks for something to be built."
                ),
                "model": None,
                "temperature": temp,
                "attempts": 0,
                "latency_ms": 0,
                "recorded": _recorded_mode(),
                "cached": False,
                "cache_key": cache_key[:12],
            },
            "checked_chars": len(body.text),
            "max_paste_chars": MAX_PASTE_CHARS,
        })

    if not _recorded_mode() and not bypass_cache:
        hit = cache.get(cache_key)
        if hit is not None:
            hit_run = dict(hit.get("run", {}))
            hit_run["cached"] = True
            hit_run["cache_key"] = cache_key[:12]
            hit_run["latency_ms"] = 0
            resp = JSONResponse(content={**hit, "run": hit_run})
            resp.headers["x-cache"] = "HIT"
            return resp

    if _recorded_mode():
        fixture, rec_checklist = _load_recorded_fixture()
        if rec_checklist is None:
            return error(500, "missing_checklist", "The recorded example's checklist is missing.")
        run = status_engine.evaluate(fixture["source_text"], rec_checklist, fixture["items"])
        run["shown"] = select_shown(run["rows"], fixture["items"])
        run["no_request"] = False
        return JSONResponse(content={
            "project_type": rec_checklist["id"],
            "checklist": checklist_summary(rec_checklist),
            "run": {
                **run,
                "model": "recorded response (no model call)",
                "temperature": temp,
                "attempts": 0,
                "latency_ms": 0,
                "recorded": True,
                "cached": False,
                "cache_key": cache_key[:12],
            },
            "checked_chars": len(body.text),
            "max_paste_chars": MAX_PASTE_CHARS,
        })

    try:
        if body.temperature is None:
            result = await gemini.generate(checklist, text)
        else:
            result = await gemini.generate(checklist, text, temperature=temp)
    except gemini.ModelError as exc:
        return error(502 if exc.code != "missing_key" else 503, exc.code, exc.message)

    run = status_engine.evaluate(text, checklist, result["items"])
    run["shown"] = select_shown(run["rows"], result["items"])
    # Nothing in the message was quoted, so there is no request in it to
    # review. Scoring twenty misses for a weather line reads as a broken tool,
    # so the run says so plainly instead.
    quoted = sum(
        1 for row in run["rows"] if row["status"] in (status_engine.CONFIRMED, status_engine.UNCLEAR)
    )
    # A signature block or a greeting can still hand the model a name, a number
    # and a link to quote, so the rows alone do not settle it. The message has
    # to read as an ask too.
    run["no_request"] = quoted == 0 or not status_engine.has_request(text)
    if run["no_request"]:
        run["no_request_message"] = (
            "There is no project request in this message. Paste what the client sent you, "
            "the message that asks for something to be built."
        )
    response_payload = {
        "project_type": checklist["id"],
        "checklist": checklist_summary(checklist),
        "run": {
            **run,
            "model": result["model"],
            "temperature": result.get("temperature", temp),
            "attempts": result["attempts"],
            "latency_ms": result["latency_ms"],
            "recorded": False,
            "cached": False,
            "cache_key": cache_key[:12],
            "raw_items": result.get("raw_items", result["items"]),
        },
        "checked_chars": len(body.text),
        "max_paste_chars": MAX_PASTE_CHARS,
    }
    cache.set(cache_key, response_payload)
    # Also store under the actual resolved model if fallback fired
    actual_model = str(result.get("model") or configured_model)
    if actual_model != configured_model:
        actual_key = cache.make_key(
            project_type=checklist["id"],
            text=text,
            model=actual_model,
            temperature=temp,
            chash=chash,
        )
        cache.set(actual_key, response_payload)
    resp = JSONResponse(content=response_payload)
    resp.headers["x-cache"] = "MISS"
    return resp


ALLOWED_IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp"}
MAX_IMAGE_BYTES = 4 * 1024 * 1024  # 4 MB


@app.post("/api/extract-image")
async def extract_image(request: Request, file: UploadFile = File(...)) -> JSONResponse:
    """Extract verbatim text from a screenshot of a client's message.

    Nothing is written to disk. When the image is unreadable or vision fails,
    returns HTTP 200 with `readable: false` so the UI cleanly falls back to
    manual paste or typing.
    """
    if BRIEFREADY_TOKEN and request.headers.get("authorization", "") != f"Bearer {BRIEFREADY_TOKEN}":
        return error(401, "bad_token", "This instance requires an Authorization: Bearer token.")
    mime = (file.content_type or "").split(";")[0].strip().lower()
    if mime not in ALLOWED_IMAGE_TYPES:
        return error(
            422,
            "unsupported_image",
            "Upload a PNG, JPEG, or WebP screenshot of the client's message.",
        )
    data = await file.read()
    if not data:
        return error(422, "empty_image", "That image file is empty.")
    if len(data) > MAX_IMAGE_BYTES:
        return error(
            413,
            "image_too_large",
            "That screenshot is over 4 MB. Crop or compress it and try again.",
        )
    limited, retry_after = rate_limited(client_ip(request))
    if limited:
        response = error(
            429,
            "rate_limited",
            f"That is {RATE_LIMIT} checks in under {RATE_WINDOW_SECONDS // 60} minutes. "
            f"Try again in {retry_after} seconds.",
        )
        response.headers["retry-after"] = str(retry_after)
        return response

    if _recorded_mode():
        fixture, _ = _load_recorded_fixture()
        return JSONResponse(content={
            "text": fixture["source_text"],
            "readable": True,
            "model": "recorded",
            "latency_ms": 0,
            "reason": "",
        })

    result = await gemini.extract_text_from_image(data, mime)
    return JSONResponse(content=result)


@app.post("/api/merge")
async def merge_reply(body: MergeRequest, request: Request) -> JSONResponse:
    """Close the loop: run the client's answer through the same engine and
    merge it into the run that was sent.

    The engine is the same one the first paste used, so the evidence rule holds
    on the reply too: a row only becomes Confirmed when the client's new words
    are in the reply and attached to it.
    """
    if BRIEFREADY_TOKEN and request.headers.get("authorization", "") != f"Bearer {BRIEFREADY_TOKEN}":
        return error(401, "bad_token", "This instance requires an Authorization: Bearer token.")
    checklists = load_checklists()
    checklist = checklists.get(body.project_type)
    if checklist is None:
        return error(400, "unknown_checklist", f"No checklist called '{body.project_type}'.")

    reply = (body.reply or "").strip()
    if not reply:
        return error(400, "empty_reply", "Paste what the client answered.")
    if len(body.reply) > MAX_PASTE_CHARS:
        return error(
            413,
            "paste_too_long",
            f"That paste is {len(body.reply):,} characters. The limit is {MAX_PASTE_CHARS:,}.",
        )
    if not body.rows:
        return error(400, "no_run", "There is no run to merge into. Check a request first.")

    limited, retry_after = rate_limited(client_ip(request))
    if limited:
        response = error(
            429,
            "rate_limited",
            f"That is {RATE_LIMIT} checks in under {RATE_WINDOW_SECONDS // 60} minutes. "
            f"Try again in {retry_after} seconds.",
        )
        response.headers["retry-after"] = str(retry_after)
        return response

    try:
        result = await gemini.generate(checklist, reply)
    except gemini.ModelError as exc:
        return error(502 if exc.code != "missing_key" else 503, exc.code, exc.message)

    reply_run = status_engine.evaluate(reply, checklist, result["items"])
    merged = merge.merge_rows(body.rows, reply_run["rows"])

    return JSONResponse(content={
        "project_type": checklist["id"],
        "checklist": checklist_summary(checklist),
        "run": {
            **merged,
            "reply_text": reply,
            "model": result["model"],
            "latency_ms": result["latency_ms"],
        },
        "max_paste_chars": MAX_PASTE_CHARS,
    })


@app.post("/api/check/recorded")
async def recorded(body: CheckRequest) -> JSONResponse:
    """The plan's own example, replayed from a recorded model response.

    It exists so the tool can be shown without an API key. The statuses are
    still computed by the same engine from the same fixture, so what a judge
    sees is the real pipeline minus the network call.
    """
    checklists = load_checklists()
    fixture_path = FIXTURE_DIR / "recorded_website.json"
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    checklist = checklists.get(fixture["project_type"])
    if checklist is None:
        return error(500, "missing_checklist", "The recorded example's checklist is missing.")
    if body.project_type and body.project_type != fixture["project_type"]:
        return error(
            400,
            "recorded_mismatch",
            "The recorded example is the website checklist. Switch the type to Website to replay it.",
        )
    source_text = fixture["source_text"]
    run = status_engine.evaluate(source_text, checklist, fixture["items"])
    run["shown"] = select_shown(run["rows"], fixture["items"])
    return JSONResponse(content={
        "project_type": checklist["id"],
        "checklist": checklist_summary(checklist),
        "source_text": source_text,
        "run": {
            **run,
            "model": "recorded response (no model call)",
            "attempts": 0,
            "latency_ms": 0,
            "recorded": True,
        },
        "checked_chars": len(source_text),
        "max_paste_chars": MAX_PASTE_CHARS,
    })


# --------------------------------------------------------------------------
# the built front end, from the same origin
# --------------------------------------------------------------------------
if DIST_DIR.is_dir():
    # "/" is the landing page and "/app" is the tool: both are the same built
    # bundle, which picks the view from the path. Static assets are mounted
    # first so a request for /assets or /fonts never reaches the app shell.
    _index = DIST_DIR / "index.html"

    for _asset_dir in ("assets", "fonts", "screens"):
        if (DIST_DIR / _asset_dir).is_dir():
            app.mount(
                f"/{_asset_dir}",
                StaticFiles(directory=DIST_DIR / _asset_dir),
                name=_asset_dir,
            )

    @app.get("/", response_class=HTMLResponse)
    async def landing() -> str:
        return _index.read_text(encoding="utf-8")

    @app.get("/app", response_class=HTMLResponse)
    async def tool() -> str:
        return _index.read_text(encoding="utf-8")

    app.mount("/", StaticFiles(directory=DIST_DIR, html=True), name="web")
else:
    @app.get("/", response_class=HTMLResponse)
    async def no_build() -> str:
        return (
            "<h1>BriefReady API is running</h1>"
            "<p>The front end has not been built yet. Run "
            "<code>npm --prefix web install &amp;&amp; npm --prefix web run build</code>, "
            "then reload.</p>"
        )
