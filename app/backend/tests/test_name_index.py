"""Finding a medicine by how it sounds: the sound index, the vowel-blind comparison, and the learned "heard as"."""
from __future__ import annotations

import random

import pytest

from rxpharma.contracts.envelopes import Command, Query
from rxpharma.contexts.inventory import name_index
from rxpharma.contexts.inventory.name_index import NameIndex, ProductLite, phonetic, skeleton
from rxpharma.contexts.inventory.spoken import _rank, parse_request

BRANDS = ["Dytor 5", "Dolo 650", "Crocin 650", "Pan D", "Pantop 40", "Azithral 500", "Augmentin 625", "Cetzine 10",
          "Zerodol SP", "Combiflam", "Montek LC", "Glycomet 500", "Thyronorm 50"]


def _lite(brands):
    return [ProductLite(f"p{i}", b, "x", "", "tablet", "10", "otc", 10) for i, b in enumerate(brands)]


def _top(name, products):
    return [p.brand for _, p in _rank(parse_request(name).name, products)][:3]


def test_the_sound_ignores_vowel_spelling_and_the_soft_c():
    assert skeleton("dytor") == skeleton("dayatar") == skeleton("ditor") == "dtr"
    assert phonetic("cetzine") == phonetic("setzine")
    assert phonetic("zerodol") == phonetic("jerodol")


@pytest.mark.parametrize("heard,want", [
    ("डायटर 5", "Dytor 5"), ("jerodol", "Zerodol SP"), ("setzine", "Cetzine 10"), ("ditor 5", "Dytor 5"),
    ("krosin 650", "Crocin 650"), ("डोलो 650", "Dolo 650"), ("pan di", "Pan D"),
])
def test_a_misheard_name_still_lands_on_the_right_medicine(heard, want):
    assert _top(heard, _lite(BRANDS))[0] == want


def test_a_look_alike_is_a_suggestion_never_a_sure_match():
    ranked = _rank(parse_request("डायटर 5").name, _lite(BRANDS))
    assert ranked and ranked[0][0] < 0.9


def _random_catalogue(n, seed=7):
    rnd = random.Random(seed)
    cons, vowels = "bcdfghjklmnprstvz", "aeiou"
    seen, names = set(), []
    while len(names) < n:
        word = "".join(rnd.choice(cons) + rnd.choice(vowels) for _ in range(rnd.randint(2, 4)))
        if rnd.random() < 0.4:
            word += rnd.choice(cons)
        if word not in seen:
            seen.add(word)
            names.append(word.capitalize() + rnd.choice(["", " 5", " 10", " 500", " Plus", " DS"]))
    return names


def _garble(word, rnd):
    word = word.lower()
    kind = rnd.randrange(4)
    if kind == 0:                                               # a vowel heard as another
        i = rnd.choice([i for i, c in enumerate(word) if c in "aeiou"])
        return word[:i] + rnd.choice("aeiou") + word[i + 1:]
    if kind == 1:
        return word.replace("c", "k", 1).replace("z", "j", 1).replace("v", "w", 1)
    if kind == 2:                                               # a letter doubled
        i = rnd.randrange(len(word))
        return word[:i] + word[i] + word[i:]
    i = rnd.randrange(1, len(word))                              # a letter lost
    return word[:i] + word[i + 1:]


def test_the_index_keeps_what_a_full_scan_would_put_first(monkeypatch):
    monkeypatch.setattr(name_index, "CANDIDATES", 120)        # a real narrowing of a small catalogue
    names = _random_catalogue(1200)
    products = _lite(names)
    index = NameIndex(products)
    rnd = random.Random(11)
    kept = total = 0
    for target in rnd.sample(names, 70):
        heard = _garble(target.split()[0], rnd)
        full = _rank(heard, products)
        if not full:
            continue
        shortlisted = _rank(heard, index.candidates(heard))
        total += 1
        kept += full[0][1].product_id in {p.product_id for _, p in shortlisted[:5]}
    assert total >= 45
    assert kept / total >= 0.98, (kept, total)


def test_a_big_catalogue_is_narrowed_and_a_small_one_is_scored_whole(seeded, monkeypatch):
    qb = seeded["query_bus"]
    whole = qb.dispatch(Query(name="inventory.interpretSpoken", params={"text": "dolo 650"})).data
    monkeypatch.setattr(name_index, "SCORE_ALL_UP_TO", 0)
    narrowed = qb.dispatch(Query(name="inventory.interpretSpoken", params={"text": "dolo 650"})).data
    assert [c["productId"] for c in narrowed["candidates"]] == [c["productId"] for c in whole["candidates"]]
    assert narrowed["decision"] == whole["decision"] == "add"


def test_the_index_notices_a_new_product(seeded):
    qb, cb = seeded["query_bus"], seeded["command_bus"]
    heard = {"text": "zentrix 20"}
    assert qb.dispatch(Query(name="inventory.interpretSpoken", params=heard)).data["candidates"] == []
    cb.dispatch(Command(name="inventory.catalogueProduct", correlation="cat-zentrix", payload={
        "brand": "Zentrix", "molecule": "x", "strength": "20mg", "form": "tablet", "pack": "10s"}))
    after = qb.dispatch(Query(name="inventory.interpretSpoken", params=heard)).data["candidates"]
    assert after and after[0]["brand"].startswith("Zentrix")


# ---- the learned "heard as" --------------------------------------------------------------------

def _outcome(cb, tag, outcome, product, heard="zorbix 650"):
    return cb.dispatch(Command(name="voice.recordOutcome", correlation=f"hn-{tag}", payload={
        "utteranceId": f"utt-{tag}-0001", "heard": heard, "lang": "hi-IN", "outcome": outcome, "productId": product}))


def _ask(qb, text="zorbix 650"):
    return qb.dispatch(Query(name="inventory.interpretSpoken", params={"text": text})).data


def test_words_never_matched_before_are_not_guessed(seeded):
    assert _ask(seeded["query_bus"])["candidates"] == []


def test_a_medicine_picked_for_some_words_is_offered_as_a_sure_match_next_time(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    _outcome(cb, "p1", "chose_other", "prod-dolo")
    again = _ask(qb)
    top = again["candidates"][0]
    assert (top["productId"], top["learned"], again["decision"]) == ("prod-dolo", True, "add")
    assert not any(c["learned"] for c in _ask(qb, "krosin 650")["candidates"])      # other words are untouched


def test_a_medicine_only_accepted_needs_two_acceptances(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    _outcome(cb, "a1", "added", "prod-dolo")
    assert _ask(qb)["candidates"] == []
    _outcome(cb, "a2", "added", "prod-dolo")
    assert _ask(qb)["candidates"][0]["productId"] == "prod-dolo"


def test_two_different_choices_for_the_same_words_cancel_out(seeded):
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    _outcome(cb, "c1", "chose_other", "prod-dolo")
    _outcome(cb, "c2", "chose_other", "prod-crocin")
    assert _ask(qb)["candidates"] == []


def test_what_was_learned_survives_a_rebuild_of_the_read_models(seeded):
    from tests.test_ledger import _rebuild_all  # the production recipe for refolding every read model
    cb, qb = seeded["command_bus"], seeded["query_bus"]
    _outcome(cb, "r1", "chose_other", "prod-dolo")
    _rebuild_all(seeded)
    assert _ask(qb)["candidates"][0]["productId"] == "prod-dolo"
