# BriefReady Reference

Detailed lookup for endpoints, environment variables, checklists, and repository layout. For overview and setup, see [README.md](../README.md).

## HTTP API

All endpoints are served by `api/main.py` (FastAPI). Errors return `{ "error": { "code": "...", "message": "..." } }`.

| Method | Path | Purpose | Notes |
| --- | --- | --- | --- |
| `GET` | `/api/health` | Health check | Returns `ok`, `version`, `model`, `key_configured`, `recorded`, `checklists`, `max_paste_chars`, `vagueness`. |
| `GET` | `/api/checklists` | List checklists | Returns summaries for all loaded `api/checklists/*.json` files plus `max_paste_chars` and `rate_limit`. |
| `GET` | `/api/checklists/{checklist_id}` | Fetch one checklist | Returns full checklist JSON, or `404` (`unknown_checklist`). |
| `POST` | `/api/classify` | Guess project kind | Best-effort classification. Returns `kind: "website"` when `BRIEFREADY_RECORDED=1`. |
| `POST` | `/api/check` | Check a client message | Validates size (`MAX_PASTE_CHARS`, `413`) and rate limit (`429`). In recorded mode (`BRIEFREADY_RECORDED=1`), evaluates `api/fixtures/recorded_website.json` with no model call. |
| `POST` | `/api/check/recorded` | Replay saved website example | Runs `api/fixtures/recorded_website.json` through `api/status_engine.py` with no API key. |
| `POST` | `/api/merge` | Merge client reply | Runs a client's reply through `api/status_engine.py` and merges upward via `api/merge.py` (`Missing < Unclear < Confirmed`). |

When `BRIEFREADY_TOKEN` is set, `/api/classify`, `/api/check`, and `/api/merge` require `Authorization: Bearer <token>`.

## Environment variables

See `.env.example` for the template.

| Variable | Where used | Default | Purpose |
| --- | --- | --- | --- |
| `GEMINI_API_KEY` | Server (`api/gemini.py`) | unset | Primary API key for Google Gemini (`generativelanguage.googleapis.com`). |
| `GEMINI_MODEL` | Server (`api/gemini.py`) | `gemini-3.5-flash-lite` | First Gemini model attempted; falls back across `gemini-3.1-flash-lite`, `gemini-3.6-flash`, and `gemini-3.8-flash`. |
| `GROQ_API_KEY` | Server (`api/gemini.py`) | unset | Optional fallback API key for Groq (`api.groq.com/openai/v1`), used when Gemini fails, times out, or returns an auth error. |
| `GROQ_MODEL` | Server (`api/gemini.py`) | `openai/gpt-oss-120b` | Optional preferred Groq model ahead of `qwen/qwen3.8-27b` and `openai/gpt-oss-20b`. |
| `BRIEFREADY_RECORDED` | Server (`api/main.py`) | unset | Set to `1` to run offline using `api/fixtures/recorded_website.json` with no API key. |
| `BRIEFREADY_NO_DOTENV` | Server (`api/__init__.py`) | unset | Set to `1` to skip loading local `.env` (used by tests verifying missing-key behavior). |
| `BRIEFREADY_TOKEN` | Server (`api/main.py`) | unset | Optional bearer token guarding paid endpoints. |
| `MAX_PASTE_CHARS` | Server (`api/main.py`) | `8000` | Maximum paste length enforced by the API (`HTTP 413`). |
| `RATE_LIMIT` | Server (`api/main.py`) | `10` | Requests allowed per client per rate window. |
| `RATE_WINDOW_SECONDS` | Server (`api/main.py`) | `600` | Sliding window length in seconds. |
| `ALLOWED_ORIGINS` | Server (`api/main.py`) | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated CORS origins for local Vite dev. |
| `VITE_SUPABASE_URL` | Frontend (`web/.env`) | unset | Optional Supabase project URL for client-side profile/history features. |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | Frontend (`web/.env`) | unset | Optional Supabase publishable key for client-side profile/history features. |

## Checklists (`api/checklists/*.json`)

18 checklists ship as JSON data files loaded dynamically by `api/main.py`:

- `ai_assistant.json`
- `automation.json`
- `branding.json`
- `copywriting.json`
- `data_analysis.json`
- `graphic_design.json`
- `maintenance.json`
- `mobile_app.json`
- `performance.json`
- `photography.json`
- `presentation.json`
- `print_design.json`
- `security_review.json`
- `seo.json`
- `ui_ux.json`
- `video_editing.json`
- `website.json`
- `web_app.json`

To verify this list from the repository root:

```powershell
Get-ChildItem api\checklists\*.json | Select-Object -ExpandProperty Name
```

## Model fallback order

`api/gemini.py` uses a 10-second per-attempt timeout and a 50-second total deadline. On `404`, `429`, `500`, `502`, `503`, `504`, or network/timeout errors, it switches immediately to the next candidate:

1. Gemini: `GEMINI_MODEL` (default `gemini-3.5-flash-lite`) -> `gemini-3.1-flash-lite` -> `gemini-3.6-flash` -> `gemini-3.8-flash`
2. On Gemini `401`, `403`, or `400` mentioning `"api key"`, it jumps straight to Groq (when `GROQ_API_KEY` is set): `GROQ_MODEL` (optional) -> `openai/gpt-oss-120b` -> `qwen/qwen3.8-27b` -> `openai/gpt-oss-20b`

## Repository map

- `api/main.py`: FastAPI app, routes, checklist loader, rate limiting, static serving of `web/dist`.
- `api/status_engine.py`: Deterministic status rules (`find_span`, `normalise`, `vague_signal`, `settles`, `evaluate`).
- `api/gemini.py`: Batched model call with Gemini and Groq fallback chains.
- `api/merge.py`: Deterministic upward-only merge for client replies (`Missing < Unclear < Confirmed`).
- `api/vagueness.py`: Runtime scorer for the local linear vagueness classifier (`api/model/`).
- `api/checklists/`: 18 JSON checklist files.
- `api/fixtures/recorded_website.json`: Recorded fixture used by `/api/check/recorded` and `BRIEFREADY_RECORDED=1`.
- `web/src/screens/Sheet.jsx`: The four-station desk UI (`01 PASTE`, `02 ANNOTATE`, `03 RESOLVE`, `04 SEND`).
- `web/src/screens/Profile.jsx`: Profile and saved history screen.
- `web/src/landing/Landing.jsx`: Public landing page served at `/`.
- `web/src/components/ErrorBoundary.jsx`: React error boundary fallback.
- `web/src/lib/marks.js`: Client-side mark and tally computation.
- `web/src/lib/mailto.js`: Mailto link builder.
- `web/src/lib/store.js`: Client-side persistence helper.
- `tests/`: 11 fast test modules plus `tests/e2e/` Playwright suite.
- `scripts/`: `agreement.py`, `checklist_lint.py`, `fuzz.py`, `live_audit.py`, `train_classifier.py`, `verify_ui.py`, `lighthouse.json`.
- `CONSTRAINTS.md`: Written quality contract enforced across commits.
- `CLASSIFIER.md`: Training data, split, and evaluation details for the vagueness classifier.
