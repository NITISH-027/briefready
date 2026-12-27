"""Closing the loop: the client's answer, merged into the run you sent.

Round 2 stopped one step short. The product produced two question lists, the
freelancer sent them, the client answered, and the answers were retyped into
the brief by hand. This module is the step that was missing: the client's reply
is run through the same engine and merged into the same run.

The rule, in one line: a row keeps the evidence it already had and only gains
evidence it did not have. So a decision the client already settled in the
original message cannot be unsettled by a reply that happens not to repeat it,
and a decision the reply does settle is marked Confirmed on the client's new
words, with the old state kept beside it.

Statuses are ranked, and a merge only ever moves a row up:

    Missing  <  Unclear  <  Confirmed

Three transitions are the whole of it, and each one is a test in
tests/test_merge.py:

    answered                 Unclear or Missing  ->  Confirmed
    still open               Unclear or Missing  ->  same status
    answered differently     Confirmed, but not by the default the brief
                             would otherwise have assumed

Nothing here talks to a model and nothing here reads the clock, so the merge is
deterministic and the tests need no key.
"""

from __future__ import annotations

from typing import Any, Iterable

CONFIRMED = "Confirmed"
UNCLEAR = "Unclear"
MISSING = "Missing"

RANK = {MISSING: 0, UNCLEAR: 1, CONFIRMED: 2}


def _normalise(value: Any) -> str:
    """Lowercase, collapse whitespace, drop the punctuation that carries no
    meaning in a comparison. Deliberately dumb: this is used to say whether two
    short strings are the same words, never to judge what they mean."""
    text = str(value or "").lower()
    for char in "\u2018\u2019\u201c\u201d\"'.,;:!?()[]{}":
        text = text.replace(char, " ")
    return " ".join(text.split())


def answered_differently(span: Any, default: Any) -> bool:
    """Did the client's answer say something other than the default?

    A string comparison, not a reading of meaning: the answer differs when the
    default's words are not all present in it. The brief prints the default
    beside the answer either way, so a wrong call here costs a reader nothing
    more than a line they did not need. It never changes a status.
    """
    answer = _normalise(span)
    assumed = _normalise(default)
    if not answer or not assumed:
        return False
    return assumed not in answer and answer not in assumed


def merge_rows(
    original_rows: Iterable[dict],
    reply_rows: Iterable[dict],
) -> dict:
    """Merge the reply's rows into the rows the freelancer already had.

    Every row that existed keeps its place and its order; the reply can move a
    row's status and give it a new span, but it cannot add or remove a decision,
    because the checklist is the same on both sides.
    """
    reply_by_id = {row["id"]: row for row in reply_rows or []}

    merged: list[dict] = []
    changes: list[dict] = []

    for original in original_rows or []:
        row = dict(original)
        row["history"] = list(original.get("history") or [])
        reply = reply_by_id.get(original["id"])

        if not reply:
            merged.append(row)
            continue

        before = original["status"]
        after = reply.get("status", MISSING)

        if RANK.get(after, 0) > RANK.get(before, 0):
            # The reply settles, or partly settles, a decision the first paste
            # left open. The evidence moves to the client's new words and the
            # old state is kept rather than overwritten.
            row["history"].append({
                "status": before,
                "span": original.get("span"),
                "source": "original",
            })
            row["status"] = after
            row["span"] = reply.get("span")
            row["span_start"] = reply.get("span_start")
            row["span_end"] = reply.get("span_end")
            row["vague"] = reply.get("vague")
            row["vague_signal"] = reply.get("vague_signal")
            row["from_reply"] = True

            if after == CONFIRMED:
                row["answered"] = True
                row["differs_from_default"] = answered_differently(
                    reply.get("span"), original.get("default")
                )

            changes.append({
                "id": row["id"],
                "decision": row.get("decision", ""),
                "from": before,
                "to": after,
                "span": row.get("span"),
            })

        merged.append(row)

    counts = {
        "total": len(merged),
        "confirmed": sum(1 for r in merged if r["status"] == CONFIRMED),
        "unclear": sum(1 for r in merged if r["status"] == UNCLEAR),
        "missing": sum(1 for r in merged if r["status"] == MISSING),
    }
    counts["settled"] = counts["confirmed"]
    counts["unsettled"] = counts["unclear"] + counts["missing"]

    return {
        "rows": merged,
        "counts": counts,
        "changes": changes,
        "settled_by_reply": sum(1 for c in changes if c["to"] == CONFIRMED),
        "still_open": counts["unsettled"],
    }
