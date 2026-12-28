# BriefReady

**Live demo:** https://briefready-fbpi.onrender.com/

BriefReady checks a raw client message against a fixed project checklist before you quote or build. You get back every decision marked **Confirmed**, **Unclear**, or **Missing**, with the client's exact words attached to each answered line and one question for each open decision. Unlike tools that summarize what a client said, BriefReady uses deterministic code (`api/status_engine.py`) to decide every status and highlights what the client never said.

Built for CodeWarriors India 2026. Documentation index: [`docs/README.md`](docs/README.md) · Evaluation numbers & sources: [`docs/eval.md`](docs/eval.md).

- **Single service:** FastAPI (`api/main.py`) serves both the API and the built React frontend (`web/dist`).
- **18 project checklists:** JSON files in `api/checklists/` loaded dynamically with no hardcoded project types.
- **Deterministic status engine:** The model returns verbatim spans and flags only; `api/status_engine.py` decides every status.
- **Verified offline mode:** Set `BRIEFREADY_RECORDED=1` to run the entire flow and test suite with no API key.
- **Tests:** 200 fast tests and 13 Playwright E2E tests pass locally (`python -m pytest -q` and `python -m pytest -q -m e2e`).

```mermaid
flowchart LR
  P["01 PASTE\nRaw client message"] --> A["02 ANNOTATE\nHighlights & marks"]
  A --> R["03 RESOLVE\nAnswer open items"]
  R --> S["04 SEND\nBrief, copy & mailto"]
  S -. "Client reply\nPOST /api/merge" .-> A
```

## What shipped in Round 3

Round 2 shipped four checklists and a workflow that stopped one step short. This round:

- **Eighteen checklists, 303 decisions.** One JSON file per kind of work in `api/checklists/`, loaded at request time, so adding a kind of work is adding a file.
- **The agreement run, published.** 52 real client briefs, stripped of client names, companies and prices, hand-labelled decision by decision: 929 labels. Across three repeat live runs (`temp = 0.15`, `data/runs/run_1.json`–`run_3.json`, `data/runs/spread_summary.json`), the engine agrees on **764**, **753**, and **762 of 929** (**mean 81.77%**, min **81.05%**, max **82.24%**, stdev **0.63%**, **111 flips** / `11.95%`). On the frozen 26/26 split at commit `b047e1b` (`data/split_report.json`): tuning **81.43%** mean, held-out **82.12%** mean. Reproduce with `python scripts/run_repeats.py --runs 3` and `python scripts/eval_split.py`.
- **The kind of work is read, not picked.** The message is classified and the kind named on one line, with the full list one click behind it: 47 of 52 briefs right, **90.4%**, including the mapping errors the first run exposed (`data/classify_audit.json`).
- **The reply loop closes the brief.** `POST /api/merge` runs the client's answer through the same engine and merges upward only, `Missing < Unclear < Confirmed`, so silence never settles a line.
- **The brief leaves the app without an account.** A print stylesheet, a `mailto:` carrying every open question, a share link compressed into the URL fragment so nothing is stored, and an optional per-device history that is written only when Save is pressed.

## Confirmed, Unclear, and Missing

The model never returns a status. It returns `{ id, span, vague, relevant }` for each checklist item. Code in `api/status_engine.py` then evaluates each line in order:

| Status | Rule |
| --- | --- |
| **Confirmed** | The span appears verbatim in the pasted text (exact match, or 1-to-1 `normalise()` index mapping), is at most 400 characters, is not vague, and satisfies the item's `settles` rule. |
| **Unclear** | The span appears in the text, but wording leaves the answer open (`numeric_alternative`, `alternative`, `open_count`, `quality_only`, classifier/lexicon, or model `vague` flag) or does not satisfy the item's `settles` rule. |
| **Missing** | No span was returned, the span was longer than 400 characters, the span only contained contact details, the span could not be found in the pasted text, or the span named the thing an item asks about without naming the attribute it asks for. |

A hedged number, price, or duration (`"around ₹50,000"`, `"within 3 weeks if possible"`) counts as a value and can be **Confirmed**. Quality-only directions (`"modern"`, `"minimal"`, `"load fast"`) stay **Unclear**.

Two item-level blocks in the checklist files cover the cases where the model quotes the wrong words rather than the wrong wording, and both are opt-in, so a checklist that carries neither reads exactly as it did before:

- `attribute` lists the words that name the attribute an item asks for. "Which fields does the output need?" is not answered by `"supplier invoices"` — that is the document, not the fields — so a span carrying none of the listed words is **Missing**, not **Confirmed**.
- `recover` lists the words that settle an item when the model's own quote does not. Asked for visual direction, the model can spend its one span on `"warm and hand made"` and leave the two reference sites the client named unquoted; the engine then answers on the client's sentence that holds them, `"Reference sites are monsieurbakery.com and poilane.com."`. A recovered sentence has to pass the same checks the quote had to pass, so recovery cannot confirm vague words or rescue a row the model left empty.

When a client replies to your follow-up questions, `POST /api/merge` runs the reply through `api/status_engine.py` and merges upward only via `api/merge.py` (`Missing < Unclear < Confirmed`).

## The four stations

| Station | What it does |
| --- | --- |
| `01 PASTE` | Paste the client's raw message, pick one of the 18 checklists (or use `/api/classify` suggestion), and run the check. |
| `02 ANNOTATE` | Inspect the message alongside checklist decisions marked **Confirmed**, **Unclear**, or **Missing** with the tally in the footer. |
| `03 RESOLVE` | Accept defaults or write your own answer for open items. Editing a line marks it **Assumed** with your name on it. |
| `04 SEND` | View the brief, open questions, copy slip, print view, and mailto link. |

## How to run it

Requires Python 3.10+ and Node 18+.

### Local run (with your API keys)

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # add GEMINI_API_KEY (and optional GROQ_API_KEY)
npm --prefix web install
npm --prefix web run build
python -m uvicorn api.main:app --port 8000
```

Open `http://127.0.0.1:8000` for the landing page or `http://127.0.0.1:8000/app` for the tool.

### Offline recorded mode (no API key required)

```powershell
$env:BRIEFREADY_RECORDED = "1"
python -m uvicorn api.main:app --port 8000
```

In recorded mode, `GET /api/health` returns `"recorded": true`, `POST /api/classify` returns `"website"`, and `POST /api/check` evaluates `api/fixtures/recorded_website.json` through `api/status_engine.py` with no external calls.

### Deploy on Render

`render.yaml` configures one Python web service on Render:

- **Build command:** `pip install -r requirements.txt`
- **Start command:** `uvicorn api.main:app --host 0.0.0.0 --port $PORT`
- **Required env var:** `GEMINI_API_KEY` (optional fallback: `GROQ_API_KEY`)

See [docs/reference.md](docs/reference.md) for all endpoints, environment variables, checklists, model fallback order, and the repository map.

## What is tested

Install test dependencies once:

```bash
pip install -r requirements-dev.txt
python -m playwright install chromium
```

| Suite | Command | Latest result |
| --- | --- | --- |
| Fast unit, API, checklist, property, merge, cache, vision, and recorded-mode tests | `python -m pytest -q` | `200 passed, 13 deselected, 2 warnings in 8.94s` |
| Playwright E2E, mobile (`390x844`), reliability, scope guard, screenshot paste, share/print, and `axe-core` tests | `python -m pytest -q -m e2e` | `13 passed in 37.06s` |
| Accessibility report (landing desktop/mobile, 4 stations desktop/mobile, print) | `tests/e2e/a11y_report.json` | `11 contexts, 410 passes, 11 incomplete, 0 violations` |
| Landing page Lighthouse scores | `scripts/lighthouse.json` | Performance `100`, Accessibility `100`, Best Practices `100`, SEO `100` |
| OpenAPI schema fuzzing (recorded server) | `python scripts/fuzz.py` | 62 fuzzed requests, 0 `5xx` errors |

`pytest.ini` excludes `@pytest.mark.e2e` from the default `python -m pytest -q` run so fast tests stay under 10 seconds. `.github/workflows/ci.yml` runs both `python -m pytest -q` and `python -m pytest tests/e2e -m e2e -q` on every push and pull request.

Additional project quality docs: [CONSTRAINTS.md](CONSTRAINTS.md) and [CLASSIFIER.md](CLASSIFIER.md).

## What is not built and why

- **Server-side storage for pasted briefs:** Pasted text is processed in memory and not written to a server database or log. Optional profile/history features use client-side Supabase keys configured in `web/.env`.
- **File uploads (PDF/DOCX):** Out of scope; screenshot images (`PNG`/`JPEG`/`WebP`, max 4 MB) can be read into `#client-message` via `POST /api/extract-image` with fallback to typed paste.
- **Automated sending:** BriefReady prepares a brief, copy slip, print view, and `mailto:` link. Sending the message stays with you.

## Disclosure of AI assistance and external services

- **AI assistance:** tests, and documentation in this repository were developed with AI assistance under the my direction.
- **External model APIs:** Live checks call Google Gemini (`generativelanguage.googleapis.com`) using `GEMINI_API_KEY`. When Gemini fails, times out, or returns an auth error, `api/gemini.py` falls back to Groq (`api.groq.com/openai/v1`) when `GROQ_API_KEY` is configured.
- **Optional client-side service:** `web/.env` accepts `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` for profile/history features. No server-side secret keys are sent to the browser.
- **No paid analytics or ad trackers.**

## Roadmap

One thing is planned, and it is the half of the loop the product does not do yet.

**Automate the chase with n8n.** Today the brief leaves the app three ways: by print, by `mailto:`, and by a share link. The client's answer comes back by pasting it in. The next step wires that into an n8n workflow. It will send the questions, remind at three days, and take the reply back into the same brief without the freelancer copying anything. `POST /api/merge` already does the merging, so the workflow calls an endpoint that exists rather than new logic.

Why it is the only item: everything else is either built or a stated design decision. Accounts and uploads are deliberately out. History is per device and written only on Save. The eighteen checklists already cover the kinds of work in a working freelancer's inbox. Adding features would not make the loop tighter. Closing the chase would.

## License

MIT License. Copyright (c) 2026 Nitish Prabagaran. See [LICENSE](LICENSE).

