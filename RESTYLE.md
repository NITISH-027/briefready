# Restyle notes — v4

Visual restyle only. The status engine, the model client, the checklists and the API
contract are untouched.

## Routes

- `/` is the landing page. See `LANDING.md`.
- `/app` serves the tool: Paste → Review → Brief → Questions. `/app?example=1` replays the
  recorded bakery run, which is what the landing's "see it on a real request" link uses.
- `/api/...` unchanged. Static assets under `/assets`, bundled fonts under `/fonts`.

The split lives in `web/src/main.jsx` (path switch) and in `api/main.py` (explicit `/`
and `/app` handlers returning `dist/index.html`, ahead of the SPA static mount).

## Type

Bundled in `web/public/fonts/`, no runtime font fetch:

| file | bytes | use |
| --- | --- | --- |
| `archivo-black-latin.woff2` | 18,604 | display |
| `geist-latin-var.woff2` | 29,400 | body |
| `jetbrains-mono-latin-var.woff2` | 31,432 | ids, counters, labels |
| `instrument-serif-italic-latin.woff2` | 22,128 | "To be confirmed", the lede line |

Each `@font-face` declares a system fallback stack.

## Colour

Flat only: no gradients, blur, glass or glow. Cards are cream, 2px ink border,
hard shadow `4px 4px 0` ink.

Tokens in `web/src/styles.css`:

```
--paper #F2EDE1   --ink #14231C    --green #1E4436
--red #D4482F     --olive #B8A63F
--ink-soft #4F5F55  --olive-ink #6E6114  --red-deep #B93A24  --marker #E0C25F
```

**One deliberate departure from the palette as written.** `#D4482F` cannot carry text
at 4.5:1: cream on it is 3.77:1, ink on it 3.70:1. Every red element that prints a word
(the "Missing" status tag) uses `--red-deep #B93A24` instead, where cream text is
4.87:1. `#D4482F` survives only as a non-text shape: the left rail bar on the Brief
screen.

Status colour is meaning only and always repeats a printed word: green = confirmed,
olive = unclear, red = missing. The olive-amber marker (`--marker #E0C25F`) sits behind
the client's own words and nothing else.

### Measured contrast

`measure_contrast.py` walks the rendered DOM of all four screens and computes the ratio
for every element that carries text against its nearest opaque background. Last run:
**70 elements measured, 0 below 4.5:1.**

| pair | ratio |
| --- | --- |
| ink on paper | 13.97 |
| cream on green | 9.29 |
| ink on olive | 6.65 |
| cream on `--red-deep` | 4.87 |
| muted ink `#4F5F55` on card | 6.02 |
| olive text `#6E6114` on card | 5.52 |
| ink on marker | 9.36 |

Full log: `contrast.txt`, raw values `contrast.json`.

## Three things the mockups got wrong, not copied

1. The client's paste is rendered verbatim, character for character. Only matched spans
   are marked; no rewording, no truncation.
2. The real four steps (Paste, Review, Brief, Questions) and the real 20-item checklist
   stay. The bakery example prints **1 Confirmed, 4 Unclear, 15 Missing**, not the
   mockup's 3/6/9.
3. Real ids (`A1`…`F20` across six sections) replace the mockup's invented `A.01` style.

## Keyboard and motion

- Every review row is a focusable element (20 of them) and every button and link takes a
  visible `3px solid` ink focus ring at `2px` offset.
- One animation only, on review arrival: the numeral counts from 20 down to the settled
  count over 600 ms and the 20-segment meter fills in the same beat.
  `prefers-reduced-motion: reduce` renders the final state immediately, with no
  transition. Nothing else animates beyond hover and focus.

## Responsive

- 1440: two-column review (client's words sticky left, checklist right), stats aside
  beside the paste card.
- 1120 and below: stats stack under the headline.
- 760 and below: review collapses to one column with the client's words above the
  checklist.
- 390: verified `scrollWidth === 390`, no horizontal scroll; the mascot is hidden rather
  than allowed to overlap the textarea.

## What was checked in a browser

Chrome 141 via Playwright against a live uvicorn server, 1440×900 and 390×844:

- All four screens render with the bundled faces loaded (`document.fonts.check` true for
  all four families).
- Paste: three-line display headline, "questions" on the green block, hand-drawn arrow
  and olive "20 decisions" tag, serif italic lede on one line at 1440, quiet
  "see it on a real request" link beside the primary button, mascot peeking over the
  card's bottom edge, three-item footer strip.
- Review: strip reads "1 of 20 decisions settled by the request", tags read
  Confirmed 1 / Unclear 4 / Missing 15; numeral animates (6 mid-flight → 1 settled);
  20 meter segments; 20 rows; 5 marked spans in the client's paste.
- Brief: three rail counts, copy buttons write 3,774 characters to the clipboard
  starting "Clarify these"; editing a confirmed line demotes it to "Assumed by you" and
  the reset restores it.
- Questions: two columns, header counts 4 and 15, per-list copy buttons and the centred
  "Copy both lists".
- Reduced motion: numeral shows 1 and all 20 segments are lit on first paint.
- No failed network requests on any screen.

Screenshots: `01-paste-1440.png`, `02-review-1440.png`, `03-brief-1440.png`,
`04-brief-edited-1440.png`, `05-questions-1440.png`, `07-mobile-review-390.png`,
`09-review-reduced-motion.png` (plus empty-state and mobile variants).

## What was not checked

- **The live model path.** No API key in this environment, so the Gemini call was never
  exercised. Only the recorded example (`api/fixtures/recorded_website.json`) was run —
  which is what the "see it on a real request" link replays, by design, so the demo works
  with no key.
- Browsers other than Chrome. Firefox and Safari were not opened.
- Print stylesheet: none written, none tested.

## Tests

```
pytest -q
66 passed, 2 warnings
```

Selector-only updates where a test asserted a class name; no test behaviour was changed.
