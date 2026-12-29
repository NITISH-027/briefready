"""The status engine.

This is the only place in the product where a status is decided. The model
returns two things per checklist item, a span and a vague flag, and nothing
else. Code then decides:

    no span, or a span that is not in the pasted text   -> Missing
    span found, but its wording leaves the answer open  -> Unclear
    span found, wording specific, decision settled      -> Confirmed

There is no path from the model to a status, which is the claim the Round 1
plan makes in Section 5.6 and Figure 3.

Two questions decide the middle line, and they are asked in this order.

1. Does the wording leave the answer open? That is a question about the shape
   of the sentence, so it is answered by named rules, not by a bag of words:

       alternative       two answers offered for one slot ("3 or 4 pages")
       approximate       a quantity given approximately ("around 50,000")
       open_count        a count with nothing enumerated behind it ("a few pages")
       soft_value        a wish attached to a number ("within 3 weeks if possible")
       quality_only      a judgement with no object named ("modern", "load fast")

   Those five are the whole of "vague" in code. A span that names something --
   a number, a list, a proper noun, an object, an action the client asked for --
   is not vague, whatever a politeness word in the same sentence suggests. That
   is why "it would be great if you can add a blog section" is Confirmed while
   "within 3 weeks if possible" stays Unclear: the first asks for a named thing,
   the second puts a value on a wish.

   The trained classifier and the old lexicon are still here, but they now only
   answer for spans with no substance at all -- a span made entirely of generic
   words. A classifier that says "vague" can no longer knock down a sentence
   that names what it wants.

2. Does the client's words settle *this* decision? That is a question about the
   decision, so it is answered by the decision's own `settles` block in the
   checklist file, when the item has one. A span can be perfectly specific and
   still not answer the question it was found for: "get a website built for my
   business" is concrete, and it still does not say what the business sells.
   Such a row is Unclear, not Confirmed.

An item with no `settles` block keeps the old behaviour, so a checklist file
written before this layer existed still works.

Two more blocks cover the cases where the span is the wrong words rather than
the wrong wording. Both are opt-in per item, so a checklist that carries
neither reads exactly as it did before:

    attribute   the item asks for an attribute of a thing (which fields a
                document needs). A span that names only the thing carries no
                attribute at all, so it is not evidence and the row is
                Missing, not Unclear.

    recover     the item can be settled by words the model did not quote. When
                the quote leaves the row open, the engine looks for those
                words in the message and answers on the client's sentence that
                holds them. A recovered span has to pass the same checks the
                quote had to pass, so recovery cannot talk a row into Confirmed
                on vague words.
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
# ever looks at the span, never at the status, and it only runs on a span whose
# shape the named rules could not settle.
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

_VALUE = re.compile(r"\d")
_NUMERIC_ALTERNATIVE = re.compile(r"\b\d+\s*(?:-|\u2013|\u2014|to|or)\s*\d+\b", re.IGNORECASE)

_VAGUE_PATTERNS = tuple(
    re.compile(rf"\b{re.escape(term)}\b", re.IGNORECASE) if " " not in term and "-" not in term
    else re.compile(re.escape(term), re.IGNORECASE)
    for term in VAGUE_TERMS
)


# --------------------------------------------------------------------------
# what makes wording too loose to build from
# --------------------------------------------------------------------------

# Two answers offered for one slot. A count the client has not fixed, an open
# list, "or similar": whichever answer the builder picks, the client may have
# meant the other.
_ALTERNATIVE_OTHER = re.compile(
    r"\b(?:either)\b[^.;]{0,60}\bor\b"                   # either X or Y
    r"|\betc\b|\band so on\b|\bor similar\b|\band more\b"
    r"|\bor something\b|\bsomething like that\b|\bwhichever\b|\bwhatever\b",
    re.IGNORECASE,
)
_ALTERNATIVE = _NUMERIC_ALTERNATIVE

# A quantity or a date given approximately. The approximator has to be attached
# to a number, otherwise the word "about" in a page list ("Home, About,
# Services") would read as an estimate.
_APPROXIMATE = re.compile(
    r"\b(?:around|about|approx\.?|approximately|roughly|circa|nearly|almost|"
    r"somewhere|up to|no more than|not more than|in the region of|more or less|"
    r"give or take|ballpark)\b[\s\w\u20b9$\u20ac\u00a3.,\-]{0,14}?\d"
    r"|\d[\s\w\u20b9$\u20ac\u00a3.,\-]{0,14}?\b(?:or so|ish)\b",
    re.IGNORECASE,
)

# A count the client has not fixed, with nothing enumerated behind it.
_OPEN_COUNT = re.compile(
    r"\b(?:a few|few|some|several|various|couple|a couple of|handful|a handful of|"
    r"bunch|a bunch of|lots of|a lot of|a number of|a range of|a set of)\b",
    re.IGNORECASE,
)

# A condition attached to a stated value: "within 3 weeks if possible",
# "probably 4 pages", "hopefully by June". The condition is what leaves the
# value open, so the marker has to be conditional rather than merely polite.
# "We'd like three pages" states a count the client has fixed; "if possible"
# does not.
_POSSIBILITY = re.compile(
    r"\b(?:if possible|if you can|if that'?s possible|would be great if|would be nice if|"
    r"hoping|hope to|ideally|hopefully|maybe|perhaps|probably|might|could be|"
    r"thinking of|thinking about|planning to|aiming for|targeting|something around|"
    r"something like)\b",
    re.IGNORECASE,
)

_VALUE = re.compile(
    r"\d"
    r"|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozen|"
    r"half|quarter|a couple)\b",
    re.IGNORECASE,
)

# Digits that belong to a way of reaching the client are not an answer about
# the work. "contact me at 9876543210 asap" says nothing about the budget, so
# the number has to come out before a span is read as a stated value.
_CONTACT_LINK = re.compile(
    r"[\w.+-]+@[\w-]+\.[\w.-]+"  # email
    r"|https?://\S+|www\.\S+",  # url
    re.IGNORECASE,
)
_CONTACT_RUN = re.compile(r"\+?[\d][\d\s().-]{5,}\d")


def _strip_contacts(text: str) -> str:
    """The span with emails, links and phone numbers taken out.

    A run of digits only counts as a phone number when it carries ten or more
    of them, so a real price with separators ("1,00,000") survives.
    """

    def drop(match: re.Match[str]) -> str:
        run = match.group(0)
        digits = sum(character.isdigit() for character in run)
        return " " if digits >= 10 else run

    return _CONTACT_RUN.sub(drop, _CONTACT_LINK.sub(" ", text or ""))

# The words that can sit around a phone number or an address without saying
# anything about the work. A span made only of these settles no decision: "call
# me on 98765 43210" is not an answer about the budget.
_CONTACT_FILLER = {
    "contact", "contacts", "me", "us", "him", "her", "them", "at", "on", "in",
    "call", "calls", "mail", "email", "e-mail", "phone", "mobile", "number",
    "reach", "via", "please", "asap", "soon", "here", "my", "our", "your",
    "you", "can", "could", "the", "a", "an", "is", "it", "and", "or", "to",
    "of", "for", "with", "text", "whatsapp", "ping", "dm", "message", "send",
}


def _only_contact(text: str) -> bool:
    """True when the span is a way of reaching the client and nothing else."""
    if not (_CONTACT_LINK.search(text) or _CONTACT_RUN.search(text)):
        return False
    rest = _strip_contacts(text)
    if _VALUE.search(rest):
        return False
    words = re.findall(r"[a-z0-9']+", rest.lower())
    return bool(words) and all(word in _CONTACT_FILLER for word in words)



# A message can mention the work and still not be a request. A signature block
# names the sender, their number and their site; none of it asks for anything.
# So a message needs at least one word naming an action or a deliverable before
# it counts as a brief.
_REQUEST_WORDS = {
    "need", "needs", "needed", "want", "wants", "wanted", "looking", "look",
    "require", "requires", "required",
    "build", "built", "make", "create", "design", "redesign", "develop",
    "developing", "fix", "audit", "review", "write", "edit", "shoot", "film",
    "analyze", "analyse", "automate", "launch", "migrate", "update", "maintain",
    "optimize", "optimise", "improve", "translate", "convert", "setup", "install",
    "integrate", "connect", "scrape", "brand", "rebrand", "print", "photograph",
    "help", "quote", "hire", "interested", "planning", "hoping", "asking",
    "venum", "vendum", "kudu", "kudunga", "chahiye", "chaiye",
    "kavali", "kavale", "bhavo",
    # deliverables
    "site", "website", "web", "page", "pages", "landing", "app", "mobile",
    "android", "ios", "store", "shop", "ecommerce", "commerce", "portfolio",
    "blog", "dashboard", "bot", "tool", "portal", "automation", "video",
    "logo", "branding", "deck", "slides", "presentation", "brochure", "flyer",
    "poster", "photo", "photos", "photography", "report", "chart", "data",
    "seo", "ranking", "rankings", "traffic", "copy", "content", "email",
    "emails", "newsletter", "script", "workflow", "chatbot", "assistant",
    "security", "speed", "performance", "maintenance", "plugin", "theme",
    "wordpress", "shopify", "webflow", "figma", "prototype", "wireframe",
    "ui", "ux", "screen", "screens", "feature", "api", "backend", "frontend",
}


# Greetings, thanks and signature furniture. They are removed before the
# message is measured, so "hello sir, how are you?" or "hi hello vanakkam"
# cannot pass for a brief.
_PLEASANTRY = {
    "hi", "hii", "hiii", "hello", "helo", "hey", "hiya", "yo", "sup", "wassup",
    "vanakkam", "vanakam", "namaste", "namaskaram", "salaam", "salam",
    "assalamualaikum", "hola", "bonjour", "konnichiwa", "bye", "goodbye",
    "ok", "okay", "dear", "sir", "madam", "ma'am", "thanks", "thank",
    "regards", "regard", "sincerely", "best", "kindly", "greetings", "good",
    "morning", "afternoon", "evening", "how", "are", "you", "your", "yours",
    "is", "it", "going", "hope", "well", "doing", "fine", "founder", "ceo",
    "owner", "director", "manager", "proprietor", "mr", "mrs", "ms", "dr",
    "truly", "and", "the", "a", "an", "of", "to", "for", "from", "at",
}


_NON_ASCII_REQUEST_WORDS = (
    "வேண்டும்", "இணையதளம்", "செயலி", "வடிவமைப்பு",
    "चाहिए", "वेबसाइट", "ऐप",
)


def has_request(text: str) -> bool:
    """True when the message contains at least one action or deliverable word.

    Decided locally with no model call. Contact details and greetings
    (including non-English greetings like vanakkam and namaste) are stripped
    first so a footer, pleasantry, or arbitrary string cannot pass for a brief.
    """
    rest = _strip_contacts(text or "")
    if any(token in rest for token in _NON_ASCII_REQUEST_WORDS):
        return True
    words = [word for word in re.findall(r"[a-z']+", rest.lower()) if word not in _PLEASANTRY]
    return any(word in _REQUEST_WORDS for word in words)


# Words that describe a judgement rather than name a thing.
_QUALITY = {
    "modern", "contemporary", "stylish", "sleek", "clean", "minimal", "minimalist",
    "simple", "basic", "standard", "usual", "typical", "normal", "professional",
    "polished", "nice", "good", "great", "better", "best", "cool", "pretty",
    "beautiful", "attractive", "engaging", "interactive", "dynamic", "creative",
    "premium", "robust", "scalable", "flexible", "reasonable", "affordable",
    "cheap", "quality", "quick", "quickly", "fast", "faster", "soon", "speedy",
    "promptly", "urgent", "asap", "easy", "smooth", "seamless", "friendly",
    "proper", "properly", "appropriate", "decent", "suitable", "similar",
    "user-friendly", "mobile-friendly", "friendly", "responsive", "fresh",
    "sharp", "crisp", "elegant", "tasteful", "classy", "vibrant", "lively",
    "warm", "bold", "subtle", "lightweight", "powerful", "reliable", "stable",
    "high-quality", "on-brand", "impressive", "amazing", "awesome", "lovely",
    "pleasant", "appealing", "clean-looking", "slick", "flashy", "busy", "plain",
}

# Words that point at a topic without naming anything inside it.
_GENERIC = {
    "business", "businesses", "company", "companies", "brand", "project",
    "website", "websites", "site", "sites", "web", "page", "pages", "thing",
    "things", "stuff", "work", "product", "products", "service", "services",
    "customer", "customers", "client", "clients", "people", "person", "user",
    "users", "idea", "ideas", "look", "looks", "feel", "way", "kind", "sort",
    "type", "lot", "something", "anything", "everything", "nothing", "more",
    "line", "hand", "part", "bit", "sense", "level", "feature", "features",
    "content", "information", "info", "detail", "details", "need", "needs",
    "requirement", "requirements", "budget", "price", "cost", "money", "time",
    "load", "use", "make", "get", "add", "put", "keep", "go", "come", "help",
    "share", "bring", "let", "know", "think", "want", "like", "take", "give",
    "set", "run", "build", "create", "provide", "include", "ensure", "allow",
    "show", "tell", "send", "see", "try", "start", "finish", "deliver",
    "support", "handle", "manage", "test", "testing", "check", "review",
    "possible", "please", "thanks", "thank",
    "additional", "further", "other", "new", "old", "next", "last", "first",
    "own", "same", "different", "whole", "full", "real", "actual", "general",
    "overall", "main", "key", "basic", "small", "large", "big", "long", "short",
    "built", "made", "done", "sent", "given", "took", "taken", "wrote", "written",
    "ran", "kept", "brought", "spent", "paid", "chose", "chosen", "put", "cut",
    "found", "got", "gotten", "became", "began", "begun", "seen", "shown", "told",
    "asked", "called", "used", "added", "included", "provided", "needed", "wanted",
    "looking", "getting", "building", "making", "doing", "using", "adding",
    "including", "providing", "needing", "wanting", "having", "being",
}

_STOP = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being", "am",
    "to", "of", "for", "in", "on", "at", "by", "with", "from", "into", "onto",
    "and", "or", "but", "if", "as", "so", "than", "then", "that", "this",
    "these", "those", "it", "its", "we", "you", "i", "he", "she", "they",
    "them", "our", "your", "my", "us", "me", "his", "her", "their", "there",
    "here", "what", "which", "who", "whom", "whose", "when", "where", "why",
    "how", "can", "will", "would", "should", "could", "may", "might", "must",
    "do", "does", "did", "have", "has", "had", "not", "no", "yes", "very",
    "more", "most", "also", "just", "only", "too", "up", "out", "off", "down",
    "all", "any", "each", "both", "every", "such", "own", "same", "one",
    "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "about", "around", "like", "well", "now", "still", "even", "much", "many",
    "because", "while", "during", "after", "before", "again", "once",
    "don", "doesn", "didn", "isn", "aren", "wasn", "weren", "won", "wouldn",
    "couldn", "shouldn", "haven", "hasn", "hadn", "let",
}

_WORD = re.compile(r"[a-z0-9][a-z0-9'@._+#-]*")


def _base(word: str) -> str:
    """The word with a common suffix taken off, so a vocabulary entry written
    once covers its inflections: "thinking" -> "think", "properly" -> "proper"."""
    for suffix in ("ing", "ed", "ly", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def _in(word: str, vocabulary: set[str]) -> bool:
    return word in vocabulary or _base(word) in vocabulary


def _words(text: str) -> list[str]:
    return _WORD.findall((text or "").lower())


def _content_words(text: str) -> list[str]:
    """The words that carry meaning: no function words, and no contractions.

    "I'm thinking something minimal" is a judgement with nothing named, and it
    only reads that way once "I'm" stops counting as a thing.
    """
    out: list[str] = []
    for word in _words(text):
        head = word.split("'")[0]
        if word in _STOP or head in _STOP:
            continue
        out.append(word)
    return out


def _enumerates(span: str) -> bool:
    """Does the span name at least two specific items?

    A list of proper nouns or numbers settles "which pages" even when it is
    introduced by "a few": "a few key pages like Home, About, Services,
    Portfolio, and a Contact form" names the pages, so the count being open
    does not leave the answer open.
    """
    parts = re.split(r",|;|\band\b|\bor\b", span or "")
    specific = 0
    for part in parts:
        tokens = [token for token in re.findall(r"[A-Za-z][A-Za-z0-9'&.-]*|\d[\d,.]*", part or "")]
        for index, token in enumerate(tokens):
            if re.match(r"\d", token):
                specific += 1
                break
            if index > 0 and token[:1].isupper():
                specific += 1
                break
    return specific >= 2


def _quality_only(span: str) -> bool:
    """Is the span nothing but a judgement about how it should be?

    "modern", "nice and clean", "load fast", "budget friendly", "minimal and in
    line with our brand": a quality word and generic filler, and nothing that
    names a thing the builder could act on.
    """
    content = _content_words(span)
    if not content:
        return False
    if not any(_in(word, _QUALITY) for word in content):
        return False
    return all(_in(word, _QUALITY) or _in(word, _GENERIC) for word in content)


def _names_something(span: str) -> bool:
    """Does the span name a thing, rather than only talk about one?"""
    if re.search(r"\d", span or ""):
        return True
    if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+|https?://|\bwww\.", span or ""):
        return True
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9'&.-]*", span or "")
    for index, token in enumerate(tokens):
        if index > 0 and token[:1].isupper():
            return True
    return any(not _in(word, _QUALITY) and not _in(word, _GENERIC) for word in _content_words(span))


def _lexicon_says_vague(span: str) -> bool:
    return any(pattern.search(span) for pattern in _VAGUE_PATTERNS)


def vague_signal(span: str, context: str = "") -> tuple[bool, str]:
    """Is this wording too loose to build from, and which rule said so?

    The named rules come first, because they are about the shape of the
    sentence. The classifier and the lexicon answer only for a span that names
    nothing, so neither of them can knock down a sentence that states what the
    client wants.

    `context` is the client's sentence around the span. It is used for one
    thing only: an open count ("a few pages") is not open when the same
    sentence lists the pages behind it.
    """

    if not span:
        return False, "none"

    if _NUMERIC_ALTERNATIVE.search(span):
        return True, "numeric_alternative"

    # A stated value is an answer. A hedge around it changes how firm it is,
    # not whether the client gave one, so a span carrying a number, a price or
    # a duration is never vague however it is worded.
    if _VALUE.search(_strip_contacts(span)):
        return False, "value"
    if _ALTERNATIVE_OTHER.search(span):
        return True, "alternative"
    if _APPROXIMATE.search(span):
        return True, "approximate"
    if _OPEN_COUNT.search(span) and not (_enumerates(span) or _enumerates(context)):
        return True, "open_count"
    if _POSSIBILITY.search(span) and _VALUE.search(span):
        return True, "soft_value"
    if _quality_only(span):
        verdict = vagueness.is_vague(span)
        if verdict:
            return True, "classifier"
        if verdict is None and _lexicon_says_vague(span):
            return True, "lexicon"
        return True, "quality_only"
    if _names_something(span):
        return False, "named"
    if _enumerates(span):
        return False, "named"

    verdict = vagueness.is_vague(span)
    if verdict is not None:
        return verdict, "classifier"
    return _lexicon_says_vague(span), "lexicon"


def is_vague(span: str) -> bool:
    """Is this wording too loose to build from?"""
    return vague_signal(span)[0]


# --------------------------------------------------------------------------
# does the client's words settle this decision
# --------------------------------------------------------------------------

_SETTLES_KEYS = {"any", "all", "none", "named"}


def _validate_patterns(
    name: str,
    spec: Any,
    allowed: tuple[str, ...],
    pattern_keys: tuple[str, ...],
) -> list[str]:
    """A rule block is a small dict of pattern lists, and every pattern has to
    compile before the checklist it sits in is allowed to load."""
    if spec is None:
        return []
    if not isinstance(spec, dict):
        return [f"{name} must be an object"]
    problems: list[str] = []
    for key in spec:
        if key not in allowed:
            problems.append(f"{name} has unknown key {key}")
    for key in pattern_keys:
        value = spec.get(key)
        if value is None:
            continue
        if not isinstance(value, list) or not all(isinstance(entry, str) for entry in value):
            problems.append(f"{name}.{key} must be a list of patterns")
            continue
        for pattern in value:
            try:
                re.compile(pattern)
            except re.error as exc:
                problems.append(f"{name}.{key} has a bad pattern ({exc})")
    return problems


def validate_settles(spec: Any) -> list[str]:
    """A `settles` block has to be four kinds of list and compile."""
    problems = _validate_patterns("settles", spec, ("any", "all", "none", "named"), ("any", "all", "none"))
    if isinstance(spec, dict) and "named" in spec and not isinstance(spec["named"], bool):
        problems.append("settles.named must be true or false")
    return problems


def validate_attribute(spec: Any) -> list[str]:
    """An `attribute` block lists the words that name the attribute an item
    asks for. Only `any` is read."""
    return _validate_patterns("attribute", spec, ("any",), ("any",))


def validate_recover(spec: Any) -> list[str]:
    """A `recover` block lists the words whose sentence answers an item when
    the model quoted something that does not. Only `any` is read."""
    return _validate_patterns("recover", spec, ("any",), ("any",))


def _matches(pattern: str, text: str) -> bool:
    try:
        return re.search(pattern, text or "", re.IGNORECASE) is not None
    except re.error:
        return False


def names_attribute(span: str, spec: dict | None) -> bool:
    """Does the span name the attribute itself?

    An item that asks which fields a document needs is not answered by the
    document's name: "supplier invoices" names the thing a field list would be
    read from, not the fields. `attribute` lists the words that do answer it,
    and a span that carries none of them is not evidence for that item.

    The span alone is read, not the sentence around it, because the words in
    that sentence are what makes the mistake: "we get 200 supplier invoices a
    week by email" mentions email without saying that email is one of the
    fields wanted.

    An item with no `attribute` block asks nothing of the sort, so this never
    takes a span away from it.
    """
    if not spec:
        return True
    patterns = spec.get("any") or []
    if not patterns:
        return True
    return any(_matches(pattern, span) for pattern in patterns)


def recover_span(source_text: str, spec: dict | None) -> tuple[int, int] | None:
    """The sentence carrying words this decision is settled by, or None.

    A model returns one span per item, and a message can carry two things that
    bear on the same decision. Asked for visual direction, it can quote "warm
    and hand made" and leave the two reference sites the client also named
    unquoted. An item can list, in `recover`, the words that answer it; the
    engine then looks for those words itself and answers on the sentence that
    holds them. The earliest match wins, so the first reference in the message
    is the one quoted.
    """
    patterns = (spec or {}).get("any") or []
    earliest: int | None = None
    for pattern in patterns:
        try:
            match = re.search(pattern, source_text or "", re.IGNORECASE)
        except re.error:
            continue
        if match and (earliest is None or match.start() < earliest):
            earliest = match.start()
    if earliest is None:
        return None
    return _sentence_bounds(source_text, earliest, earliest + 1)


def settles(span: str, sentence: str, spec: dict | None) -> bool:
    """Do these words answer the decision, or only touch it?

    The span is the model's quote. The sentence is the client's own sentence
    around it, used because a model often quotes the two words it is sure of
    out of a sentence that settles the decision.

    `none` is checked against the span only: a word that reopens the answer has
    to be in the words the model chose.
    """
    if not spec:
        return True
    for pattern in spec.get("none") or []:
        if _matches(pattern, span):
            return False
    for pattern in spec.get("all") or []:
        if not _matches(pattern, span) and not _matches(pattern, sentence):
            return False
    any_patterns = spec.get("any") or []
    if any_patterns and not any(_matches(pattern, span) or _matches(pattern, sentence)
                                for pattern in any_patterns):
        return False
    if spec.get("named") and not _names_something(span):
        return False
    return True


def _sentence_bounds(text: str, start: int, end: int) -> tuple[int, int]:
    """The offsets of the client's sentence around a span.

    The sentence is the unit a decision is read in, because a model often
    quotes two words out of a sentence that says more, and because a recovered
    span has to be quoted back to the client as they wrote it.

    A full stop only ends a sentence when a space follows it, so the stops
    inside a domain ("monsieurbakery.com") or a decimal stay where they are.
    """
    left = start
    while left > 0:
        char = text[left - 1]
        if char == "\n" or (char in ".!?" and (left >= len(text) or text[left].isspace())):
            break
        left -= 1
    right = end
    while right < len(text):
        char = text[right]
        if char == "\n":
            right += 1
            break
        if char in ".!?" and (right + 1 >= len(text) or text[right + 1].isspace()):
            right += 1
            break
        right += 1
    while left < right and text[left].isspace():
        left += 1
    while right > left and text[right - 1].isspace():
        right -= 1
    return (left, right)


def _sentence_around(text: str, start: int, end: int) -> str:
    left, right = _sentence_bounds(text, start, end)
    return text[left:right]


# --------------------------------------------------------------------------
# quoting the client
# --------------------------------------------------------------------------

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


# --------------------------------------------------------------------------
# the decision
# --------------------------------------------------------------------------

def _recovered(source_text: str, item: dict) -> tuple[int, int] | None:
    """The span to answer on when the model's quote did not settle the item.

    A recovered span has to pass every check the model's own quote had to
    pass: it must name the attribute when the item asks for one, must not be
    vague in its own right, and must settle the decision. A message with no
    such sentence recovers nothing, so a row the model quoted badly stays
    Unclear rather than being talked into Confirmed.
    """
    bounds = recover_span(source_text, item.get("recover"))
    if bounds is None:
        return None
    if bounds[1] - bounds[0] > MAX_SPAN_CHARS:
        return None
    recovered = source_text[bounds[0]:bounds[1]]
    if _only_contact(recovered):
        return None
    if not names_attribute(recovered, item.get("attribute")):
        return None
    if vague_signal(recovered, recovered)[0]:
        return None
    if not settles(recovered, recovered, item.get("settles")):
        return None
    return bounds


def decide(
    source_text: str,
    span: Any,
    vague_flag: bool,
    item: dict | None = None,
) -> tuple[str, tuple[int, int] | None, bool, str]:
    """The decision, plus which rule was consulted.

    Returns (status, offsets, vague, signal).
    """
    offsets = find_span(source_text, span)
    if offsets is None:
        return (MISSING, None, False, "none")
    matched = source_text[offsets[0]:offsets[1]]
    # A phone number or an address says how to reach the client, not what they
    # want built, so it settles nothing.
    if _only_contact(matched):
        return (MISSING, None, False, "contact_only")
    sentence = _sentence_around(source_text, offsets[0], offsets[1])
    item = item or {}

    # An item that asks for an attribute of a thing is not answered by the
    # thing's own name, so those words are not evidence and the row is Missing
    # rather than Unclear. The client named the object, not the answer.
    if not names_attribute(matched, item.get("attribute")):
        return (MISSING, None, False, "attribute_unnamed")

    code_vague, signal = vague_signal(matched, sentence)
    vague = bool(vague_flag) or code_vague
    if not vague and not settles(matched, sentence, item.get("settles")):
        vague, signal = True, "not_settled"
    if not vague:
        return (CONFIRMED, offsets, False, signal)

    # The quote does not settle the item. The message may still hold the words
    # that do, in a sentence the model passed over, so the item gets one more
    # look before the row is left open.
    recovered = _recovered(source_text, item)
    if recovered is not None:
        return (CONFIRMED, recovered, False, "recovered")
    return (UNCLEAR, offsets, True, signal)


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

        status, offsets, vague, signal = decide(source_text, raw_span, model_vague, item)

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
            "label": item.get("label", ""),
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

    # Which rule actually decided the vague rows, and whether the trained
    # classifier was loaded at all. Reported, never used to set a status.
    signals: dict[str, int] = {
        "classifier": 0, "lexicon": 0, "numeric_alternative": 0,
        "alternative": 0, "approximate": 0, "open_count": 0,
        "soft_value": 0, "quality_only": 0, "not_settled": 0,
    }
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
