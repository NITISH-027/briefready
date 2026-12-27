"""Property-based tests for api/status_engine.py using Hypothesis."""

from __future__ import annotations

import string
from hypothesis import HealthCheck, assume, given, settings, strategies as st

from api import status_engine

# Rich alphabet including ASCII, unicode, emoji, RTL, tabs, newlines, zero-width chars.
_EXTRA_CHARS = (
    "éèêëüößİı₹€£¥"
    "مرحباשלום"
    "日本語한국어"
    "🎂🚀✅"
    "\t\r\n \u00a0\u200b\u200c\u200d\ufeff"
)
_ALPHABET = string.ascii_letters + string.digits + string.punctuation + _EXTRA_CHARS

text_strategy = st.text(alphabet=_ALPHABET, min_size=0, max_size=250)
non_empty_source = st.text(alphabet=_ALPHABET, min_size=1, max_size=250)
huge_text = st.text(alphabet=string.ascii_letters + " \n", min_size=401, max_size=600)
full_paste_text = st.text(alphabet=string.ascii_letters + " \n₹,.!", min_size=8000, max_size=8000)

DUMMY_CHECKLIST = {
    "id": "prop_test",
    "label": "Property Test",
    "sections": [{"id": "A", "title": "Main"}],
    "items": [
        {
            "id": "A1",
            "section": "A",
            "decision": "Test decision",
            "default": "Default value",
            "question": "What?",
        }
    ],
}


@settings(max_examples=300, deadline=None)
@given(source=text_strategy, span=text_strategy)
def test_offsets_always_within_source_and_match_normalised(source: str, span: str):
    offsets = status_engine.find_span(source, span)
    if offsets is None:
        return
    start, end = offsets
    assert 0 <= start < end <= len(source)
    matched = source[start:end]
    needle = span.strip()
    norm_matched, _ = status_engine.normalise(matched)
    norm_needle, _ = status_engine.normalise(needle)
    assert norm_matched.strip() == norm_needle.strip()


@settings(max_examples=300, deadline=None)
@given(source=text_strategy, marker=st.text(alphabet=string.ascii_lowercase, min_size=8, max_size=16))
def test_absent_span_returns_no_offsets(source: str, marker: str):
    absent = f"__ABSENT_{marker}_XYZ__"
    if absent.lower() in source.lower():
        return
    assert status_engine.find_span(source, absent) is None
    status, offsets, _vague, _sig = status_engine.decide(source, absent, False)
    assert offsets is None
    assert status == status_engine.MISSING


@settings(max_examples=300, deadline=None)
@given(data=st.data())
def test_case_and_whitespace_variants_keep_valid_original_offsets(data):
    prefix = data.draw(st.text(alphabet=string.ascii_letters + " \t\n", min_size=0, max_size=20))
    core = data.draw(st.text(alphabet=string.ascii_letters + string.digits + " ", min_size=2, max_size=30))
    suffix = data.draw(st.text(alphabet=string.ascii_letters + " \t\n", min_size=0, max_size=20))
    if not core.strip():
        return
    source = f"{prefix}{core}{suffix}"
    # Flip case and collapse/expand whitespace in the query span.
    variant = "  ".join(core.strip().split()).swapcase()
    offsets = status_engine.find_span(source, variant)
    if offsets is not None:
        start, end = offsets
        assert 0 <= start < end <= len(source)
        norm_matched, _ = status_engine.normalise(source[start:end])
        norm_variant, _ = status_engine.normalise(variant)
        assert norm_matched.strip() == norm_variant.strip()


@settings(max_examples=300, deadline=None)
@given(source=text_strategy, span=text_strategy, vague=st.booleans())
def test_no_input_raises_in_find_span_or_evaluate(source: str, span: str, vague: bool):
    offsets = status_engine.find_span(source, span)
    res = status_engine.evaluate(
        source,
        DUMMY_CHECKLIST,
        [{"id": "A1", "span": span, "vague": vague}],
    )
    row = res["rows"][0]
    if offsets is None:
        assert row["status"] == status_engine.MISSING
        assert row["span_start"] is None and row["span_end"] is None
    else:
        assert row["status"] in (
            status_engine.CONFIRMED,
            status_engine.UNCLEAR,
            status_engine.MISSING,
        )


@settings(max_examples=300, deadline=None)
@given(chunk=st.text(alphabet=string.ascii_letters + " \n₹,.!", min_size=10, max_size=80))
def test_8000_char_source_never_raises(chunk: str):
    source = (chunk * ((8000 // len(chunk)) + 1))[:8000]
    assert len(source) == 8000
    needle = source[100:120]
    offsets = status_engine.find_span(source, needle)
    if needle.strip():
        assert offsets is not None
        assert 0 <= offsets[0] < offsets[1] <= len(source)
    else:
        assert offsets is None


@settings(max_examples=300, deadline=None)
@given(span=huge_text)
def test_span_over_400_chars_is_never_accepted(span: str):
    assume(len(span.strip()) > status_engine.MAX_SPAN_CHARS)
    source = f"intro {span} outro"
    assert status_engine.find_span(source, span) is None
    res = status_engine.evaluate(
        source,
        DUMMY_CHECKLIST,
        [{"id": "A1", "span": span, "vague": False}],
    )
    assert res["rows"][0]["status"] == status_engine.MISSING
    assert res["rows"][0]["span_start"] is None
    assert res["rows"][0]["span_end"] is None
