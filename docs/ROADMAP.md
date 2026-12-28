# Roadmap

## Shipped
- **2026-12-20 — Round 1:** Single-page paste-to-brief prototype with Gemini extraction and initial website checklist.
- **2026-12-25 — Round 2:** Four-station workflow (`01 PASTE` → `02 ANNOTATE` → `03 RESOLVE` → `04 SEND`), deterministic `api/status_engine.py`, offline vagueness classifier (`api/model/vagueness_model.json`), and recorded mode (`BRIEFREADY_RECORDED=1`).
- **2026-12-27 — Round 3:**
  - Expanded to **18 checklists, 303 decisions** (`api/checklists/*.json`).
  - Published 52-brief agreement audit (`data/agreement_real.json`, `758/929`, `81.6%`) and kind-detection audit (`data/classify_audit.json`, `47/52`, `90.4%`).
  - Closed reply loop (`POST /api/merge`, upward-only `Missing < Unclear < Confirmed`).
  - Added account-free export (print stylesheet, multi-part `mailto:`, URL-fragment share link, per-device history on Save).
  - Added Playwright E2E + axe suite, CI workflow, MIT license, and Lighthouse `100/100/100/100` on `/`.
- **2026-12-28 — Round 3.1 (Rigour & Polish):**
  - Verdict cache (`api/cache.py`) keyed by brief hash + checklist hash + model + temperature.
  - Three repeat live runs across all 52 briefs with raw model outputs and spread (`data/runs/`).
  - Stratified frozen 26/26 tuning vs held-out split (`data/split_52.json`, `data/split_report.json`).
  - Structured documentation index (`docs/README.md`, `docs/eval.md`, `docs/decisions.md`, `docs/ROADMAP.md`) and synced `CLASSIFIER.md`.
  - Scope Guard on `04 SEND` with visible `"Override & quote anyway"` control.
  - Screenshot paste (`POST /api/extract-image`) feeding the same `#client-message` pipeline with typed fallback.
  - Full 11-context axe-core pass (landing desktop/mobile, `/app` desktop/mobile, print media) with populated committed report (`tests/e2e/a11y_report.json`).

## Planned
- **2027-01-10:** Add client-side image compression before `POST /api/extract-image` for large mobile screenshots (> 4 MB).
- **2027-01-24:** Review per-item flip rates from `data/runs/spread_summary.json` and tighten ambiguous `settles`/`attribute` rules on the 26-brief **tuning** slice only, then re-evaluate once against the frozen 26-brief held-out slice.
- **2027-02-07:** Add optional PDF export header customization (`writing as` attribution + timestamp) via the print stylesheet.
- **2027-02-21:** Expand checklist lint coverage (`scripts/checklist_lint.py`) to verify example spans against every new checklist rule.
