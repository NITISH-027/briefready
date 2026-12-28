# BriefReady

Pre-project clarity checker that inspects a raw client message against a fixed checklist before you quote or build.

**Live app:** [briefready-fbpi.onrender.com](https://briefready-fbpi.onrender.com/)

![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-1e4436)
![FastAPI](https://img.shields.io/badge/API-FastAPI-1e4436)
![React](https://img.shields.io/badge/UI-React%20%2B%20Vite-14231c)
![Tests](https://img.shields.io/badge/tests-200%20fast%20%7C%2013%20e2e-1e4436)
![Lighthouse](https://img.shields.io/badge/lighthouse-100%20%7C%20100%20%7C%20100%20%7C%20100-1e4436)
![License: MIT](https://img.shields.io/badge/license-MIT-b8a63f)

BriefReady takes an unedited client email, Slack message, or screenshot and checks it against one of 18 project checklists. The language model returns only verbatim text spans and flags; deterministic Python code in [`api/status_engine.py`](api/status_engine.py) assigns **Confirmed**, **Unclear**, or **Missing** and rejects invented or oversized quotes. You leave with the client's exact words beside every answered decision, one follow-up question for every open decision, and a brief you can copy, print, share by URL fragment, or send via `mailto:`.

## The complete feature list

### Intake (`01 PASTE`)
- **Raw message paste:** Accepts up to 8,000 characters of unedited text; refuses empty, whitespace-only, and oversized pastes with plain error messages.
- **Screenshot and clipboard paste with vision extraction:** Accepts `PNG`, `JPEG`, and `WebP` images (up to 4 MB) via file upload, clipboard paste, or drag-and-drop, transcribes them verbatim via `POST /api/extract-image`, and populates the same text box. If an image is unreadable, it shows a plain message and focuses the text box for manual entry.
- **Automatic kind detection:** Calls `POST /api/classify` to select among 18 project checklists with a manual one-click override control.
- **Built-in samples and recorded mode:** Includes sample briefs and an offline `BRIEFREADY_RECORDED=1` mode for testing without an API key.
- **Verdict cache:** Caches `/api/check` results in [`api/cache.py`](api/cache.py) keyed by project type, checklist hash, model, temperature, and normalised text (`X-Cache: HIT` / `MISS`; bypassable with `no_cache: true`).

### Annotate (`02 ANNOTATE`)
- **Deterministic status marking:** Marks every decision across the selected checklist (`303` total decisions across `18` files in [`api/checklists/`](api/checklists/)) as **Confirmed**, **Unclear**, or **Missing**.
- **Verbatim span highlighting:** Highlights the exact substring returned by the model in the client's message and rejects fabricated spans or spans over 400 characters.
- **Offline vagueness check:** Runs [`api/vagueness.py`](api/vagueness.py) with [`api/model/vagueness_model.json`](api/model/vagueness_model.json) to flag vague wording independently of the model.
- **Live decision tally:** Shows the current Confirmed, Unclear, and Missing counts and lets you inspect every row alongside its source wording.

### Resolve (`03 RESOLVE`)
- **Open-item cards:** Presents each Unclear or Missing decision with its checklist question and the client's quote (if any).
- **Default or custom answer:** Lets you accept the checklist default (`Use default`) or enter your own text (`Write my own`).
- **Assumed attribution:** Stamps filled-in answers as **Assumed** with the name entered in `writing as`.

### Send (`04 SEND`)
- **Scope guard with one-click override:** Blocks `Copy`, `Copy link`, and `Print or save as PDF` while any decision remains `Unclear` or `Missing` (keeping the question `mailto:` links active). A visible `Override & quote anyway` button unblocks quoting in one click.
- **Client reply merge:** Pastes the client's reply into **Merge the reply** (`POST /api/merge`), running it through the same checklist and merging statuses upward only (`Missing < Unclear < Confirmed`) while preserving each moved row's previous state in `history`.
- **Account-free export and share:** Copies the plain brief, prints via a dedicated print stylesheet, generates `mailto:` links, shares via URL fragment, and saves briefs locally in the browser.

## The three improvements named at Round 2, delivered

### 1. Run the agreement set and publish what it says

The single-run audit, its runner, three repeat live runs, and the stratified 26/26 held-out split are all committed in the repository:

- **Runner scripts:** [`scripts/agreement.py`](scripts/agreement.py) (single audit), [`scripts/run_repeats.py`](scripts/run_repeats.py) (three repeat live runs), and [`scripts/eval_split.py`](scripts/eval_split.py) (26/26 tuning vs held-out split).
- **Single-run historical baseline:** `758 / 929` (`81.6%`) across 52 briefs in [`data/agreement_real.json`](data/agreement_real.json) (recorded 2026-12-27).
- **Three repeat live runs (`temp = 0.15`):** Raw model outputs and computed statuses are saved in [`data/runs/run_1.json`](data/runs/run_1.json), [`data/runs/run_2.json`](data/runs/run_2.json), and [`data/runs/run_3.json`](data/runs/run_3.json). Summary from [`data/runs/spread_summary.json`](data/runs/spread_summary.json):

| Run | Agree | Rate | Models used |
| --- | --- | --- | --- |
| `run_1.json` | `764 / 929` | `82.24%` | `gemini-3.5-flash-lite` (30), `gemini-3.1-flash-lite` (15), `groq/openai/gpt-oss-120b` (7) |
| `run_2.json` | `753 / 929` | `81.05%` | `gemini-3.1-flash-lite` (23), `gemini-3.5-flash-lite` (20), `groq/openai/gpt-oss-120b` (9) |
| `run_3.json` | `762 / 929` | `82.02%` | `gemini-3.5-flash-lite` (24), `gemini-3.1-flash-lite` (19), `groq/openai/gpt-oss-120b` (9) |
| **Spread** | Mean **`81.77%`** | Min `81.05%`, max `82.24%`, stdev `0.63%` | **`111 / 929`** rows flipped between runs (`11.95%`) |

- **Frozen 26/26 held-out split (`rules_commit`: `b047e1b`, seed `20261228`):** Defined in [`data/split_52.json`](data/split_52.json) and reported in [`data/split_report.json`](data/split_report.json):

| Slice | Briefs / rows | Mean | Min | Max | Stdev | Flips |
| --- | --- | --- | --- | --- | --- | --- |
| `tuning_26` | `26` / `463` | `81.43%` | `79.48%` | `82.51%` | `1.69%` | `63 / 463` (`13.61%`) |
| `held_out_26` | `26` / `466` | `82.12%` | `81.76%` | `82.62%` | `0.45%` | `48 / 466` (`10.30%`) |

- **Kind classification audit:** `47 / 52` (`90.4%`, `92.2%` when answered; first run before mapping fixes and prompt rules was `40 / 52`, `76.9%`) in [`data/classify_audit.json`](data/classify_audit.json).

### 2. Fifty real client requests, collected with consent

[`data/real_set.json`](data/real_set.json) contains **52 real client briefs** spanning all **18 checklists** (`929` labelled rows total), hand-labelled against their own checklist before any pipeline run.

- **Consent and de-identification (verbatim from `data/real_set.json`):** The 52 briefs were shared by a practising freelancer with his written permission from the inbox of requests he received from clients. Client names, companies, emails, phone numbers, links, and quoted prices were removed before the set was built; the brief text is unchanged, typos included. **The freelancer consented to their use; the clients did not, and their identities were removed.** It is not a random sample, and all 52 briefs provided were used rather than trimming to 50.

### 3. Close the loop: paste the client's answer back

When a client answers the generated questions, [`api/merge.py`](api/merge.py) (`POST /api/merge`) runs the reply through the same checklist and merges it into the existing run without calling a model. Statuses move upward only (`Missing < Unclear < Confirmed`), every changed row keeps its prior `{status, span, source}` entry in `row["history"]`, and confirmed replies are checked against the checklist default via `answered_differently()` without altering status.

![04 Send screen showing reply merge box, settled decisions, and remaining open questions](docs/screenshots/04-send.png)
*04 SEND: Reply merge box, settled decisions, and the remaining open questions list.*

## Architecture and implementation

```mermaid
flowchart LR
  P["01 PASTE\nText or screenshot"] --> C["POST /api/classify\n18 checklists"]
  C --> G["api/gemini.py\nVerbatim spans (temp 0.15)"]
  G --> E["api/status_engine.py\n303 decisions + vagueness"]
  E --> R["03 RESOLVE / 04 SEND\nScope guard & export"]
  R -. "POST /api/merge\nMissing < Unclear < Confirmed" .-> E
```

1. **Paste / OCR:** Text arrives directly at `POST /api/check`; screenshots go through `POST /api/extract-image` (`PNG`/`JPEG`/`WebP`, max 4 MB) before entering the same text box.
2. **Classify:** `POST /api/classify` selects one of the 18 checklists in [`api/checklists/`](api/checklists/) (`303` decisions total).
3. **Model contract:** [`api/gemini.py`](api/gemini.py) sends one batched call containing the checklist and the client message at `MODEL_TEMPERATURE = 0.15` (override with `GEMINI_TEMPERATURE`), asking strictly for `{id, span, vague, relevant}` — never a status.
4. **Provider fallback:** Starts with `gemini-3.5-flash-lite`, then falls back across `("gemini-3.1-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash")`, and then Groq `("openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b")` if a model fails or exceeds `REQUEST_TIMEOUT = 6.0` s (`TOTAL_DEADLINE = 50.0` s).
5. **Deterministic status engine:** [`api/status_engine.py`](api/status_engine.py) verifies each span is verbatim in the source message (up to 400 characters) and combines it with the offline logistic regression classifier in [`api/vagueness.py`](api/vagueness.py) (`73 / 82` = `89.02%` test accuracy in [`api/model/vagueness_model.json`](api/model/vagueness_model.json)) to output `Confirmed`, `Unclear`, or `Missing`.
6. **Cache key:** [`api/cache.py`](api/cache.py) stores up to `512` LRU entries in memory (or on disk when `BRIEFREADY_CACHE_DIR` is set), keyed by `sha256(project_type, checklist_hash[:16], model, temperature:.4f, normalised_text)`.
7. **Merge ranking:** [`api/merge.py`](api/merge.py) ranks statuses `Missing (0) < Unclear (1) < Confirmed (2)` and appends overwritten states to `row["history"]`.

### File map

| Path | Responsibility |
| --- | --- |
| [`api/main.py`](api/main.py) | FastAPI routes, validation, rate limiting, cache lookup, recorded mode |
| [`api/gemini.py`](api/gemini.py) | Model contract, Gemini + Groq fallback chain, vision OCR |
| [`api/status_engine.py`](api/status_engine.py) | Verbatim span verification and deterministic status assignment |
| [`api/vagueness.py`](api/vagueness.py) | Offline vagueness classifier loader and scorer |
| [`api/merge.py`](api/merge.py) | Upward-only reply merge and row history |
| [`api/cache.py`](api/cache.py) | Bounded LRU verdict cache for `/api/check` |
| [`api/checklists/`](api/checklists/) | 18 checklist JSON files (`303` decisions) |
| [`web/src/screens/Sheet.jsx`](web/src/screens/Sheet.jsx) | Four-station app UI, screenshot paste, scope guard, reply merge |
| [`data/`](data/) | Real set, agreement audit, classify audit, 3 repeat runs, frozen split |
| [`scripts/`](scripts/) | Agreement, repeat-run, split, lint, training, and Lighthouse runners |
| [`docs/`](docs/) | Documentation index, eval summary, ADRs, HTTP reference, roadmap |

## Testing

### What is covered

| Check | Result | Source / test files |
| --- | --- | --- |
| Fast unit & API tests (`pytest -q`) | `200 passed` | [`tests/test_api.py`](tests/test_api.py), [`test_agreement.py`](tests/test_agreement.py), [`test_cache.py`](tests/test_cache.py), [`test_checklists.py`](tests/test_checklists.py), [`test_classifier.py`](tests/test_classifier.py), [`test_demo.py`](tests/test_demo.py), [`test_extract_image.py`](tests/test_extract_image.py), [`test_marking.py`](tests/test_marking.py), [`test_merge.py`](tests/test_merge.py), [`test_recorded.py`](tests/test_recorded.py), [`test_robustness.py`](tests/test_robustness.py), [`test_span_properties.py`](tests/test_span_properties.py), [`test_split.py`](tests/test_split.py), [`test_status_engine.py`](tests/test_status_engine.py) |
| Playwright E2E tests (`pytest tests/e2e -m e2e -q`) | `13 passed` | [`tests/e2e/test_a11y.py`](tests/e2e/test_a11y.py), [`test_journey.py`](tests/e2e/test_journey.py), [`test_mobile.py`](tests/e2e/test_mobile.py), [`test_reliability.py`](tests/e2e/test_reliability.py), [`test_scope_guard.py`](tests/e2e/test_scope_guard.py), [`test_screenshot_paste.py`](tests/e2e/test_screenshot_paste.py), [`test_share_and_print.py`](tests/e2e/test_share_and_print.py) |
| Accessibility (`axe-core 4.14.1`) | `11` contexts, `410` passes, `11` incomplete, `0` violations | [`tests/e2e/a11y_report.json`](tests/e2e/a11y_report.json) |
| Landing page Lighthouse | Performance `100`, Accessibility `100`, Best Practices `100`, SEO `100` | [`scripts/lighthouse.json`](scripts/lighthouse.json) |
| Bad input, empty state, double submit, refresh, rate limit, missing key | Refuses empty / whitespace / `> 8,000` chars / malformed JSON / unknown project type; renders `<script>` as plain text; double-click sends 1 request; refresh keeps draft; 429 & missing-key messages checked | [`tests/test_robustness.py`](tests/test_robustness.py), [`tests/e2e/test_reliability.py`](tests/e2e/test_reliability.py) |

### What is not tested

- Live Gemini and Groq API calls are mocked or run in `BRIEFREADY_RECORDED=1` mode during automated CI; live model drift is measured only by running [`scripts/run_repeats.py`](scripts/run_repeats.py) manually.
- The 52-brief agreement set is from one freelancer's inbox rather than a multi-industry random sample.
- Automated Playwright tests run in Chromium only; Safari and Firefox rendering are not covered in CI.
- Client-side screenshot compression for files over 4 MB is not yet implemented.
- No multi-user accounts, server-side database, or load/stress tests beyond rate-limit checks exist.

## Roadmap

Only unbuilt work is listed below; shipped milestones are recorded in [`docs/ROADMAP.md`](docs/ROADMAP.md).

- **2027-01-10:** Add client-side image compression before `POST /api/extract-image` for mobile screenshots over 4 MB.
- **2027-01-24:** Review per-item flip rates from [`data/runs/spread_summary.json`](data/runs/spread_summary.json) and tighten ambiguous rules on the 26-brief tuning slice only, then re-evaluate once on the frozen held-out slice.
- **2027-02-07:** Add optional PDF export header customization (`writing as` attribution and timestamp) via the print stylesheet.
- **2027-02-21:** Expand [`scripts/checklist_lint.py`](scripts/checklist_lint.py) to verify example spans against every checklist rule.

## Run it from the repository

Requires Python 3.10+ and Node 18+.

```bash
git clone https://github.com/NITISH-027/briefready.git
cd briefready
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
npm --prefix web install
npm --prefix web run build
```

**API keys:** Copy `.env.example` to `.env` in the repository root and set `GEMINI_API_KEY` (optional fallback: `GROQ_API_KEY`). No API key is needed to run in recorded mode:

```powershell
# PowerShell (no API key required)
$env:BRIEFREADY_RECORDED = "1"
python -m uvicorn api.main:app --port 8000
```

```bash
# macOS / Linux (no API key required)
BRIEFREADY_RECORDED=1 python -m uvicorn api.main:app --port 8000
```

Open `http://127.0.0.1:8000` for the landing page or `http://127.0.0.1:8000/app` for the tool.

Run the fast test suite:

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

## Screenshots

| | |
| --- | --- |
| ![01 Paste screen](docs/screenshots/01-paste.png)<br>**01 PASTE:** Raw message input, detected kind of work, and screenshot upload control. | ![02 Annotate screen](docs/screenshots/02-annotate.png)<br>**02 ANNOTATE:** Verbatim highlighted spans, open decisions, and live Confirmed / Unclear / Missing tally. |
| ![03 Resolve screen](docs/screenshots/03-resolve.png)<br>**03 RESOLVE:** Open item card with `Use default` and `Write my own` alongside the client's words. | ![04 Send screen](docs/screenshots/04-send.png)<br>**04 SEND:** Reply merge box, settled decisions, and the remaining open questions list. |

---

See [`docs/README.md`](docs/README.md) for the documentation index, [`docs/eval.md`](docs/eval.md) for every metric and reproduction command, [`docs/reference.md`](docs/reference.md) for the HTTP API reference, [`CLASSIFIER.md`](CLASSIFIER.md) for classifier details, and [`LICENSE`](LICENSE) for the MIT License.
