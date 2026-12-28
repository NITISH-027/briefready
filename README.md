# BriefReady

Pre-project clarity checker that inspects a raw client message against a fixed checklist before you quote or build.

**Live app:** [briefready-fbpi.onrender.com](https://briefready-fbpi.onrender.com/)

![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-1e4436)
![FastAPI](https://img.shields.io/badge/API-FastAPI-1e4436)
![React](https://img.shields.io/badge/UI-React%20%2B%20Vite-14231c)
![Tests](https://img.shields.io/badge/tests-200%20fast%20%7C%2013%20e2e-1e4436)
![Lighthouse](https://img.shields.io/badge/lighthouse-100%20%7C%20100%20%7C%20100%20%7C%20100-1e4436)
![License: MIT](https://img.shields.io/badge/license-MIT-b8a63f)

## What it does

BriefReady takes an unedited email, Slack message, or screenshot of a client request and checks it against one of 18 project checklists. The model returns only verbatim spans and flags; deterministic Python code in [`api/status_engine.py`](api/status_engine.py) marks every decision **Confirmed**, **Unclear**, or **Missing** and rejects invented or oversized quotes. You leave with the client's exact words beside every answered line, one follow-up question for every open decision, and a brief you can copy, print, share by URL fragment, or send via `mailto:`.

## How the loop works

```mermaid
flowchart LR
  P["01 PASTE\nText or screenshot"] --> A["02 ANNOTATE\nConfirmed / Unclear / Missing"]
  A --> R["03 RESOLVE\nDefaults or own answer"]
  R --> S["04 SEND\nScope guard, copy & mailto"]
  S -. "Client reply\nPOST /api/merge" .-> A
```

1. **Paste** — Drop in the raw client message, or upload/paste a screenshot (`PNG`, `JPEG`, `WebP`, up to 4 MB) to transcribe it via `POST /api/extract-image` into the same input box. If an image is unreadable, BriefReady returns a plain message and focuses the text box so you can type or paste instead.
2. **Annotate** — One of 18 checklists (`303` decisions total) is chosen automatically by `POST /api/classify` (with a one-click override). Each decision is marked **Confirmed**, **Unclear**, or **Missing** in code using verbatim span matching, a 400-character cap, and the offline vagueness classifier in [`api/vagueness.py`](api/vagueness.py).
3. **Resolve** — Accept a sensible default or write your own answer for any open item. Anything you fill in is stamped **Assumed** with the name you typed in `writing as`.
4. **Ask & merge** — On `04 SEND`, the Scope Guard blocks `Copy`, `Copy link`, and `Print or save as PDF` while any item remains `Unclear` or `Missing`, keeping the question `mailto:` links active. When the client replies, paste their answer into **Merge the reply** (`POST /api/merge`): statuses move upward only (`Missing < Unclear < Confirmed`), so silence never settles a line.

## Screenshots

| | |
| --- | --- |
| ![01 Paste screen](docs/screenshots/01-paste.png)<br>**01 PASTE:** Raw message input, detected kind of work, and screenshot upload control. | ![02 Annotate screen](docs/screenshots/02-annotate.png)<br>**02 ANNOTATE:** Verbatim highlighted spans, open decisions, and live Confirmed / Unclear / Missing tally. |
| ![03 Resolve screen](docs/screenshots/03-resolve.png)<br>**03 RESOLVE:** Open item card with `Use default` and `Write my own` alongside the client's words. | ![04 Send screen](docs/screenshots/04-send.png)<br>**04 SEND:** Reply merge box, settled decisions, and the remaining open questions list. |

## Numbers

Every figure below was read directly from the file named beside it.

| Metric | Value | Source file |
| --- | --- | --- |
| Project checklists | `18` | [`api/checklists/`](api/checklists/) |
| Total decisions across checklists | `303` | [`api/checklists/`](api/checklists/) |
| Round 3 single-run agreement (52 briefs) | `758 / 929` (`81.6%`) | [`data/agreement_real.json`](data/agreement_real.json) |
| Three repeat live runs (52 briefs, `temp = 0.15`) | `764 / 929` (`82.24%`), `753 / 929` (`81.05%`), `762 / 929` (`82.02%`) | [`data/runs/run_1.json`](data/runs/run_1.json), [`run_2.json`](data/runs/run_2.json), [`run_3.json`](data/runs/run_3.json) |
| Three-run spread & flip rate | Mean `81.77%` (min `81.05%`, max `82.24%`, stdev `0.63%`), `111 / 929` flips (`11.95%`) | [`data/runs/spread_summary.json`](data/runs/spread_summary.json) |
| Frozen split (`b047e1b`) — tuning (26 briefs, 463 rows) | Mean `81.43%` (min `79.48%`, max `82.51%`, `63 / 463` flips) | [`data/split_report.json`](data/split_report.json) |
| Frozen split (`b047e1b`) — held-out (26 briefs, 466 rows) | Mean `82.12%` (min `81.76%`, max `82.62%`, `48 / 466` flips) | [`data/split_report.json`](data/split_report.json) |
| Kind classification (52 briefs) | `47 / 52` (`90.4%`) | [`data/classify_audit.json`](data/classify_audit.json) |
| Vagueness classifier (held-out test) | `73 / 82` (`89.02%`, `855` weights, `410` phrases) | [`api/model/vagueness_model.json`](api/model/vagueness_model.json) |
| Fast unit & API test suite | `200 passed` (`pytest -q`) | [`tests/`](tests/) |
| Playwright end-to-end test suite | `13 passed` (`pytest tests/e2e -m e2e -q`) | [`tests/e2e/`](tests/e2e/) |
| Landing page Lighthouse scores | Performance `100`, Accessibility `100`, Best Practices `100`, SEO `100` | [`scripts/lighthouse.json`](scripts/lighthouse.json) |
| Accessibility (`axe-core 4.14.1`) | `11` contexts, `410` passes, `11` incomplete, `0` violations | [`tests/e2e/a11y_report.json`](tests/e2e/a11y_report.json) |

## What changed after Round 3

**28 December 2026**

- **Screenshot paste with vision:** Added `POST /api/extract-image` (`PNG`, `JPEG`, `WebP`, max 4 MB) using Gemini vision verbatim OCR, plus upload, clipboard paste, and drag-and-drop on `01 PASTE` with a clean fallback to manual paste when an image is unreadable.
- **Scope guard with one-click override:** On `04 SEND`, `Copy`, `Copy link`, and `Print or save as PDF` are blocked while any decision is still `Unclear` or `Missing` (keeping question `mailto:` links active), with a visible `Override & quote anyway` button so quoting is never dead-ended.
- **Verdict cache:** Added [`api/cache.py`](api/cache.py), a bounded LRU cache for `/api/check` keyed by brief text, checklist hash, model, and temperature, so repeat requests return identical verdicts with zero model calls (`X-Cache: HIT` / `MISS`, bypassable with `no_cache: true`).
- **Three repeat runs:** Ran all 52 real briefs three times and committed raw model outputs beside computed statuses in [`data/runs/`](data/runs/) with the spread summary in [`data/runs/spread_summary.json`](data/runs/spread_summary.json).
- **26/26 held-out split:** Split the 52 briefs deterministically into 26 tuning and 26 held-out ([`data/split_52.json`](data/split_52.json)), froze the rules at commit `b047e1b`, and published both scores side by side in [`data/split_report.json`](data/split_report.json).
- **Docs folder:** Added [`docs/README.md`](docs/README.md), [`docs/eval.md`](docs/eval.md), [`docs/decisions.md`](docs/decisions.md), and [`docs/ROADMAP.md`](docs/ROADMAP.md).

The Round 3 document reported the single run at `81.6%` (`758 / 929`, still kept in [`data/agreement_real.json`](data/agreement_real.json)); the repeat runs now published land at `81.05%` (`753 / 929`), `82.02%` (`762 / 929`), and `82.24%` (`764 / 929`) — **mean `81.77%`** (`min 81.05%`, `max 82.24%`), with **`11.95%`** of rows (`111 / 929`) flipping between runs.

## How to run it locally

Requires Python 3.10+ and Node 18+.

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # add GEMINI_API_KEY (optional fallback: GROQ_API_KEY)
npm --prefix web install
npm --prefix web run build
python -m uvicorn api.main:app --port 8000
```

Open `http://127.0.0.1:8000` for the landing page or `http://127.0.0.1:8000/app` for the tool.

To run the full flow and tests offline with no API key:

```powershell
$env:BRIEFREADY_RECORDED = "1"
python -m uvicorn api.main:app --port 8000
```

Run tests with:

```bash
pip install -r requirements-dev.txt
python -m playwright install chromium
python -m pytest -q
python -m pytest tests/e2e -m e2e -q
```

## Documentation

- [`docs/README.md`](docs/README.md) — Documentation index
- [`docs/eval.md`](docs/eval.md) — Every metric, its source file, and reproduction commands
- [`docs/decisions.md`](docs/decisions.md) — Architecture and design decisions (ADRs)
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — Dated shipped and planned milestones
- [`docs/reference.md`](docs/reference.md) — HTTP API reference
- [`CLASSIFIER.md`](CLASSIFIER.md) — Offline vagueness classifier details
- [`LICENSE`](LICENSE) — MIT License
