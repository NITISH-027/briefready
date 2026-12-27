"""Tests for closing the loop: the client's reply merged into the same run.

Three transitions carry the feature, and each one is named here:

    answered                 a row the first paste left open is now Confirmed
    still open               a row the reply does not settle keeps its status
    answered differently     the client said something other than the default

The rest of the file is the invariants that make the merge safe to put in front
of a freelancer: evidence is never lost, a row cannot be added or dropped, and
the counts always agree with the rows.
"""

from api.merge import CONFIRMED, MISSING, UNCLEAR, answered_differently, merge_rows


def row(id_, status, span=None, default="", decision=None):
    return {
        "id": id_,
        "section": "Scope",
        "decision": decision or f"Decision {id_}",
        "status": status,
        "span": span,
        "span_start": 0 if span else None,
        "span_end": len(span) if span else None,
        "vague": status == UNCLEAR,
        "vague_signal": None,
        "default": default,
        "question": f"Question {id_}?",
    }


def test_answered_moves_the_row_to_confirmed_on_the_clients_new_words():
    original = [row("S1", UNCLEAR, "a few pages")]
    reply = [row("S1", CONFIRMED, "eight pages, single spaced")]

    merged = merge_rows(original, reply)
    s1 = merged["rows"][0]

    assert s1["status"] == CONFIRMED
    assert s1["span"] == "eight pages, single spaced"
    assert s1["answered"] is True
    assert s1["from_reply"] is True
    assert s1["history"] == [
        {"status": UNCLEAR, "span": "a few pages", "source": "original"}
    ]
    assert merged["changes"] == [
        {
            "id": "S1",
            "decision": "Decision S1",
            "from": UNCLEAR,
            "to": CONFIRMED,
            "span": "eight pages, single spaced",
        }
    ]
    assert merged["settled_by_reply"] == 1


def test_still_open_keeps_the_row_exactly_as_it_was():
    original = [row("S2", UNCLEAR, "something modern")]
    reply = [row("S2", UNCLEAR, "something modern")]

    merged = merge_rows(original, reply)
    s2 = merged["rows"][0]

    assert s2["status"] == UNCLEAR
    assert s2["span"] == "something modern"
    assert s2.get("answered") is not True
    assert s2["history"] == []
    assert merged["changes"] == []
    assert merged["still_open"] == 1


def test_answered_differently_from_the_default_is_flagged():
    original = [row("S3", MISSING, None, default="three pages")]
    reply = [row("S3", CONFIRMED, "eight pages including the pricing table")]

    merged = merge_rows(original, reply)
    s3 = merged["rows"][0]

    assert s3["status"] == CONFIRMED
    assert s3["differs_from_default"] is True
    assert s3["answered"] is True


def test_an_answer_that_matches_the_default_is_not_flagged():
    original = [row("S4", MISSING, None, default="three pages")]
    reply = [row("S4", CONFIRMED, "Three pages.")]

    merged = merge_rows(original, reply)
    assert merged["rows"][0]["differs_from_default"] is False


def test_a_confirmed_row_is_never_unsettled_by_a_silent_reply():
    original = [row("S5", CONFIRMED, "shop with 40 products")]
    reply = [row("S5", MISSING, None)]

    merged = merge_rows(original, reply)
    s5 = merged["rows"][0]

    assert s5["status"] == CONFIRMED
    assert s5["span"] == "shop with 40 products"
    assert s5["history"] == []
    assert merged["changes"] == []


def test_missing_to_unclear_is_progress_and_takes_the_new_span():
    original = [row("S6", MISSING, None)]
    reply = [row("S6", UNCLEAR, "sometime soon")]

    merged = merge_rows(original, reply)
    s6 = merged["rows"][0]

    assert s6["status"] == UNCLEAR
    assert s6["span"] == "sometime soon"
    assert s6.get("answered") is not True
    assert merged["changes"][0]["to"] == UNCLEAR


def test_the_checklist_cannot_grow_or_shrink():
    original = [row("S1", MISSING), row("S2", CONFIRMED, "two")]
    reply = [row("S1", CONFIRMED, "one"), row("S9", CONFIRMED, "nine")]

    merged = merge_rows(original, reply)
    assert [r["id"] for r in merged["rows"]] == ["S1", "S2"]


def test_counts_always_agree_with_the_rows():
    original = [
        row("S1", MISSING),
        row("S2", UNCLEAR, "a few"),
        row("S3", CONFIRMED, "two weeks"),
    ]
    reply = [row("S1", CONFIRMED, "one week"), row("S2", UNCLEAR, "a few")]

    merged = merge_rows(original, reply)
    counts = merged["counts"]

    assert counts["total"] == 3
    assert counts["confirmed"] == 2
    assert counts["unclear"] == 1
    assert counts["missing"] == 0
    assert counts["settled"] + counts["unsettled"] == counts["total"]


def test_a_second_reply_keeps_the_whole_history():
    first = merge_rows(
        [row("S1", MISSING)],
        [row("S1", UNCLEAR, "a few pages")],
    )
    second = merge_rows(first["rows"], [row("S1", CONFIRMED, "eight pages")])

    s1 = second["rows"][0]
    assert s1["status"] == CONFIRMED
    assert [h["status"] for h in s1["history"]] == [MISSING, UNCLEAR]


def test_answered_differently_is_a_string_comparison_and_says_so():
    assert answered_differently("eight pages", "three pages") is True
    assert answered_differently("Three pages", "three pages") is False
    assert answered_differently(None, "three pages") is False
    assert answered_differently("eight pages", "") is False
