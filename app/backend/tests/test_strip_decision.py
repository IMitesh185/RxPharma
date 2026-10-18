"""Deciding which shelf batch a photographed strip is.

The reader's own transcription is covered in ``test_strip_reader``; what is tested
here is the judgement built on top of it — that narrowing to one medicine makes a
bad read survivable, and that expiry does the work the frozen design gives it.

The dangerous outcome is not a refusal, it is a silent wrong answer, so most of
these assert that something is *flagged* rather than that something is matched.
"""
from __future__ import annotations

from rxpharma.contexts.receiving.strip import (
    Candidate,
    StripRead,
    decide,
    same_month,
)


def _shelf(*pairs: tuple[str, str]) -> list[Candidate]:
    return [
        Candidate(batch_id=f"b{i}", batch_no=no, exp=exp, qty=10)
        for i, (no, exp) in enumerate(pairs)
    ]


def test_a_mangled_read_suggests_a_batch_but_requires_review():
    # OCR turned 5 into S and swapped a digit; the alternatives look nothing like it.
    shelf = _shelf(("GC25399A", "2028-04-30"), ("OB6003", "2028-03-31"), ("TMF26091", "2028-04-30"))
    out = decide(StripRead(batch="GC2S399A", exp="04/28"), shelf)
    assert out.verdict == "check"
    assert out.batch_no == "GC25399A"
    assert out.expiry_agrees == "yes"


def test_punctuation_is_not_part_of_the_batch():
    shelf = _shelf(("T-19526V", "2027-12-31"))
    out = decide(StripRead(batch="T19526V", exp="12/27"), shelf)
    assert out.verdict == "confident"
    assert out.batch_id == "b0"


def test_a_batch_that_is_not_on_the_shelf_is_refused_not_guessed():
    shelf = _shelf(("GC25399A", "2028-04-30"), ("OB6003", "2028-03-31"))
    out = decide(StripRead(batch="ZZ99188Q", exp="01/29"), shelf)
    assert out.verdict == "unmatched"
    assert out.batch_no == ""


def test_expiry_separates_two_batches_that_read_alike():
    # One character apart: the print alone cannot decide, but the months differ.
    shelf = _shelf(("SIE2452A", "2027-06-30"), ("SIE2453A", "2028-01-31"))
    out = decide(StripRead(batch="SIE2453A", exp="01/28"), shelf)
    assert out.verdict == "confident"
    assert out.batch_no == "SIE2453A"
    assert "exact batch and expiry" in out.reason


def test_look_alike_batches_sharing_an_expiry_are_refused():
    shelf = _shelf(("SIE2452A", "2027-06-30"), ("SIE2453A", "2027-06-30"))
    out = decide(StripRead(batch="SIE245?A", exp="06/27"), shelf)
    assert out.verdict == "ambiguous"


def test_a_matching_batch_with_a_different_expiry_is_flagged_loudly():
    """The case the whole design exists for: the batch scores well but the strip's
    expiry disagrees, which is what a wrongly supplied batch looks like."""
    shelf = _shelf(("GC25399A", "2028-04-30"))
    out = decide(StripRead(batch="GC25399A", exp="11/26"), shelf)
    assert out.verdict == "check"
    assert out.expiry_agrees == "no"


def test_a_batch_alone_is_never_enough():
    # Two fields must agree; an unread expiry is not agreement.
    shelf = _shelf(("GC25399A", "2028-04-30"))
    out = decide(StripRead(batch="GC25399A", exp=""), shelf)
    assert out.verdict == "check"
    assert out.expiry_agrees == "unknown"


def test_nothing_readable_and_nothing_stocked_are_different_answers():
    empty = decide(StripRead(batch="GC25399A", exp="04/28"), [])
    assert empty.verdict == "unmatched" and "in stock" in empty.reason

    blind = decide(StripRead(batch="", exp="04/28"), _shelf(("GC25399A", "2028-04-30")))
    assert blind.verdict == "unmatched" and "off the strip" in blind.reason


def test_expiry_months_compare_across_the_formats_they_are_written_in():
    assert same_month("03/27", "2027-03-31") is True
    assert same_month("MAR 2027", "2027-03-01") is True
    assert same_month("03/27", "2027-04-30") is False
    # Unknown is not disagreement — the two-field rule depends on telling them apart.
    assert same_month("", "2027-03-31") is None
    assert same_month("03/27", "") is None


def test_unknown_batch_cannot_become_the_only_recorded_batch():
    shelf = _shelf(("AB1234", "2028-04-30"))
    out = decide(StripRead(batch="ZZ9999", exp="04/28"), shelf)
    assert out.verdict == "unmatched"
    assert out.batch_id == ""


def test_nearby_unrecorded_batch_with_same_expiry_needs_review():
    shelf = _shelf(("AB1234", "2028-04-30"))
    out = decide(StripRead(batch="AB1235", exp="04/28"), shelf)
    assert out.verdict == "check"
    assert out.batch_no == "AB1234"


def test_expiry_cannot_certify_a_fuzzy_tie():
    shelf = _shelf(("SIE2452A", "2027-06-30"), ("SIE2453A", "2028-01-31"))
    out = decide(StripRead(batch="SIE2454A", exp="01/28"), shelf)
    assert out.verdict == "check"
    assert out.batch_no == "SIE2453A"


def test_duplicate_stock_records_require_manual_selection():
    shelf = _shelf(("AB1234", "2028-04-30"), ("AB1234", "2028-04-30"))
    out = decide(StripRead(batch="AB1234", exp="04/28"), shelf)
    assert out.verdict == "ambiguous"
    assert out.batch_id == ""


def test_exact_batch_can_be_selected_despite_a_nearby_batch():
    shelf = _shelf(("AB1234", "2028-04-30"), ("AB1235", "2028-04-30"))
    out = decide(StripRead(batch="AB1235", exp="04/28"), shelf)
    assert out.verdict == "confident"
    assert out.batch_id == "b1"
