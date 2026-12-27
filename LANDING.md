# Landing page at "/"

The page is the product site a customer reads. Nothing on it names a round, a
submission or an event except one optional credit line at the very bottom
(`.l-credit`); delete that paragraph and the page carries no trace of the
event.

Built from the five mockups (L1 to L5), with one overriding correction: L1 and L5 are the
standard. The page sits on deep green `#1E4436` throughout, and every card, table and
panel is cream `#F2EDE1` inside it. L2, L3 and L4 were generated on cream ground, so
their layouts and content are kept and their surfaces inverted: green ground, cream
surfaces, ink type on cream, cream type on green.

The tool at `/app` is untouched by this work. It keeps its own stylesheet, its own
screens and its own behaviour.

## Files

```
web/src/landing/Landing.jsx   the page, one section per mockup
web/src/landing/Momo.jsx      the mascot, five poses, interactive
web/src/landing/landing.css   scoped under .landing
web/src/main.jsx              "/" -> Landing, "/app" -> the tool
```

## Sections

1. **Hero.** Headline with "questions" on a cream block, the serif italic lede, the two
   tag pills ("18 kinds of work" olive, "every line quoted" cream outline) with hand-drawn arrows,
   "Open BriefReady", and "see it on a real request" (a link, not a button).
2. **The problem.** The client's own message in a cream card, the argument beside it, and
   a five-row table: what the request said, the decision it leaves open, and what happens
   if you guess it. The rows are written from `api/checklists/website.json` (A3, A4, C8,
   D11, B5); the quotes carry the olive marker the tool uses for the client's words, and
   the row with no quote says so instead of inventing one.
3. **Three rules.** Evidence or nothing, Unclear is not Missing, Editing demotes, each on
   a cream card with its numeral and its olive tag.
4. **Who it is for.** Three cream cards: freelance designers and developers, studios of two
   or three, agencies. Situations, not customers: the page claims no users.
5. **What you get.** One cream panel, four rows: every decision marked, one question per
   open decision, the kind of work read, and a brief that leaves the app (print, mail draft,
   share link). Every row is behaviour the tool already has.
6. **Four screens.** Paste, Review, Brief, Questions as four cream frames with mono
   captions, then "Open the tool" to `/app`.
7. **Limits, closing and footer.** The four "what it does not do" lines, then a closing
   band with the hero's two calls to action, then the three-item footer (no sign-up;
   18 kinds of work, 303 decisions; built by Nitish Prabagaran) and the optional credit line.

The header carries two section links, "How it works" (`#how`) and "What you get" (`#what`).
Both are hidden below 900px, where the top bar keeps only the wordmark and "Open the tool".

## Momo

Five instances, one per section, in the pose each mockup shows: peeking over the hero's
bottom edge, pointing at the table, holding a ticked box beside the rules, peeking over
the top of the four frames, waving at the limits.

It is one drawing at five scales, not five drawings:

- The outline is one weight **relative to the body**, not one number in user units. The
  standing body is 175 units tall and carries a 6.5 stroke; the peeking body is 84 units
  tall, so it carries 3.12. Measured on the rendered page, every pose shows about 3.7% of
  its body height in ink. The dash rhythm follows the same ratio (13/12 standing, 6.2/5.8
  peeking).
- Arms are cream limbs with that same outline, 30 units of ink band with a 17-unit cream
  core, ending in a rounded mitten. The cream core is laid over the mitten, so there is no
  wrist line across the hand: the limb flows into it.
- The ticked box in the rules section is drawn first, so the arm passes in front of it, and
  the mitten sits on the box's bottom edge, touching it. Nothing floats above a thin line.

Each one is interactive, not painted:

- `cursor: pointer`, and hover lifts it 10px and tilts it -3 degrees.
- The eyes follow the cursor: the pair translates up to 4 units inside the face.
- A click (or Enter, or Space) blinks: the eyes become two closed lines for 140ms.
- `prefers-reduced-motion: reduce` holds it still: no lift, no eye tracking, no blink.
  The mascot is still focusable and still labelled; only the movement stops.

The ring and hand-cursor in the mockups were clickability signals only, so they are not
drawn. The real hover state replaces them.

## Colour and contrast

Tokens are the tool's, plus `--cream` and `--cream-soft` for the green ground. Flat only:
no gradients, blur, glass or glow. Cards keep the 2px ink border and the 4px/4px ink
shadow.

Measured on the rendered page: **0 text elements below their WCAG AA ratio** (checked on
every element with a text node, 1440 and 390). Lowest pair 5.80 (mono labels in the table
header on cream); the new mono lines, nav links and credit line sit at 6.44 or above. Cream on green is 9.29, ink on cream 13.97,
ink on the olive tags 6.65, ink on the marker 9.36.

## Keyboard

Fifteen focus stops at 1440 in order: wordmark, "How it works", "What you get", "Open the
tool" in the header, "Open BriefReady", "see it on a real request", the five mascots (hero,
table, rules, screens, limits), "Open the tool" in the frames section, "Open BriefReady" and
"see it on a real request" in the closing band, then the footer pill. At 390 the two section
links are hidden, so there are thirteen. Every one takes a 3px cream focus ring at 3px
offset. The mascots respond to Enter and Space as well as click.

## Responsive

- 1440: the layouts above.
- 1180 and below: the problem section stacks, the four frames go to two columns.
- 760 and below: one column, the table becomes stacked rows with mono labels, the frames
  stack, the footer items stack.
- 390: verified `scrollWidth === 390`, no horizontal scroll. The two hero arrows drop below
  560px rather than overlap, the heading break in "Who it is for" is dropped so the line
  wraps on its own, and the mascot shrinks so its whole head stays on screen.

## What was checked in a browser

Chrome via Playwright against a live uvicorn server, 1440x900 and 390x844:

- All five sections render with the four bundled faces loaded.
- Hover: transform is `matrix(0.99863, -0.052336, ...)` with a -10px Y, i.e. the lift and
  tilt are live.
- Eyes: `translate(-4.00 -3.00)` with the cursor at the top-left of the page,
  `translate(4.00 3.00)` at the bottom-right.
- Click, Enter and Space all close the eyes (0 eye ellipses) and reopen them after 140ms.
- Reduced motion: hover transform `none`, no eye transform, no blink.
- No animations running at rest.
- No failed network requests on either width.
- `/app` still serves the tool with its own title and its own headline.

## What was not checked

- The live model path (no API key here). "see it on a real request" uses the tool's
  existing `?example=1` deep link, which replays the recorded run, so it works with no key.
- Browsers other than Chrome.

## Scroll motion

Five effects, all in `Landing.jsx` (one `useLayoutEffect`) and the tail of `landing.css`:
a progress line under the header, the client message pinning while its four open decisions
scroll past, the four screens travelling sideways, section headings revealing once, and the
hero drifting as it leaves.

Nothing is added to `package.json`. Every rule that hides or moves something is gated on
`.l-motion`, which is only added when the script runs and the visitor has not asked for
reduced motion, so the page without it is the complete static version. Under 900px the pin
and the sideways track are dropped and the four screens become a snap row. The tool at
`/app` is untouched by any of it.
