# Landing page at "/"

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
   tag pills ("20 decisions" olive, "0 accounts" cream outline) with hand-drawn arrows,
   "Open BriefReady", and "see it on a real request" (a link, not a button).
2. **The problem.** The client's own message in a cream card, the argument beside it, and
   a five-row table: what the request said, the decision it leaves open, and what happens
   if you guess it. The rows are written from `api/checklists/website.json` (A3, A4, C8,
   D11, B5); the quotes carry the olive marker the tool uses for the client's words, and
   the row with no quote says so instead of inventing one.
3. **Three rules.** Evidence or nothing, Unclear is not Missing, Editing demotes, each on
   a cream card with its numeral and its olive tag.
4. **Four screens.** Paste, Review, Brief, Questions as four cream frames with mono
   captions, then "Open the tool" to `/app`.
5. **Limits and footer.** The four "what this tool does not claim" lines, then the
   four-item footer with no repository link.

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

Measured on the rendered page: **70 text elements, 0 below 4.5:1**, lowest pair 5.80
(mono labels in the table header on cream). Cream on green is 9.29, ink on cream 13.97,
ink on the olive tags 6.65, ink on the marker 9.36.

## Keyboard

Nine focus stops in order: wordmark, "Open the tool", "Open BriefReady", "see it on a real
request", the five mascots, "Open the tool" in the frames section, then the footer pill.
Every one takes a 3px cream focus ring at 3px offset. The mascots respond to Enter and
Space as well as click.

## Responsive

- 1440: the layouts above.
- 1180 and below: the problem section stacks, the four frames go to two columns.
- 760 and below: one column, the table becomes stacked rows with mono labels, the frames
  stack, the footer items stack.
- 390: verified `scrollWidth === 390`, no horizontal scroll. The round pill and the two
  hero arrows drop below 560px rather than overlap, and the mascot shrinks so its whole
  head stays on screen.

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
