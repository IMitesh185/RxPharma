# Choosing the speech engine

The counter's voice input takes whatever text a speech engine writes and runs it through the same reader as typing. It
never adds anything without the pharmacist confirming (ADR-029). What is still open is **which engine** to use on the
shop PC and phone. That is decided by measuring, with real Hindi and Marathi counter requests, not by guessing.

## What to record

About 50 requests per candidate engine, said the way they are said at the counter, by the people who say them:

- Hindi, Marathi and a few Hinglish ("dolo 650 do strip", "डोलो 650 दो पट्टी", "azithral 500 teen patta")
- a medicine alone, with a strength, with a quantity, with a batch ("… 2411"), by molecule ("paracetamol 650")
- some medicines that are not stocked, and some that look alike
- with the shop's real background noise, on the headset that will be used

Get the speakers' consent before recording and keep no audio you do not need: the harness reads **text only**.

## Candidates to try

| Engine | How to get its text |
|---|---|
| Phone keyboard microphone (Hindi / Marathi) | speak into any text box on the phone, copy what it wrote |
| Windows voice typing (`Win` + `H`) | click the counter's request line, press `Win` + `H`, speak |
| A small offline engine, if one is tried | whatever it outputs |

## The corpus file

One request per row, saved as CSV (UTF-8):

```
id,engine,lang,heard,product,qty,unit
1,phone,hi-IN,dolo 650 do strip,Dolo 650,2,strip
2,phone,mr-IN,डोलो 650 तीन पट्टा,Dolo 650,3,strip
3,pc,hi-IN,paracetamol 650,Dolo 650,,
4,pc,mr-IN,something we do not stock,-,,
```

`heard` is what the engine wrote. `product` is what the pharmacist meant (the brand as it is in the catalogue, or its id),
or `-` when nothing in stock should match. `qty` and `unit` (`strip`, `tab`, `unit`) are optional.

## Run it

From `app/backend`, against the shop's own database or a copy:

```
.venv\Scripts\python.exe -m rxpharma.tools.voice_replay corpus.csv --db sqlite:///rxpharma.db
```

(`--demo` seeds the demo catalogue into an empty database, for trying the tool.) The tool prints a table per engine and per
language, then lists every line worth a look. It exits with status 1 if any request would have gone on by itself as the
wrong medicine or quantity.

| Result | Meaning |
|---|---|
| `exact` | the right medicine and quantity; it would have been proposed as understood |
| `asked` | the right medicine was offered as a choice, or named but not in stock |
| `missed` | the right medicine was not found (the pharmacist types it; no harm) |
| `correct_miss` | nothing should match and nothing did |
| `wrong_committed` | the wrong medicine or quantity would have been proposed as understood. **Keep this near zero.** |

## Deciding

Choose the engine with the highest `useful` rate (`exact` + `asked`) among those with `wrong_committed` at or near zero,
that fits the 2 GB budget. If no engine reaches that on Marathi, keep typing for Marathi and say so. Write the choice in a
superseding ADR.

When the misspelled words are the problem rather than the engine, `Stock trail > Voice accuracy` lists the words most often
corrected in real use. Those are the spellings to add to `contexts/inventory/indic.py`.

## After the choice

Live use is measured the same way: every spoken request records whether it was added, cancelled, or another medicine was
chosen (no audio, no customer data). Read it in **Stock trail > Voice accuracy**: the correction rate and the typical time
to add a line, per language.
