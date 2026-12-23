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

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from api import gemini, status_engine, vagueness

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


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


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


@app.get("/api/checklists/{checklist_id}")
async def get_checklist(checklist_id: str) -> JSONResponse:
    checklists = load_checklists()
    data = checklists.get(checklist_id)
    if data is None:
        return error(404, "unknown_checklist", f"No checklist called '{checklist_id}'.")
    return JSONResponse(content={"checklist": data})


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

    try:
        result = await gemini.generate(checklist, text)
    except gemini.ModelError as exc:
        return error(502 if exc.code != "missing_key" else 503, exc.code, exc.message)

    run = status_engine.evaluate(text, checklist, result["items"])
    return JSONResponse(content={
        "project_type": checklist["id"],
        "checklist": checklist_summary(checklist),
        "run": {
            **run,
            "model": result["model"],
            "attempts": result["attempts"],
            "latency_ms": result["latency_ms"],
            "recorded": False,
        },
        "checked_chars": len(body.text),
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
