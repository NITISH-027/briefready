# Evaluation & Numbers

Every number published for BriefReady traces to a committed file in this repository and a reproducible command.

## Summary Table

| Metric | Value | Source File | Reproduce With |
| --- | --- | --- | --- |
| Checklists | **18** | `api/checklists/*.json` | `pytest tests/test_checklists.py` |
| Decisions | **303** | `api/checklists/*.json` | `python -c "import json,pathlib; print(sum(len(json.loads(p.read_text())['items']) for p in pathlib.Path('api/checklists').glob('*.json')))"` |
| Single-run agreement (52 briefs) | **758 / 929 (81.6%)** | `data/agreement_real.json` | `python scripts/agreement.py --base-url <url> --set data/real_set.json` |
| 3-run repeat mean (52 briefs) | **81.77%** (min **81.05%**, max **82.24%**, stdev **0.63%**) | `data/runs/spread_summary.json` | `python scripts/run_repeats.py --runs 3` |
| 3-run decision flips | **111 / 929 (11.95%)** | `data/runs/spread_summary.json` | `python scripts/run_repeats.py --runs 3` |
| Frozen split — Tuning (26 briefs, 463 rows) | **81.43%** mean (min **79.48%**, max **82.51%**, flips **63/463**) | `data/split_report.json` | `python scripts/eval_split.py` |
| Frozen split — Held-out (26 briefs, 466 rows) | **82.12%** mean (min **81.76%**, max **82.62%**, flips **48/466**) | `data/split_report.json` | `python scripts/eval_split.py` |
| Kind classification (52 briefs) | **47 / 52 (90.4%)** | `data/classify_audit.json` | `python scripts/live_audit.py` |
| Vagueness classifier (held-out test) | **73 / 82 (89.0%)** | `api/model/vagueness_model.json` | `python scripts/train_classifier.py` |
| Lighthouse (`/`) | **100 / 100 / 100 / 100** | `scripts/lighthouse.json` | Lighthouse CLI on `/` |
| Accessibility (`axe-core 4.14.1`) | **11 contexts, 410 passes, 0 violations** | `tests/e2e/a11y_report.json` | `python -m pytest tests/e2e/test_a11y.py -m e2e -q` |

## Three Repeat Runs (`temp = 0.15`)

Raw model outputs (`raw_span`, `raw_vague`, `raw_relevant`) are stored directly beside each computed status in `data/runs/run_1.json`, `data/runs/run_2.json`, and `data/runs/run_3.json`.

| Run | Agree / Total | Rate | Models Used |
| --- | ---: | ---: | --- |
| `run_1.json` | `764 / 929` | `82.24%` | `gemini-3.5-flash-lite` (30), `gemini-3.1-flash-lite` (15), `groq/openai/gpt-oss-120b` (7) |
| `run_2.json` | `753 / 929` | `81.05%` | `gemini-3.1-flash-lite` (23), `gemini-3.5-flash-lite` (20), `groq/openai/gpt-oss-120b` (9) |
| `run_3.json` | `762 / 929` | `82.02%` | `gemini-3.5-flash-lite` (24), `gemini-3.1-flash-lite` (19), `groq/openai/gpt-oss-120b` (9) |

> **Honesty note:** Because the live fallback chain switches models on 429/timeout under free-tier load, the `11.95%` flip rate reflects both temperature `0.15` variance and fallback model drift.

## Frozen 26 / 26 Split

- **Split file:** `data/split_52.json` (deterministic stratified round-robin by `project_type`, seed `20261228`).
- **Frozen rules commit:** `b047e1b` (rules in `api/status_engine.py`, `api/checklists/*.json`, and `api/gemini.py` prompts were frozen before evaluating the held-out slice).

| Slice | Briefs | Rows | Mean Rate | Min | Max | Stdev | Flips |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Tuning | `26` | `463` | `81.43%` | `79.48%` | `82.51%` | `1.69%` | `63 / 463 (13.61%)` |
| Held-out | `26` | `466` | `82.12%` | `81.76%` | `82.62%` | `0.45%` | `48 / 466 (10.30%)` |

## Accessibility Audit (`tests/e2e/a11y_report.json`)

Audited with `axe-core 4.14.1` across **11 contexts**:
- Landing page: `landing-desktop` (`44` passes, `0` violations), `landing-mobile` (`43` passes, `0` violations)
- `/app` desktop (`1440x900`): `paste` (`32`), `annotate` (`38`), `resolve` (`38`), `send` (`38`) — all `0` violations
- `/app` mobile (`390x844`): `paste` (`32`), `annotate` (`38`), `resolve` (`38`), `send` (`38`) — all `0` violations
- Print media: `print:send` (`31` passes, `0` violations)
- **Totals:** `410` passes, `11` incomplete, `0` violations.
