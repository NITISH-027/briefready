# BriefReady

Paste a client request. Get back every decision the project needs, marked **Confirmed**, **Unclear** or **Missing**, with the client's own words beside each line and one question for every decision they never raised.

Built for CodeWarriors India 2026, Round 2, from the Round 1 plan (`BriefReady_CodeWarriorsIndia2026_Round1_v4.pdf`).

- **Live demo:** add your Render URL here after the first deploy.
- **Run it:** two commands locally, or one Render web service. Both below.

## The three rules the product follows

1. **Evidence or nothing.** A line is Confirmed only when a span of the client's own text is attached to it and that span appears verbatim in what they pasted. No quote, no claim.
2. **Unclear is not Missing.** A vague word gets a definition question. An absent decision gets a default and a question.
3. **Editing demotes.** Change a Confirmed line and it becomes your assumption, with your name on it.

## The four screens

| Screen | What is on it |
| --- | --- |
| 1. Paste | One text box, four project-type chips, one button. The text is never summarised or rewritten. |
| 2. Review | Two panes. Left, the client's message with matched spans highlighted. Right, the checklist grouped into its six sections, each row showing status, span, and for unsettled rows a default and one question. |
| 3. Brief | The clean document. Confirmed lines only, everything else prints `To be confirmed`. Editing a Confirmed line demotes it to an assumption attributed to you. A deliverables list is built from the confirmed and assumed lines. |
| 4. Questions | Two lists: **Clarify these** (Unclear rows) and **Decide these** (Missing rows), each row carrying its default and question, one copy button per list plus a copy-both. |

Counts, never a percentage: the review prints how many of the checklist the request settled (the plan's own example settles 1 of 20).

## Run it locally

Python 3.10+ and Node 18+.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then put your key in GEMINI_API_KEY
npm --prefix web install
npm --prefix web run build         # FastAPI serves web/dist, so this is the deploy build too
uvicorn api.main:app --reload --port 8000
```

Open <http://127.0.0.1:8000>.

For front-end work with hot reload, run the API and Vite side by side:

```bash
uvicorn api.main:app --reload --port 8000
npm --prefix web run dev           # http://127.0.0.1:5173, /api proxied to 8000
```

Tests:

```bash
python -m pytest -q
```

## Deploy on Render as one web service

The API serves the built front end, so a single service runs the whole app.

1. Push this folder to a public GitHub repository.
2. Render → New → Web Service → connect the repository.
3. Runtime: **Python**. Plan: **Free**.
4. Build command:

   ```
   pip install -r requirements.txt
   ```

5. Start command:

   ```
   uvicorn api.main:app --host 0.0.0.0 --port $PORT
   ```

6. Environment variable: `GEMINI_API_KEY` = your key from <https://aistudio.google.com/apikey>. Optional: `GEMINI_MODEL` (default `gemini-3.8-flash`), and `BRIEFREADY_TOKEN` if you want `/api/check` to require an `Authorization: Bearer` token (the agreement script sends it as `--api-key`).
7. Create the service. First build takes two to three minutes; the free plan sleeps after idle, so the first load of the day takes about a minute.

`render.yaml` in the repository root does the same thing as a Blueprint if you prefer that route.

Vercel variant (optional, and not needed): the front end is a static bundle in `web/dist`, so a Vercel static build with `npm --prefix web run build` works, but `/api` would then need a separate host and a rewrite. One Render service is simpler and is what is verified here.

## How the status engine works

The model returns two things per checklist item: a **span** and a **vague** flag. It never returns a status. Code decides, in `api/status_engine.py`, and it asks two questions in this order.

**1. Does the wording leave the answer open?** That is a question about the shape of the sentence, so it is answered by named rules, not by a bag of words:

| rule | what it catches | example |
| --- | --- | --- |
| alternative | two answers offered for one slot | `3 or 4 pages` |
| approximate | a quantity or date given approximately | `around 50,000` |
| open count | a count with nothing enumerated behind it | `a few pages` |
| soft value | a condition attached to a stated value | `within 3 weeks if possible` |
| quality only | a judgement with no object named | `modern`, `load fast` |

A span that names something - a number, a list, a proper noun, an object, an action the client asked for - is not vague, whatever a politeness word in the same sentence suggests. `it would be great if you can add a blog section` is a request for a blog section, so it is Confirmed. `within 3 weeks if possible` stays Unclear, because the condition is attached to the value.

**2. Do the client's words settle *this* decision?** That is a question about the decision, so it is answered by the decision's own `settles` block in the checklist file. A span can be perfectly specific and still not answer the question it was found for: `get a website built for my business` is concrete, and it still does not say what the business sells. Such a row is Unclear, not Confirmed. An item with no `settles` block keeps the old behaviour, so the three checklists that have not been given one still work unchanged.

```python
def decide(source_text, span, vague_flag, item):
    offsets = find_span(source_text, span)
    if offsets is None:
        return "Missing"      # no quote in hand, no claim made
    matched = source_text[offsets[0]:offsets[1]]
    if vague_flag or is_vague(matched, sentence):
        return "Unclear"      # their own word, not defined yet
    if not settles(matched, sentence, item.get("settles")):
        return "Unclear"      # specific words, wrong decision
    return "Confirmed"        # their words, and they answer the question
```

- **Span check.** Exact match first, then case-insensitive, then whitespace-tolerant: the source and the span are normalised (case folded, whitespace runs collapsed) with an index map back to the original, so a quote that crosses a line break still matches and the highlight still points at the client's own characters. A span that is not found is discarded and the row falls to Missing. A span longer than 400 characters is not a quote, it is the whole message, so it is discarded too.
- **The classifier and the lexicon** in `api/vagueness.py` are still here, but they now answer only for a span with no substance at all - a span made entirely of generic words. Neither of them can knock down a sentence that states what the client wants, and neither can raise one. Each row reports which rule decided it.
- **All Missing guard.** If every row comes back Missing the run is marked suspect: the review says the run looks wrong and offers a retry instead of presenting a full page of Missing as an answer.

Every discarded span is returned to the interface and shown as a note, which is where the failure list below comes from.

## The trained vagueness classifier

The second signal is a small linear classifier, not a word list. It is trained
on 410 short phrases written by hand for this project, exported as JSON, and
scored in plain Python: no scikit-learn, no new runtime dependency, no model
download.

- **What it is:** logistic regression over character 2-grams and 5-grams plus
  word unigrams and bigrams, 855 features, about 21 KB of JSON.
- **Held-out score:** 73 of 82 held-out phrases, **89.0% accuracy** (vague recall
  97.5%, 19% of specific phrases wrongly called vague), on a stratified 60/20/20
  split with seed `20261222`.
- **Where it sits:** behind the named rules, beside the lexicon. `vague_signal()`
  asks the classifier only for a span the rules could not read - one that names
  nothing - and falls back to the lexicon when the weights file is missing or the
  span is one the model has no evidence about. It is one opinion among several,
  never the first word: a classifier that calls a named thing vague can no longer
  knock it down. The three statuses work with the file deleted, and a test proves
  it.
- **Retrain:** `python scripts/train_classifier.py`, standard library only,
  deterministic.

[`CLASSIFIER.md`](CLASSIFIER.md) has the data, the split, every measured number,
the abstention rules and the limits.

## The agreement set, and the agreement run

`data/agreement_set.json` is 25 messy synthetic client requests, labelled by
hand against the 20 website decisions: 500 labels, 188 Confirmed, 59 Unclear,
253 Missing. They are written in the shape a freelancer receives: two are mixed
Hindi or Tamil and English, several paste three messages together, most leave
whole sections out, one contradicts its own budget, and one mentions almost
everything.

What it is: a fixed, published set of inputs with an independent human reading,
so a disagreement can be looked at instead of argued about.
What it is not: real client messages, a random sample, or a measure of accuracy
in the world. It was written by the same person who wrote the classifier's
training phrases, so it is a test of this system against this set.

The run itself:

```bash
python scripts/agreement.py --base-url https://your-service.onrender.com
```

It prints, per decision and overall, the agreement rate between the hand labels
and the system's statuses, plus every case where they disagree. `--api-key`
sends an `Authorization: Bearer` token, for an instance that sets
`BRIEFREADY_TOKEN`; it is not the Gemini key, which stays on the server.

> **The published agreement run has not been produced yet.** This build had no
> Gemini key in its environment, so the script could not be run against a live
> model. The set and the script ship; the numbers are produced by running the
> command above against the deployed instance and pasting the output here. No
> agreement rate is printed anywhere in this repository until that is done.

## Where the checklist lives

`api/checklists/*.json`, one file per project type. Each file is a list of sections and a list of items, and each item has an `id`, a `section`, a `decision`, a `default`, a `question` and an optional `deliverable`:

```json
{
  "id": "A3",
  "section": "A",
  "decision": "Which pages exist",
  "default": "Four pages: Home, About, What we offer, Contact.",
  "question": "Is it three or four pages, and which pages are they?",
  "deliverable": "Page list"
}
```

- **Add a decision:** add a row. No code changes.
- **Add a project type:** add a file. `api/main.py` loads every `*.json` in that folder, so the new type appears as a chip and works end to end. Nothing in the code names a project type.
- **Shipped files:** `website.json` (20 decisions, 6 sections, the plan's Table 1), `web_app.json` (20), `mobile_app.json` (18), `automation.json` (16). The three non-website files exist to prove the data-file claim; only the website list is written against the plan's evidence.
- Validation runs at load: required fields, unique ids, and section references are checked, and a malformed file raises instead of rendering a broken checklist.

## The model call

One batched call for the whole checklist (`api/gemini.py`): the prompt carries the item ids and decisions plus the pasted text, and asks for `{id, span, vague}` per item with strict rules against paraphrasing, inventing, or returning a status. The response is constrained with a JSON schema and `responseMimeType: application/json`.

- Retries with backoff (1.5s, 4s, 9s plus jitter) on 429, 500, 502, 503, 504.
- If the configured model is not available (404), it falls back to `gemini-3-flash`, then `gemini-2.5-flash`, then `gemini-3.6-flash`.
- If the model rejects the response schema (400), it retries once without the schema, still asking for JSON.
- No key, or a call that fails after retries, returns a message the interface prints. Nothing crashes and nothing pretends to be a result.

## Failure cases and what the product does

| Failure | What happens |
| --- | --- |
| The model returns a quote that is not in the text | The span is discarded, the line falls to Missing, and the review says how many quotes were discarded. |
| Every line comes back Missing | The review says the run looks wrong and offers a retry. It is not shown as an answer. |
| A very long paste | The cap is 8,000 characters, shown under the box and enforced by the API (HTTP 413). The button disables before that. |
| Mixed language or a six-message thread | Nothing to catch: matching is a substring check on the client's own string, so a Tanglish span matches exactly like an English one. |
| The project type is guessed wrong | The chip shows which type is loaded; one click switches the checklist, no text is lost. |
| Rate limit | 10 checks per client per 10 minutes, in memory, with a `retry-after` header and a plain message. |
| Missing API key | HTTP 503 with "Add GEMINI_API_KEY to the environment and restart", printed in the interface. |

## Tests

```bash
python -m pytest -q
```

66 tests, no network and no API key needed (the model call is faked in the API
tests):

- the three statuses, and that a status only ever comes from the engine;
- a span that is not in the text is rejected, and the case is recorded as discarded;
- spans over the length cap, empty spans, whitespace-only spans;
- case tolerance and whitespace tolerance across a line break, with offsets pointing into the original text;
- the lexicon catching vague wording even when the model says it is specific, and specific wording staying Confirmed;
- counts reproducing the plan's Table 1 exactly (1 Confirmed, 4 Unclear, 15 Missing of 20);
- the all-Missing run flagged as suspect;
- every checklist file valid, unique ids, website = 20 items in six sections (4/3/3/5/2/3), every item carrying a default and a question;
- the API: health, checklists, recorded run, empty paste, unknown type, size cap, rate limit, missing key, an optional bearer token, and a fake model whose invented quote still lands as Missing;
- the classifier: the shipped file loads, the score equals a hand-computed dot product of the shipped weights, the metrics in the file are recomputed from the weights and the data, a span the model has never seen abstains, a missing file and four kinds of broken file fall back to the lexicon with the plan's table unchanged, and the classifier catches vague wording the lexicon does not know;
- the agreement set: the shipped set is complete and uses all three labels, five kinds of broken set are refused, the response parsing and the comparison maths are checked, and the script runs end to end against a local stub server, including `--out` and a dead endpoint failing loudly.

Last run:

```
$ python -m pytest -q
66 passed, 2 warnings in 2.22s
```

## What is verified, and what is not

Verified in a real browser (headless Chrome, desktop 1440px and mobile 390px) against a running server, using the recorded run: all four screens render; the review shows 1 of 20 settled with 5 highlighted spans and 20 keyboard-focusable rows, and a visible focus ring when tabbed into a row; the brief prints 19 `To be confirmed` lines and one editable Confirmed line, editing it demotes it to "Assumed by you" and resetting restores it; the questions screen shows 4 clarify and 15 decide rows; the copy buttons put 3,774 characters on the clipboard and the copied brief reads correctly; the missing-key error prints on the paste screen; a paste over the cap disables the button and says so; an all-Missing response shows the "run looks wrong" banner with a retry; and a client message containing `<img onerror=...>` and `<script>` renders as characters with no element and no execution. `scripts/verify_ui.py` reproduces most of that walk and writes the screenshots.

**Not verified here: the live Gemini call, and the agreement run.** The build
environment had no API key, so the real request to
`generativelanguage.googleapis.com` has not been executed. The request shape,
schema, parsing, retry and error paths are tested with a fake client, and the
prompt is in `api/gemini.py`. The first thing to do after deploying is paste a
request and check the review. If the model name is not available on the key, the
fallback chain and the on-screen error are how you will find out.

For the same reason the agreement script has never been run against a live
model. It was run against a local stub server in the tests, which proves the
script's parsing, comparison and report, and proves nothing about accuracy.

## Privacy, security, accessibility

- No accounts, no database, no stored history, no file uploads, no integrations. The paste lives in the browser tab, goes out once for the model call, and is not written to disk or logs on the server.
- The API key stays server side; the browser never sees it.
- Pasted text is rendered as text through React, never as HTML, so a script tag in a client message shows as characters.
- Size cap (8,000 characters) and an in-memory rate limit per client.
- Status is a word as well as a colour, so it survives colour blindness and greyscale printing.
- Review rows are keyboard focusable with a visible focus ring; headings, fieldsets and form labels are semantic; every input has a label.
- The four limits from the plan's Section 6.4 are printed on the paste screen.

## What changed from the Round 1 plan

| Plan | Round 2 |
| --- | --- |
| Two services (static front end, container API) | One service: FastAPI serves the built front end. Fewer moving parts to deploy in one night. |
| Trained vagueness classifier on a few hundred labelled phrases | Built: 410 hand-written phrases, a linear model exported to JSON, scored in plain Python, 89.0% on a held-out slice. See `CLASSIFIER.md`. |
| A 50-request hand-labelled agreement set | A 25-request set, hand-labelled across all 20 decisions (500 labels), with `scripts/agreement.py` to run it. The run itself is not published: there was no Gemini key here to run it against. |
| PDF export, history, integrations, uploads | Not built, as the plan's cut list says. |

Nothing else in the plan was dropped: six steps, four screens, twenty decisions in six sections, counts not percentages, the all-Missing guard, the demotion rule, and the four printed limits are all in.

## Disclosure

Built with AI assistance (an AI coding agent wrote the code from the Round 1 plan, under the author's direction). Model calls go to the Google Gemini API on the operator's own key. No other external service is used: no analytics, no fonts CDN, no auth provider, no database. No third-party boilerplate is reused.

## Repository map

```
api/
  main.py              FastAPI app: routes, checklist loading, rate limit, static serving
  status_engine.py     the only place a status is decided
  gemini.py            the single batched call, schema, retries, model fallback
  checklists/*.json    one file per project type (website, web app, mobile app, automation)
  fixtures/            the recorded model response used by the no-key example
web/
  src/App.jsx          four-step state machine
  src/screens/         Paste, Review, Brief, Questions
  src/components/      status pill, copy button, stepper, limits
  src/lib/             API calls and the brief/question text builders
  src/styles.css
  vagueness.py         the classifier at runtime: load JSON, score, abstain
  model/               the exported weights (855 features, about 21 KB)
data/
  vagueness_phrases.json  410 hand-written training phrases
  agreement_set.json      25 hand-labelled requests, 500 labels
tests/                 66 tests for the engine, the classifier, the agreement set and the API
scripts/train_classifier.py  offline training, deterministic
scripts/agreement.py   the agreement run against a deployed instance
scripts/verify_ui.py   browser walk that writes screenshots (optional, needs playwright)
CLASSIFIER.md          the model, its data, its score and its limits
render.yaml            one-service Blueprint
```
