# Architectural Decisions

## ADR-001: Deterministic status engine over LLM verdicts
- **Decision:** Models return only `{ id, span, vague, relevant }`. `api/status_engine.py` computes `Confirmed`, `Unclear`, and `Missing` deterministically in code.
- **Why:** Prevents hallucinated confirmations, caps spans at 400 characters, requires verbatim substring matches, and lets every status be unit-tested offline.

## ADR-002: No accounts, no server-side brief storage
- **Decision:** The public app has no login, no database of client briefs, and carries shared briefs compressed inside the URL fragment (`#b=...`).
- **Why:** Zero friction for freelancers and judges, and client messages never sit stored on the server.

## ADR-003: Bounded LRU verdict cache keyed by brief + checklist + model + temperature
- **Decision:** `api/cache.py` caches `/api/check` responses in memory (max 512 entries, optional local `BRIEFREADY_CACHE_DIR` for evals) keyed by SHA-256 of `(project_type, checklist_hash, model, temperature, normalised_text)`.
- **Why:** Repeat runs return identical verdicts with zero model calls; `no_cache: true` / `X-BriefReady-No-Cache: 1` allows controlled variance studies.

## ADR-004: Report 3-run spread and a frozen 26/26 split
- **Decision:** Instead of citing one lucky run, publish three full repeat runs across all 52 real briefs (`data/runs/run_{1,2,3}.json`), their spread/flip rate (`data/runs/spread_summary.json`), and a stratified 26 tuning / 26 held-out split (`data/split_52.json`, `data/split_report.json`) with the rules commit SHA frozen.
- **Why:** Honest measurement exposes model nondeterminism and separates tuning performance from held-out generalization.

## ADR-005: Scope Guard blocks quoting with open items, with visible override
- **Decision:** On `04 SEND`, `Copy`, `Copy link`, and `Print or save as PDF` are blocked while any item remains `Unclear` or `Missing`. Question emails stay active, and an explicit `"Override & quote anyway"` button unlocks quoting with an inline warning banner.
- **Why:** Enforces the product promise without dead-ending a live demo.

## ADR-006: Screenshot paste feeds the same text pipeline with graceful fallback
- **Decision:** `POST /api/extract-image` reads PNG/JPEG/WebP screenshots via Gemini vision verbatim into `#client-message` and falls back to manual paste/typing (`readable: false`, HTTP 200) when unreadable. No image bytes are written to disk.
- **Why:** Keeps one audited extraction pipeline and guarantees a bad screenshot never blocks a user.

## ADR-007: Commit full structured axe-core reports
- **Decision:** `tests/e2e/test_a11y.py` audits 11 contexts (landing desktop/mobile, all four `/app` stations desktop/mobile, and print media on `send`) and commits `tests/e2e/a11y_report.json` with exact pass/incomplete/violation counts per context.
- **Why:** A populated report proves coverage even when `violations` is `[]`.
