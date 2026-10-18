"""Counter requests by voice or text: product from this shop's own stock, and which batch.

The matcher never adds on a guess: only an exact brand is `add`, a near-miss is a choice,
and a product with more than one saleable batch always comes back as `batchChoice: "choose"`
(there is no expiry-order default)."""
from rxpharma.contexts.inventory.spoken import match_batch, merge_numbers, parse_request, spoken_alnum
from rxpharma.contracts.envelopes import Query


def _interpret(seeded, text):
    return seeded["query_bus"].dispatch(Query(name="inventory.interpretSpoken", params={"text": text})).data


def _match(seeded, med_id, heard):
    return seeded["query_bus"].dispatch(
        Query(name="inventory.matchSpokenBatch", params={"medId": med_id, "heard": heard})).data


# ---- parsing (no database) -------------------------------------------------------------------

def test_number_words_become_digits():
    assert merge_numbers("six hundred fifty".split()) == ["650"]
    assert merge_numbers("six fifty".split()) == ["650"]
    assert merge_numbers("twenty five".split()) == ["25"]
    assert merge_numbers("teen patte".split()) == ["3", "patte"]


def test_quantity_and_unit_are_taken_out_of_the_name():
    r = parse_request("dolo 650 two strips")
    assert (r.name, r.qty, r.unit) == ("dolo 650", 2, "strip")
    r = parse_request("give me three strips of crocin 650")
    assert (r.name, r.qty, r.unit) == ("crocin 650", 3, "strip")
    r = parse_request("teen patte dolo")
    assert (r.name, r.qty, r.unit) == ("dolo", 3, "strip")


def test_hindi_give_is_not_the_number_two():
    r = parse_request("alprax 0.5 de do")
    assert (r.name, r.qty) == ("alprax 0.5", 1)


def test_two_numbers_make_the_last_one_the_quantity():
    r = parse_request("crocin 650 three")
    assert (r.name, r.qty) == ("crocin 650", 3)


def test_a_lone_trailing_number_is_left_for_the_match_to_decide():
    r = parse_request("dolo 650")
    assert (r.name, r.maybe_qty) == ("dolo 650", None)   # 650 is too large to be a count
    assert parse_request("dolo 2").maybe_qty == 2


# ---- product ---------------------------------------------------------------------------------

def test_exact_brand_is_added_and_a_strength_is_not_taken_for_a_quantity(seeded):
    res = _interpret(seeded, "dolo 650")
    assert res["decision"] == "add"
    assert res["qty"] == 1
    assert res["candidates"][0]["brand"].startswith("Dolo")


def test_spoken_quantity_and_unit(seeded):
    res = _interpret(seeded, "dolo 650 two strips")
    assert (res["decision"], res["qty"], res["unit"]) == ("add", 2, "strip")


def test_a_lone_number_that_is_not_a_strength_is_the_quantity(seeded):
    res = _interpret(seeded, "dolo 2")
    assert res["decision"] == "add"
    assert res["qty"] == 2


def test_a_misheard_brand_is_offered_never_added(seeded):
    res = _interpret(seeded, "dolu 650")
    assert res["decision"] == "choose_product"
    assert res["candidates"][0]["brand"].startswith("Dolo")


def test_a_molecule_names_several_medicines_so_it_is_a_choice(seeded):
    res = _interpret(seeded, "paracetamol 650")
    assert res["decision"] == "choose_product"
    assert len(res["candidates"]) >= 2


def test_among_equally_good_names_what_is_on_the_rack_comes_first(seeded):
    res = _interpret(seeded, "paracetamol 650")
    assert res["decision"] == "choose_product"
    best = res["candidates"][0]["score"]
    near = [c for c in res["candidates"] if c["score"] >= best - 0.05]
    assert [c["inStock"] for c in near] == sorted((c["inStock"] for c in near), reverse=True)


def test_out_of_stock_brand_is_not_added(seeded):
    res = _interpret(seeded, "calpol")
    assert res["decision"] == "out_of_stock"
    assert res["candidates"][0]["inStock"] is False


def test_an_order_line_for_something_out_of_stock_still_reads_its_quantity(seeded):
    """Ordering uses the same reading as selling, and what is out of stock is just what is ordered."""
    bare = _interpret(seeded, "calpol")["candidates"][0]
    pack = bare["packSize"]
    res = _interpret(seeded, "calpol ten strips")
    assert res["decision"] == "out_of_stock"
    [line] = res["candidates"][0]["plan"]["lines"]
    assert (line["qty"], line["unit"], line["base"], line["error"]) == (10, "strip", 10 * pack, None)
    assert _interpret(seeded, "calpol twenty tablets")["candidates"][0]["plan"]["lines"][0]["base"] == 20
    assert _interpret(seeded, "calpol")["candidates"][0]["plan"]["lines"][0]["base"] == pack       # no quantity said: one strip
    assert _interpret(seeded, "calpol 3 boxes")["candidates"][0]["plan"]["lines"][0]["error"]      # a box of an unknown size is refused


def test_nothing_recognisable_is_no_match(seeded):
    assert _interpret(seeded, "")["decision"] == "no_match"
    assert _interpret(seeded, "xyzzy")["decision"] == "no_match"


def test_scheduled_medicine_carries_its_schedule(seeded):
    cand = _interpret(seeded, "alprax")["candidates"][0]
    assert cand["schedule"] == "h1"          # the counter keeps the patient + prescriber step


# ---- batch -----------------------------------------------------------------------------------

def test_more_than_one_batch_must_be_chosen_not_picked_for_you(seeded):
    cand = _interpret(seeded, "dolo 650")["candidates"][0]
    assert cand["batchChoice"] == "choose"
    assert len(cand["batches"]) == 2
    assert not any(key in cand for key in ("batchId", "selectedBatch", "defaultBatch"))


def test_a_single_batch_is_implied(seeded):
    cand = _interpret(seeded, "alprax")["candidates"][0]
    assert cand["batchChoice"] == "single"
    assert len(cand["batches"]) == 1


def test_batch_carries_a_short_label_for_the_buttons(seeded):
    batches = _interpret(seeded, "dolo 650")["candidates"][0]["batches"]
    assert {b["tail"] for b in batches} == {"2405", "2411"}
    assert all(b["label"].startswith(b["tail"]) for b in batches)


def test_spoken_batch_characters():
    assert spoken_alnum("eleven forty two") == "1142"
    assert spoken_alnum("one one four two") == "1142"
    assert spoken_alnum("double one four two") == "1142"
    assert spoken_alnum("b e c one one four two") == "BEC1142"
    assert spoken_alnum("the batch number is 1142") == "1142"


def test_spoken_batch_picks_the_one_it_names(seeded):
    dolo = _interpret(seeded, "dolo 650")["candidates"][0]["productId"]
    got = _match(seeded, dolo, "two four one one")
    assert got["reason"] == "unique" and got["candidates"][0]["tail"] == "2411"
    got = _match(seeded, dolo, "twenty four oh five")
    assert got["reason"] == "unique" and got["candidates"][0]["tail"] == "2405"


def test_spoken_batch_that_fits_two_is_ambiguous_not_guessed(seeded):
    dolo = _interpret(seeded, "dolo 650")["candidates"][0]["productId"]
    got = _match(seeded, dolo, "twenty four")
    assert got["reason"] == "ambiguous" and got["batchId"] is None
    assert len(got["candidates"]) == 2


def test_spoken_batch_that_fits_none_is_none(seeded):
    dolo = _interpret(seeded, "dolo 650")["candidates"][0]["productId"]
    got = _match(seeded, dolo, "nine nine nine")
    assert got["reason"] == "none" and got["batchId"] is None


def test_match_batch_on_real_world_numbers_that_share_a_prefix():
    batches = [{"batchId": "a", "batchNo": "BEC1142"}, {"batchId": "b", "batchNo": "BEC1191"}]
    assert match_batch("one one four two", batches)["batchId"] == "a"
    assert match_batch("ninety one", batches)["batchId"] == "b"
    assert match_batch("b e c one one", batches)["reason"] == "ambiguous"   # shared prefix alone cannot tell them apart


_PACKS = [
    {"batchId": "a", "batchNo": "BEC1142", "mrp": 3592, "exp": "2028-04-30"},
    {"batchId": "b", "batchNo": "BEC1191", "mrp": 3592, "exp": "2028-06-30"},
    {"batchId": "c", "batchNo": "XYZ7777", "mrp": 4100, "exp": "2027-04-30"},
]


def test_a_batch_can_be_named_by_what_is_printed_on_the_pack():
    assert match_batch("mrp forty one", _PACKS)["batchId"] == "c"
    assert match_batch("41 rupees", _PACKS)["batchId"] == "c"
    assert match_batch("\u20b941", _PACKS)["batchId"] == "c"
    assert match_batch("expiry june 2028", _PACKS)["batchId"] == "b"
    assert match_batch("06/28", _PACKS)["batchId"] == "b"
    assert match_batch("exp 06-2028", _PACKS)["batchId"] == "b"
    assert match_batch("mrp 35.92 exp april 28", _PACKS)["batchId"] == "a"
    assert match_batch("mrp thirty five ninety two june 28", _PACKS)["batchId"] == "b"


def test_when_the_pack_details_fit_several_batches_they_are_all_offered():
    got = match_batch("mrp 35", _PACKS)
    assert got["reason"] == "ambiguous" and {b["batchId"] for b in got["candidates"]} == {"a", "b"}
    both = match_batch("april", _PACKS)                  # a month with no year fits two batches, one in each year
    assert both["reason"] == "ambiguous" and {b["batchId"] for b in both["candidates"]} == {"a", "c"}
    assert match_batch("mrp 35 and the last digits eleven forty two", _PACKS)["batchId"] == "a"


def test_pack_details_that_fit_nothing_fall_back_to_the_batch_number_and_never_guess():
    assert match_batch("mrp 99", _PACKS)["reason"] == "none"
    assert match_batch("may 2031", _PACKS)["reason"] == "none"
    # a spoken batch number that begins like a month is still a batch number
    marched = [{"batchId": "m", "batchNo": "MAR1234", "mrp": 100, "exp": "2028-04-30"}]
    assert match_batch("mar 1234", marched)["batchId"] == "m"
    assert match_batch("one two three four", marched)["batchId"] == "m"
