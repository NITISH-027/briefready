# Constraints

Last reviewed: 2026-12-27

This file is BriefReady's written quality contract. Read it before writing code. Do not weaken it to make a change pass.

## Floor (always enforced)

- A decision status (`Confirmed`, `Unclear`, `Missing`) is decided in `api/status_engine.py` and never by the model.
- A `Confirmed` row carries a span that appears verbatim at its reported `(span_start, span_end)` offset in the source text (`find_span` uses exact matching or 1-to-1 `normalise()` index mapping; no length-changing `.lower()` shortcut).
- The front end renders pasted client text as text, never as HTML (`dangerouslySetInnerHTML` is never used on client input).
- Test-only packages go in `requirements-dev.txt`, never `requirements.txt` (Render builds from `requirements.txt`).
- No screen may change appearance (CSS, fonts, colours, spacing, copy, layout) without an approved screenshot.
- No raw error text or stack trace reaches the person; API errors return structured `{ "error": { "code", "message" } }`.
- No secrets in source or git history (`.env` is gitignored, never staged, never printed).
- No new suppression comments (`@ts-ignore`, `eslint-disable`, `# noqa`, `# type: ignore`) to hide real failures.
- No skipped or deleted tests without a reason in the commit message.
- This file does not get weakened to make a change pass.

## Enforced with numbers

| Dimension | Rule | Checked by | Runs at |
|-----------|------|-----------|---------|
| Fast test suite | 100% passing (0 failures) | `python -m pytest -q` | every task end, CI |
| Status & span invariants | 300 examples per property, 0 failures | `python -m pytest tests/test_span_properties.py -q` | task end, CI |
| Offline recorded mode | Zero network calls with `BRIEFREADY_RECORDED=1` | `python -m pytest tests/test_recorded.py -q` | task end, CI |
| E2E browser journey & reliability | All functional E2E tests pass (no console errors, no 5xx, XSS safe, double-click dedupe, 8000/8001 cap, rate limit, missing key) | `python -m pytest tests/e2e -m e2e -k "not a11y" -q` | task end, CI |
| API fuzz robustness | 0 `5xx` errors or crashes across all `/api/` endpoints | `python scripts/fuzz.py` | task end |
| Accessibility (axe-core) | 0 critical violations; serious visual contrast items tracked in Exceptions below until screenshot approval | `python -m pytest tests/e2e/test_a11y.py -m e2e -q` | task end, CI |
| Production build | Clean build, exit 0 | `npm --prefix web run build` | frontend edits |

## Measured, not yet enforced

| Metric | Today | Direction |
|--------|-------|-----------|
| Fast tests passing | 182 | must not fall |
| E2E tests passing | 7 / 8 (`test_a11y` tracks contrast exceptions below) | must not fall |
| Lighthouse Performance (`/`) | 100 | must not fall |
| Lighthouse Accessibility (`/`) | 98 | must not fall |
| Lighthouse Best Practices (`/`) | 100 | must not fall |
| Lighthouse SEO (`/`) | 100 | must not fall |
| Main JS bundle (gzip) | 71.91 kB | must not grow significantly |
| Main CSS bundle (gzip) | 17.48 kB | must not grow significantly |

## Exceptions

| ID | Rule | Path | Reason | Owner | Expires |
|----|------|------|--------|-------|---------|
| A11Y-1 | WCAG AA `color-contrast` (serious) | `web/src/screens/desk.css` (`.card-flag`, `.key-dark`, `.key-line`, `.slip-badge`) | Fixing changes visual colours; held for screenshot approval per floor rule | repo owner | 2027-03-27 |
| A11Y-2 | `page-has-heading-one` (moderate) | `web/src/screens/Sheet.jsx` (`paste`, `annotate`, `resolve`) | Adding visible `<h1>` changes layout; held for screenshot approval per floor rule | repo owner | 2027-03-27 |
