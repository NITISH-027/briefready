# The vagueness classifier

A small linear model that answers one question about one span of a client's
message: **is this wording too loose to build from?** It is the second signal
next to the model's own vague flag, and it sits exactly where the fixed lexicon
sat before it. It is a signal, never a status: `api/status_engine.py` still
decides Confirmed, Unclear or Missing, and there is still no path from a model
to a status.

Nothing is downloaded at runtime and there is no new dependency. The weights
ship as JSON, the scorer is the arithmetic in `api/vagueness.py`, and the
training happened offline in one script.

## What it is

| | |
| --- | --- |
| Model | Logistic regression, trained by seeded stochastic gradient descent |
| Features | Character 2-grams and 5-grams, word unigrams and word bigrams, plus two shape flags (has a digit, has `@` or `#`), each span scaled to unit length |
| Size | 855 features, about 21 KB of JSON, `api/model/vagueness_model.json` |
| Runtime | `api/vagueness.py`: load the JSON, dot product, sigmoid. No numpy, no scikit-learn, no download |
| Decision | vague when the score is at or above the threshold stored in the file (0.89) |
| Training | `scripts/train_classifier.py`, standard library only, deterministic |

Character n-grams are what makes it work on spans this short. A client writes
"in two weeks" or "2-3 pages", not a paragraph, so word-level features alone
would miss most of it, and a 5-gram carries enough context to tell "budget
friendly" from "budget is 25,000". The 2-grams catch the small connective
shapes ("or so", "and some") that carry vagueness on their own. The 3- and
4-grams were measured and left out: they did worse on the validation slice and
doubled the file.

## The training data

`data/vagueness_phrases.json`: **410 short phrases, written by hand for this
project**, 200 labelled vague and 210 labelled specific, in eight categories:

| Category | Vague looks like | Specific looks like |
| --- | --- | --- |
| Duration | "quickly", "in a few weeks", "by next month sometime" | "in two weeks", "by 15 January 2027", "within 30 days of sign off" |
| Quantity | "3 or 4 pages", "a few pages", "around 5 products" | "4 pages", "40 photos", "18 products" |
| Visual direction | "modern", "clean like Apple", "make it pop" | "brand colours #0A5C36 and #F2F2F2", "two references: stripe.com and linear.app" |
| Budget | "budget friendly", "reasonable budget", "not too expensive" | "under 20k", "between 20,000 and 30,000 rupees", "1.2 lakh approved" |
| Scope | "and some extras", "the usual pages", "if possible a blog" | "five pages plus a contact form", "Home, Shop, Cart, Checkout" |
| Content | "we will send content later", "use stock photos" | "we have 40 photos from our photographer", "the copy is in copy-final-v3.docx" |
| Launch, domain, handover | "sort out the hosting", "domain is with a friend" | "the domain mayabakery.in is on GoDaddy in our name", "you keep a collaborator login we can remove" |
| Done, devices, payments | "test it properly", "the usual browsers" | "test on iPhone 13 and a Redmi Note 12", "payments through our Razorpay account" |

The label rule is in the file and in the phrases themselves: **vague** needs a
definition before anyone can build (a pace word, a taste word, an open
quantity, an open scope, a price adjective); **specific** carries a value a
person can act on (a date, a count, a colour, a named file, account or person,
a stated range or ceiling). A duration counts as specific ("in two weeks"); a
season or festival boundary counts as vague ("before the new year").

What this data is **not**: real client messages, and not a sample of anything.
The phrases were written by the same person who wrote the agreement set, in the
same week, so a score measured on them is a score on this style of English with
some Hinglish and Tanglish shapes mixed in. It says nothing on its own about how the model behaves on a real client's
writing. The honest test of that is the 52-brief agreement evaluation across three repeat
live runs (`temp = 0.15`, `data/runs/spread_summary.json`): **764**, **753**,
and **762 of 929** (**mean 81.77%**, min **81.05%**, max **82.24%**,
**111 flips** / `11.95%`), plus the frozen 26/26 split at commit `b047e1b`
(`data/split_report.json`: tuning **81.43%** mean, held-out **82.12%** mean).
See `docs/eval.md` for every source file and reproduction command.

## The split, and the held-out score

| | |
| --- | --- |
| Split | Stratified 60/20/20 by label, seed **20261222** |
| Phrases | 410 total: 246 train, 82 validation, 82 test |
| Threshold chosen on | the validation slice only, by weighted cost (below) |
| Reported on | the test slice, which no choice above touched |

Held-out numbers, computed by `scripts/train_classifier.py` and stored in the
weights file itself (`metrics.test`):

| Measure | Value |
| --- | --- |
| Accuracy | **73 of 82, 89.0%** |
| Vague class precision | 83.0% |
| Vague class recall | 97.5% |
| Vague class F1 | 0.897 |
| Specific spans wrongly called vague | 8 of 42 (19.0%) |
| Vague spans wrongly called specific | 1 of 40 (2.5%) |
| Validation accuracy (threshold picked here) | 91.5% |
| Training accuracy | 100% (the model fits its own 246 phrases; that is why the held-out column is the one that counts) |

The threshold is picked to favour catching vague wording over protecting
specific wording, on purpose: a false "vague" turns a Confirmed line into one
extra question, while a false "specific" prints a Confirmed line the client
never agreed to, which is the product's whole claim. On the validation slice a
false "specific" was weighted three times a false "vague". The same asymmetry
is why the threshold never drops below 0.5.

## When it abstains

Two ways, both of which hand the span back to the fixed lexicon:

1. **No file, or a file it cannot use.** Missing, unreadable, wrong version,
   no weights: `is_vague()` returns `None`, and the engine uses the lexicon. The
   three statuses keep working. `api/vagueness.py` says so in the docstring,
   and `tests/test_classifier.py` proves it by pointing the loader at a missing
   file and a set of broken ones.
2. **Coverage.** If fewer than half the span's features appear in the weights,
   the model has no evidence about that text, so it abstains instead of guessing
   from its intercept. On the test slice this guard fired on 13 of 82 phrases
   (16%), which is the honest share of spans where the classifier is not the
   signal that decided. The lexicon catches those.

The intercept is calibrated so the model's average prediction matches the class
balance. Without that, the intercept absorbs the weight mass and any span made
of unseen features falls to "vague" by default.

## How it plugs into the engine

`api/status_engine.py`:

```python
def vague_signal(span):
    if NUMERIC_ALTERNATIVE.search(span):      # "3 or 4 pages" is a shape, not a word
        return True, "numeric_alternative"
    verdict = vagueness.is_vague(span)        # the trained classifier
    if verdict is not None:
        return verdict, "classifier"
    return lexicon_says_vague(span), "lexicon"  # fallback
```

`status_for` then ORs that with the model's own vague flag and returns Unclear
or Confirmed. Every row carries `vague_signal`, and every run carries a
`second_signal` count, so the interface and the README can say which signal
actually decided. The status engine's rule is unchanged: the model returns a
span and a vague flag, code decides.

## Retraining

```bash
python scripts/train_classifier.py
```

Reads `data/vagueness_phrases.json`, writes `api/model/vagueness_model.json`,
prints the metrics and a set of probe phrases. Standard library only, seeded,
and deterministic: running it twice produces the same weights. Add phrases,
run it again, and commit the new JSON; the server picks it up on restart. To
try a model without touching the shipped file, point the environment at another
one:

```bash
BRIEFREADY_VAGUE_MODEL=/tmp/other-model.json uvicorn api.main:app
```

`GET /api/health` reports what was actually loaded: path, weight count,
threshold, held-out accuracy, and the reason when it fell back.

## What this model cannot do

- It reads wording, not meaning. "Three pages" and "3 pages" and "3 pgs" are
  three different feature sets, and a typo can move the score.
- It is English plus some Hinglish and Tanglish shapes. It has never seen
  Gujarati, Bengali or Marathi script, and nothing here claims it handles them.
- 19% of specific phrases in the test slice came back vague. In the product
  that means roughly one in five buildable spans gets an extra question instead
  of a Confirmed line. That is the trade the threshold makes, and it is
  measured, not estimated.
- It is 855 weights trained on 410 phrases. A reviewer is right to call that
  small. It is small on purpose: it ships, it runs offline, and it can be
  retrained in a second.
