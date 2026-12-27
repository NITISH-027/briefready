"""What a status means, and the cases that made it wrong.

The user's complaint was that the sheet marked a decision NOT SAID when the
letter plainly said it, and marked others settled when it did not. Each test
here pins one of the cases from his letter, or one shape of wording the engine
has to keep reading the same way.

The three words mean exactly this:

    Confirmed   the client's words settle the decision
    Unclear     the words touch it without settling it
    Missing     the message is silent on it
"""

import json
from pathlib import Path

import pytest

from api import status_engine as engine
from api.main import load_checklists

ROOT = Path(__file__).resolve().parent.parent

LETTER = (
    "Hi there,\n\n"
    "I'm looking to get a website built for my business, a modern and clean site that can help "
    "us look more professional and bring in more customers.\n\n"
    "The site should have a few key pages like Home, About, Services, Portfolio, and a Contact form.\n\n"
    "I also want it to be mobile-friendly and load fast, and it would be great if you can add a blog "
    "section so we can share updates and tips.\n\n"
    "In terms of design, I'm thinking something minimal, modern, and in line with our brand. We'd like "
    "to get this done within 3 weeks if possible, as we are planning to launch a campaign soon.\n\n"
    "Our estimated budget for this is around \u20b950,000. Let me know your thoughts, the next steps, "
    "and what additional details you might need from me.\n\n"
    "Thanks,\nRaghav"
)

# What a correct extraction returns for this letter: the client's own words,
# nothing invented. The statuses below are what the engine must make of them.
LETTER_SPANS = {
    "A1": "get a website built for my business",
    "A2": "a modern and clean site that can help us look more professional and bring in more customers",
    "A3": "a few key pages like Home, About, Services, Portfolio, and a Contact form",
    "A4": "I'm thinking something minimal, modern, and in line with our brand",
    "C8": "within 3 weeks if possible",
    "D11": "around \u20b950,000",
    "F19": "mobile-friendly and load fast",
}

LETTER_EXPECTED = {
    "A1": engine.UNCLEAR,   # "my business" does not say what the business sells
    "A2": engine.UNCLEAR,   # a purpose is gestured at, orders and payments are never settled
    "A3": engine.CONFIRMED,  # the pages are named, so the list is settled
    "A4": engine.UNCLEAR,   # "minimal, modern" is a judgement, not a direction
    "B5": engine.MISSING,
    "B6": engine.MISSING,
    "B7": engine.MISSING,
    "C8": engine.CONFIRMED,   # "if possible" leaves the date open
    "C9": engine.MISSING,
    "C10": engine.MISSING,
    "D11": engine.CONFIRMED,  # "around" leaves the number open
    "D12": engine.MISSING,
    "D13": engine.MISSING,
    "D14": engine.MISSING,
    "D15": engine.MISSING,
    "E16": engine.MISSING,
    "E17": engine.MISSING,
    "F18": engine.MISSING,
    "F19": engine.UNCLEAR,  # "mobile-friendly" names no device or browser
    "F20": engine.MISSING,
}


def row_for(source, span, vague=False, item=None):
    item = item or {
        "id": "A1", "section": "A", "decision": "A decision",
        "default": "A default", "question": "A question?", "deliverable": "A deliverable",
    }
    checklist = {
        "id": "t", "label": "T", "sections": [{"id": "A", "title": "A"}],
        "items": [item],
    }
    run = engine.evaluate(source, checklist, [{"id": item["id"], "span": span, "vague": vague}])
    return run["rows"][0]


# --------------------------------------------------------------------------
# a concrete ask is not vague because it was asked politely
# --------------------------------------------------------------------------

@pytest.mark.parametrize("span", [
    "add a blog section",
    "it would be great if you can add a blog section so we can share updates and tips",
])
def test_a_named_thing_is_not_vague_however_politely_it_is_asked(span):
    """The classifier used to call "add a blog section" vague, and the lexicon
    used to fire on the word "great". Both were wrong: the client named the
    thing they want built."""
    assert engine.is_vague(span) is False
    assert row_for(LETTER, span)["status"] == engine.CONFIRMED


@pytest.mark.parametrize("span", [
    "it would be nice if you could use WordPress for the blog",
    "please add a contact form",
    "we would like three pages",
])
def test_politeness_never_makes_a_named_thing_vague(span):
    assert engine.is_vague(span) is False


@pytest.mark.parametrize("span", [
    "modern",
    "nice and clean",
    "budget friendly",
    "quickly",
    "I'm thinking something minimal, modern, and in line with our brand",
    "mobile-friendly and load fast",
])
def test_a_judgement_with_nothing_named_stays_unclear(span):
    assert engine.is_vague(span) is True


# --------------------------------------------------------------------------
# the two cases that must not flip
# --------------------------------------------------------------------------

@pytest.mark.parametrize("span", [
    "within 3 weeks if possible",
    "We'd like to get this done within 3 weeks if possible",
    "around \u20b950,000",
    "Our estimated budget for this is around \u20b950,000.",
])
def test_a_wish_or_an_estimate_on_a_value_is_still_an_answer(span):
    """A hedge changes how firm a value is, not whether the client gave one."""
    assert engine.is_vague(span) is False
    assert row_for(LETTER, span)["status"] == engine.CONFIRMED


@pytest.mark.parametrize("span", ["roughly 6 weeks", "up to 4 pages", "in about 3 weeks", "50,000 or so"])
def test_an_estimate_is_an_answer_wherever_it_appears(span):
    assert engine.is_vague(span) is False


@pytest.mark.parametrize("span", ["within 3 weeks", "50,000", "\u20b950,000", "6 weeks", "4 pages"])
def test_the_same_value_stated_plainly_is_confirmed(span):
    assert engine.is_vague(span) is False


@pytest.mark.parametrize("span", ["3 or 4 pages", "either 2 or 3 pages", "Home, About, etc", "a few pages"])
def test_an_open_choice_or_an_open_count_is_unclear(span):
    assert engine.is_vague(span) is True


def test_an_open_count_with_the_list_behind_it_is_settled():
    """"a few key pages like Home, About, Services, Portfolio, and a Contact
    form" names the pages, so the count being loose does not matter."""
    span = "a few key pages like Home, About, Services, Portfolio, and a Contact form"
    assert engine.is_vague(span) is False


# --------------------------------------------------------------------------
# mentioning a topic is not settling a decision
# --------------------------------------------------------------------------

def test_the_business_decision_needs_the_business_named():
    """"my business" is concrete wording and still does not say what is sold."""
    row = row_for(LETTER, "get a website built for my business", item=load_checklists()["website"]["items"][0])
    assert row["status"] == engine.UNCLEAR
    assert row["vague_signal"] == "not_settled"


def test_the_pages_decision_is_settled_by_the_list():
    item = next(entry for entry in load_checklists()["website"]["items"] if entry["id"] == "A3")
    row = row_for(LETTER, LETTER_SPANS["A3"], item=item)
    assert row["status"] == engine.CONFIRMED


def test_a_brand_mention_does_not_settle_the_logo_decision():
    item = next(entry for entry in load_checklists()["website"]["items"] if entry["id"] == "B7")
    row = row_for(LETTER, "in line with our brand", item=item)
    assert row["status"] == engine.UNCLEAR
    assert row["vague_signal"] == "not_settled"


def test_an_item_without_a_settles_block_keeps_the_old_behaviour():
    """The other three checklists ship without settle blocks, and must not
    change until they get one."""
    row = row_for(LETTER, "get a website built for my business")
    assert row["status"] == engine.CONFIRMED


# --------------------------------------------------------------------------
# the letter, decision by decision
# --------------------------------------------------------------------------

def test_the_whole_letter_is_marked_as_the_client_wrote_it():
    checklist = load_checklists()["website"]
    items = [{"id": key, "span": LETTER_SPANS.get(key), "vague": False} for key in
             [entry["id"] for entry in checklist["items"]]]
    run = engine.evaluate(LETTER, checklist, items)
    got = {row["id"]: row["status"] for row in run["rows"]}
    assert got == LETTER_EXPECTED
    assert run["counts"] == {
        "total": 20, "confirmed": 3, "unclear": 4, "missing": 13, "settled": 3, "unsettled": 17,
    }


def test_nothing_the_letter_says_is_marked_not_said():
    """The complaint, as an assertion: every decision the client touched is
    Unclear or Confirmed, and only the silent ones are Missing."""
    checklist = load_checklists()["website"]
    items = [{"id": key, "span": span, "vague": False} for key, span in LETTER_SPANS.items()]
    run = engine.evaluate(LETTER, checklist, items)
    for row in run["rows"]:
        if row["id"] in LETTER_SPANS:
            assert row["status"] != engine.MISSING, row["id"]
        else:
            assert row["status"] == engine.MISSING, row["id"]


# --------------------------------------------------------------------------
# the settles block as data
# --------------------------------------------------------------------------

def test_every_website_item_has_a_label_and_a_settles_block():
    for item in load_checklists()["website"]["items"]:
        assert item.get("label"), item["id"]
        assert engine.validate_settles(item.get("settles")) == [], item["id"]
        assert item.get("settles"), item["id"]


def test_a_broken_settles_block_is_refused():
    assert engine.validate_settles("nope") == ["settles must be an object"]
    assert "unknown key" in " ".join(engine.validate_settles({"al": ["x"]}))
    assert any("bad pattern" in problem for problem in engine.validate_settles({"any": ["("]}))
    assert engine.validate_settles({"any": "not a list"})
    assert engine.validate_settles(None) == []


def test_settles_checks_the_sentence_when_the_quote_is_narrow():
    """A model often quotes the two words it is sure of. The sentence around
    them is the client's own, so it counts."""
    item = next(entry for entry in load_checklists()["website"]["items"] if entry["id"] == "A3")
    row = row_for(LETTER, "a few key pages", item=item)
    assert row["status"] == engine.CONFIRMED
