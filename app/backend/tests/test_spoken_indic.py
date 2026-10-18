"""Hindi and Marathi at the counter: number words, and Devanagari script as a speech engine returns it."""
from rxpharma.contexts.inventory.indic import fold_hundreds, to_latin_tokens, transliterate
from rxpharma.contexts.inventory.spoken import merge_numbers, parse_request
from rxpharma.contracts.envelopes import Query


def _interpret(seeded, text):
    return seeded["query_bus"].dispatch(Query(name="inventory.interpretSpoken", params={"text": text})).data


# ---- numbers ---------------------------------------------------------------------------------

def test_hindi_and_marathi_numbers_above_ten_are_single_words():
    assert merge_numbers("gyarah".split()) == ["11"]           # Hindi
    assert merge_numbers("pandrah".split()) == ["15"]
    assert merge_numbers("akra".split()) == ["11"]             # Marathi
    assert merge_numbers("pandhra".split()) == ["15"]
    assert merge_numbers("pachvis".split()) == ["25"]


def test_hundreds_are_said_with_sau():
    assert merge_numbers("paanch sau".split()) == ["500"]
    assert merge_numbers("chhe sau pachas".split()) == ["650"]
    assert merge_numbers("do sau pachas".split()) == ["250"]
    assert merge_numbers("chhe pachas".split()) == ["650"]      # "six fifty", as English speakers say it
    assert fold_hundreds(["6", "sau", "50"]) == ["650"]


def test_english_numbers_still_read_as_before():
    assert merge_numbers("six hundred fifty".split()) == ["650"]
    assert merge_numbers("twenty five".split()) == ["25"]
    assert merge_numbers("teen patte".split()) == ["3", "patte"]


# ---- script ----------------------------------------------------------------------------------

def test_devanagari_brand_names_are_read_by_sound():
    assert transliterate("डोलो") == "dolo"
    assert transliterate("क्रोसिन") == "krosin"
    assert transliterate("कमल") == "kamal"                     # no vowel is spoken after the last consonant


def test_devanagari_digits_numbers_units_and_give_become_the_words_the_parser_knows():
    assert to_latin_tokens("डोलो ६५० दो पत्ते") == ["dolo", "650", "2", "patte"]
    assert to_latin_tokens("छह सौ पचास") == ["650"]
    assert to_latin_tokens("पंद्रह गोली") == ["15", "goli"]


def test_requests_in_devanagari_and_marathi_have_the_same_meaning_as_english():
    for text in ("dolo 650 two strips", "डोलो ६५० दो पत्ते", "dolo 650 don patte", "dolo chhe sau pachas do patte"):
        r = parse_request(text)
        assert (r.name, r.qty, r.unit) == ("dolo 650", 2, "strip"), text


def test_give_is_not_the_number_two_in_devanagari_either():
    r = parse_request("डोलो ६५० दे दो")
    assert (r.name, r.qty) == ("dolo 650", 1)


def test_marathi_quantities_above_ten(seeded):
    r = parse_request("dolo 650 pandrah patte")
    assert (r.name, r.qty, r.unit) == ("dolo 650", 15, "strip")
    r = parse_request("mala dolo 650 don patte pahije")
    assert (r.name, r.qty) == ("dolo 650", 2)


def test_a_devanagari_request_finds_the_product(seeded):
    res = _interpret(seeded, "डोलो 650 दो पत्ते")
    assert (res["decision"], res["qty"], res["unit"]) == ("add", 2, "strip")
    assert res["candidates"][0]["brand"].startswith("Dolo")


def test_a_devanagari_near_miss_is_offered_never_added(seeded):
    res = _interpret(seeded, "डोलु 650")
    assert res["decision"] == "choose_product"
    assert res["candidates"][0]["brand"].startswith("Dolo")
