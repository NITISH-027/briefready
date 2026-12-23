"""The status engine.

This is the only place in the product where a status is decided. The model
returns two things per checklist item, a span and a vague flag, and nothing
else. Code then decides:

    no span, or a span that is not in the pasted text   -> Missing
    span found, wording vague                           -> Unclear
    span found, wording specific                        -> Confirmed

There is no path from the model to a status, which is the claim the Round 1
plan makes in Section 5.6 and Figure 3.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

from api import vagueness

CONFIRMED = "Confirmed"
UNCLEAR = "Unclear"
MISSING = "Missing"

# A quote longer than this is not evidence for one decision; it is the whole
# message with an id attached. It is rejected and the row falls to Missing.
MAX_SPAN_CHARS = 400

# The second signal is the trained classifier in api/vagueness.py. This lexicon
# is what the product used before the classifier existed, and it is still the
# fallback: when the weights file is missing, unreadable, or the span is one the
# model has no evidence about, these words decide. Like the classifier it only
# ever looks at the span, never at the status.
VAGUE_TERMS = (
    "modern", "contemporary", "stylish", "sleek", "clean", "minimal", "simple",
    "basic", "standard", "usual", "typical", "normal", "professional", "polished",
    "nice", "good", "great", "better", "best", "cool", "pretty", "beautiful",
    "attractive", "eye-catching", "engaging", "interactive", "dynamic", "creative",
    "quality", "high quality", "high-quality", "premium", "robust", "scalable",
    "flexible", "reasonable", "affordable", "cheap", "budget friendly",
    "budget-friendly", "on a budget", "cost effective", "cost-effective",
    "quickly", "quick", "fast", "faster", "soon", "asap", "urgent", "promptly",
    "user friendly", "user-friendly", "easy", "smooth", "seamless", "friendly",
    "some", "few", "several", "various", "couple", "etc", "and more", "or so",
    "as needed", "if possible", "maybe", "probably", "roughly", "around",
    "appropriate", "proper", "decent", "suitable", "similar", "like that",
)

_NUMERIC_ALTERNATIVE = re.compile(r"\b\d+\s*(?:-|\u2013|to|or)\s*\d+\b", re.IGNORECASE)

_VAGUE_PATTERNS = tuple(
    re.compile(rf"\b{re.escape(term)}\b", re.IGNORECASE) if " " not in term and "-" not in term
    else re.compile(re.escape(term), re.IGNORECASE)
    for term in VAGUE_TERMS
)


def normalise(text: str) -> tuple[str, list[int]]:
    """Case-fold and collapse whitespace, keeping a map back to source indices.

    Returns the normalised string and, for every character in it, the index of
    that character in the original text. This is what makes matching tolerant
    of a newline where the client wrote a space, and of a model that changes
    the case of a quote.
    """
    out: list[str] = []
    index: list[int] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            j = i
            while j < n and text[j].isspace():
                j += 1
            out.append(" ")
            index.append(i)
            i = j
            continue
        low = ch.lower()
        # A few characters lower-case into more than one character. Keep the
        # original so the index map stays one to one.
        out.append(low if len(low) == 1 else ch)
        index.append(i)
        i += 1
    return "".join(out), index


def find_span(source_text: str, span: Any) -> tuple[int, int] | None:
    """Return the (start, end) of the span inside the source text, or None.

    Tried in order: exact, case-insensitive, then whitespace-tolerant. The
    offsets always point into the original text so the interface can highlight
    the client's own characters.
    """
    if not isinstance(span, str):
        return None
    needle = span.strip()
    if not needle:
        return None
    if len(needle) > MAX_SPAN_CHARS:
        return None

    exact = source_text.find(needle)
    if exact >= 0:
        return (exact, exact + len(needle))

    folded_source = source_text.lower()
    folded_needle = needle.lower()
    loose = folded_source.find(folded_needle)
    if loose >= 0:
        return (loose, loose + len(needle))

    norm_source, index_map = normalise(source_text)
    norm_needle, _ = normalise(needle)
    norm_needle = norm_needle.strip()
    if not norm_needle:
        return None
    pos = norm_source.find(norm_needle)
    if pos < 0:
        return None
    start = index_map[pos]
    end = index_map[pos + len(norm_needle) - 1] + 1
    return (start, end)


def vague_signal(span: str) -> tuple[bool, str]:
    """Is this wording too loose to build from, and which signal said so?

    Order: the numeric-alternative shape (a rule, not a model), then the
    trained classifier, then the lexicon. The classifier answers for the spans
    it has evidence about; the lexicon answers for everything else, so a
    missing or retrained model can never make the three statuses stop working.
    """
    if not span:
        return False, "none"
    if _NUMERIC_ALTERNATIVE.search(span):
        return True, "numeric_alternative"
    verdict = vagueness.is_vague(span)
    if verdict is not None:
        return verdict, "classifier"
    return any(pattern.search(span) for pattern in _VAGUE_PATTERNS), "lexicon"


def is_vague(span: str) -> bool:
    """Is this wording too loose to build from?"""
    return vague_signal(span)[0]


def decide(source_text: str, span: Any, vague_flag: bool) -> tuple[str, tuple[int, int] | None, bool, str]:
    """The decision, plus which second signal was consulted.

    Returns (status, offsets, vague, signal).
    """
    offsets = find_span(source_text, span)
    if offsets is None:
        return (MISSING, None, False, "none")
    matched = source_text[offsets[0]:offsets[1]]
    code_vague, signal = vague_signal(matched)
    vague = bool(vague_flag) or code_vague
    if vague:
        return (UNCLEAR, offsets, True, signal)
    return (CONFIRMED, offsets, False, signal)


def status_for(source_text: str, span: Any, vague_flag: bool) -> tuple[str, tuple[int, int] | None, bool]:
    """The plan's pseudocode, in one function.

    Returns (status, offsets, vague). `vague` is the flag actually used, which
    is the model's flag OR the code's own reading of the span.
    """
    status, offsets, vague, _signal = decide(source_text, span, vague_flag)
    return (status, offsets, vague)


def evaluate(source_text: str, checklist: dict, model_items: Iterable[dict] | None) -> dict:
    """Run the whole checklist against the pasted text.

    `model_items` is whatever the model returned: a list of {id, span, vague}.
    Anything unusable in it is discarded here, and a discarded span is recorded
    so the failure list in the README has something to point at.
    """
    by_id: dict[str, dict] = {}
    for entry in model_items or []:
        if isinstance(entry, dict) and isinstance(entry.get("id"), str):
            by_id[entry["id"].strip().upper()] = entry

    rows: list[dict] = []
    discarded: list[dict] = []

    for item in checklist["items"]:
        entry = by_id.get(str(item["id"]).upper(), {})
        raw_span = entry.get("span")
        model_vague = bool(entry.get("vague"))

        if isinstance(raw_span, str) and raw_span.strip() and len(raw_span.strip()) > MAX_SPAN_CHARS:
            discarded.append({
                "id": item["id"],
                "span": raw_span.strip()[:200],
                "reason": "span_too_long",
            })
            raw_span = None

        status, offsets, vague, signal = decide(source_text, raw_span, model_vague)

        if status == MISSING and isinstance(raw_span, str) and raw_span.strip():
            discarded.append({
                "id": item["id"],
                "span": raw_span.strip()[:200],
                "reason": "not_in_text",
            })

        rows.append({
            "id": item["id"],
            "section": item["section"],
            "decision": item["decision"],
            "status": status,
            "span": source_text[offsets[0]:offsets[1]] if offsets else None,
            "span_start": offsets[0] if offsets else None,
            "span_end": offsets[1] if offsets else None,
            "vague": vague,
            "model_vague": model_vague,
            "vague_signal": signal,
            "default": item.get("default", ""),
            "question": item.get("question", ""),
            "deliverable": item.get("deliverable", ""),
        })

    counts = {
        "total": len(rows),
        CONFIRMED.lower(): sum(1 for r in rows if r["status"] == CONFIRMED),
        UNCLEAR.lower(): sum(1 for r in rows if r["status"] == UNCLEAR),
        MISSING.lower(): sum(1 for r in rows if r["status"] == MISSING),
    }
    counts["settled"] = counts[CONFIRMED.lower()]
    counts["unsettled"] = counts[UNCLEAR.lower()] + counts[MISSING.lower()]

    # A page of nothing but Missing is not an answer, it is a failed run.
    suspect = counts["total"] > 0 and counts[MISSING.lower()] == counts["total"]

    # Which signal actually decided the vague rows, and whether the trained
    # classifier was loaded at all. Reported, never used to set a status.
    signals: dict[str, int] = {"classifier": 0, "lexicon": 0, "numeric_alternative": 0}
    for row in rows:
        if row["status"] == UNCLEAR and row["vague_signal"] in signals:
            signals[row["vague_signal"]] += 1

    return {
        "rows": rows,
        "counts": counts,
        "suspect": suspect,
        "discarded": discarded,
        "second_signal": {**signals, "classifier_loaded": vagueness.load() is not None},
    }
