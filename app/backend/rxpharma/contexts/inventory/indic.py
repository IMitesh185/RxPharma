"""Hindi and Marathi for the counter: number words and Devanagari script.

A speech engine set to Hindi or Marathi usually answers in Devanagari ("डोलो 650 दो पत्ते"),
and people say numbers in their own language. This turns both into the Latin tokens the
rest of the spoken-request parser already understands, so "dolo 650 do patte" and
"डोलो ६५० दो पत्ते" and "dolo chhe sau pachas" all reach the same place.

Spellings are the common transliterations; they are a starting set to be checked against
real recordings (plan task 12.1), not a finished list. Numbers above 30 are spoken as a
tens word (forty, fifty ...) and as hundreds ("chhe sau pachas" = 650).
"""
from __future__ import annotations

import re

_DEV = re.compile(r"[\u0900-\u097F]")

_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# ---- number words ----------------------------------------------------------------------------
# value -> spellings (Latin: Hindi then Marathi, Devanagari: both)
_NUMBERS: dict[int, str] = {
    1: "ek एक", 2: "do don दो दोन", 3: "teen तीन तिन", 4: "char chaar चार चौ", 5: "paanch panch paach pach पांच पाँच पाच",
    6: "chhe chhah chah chhaa saha छह छे छः सहा", 7: "saat sat सात", 8: "aath ath आठ", 9: "nau नौ नऊ", 10: "das daha दस दहा",
    11: "gyarah gyaarah giyarah akra ग्यारह अकरा", 12: "barah baarah bara बारह बारा", 13: "terah tera तेरह तेरा",
    14: "chaudah chaudaha chaudha चौदह चौदा", 15: "pandrah pandra pandhra पंद्रह पंधरा",
    16: "solah sola सोलह सोळा", 17: "satrah satra सत्रह सतरा", 18: "atharah athaarah athara athra अठारह अठरा",
    19: "unnis unis ekonvis उन्नीस एकोणीस", 20: "bees bis vees बीस वीस",
    21: "ikkis ekkis ekvis इक्कीस एकवीस", 22: "baais bais bavis बाईस बावीस", 23: "teis tevis तेईस तेवीस",
    24: "chaubis chovis चौबीस चोवीस", 25: "pachchis pachis pachvis पच्चीस पंचवीस",
    26: "chhabbis chabbis sahavis छब्बीस सव्वीस", 27: "sattais sattaees sattavis सत्ताईस सत्तावीस",
    28: "atthais athais aththavis अट्ठाईस अठ्ठावीस", 29: "untis unatis ekonatis उनतीस एकोणतीस", 30: "tees tis tees तीस",
    40: "chalis chaalis चालीस चाळीस", 50: "pachas pachaas pannas पचास पन्नास", 60: "saath sath साठ",
    70: "sattar सत्तर सत्तर", 80: "assi ashi ऐंशी अस्सी", 90: "nabbe nabbe nauvad नब्बे नव्वद",
}
NUMBER_WORDS: dict[str, int] = {w: v for v, words in _NUMBERS.items() for w in words.split()}
# "sau" and "shambhar" are a hundred; "hazaar" a thousand (too large to be a count, kept for strengths)
_HUNDRED = {"sau", "shambhar", "सौ", "शंभर"}

# ---- other words -----------------------------------------------------------------------------
_UNIT_WORDS = {"पत्ता": "patta", "पत्ते": "patte", "पट्टा": "patta", "पट्टे": "patte", "गोली": "goli",
               "गोलियां": "goli", "गोलियाँ": "goli", "गोळी": "goli", "गोळ्या": "goli", "डिब्बा": "dabba", "डब्बा": "dabba",
               "डिब्बे": "dabbe", "बॉक्स": "box", "बोतल": "bottle", "बाटली": "bottle", "शीशी": "bottle",
               "स्ट्रिप": "strip", "टैबलेट": "tablet", "टॅबलेट": "tablet", "कैप्सूल": "capsule"}
_FILLER_WORDS = {"दे": "de", "दीजिए": "dijiye", "दीजिये": "dijiye", "चाहिए": "chahiye", "द्या": "dya",
                 "पाहिजे": "pahije", "हवा": "hava", "मला": "mala", "और": "aur", "आणि": "ani", "कृपया": "please",
                 "मुझे": "mujhe"}

# ---- Devanagari -> Latin ---------------------------------------------------------------------
_VOWELS = {"अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au",
           "ऑ": "o", "ऋ": "ri"}
_MATRAS = {"ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ृ": "ri"}
_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "ळ": "l", "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f",
}
_VIRAMA, _NUKTA = "\u094D", "\u093C"
_NASAL = {"ं": "n", "ँ": "n", "ः": "h"}


def has_devanagari(text: str) -> bool:
    return bool(_DEV.search(text or ""))


def transliterate(word: str) -> str:
    """One Devanagari word as Latin letters, close enough to match a brand by sound ("डोलो" -> "dolo").
    The inherent 'a' of the last consonant is dropped, as it is when the word is spoken."""
    out: list[str] = []
    chars = list(word.replace("\u0958", "क\u093C").replace("\u0959", "ख\u093C").replace("\u095A", "ग\u093C")
                 .replace("\u095B", "ज\u093C").replace("\u095C", "ड\u093C").replace("\u095D", "ढ\u093C")
                 .replace("\u095E", "फ\u093C"))
    i = 0
    while i < len(chars):
        ch = chars[i]
        if ch in _CONSONANTS or (i + 1 < len(chars) and chars[i + 1] == _NUKTA and ch in _CONSONANTS):
            base = _CONSONANTS[ch]
            j = i + 1
            if j < len(chars) and chars[j] == _NUKTA:
                base = {"k": "q", "kh": "kh", "g": "g", "j": "z", "d": "r", "dh": "rh", "ph": "f"}.get(base, base)
                j += 1
            if ch == "क" and j + 1 < len(chars) and chars[j] == _VIRAMA and chars[j + 1] == "ष":
                out.append("ksh")
                i = j + 2
            elif ch == "ज" and j + 1 < len(chars) and chars[j] == _VIRAMA and chars[j + 1] == "ञ":
                out.append("gy")
                i = j + 2
            else:
                out.append(base)
                i = j
            if i < len(chars) and chars[i] == _VIRAMA:        # conjunct: no vowel after this consonant
                i += 1
            elif i < len(chars) and chars[i] in _MATRAS:
                out.append(_MATRAS[chars[i]])
                i += 1
            elif i < len(chars) and chars[i] in _NASAL:
                out.append("a")                               # kam / kan: the vowel is there before the nasal
            elif i < len(chars):
                out.append("a")                               # inherent vowel, kept inside the word
            # the inherent vowel at the end of a word is not spoken, so nothing is added
        elif ch in _VOWELS:
            out.append(_VOWELS[ch])
            i += 1
        elif ch in _NASAL:
            out.append(_NASAL[ch])
            i += 1
        else:
            out.append(ch if ch.isascii() else "")
            i += 1
    return "".join(out)


def to_latin_tokens(text: str) -> list[str]:
    """Devanagari and Latin words in, Latin words out. Number words, units and filler words are
    mapped to the forms the parser knows; any other Devanagari word is transliterated."""
    text = (text or "").translate(_DIGITS)
    tokens: list[str] = []
    for raw in text.split():
        word = raw.strip(".,;:!?।॥\"'()[]")
        if not word:
            continue
        low = word.lower()
        if low in NUMBER_WORDS:
            tokens.append(str(NUMBER_WORDS[low]))
        elif low in _HUNDRED:
            tokens.append("sau")
        elif word in _UNIT_WORDS:
            tokens.append(_UNIT_WORDS[word])
        elif word in _FILLER_WORDS and word != "दो":
            tokens.append(_FILLER_WORDS[word])
        elif _DEV.search(word):
            tokens.append(transliterate(word))
        else:
            tokens.append(low)
    return fold_hundreds(tokens)


def fold_hundreds(tokens: list[str]) -> list[str]:
    """"6 sau 50" -> "650", "5 sau" -> "500", "sau" alone -> "100": a hundred said Hindi or Marathi style."""
    out: list[str] = []
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t == "sau":
            has_lead = bool(out) and out[-1].isdigit() and 1 <= int(out[-1]) <= 9
            value = (int(out.pop()) if has_lead else 1) * 100
            if i + 1 < len(tokens) and tokens[i + 1].isdigit() and 1 <= int(tokens[i + 1]) <= 99:
                value += int(tokens[i + 1])
                i += 1
            out.append(str(value))
        else:
            out.append(t)
        i += 1
    return out
