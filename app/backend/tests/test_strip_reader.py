"""Reading real medicine strips, and matching them to the bill.

Every OVERPRINT below is transcribed from an actual strip photographed at the
pharmacy - eight manufacturers, black ink and blue, printed along the strip and
across it. They are the regression set: no two write the batch, the expiry or the
price the same way, and the reader has to survive all of them.
"""
from __future__ import annotations

from rxpharma.contexts.receiving.strip import match_batch, read_strip

# (name, overprint exactly as printed)
_REAL_STRIPS = [
    ("Glimith 1", "B.NO. HTN109A   MFG. 01/21   EXP. 12/23\n"
                  "M.R.P.Rs.34.20 PER 10 TABS.INCL.OF ALL TAXES"),
    ("Ciprodac 250", "B.NO.16011 MFG.JUN.2016 EXP.MAY 2019 "
                     "M.R.P.Rs.17.01 PER 10 TABLETS (INCL.OF ALL TAXES) M.L.NO.G/1500"),
    ("Levolin 1", "B.NO.SA73310 MFD.JUL.17 EXP.JUN.19 "
                  "A.S.P RS.9.78 FOR 10 TABS (INCL. OF ALL TAXES)"),
    ("Dytor 10", "B.NO BA7390I MFD:NOV:17 EXP:OCT:20 "
                 "M.R.P Rs.58.00 FOR 15 TABS (INCL.OF ALL TAXES)"),
    ("Waklert 150", "B. No.: SIE2452A\nMfg. Dt.: 03/2023\nExp. Dt.: 07/2025\n"
                    "M.R.P. Rs. 355-00 (Incl. of all taxes) per 10 Tablets"),
    ("AD-100", "B.No.GC25399A M.R.P. Rs.128.00 MFG. MAY 2025 PER 10 CAPSULES "
               "EXP.APR.2028 INCL.OF ALL TAXES"),
    ("Amaryl M 1", "MRP for 20 TABS.\nRs.302.97  INCLUSIVE OF ALL TAXES\n"
                   "B.No.6GAF409 MFD.01/26 EXP.12/28"),
]

_EXPECTED = {
    #              batch        exp      mrp(paise)  pack
    "Glimith 1":   ("HTN109A",  "12/23",  3420,  "10 TABS"),
    "Ciprodac 250": ("16011",   "05/19",  1701,  "10 TABLETS"),
    "Levolin 1":   ("SA73310",  "06/19",   978,  "10 TABS"),
    "Dytor 10":    ("BA7390I",  "10/20",  5800,  "15 TABS"),
    "Waklert 150": ("SIE2452A", "07/25", 35500,  "10 TABLETS"),
    "AD-100":      ("GC25399A", "04/28", 12800,  "10 CAPSULES"),
    "Amaryl M 1":  ("6GAF409",  "12/28", 30297,  "20 TABS"),
}


def test_every_real_strip_is_read():
    """Eight manufacturers, eight layouts, one reader. Nothing is read by position -
    the label is found and the value taken from beside it."""
    for name, overprint in _REAL_STRIPS:
        got = read_strip(overprint)
        batch, exp, mrp, pack = _EXPECTED[name]
        assert (got.batch, got.exp, got.mrp, got.pack) == (batch, exp, mrp, pack), name


def test_expiry_survives_every_printed_format():
    """MM/YY, MMM YYYY, MMM.YY and MMM:YY all appear on real stock, and the
    manufacturing date must never be mistaken for the expiry."""
    assert read_strip("EXP. 12/23").exp == "12/23"
    assert read_strip("EXP.MAY 2019").exp == "05/19"
    assert read_strip("EXP:OCT:20").exp == "10/20"
    assert read_strip("Exp. Dt.: 07/2025").exp == "07/25"
    got = read_strip("MFG.JUN.2016 EXP.MAY 2019")
    assert (got.mfg, got.exp) == ("06/16", "05/19")


def test_price_label_and_hyphen_decimal():
    """Some strips say A.S.P instead of M.R.P, and some print the decimal point as
    a hyphen. Both are real, and both are money."""
    assert read_strip("A.S.P RS.9.78 FOR 10 TABS").mrp == 978
    assert read_strip("M.R.P. Rs. 355-00 per 10 Tablets").mrp == 35500
    assert read_strip("MRP for 20 TABS. Rs.302.97").mrp == 30297   # label and value not adjacent


def test_a_clean_read_matches_its_bill_line():
    candidates = ["TMF26091", "OB6003", "GC25399A", "T-19526V"]
    m = match_batch("GC25399A", candidates)
    assert m.verdict == "confident" and m.batch == "GC25399A"


def test_a_poor_read_still_resolves_against_a_closed_set():
    """This is the whole idea: OCR returns the WRONG string, and because the bill
    named the only possibilities, the right batch is still identified."""
    candidates = ["TMF26091", "OB6003", "GC25399A", "T-19526V"]
    for mangled in ("GC2S399A", "6C25399A", "GC25399"):
        m = match_batch(mangled, candidates)
        assert m.verdict == "confident" and m.batch == "GC25399A", mangled


def test_punctuation_noise_does_not_break_a_match():
    """OCR drops and invents dots and dashes constantly; a batch is its letters
    and digits."""
    assert match_batch("T19526V", ["T-19526V", "OB6003"]).batch == "T-19526V"


def test_a_batch_that_is_not_on_the_bill_is_flagged():
    """The legally dangerous case - a distributor slipping in a different batch -
    matches nothing, so it surfaces instead of being quietly absorbed."""
    m = match_batch("XYZ456", ["TMF26091", "OB6003", "GC25399A"])
    assert m.verdict == "unmatched" and m.batch == ""


def test_two_similar_batches_are_refused_rather_than_guessed():
    """When the bill itself holds look-alike batches, a noisy read cannot separate
    them - so the system declines to choose instead of inventing confidence. An
    EXACT read of one of them is still confident; it is the doubt that is refused."""
    m = match_batch("AB8234", ["AB1234", "AB9234"])       # the 3rd character is lost
    assert m.verdict == "ambiguous"
    assert m.runner_up > 0.7                              # the runner-up really is that close
    assert match_batch("AB1234", ["AB1234", "AB9234"]).verdict == "confident"


def test_reading_and_matching_together_on_a_real_strip():
    """End to end: the AD-100 overprint, against the AMI bill's four batches."""
    overprint = dict(_REAL_STRIPS)["AD-100"]
    got = read_strip(overprint)
    m = match_batch(got.batch, ["TMF26091", "OB6003", "GC25399A", "T-19526V"])
    assert m.verdict == "confident" and m.batch == "GC25399A"
    assert got.exp == "04/28" and got.mrp == 12800      # agrees with the bill line
