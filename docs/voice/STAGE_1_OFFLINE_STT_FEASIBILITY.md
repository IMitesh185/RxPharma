# RxPharma Voice STT — Stage 1 Feasibility and Benchmark Decision

**Branch:** `feature/voice-stt-python-whisper-no-cmake`  
**Status:** Isolated benchmark; no production integration  
**Deployment target:** Windows x64, Intel i3-class CPU, 4 GB RAM  
**Product workflow:** pharmacist-controlled, press-and-hold voice entry

## 1. Product workflow boundary

The pharmacist has already understood the customer's request and verbalizes the order while holding the microphone key/button. On release, RxPharma transcribes that single pharmacist utterance and prepares a draft for review.

V1 does not need to understand the customer's live conversation. It does not require speaker diarization, speaker identification, turn-taking, conversational LLM reasoning or continuous listening.

The intended pipeline is:

1. Press-and-hold Space or microphone button; record locally.
2. Release to finalize the audio clip.
3. Run offline STT.
4. Parse the pharmacist's utterance with deterministic pharmacy-aware rules.
5. Resolve medicine/strength against the local medicine master.
6. Resolve an optional batch only within the selected medicine's available batches.
7. Flag uncertainty; never silently guess critical fields.
8. Prepare a draft POS cart.
9. Require pharmacist review and explicit confirmation.

Voice is an input adapter. Future WhatsApp/email order text can feed the same order-resolution engine without STT.

## 2. STT selection status

Do not select the production engine from the current two-sample measurements.

| Candidate | Status | Why it remains in the comparison |
|---|---|---|
| IndicConformer INT8 + Sherpa-ONNX | Primary lightweight candidate | Small runtime footprint and fast preliminary inference; Marathi accuracy needs improvement/validation |
| Whisper Base Q5_1 via pywhispercpp | Comparator | Test smaller Whisper model for speed/RAM/accuracy trade-off |
| Whisper Small Q5_1 via pywhispercpp | Comparator | Test whether larger model improves critical pharmacy field recognition enough to justify resources |

### Important implementation correction

The previously reported Whisper.cpp measurements were run through the **`pywhispercpp` Python binding**, not a CMake-built `whisper-cli.exe`. Do not label those measurements as a CMake build.

For this benchmark iteration:
- Continue using the Python binding.
- Do not install CMake or Visual Studio Build Tools.
- If the Python package cannot install/load in the isolated venv, capture the exact failure and reassess. Do not add a large native toolchain without evidence it is necessary.
- A CMake-built CLI is a separate optional experiment only if full-corpus results show a meaningful reason to compare deployment/performance paths.

ONNX Runtime is an inference runtime, not a Whisper model size. Whisper Base/Small are model sizes. The model and decoding configuration drive recognition behavior; runtime/build choices affect compatibility and performance.

## 3. Preliminary evidence (not a decision)

Earlier tests covered only two audio samples per candidate on the developer machine:

| Engine | Hindi WER | Marathi WER | Reported inference |
|---|---:|---:|---:|
| Sherpa-ONNX / IndicConformer | 0.412 | 0.647 | ~0.61 sec average |
| Whisper.cpp via pywhispercpp | 0.471 | 0.588 | ~16.37 sec average |

These values are provisional. Only two utterances were available, and Whisper's two inference times differed substantially. Do not treat the averages as stable latency estimates or infer target-PC performance from them.

Six manifest audio files were missing in the earlier run. Complete all eight recordings before comparing candidates. Preserve the same audio and references across model runs.

## 4. Benchmark implementation

The isolated harness supports:
- IndicConformer through Sherpa-ONNX.
- Whisper Base/Small through pywhispercpp.
- WER and CER.
- Per-utterance inference time and RTF.
- Adapter initialization time and warm p50/p95 latency.
- Process-tree RSS/USS, system available RAM, memory pressure and swap.
- CPU utilization and model/runtime disk footprint.
- Optional RxPharma process-tree monitoring.
- Optional read-only SQLite DB/WAL/SHM file-size snapshots.

All benchmark dependencies remain in `tools/voice-benchmark/requirements.txt`. They must not be added to production backend requirements. Model files, audio and result files remain local/ignored and are not committed.

## 5. Accuracy evaluation must be pharmacy-aware

WER/CER are useful diagnostics but do not decide the engine.

Manually review:
- Medicine brand/generic identity.
- Strength, including decimal strengths.
- Quantity and packaging unit.
- Hindi/Marathi/English code-switch segments.
- Similar-sounding medicine/non-medicine phrases (Aaji vs Azee).
- Symptom-only utterances and false POS item insertion.
- Batch identifiers if included in the next corpus revision.

The parser must not use simplistic number-size heuristics to decide strength versus quantity. Resolve against the medicine master, grammar and unit cues. Ambiguous fields remain unresolved for pharmacist review.

## 6. Target-machine release gate

Run on an actual i3-class, 4 GB Windows machine with RxPharma open. Measure:
- STT cold start and warm latency.
- Time from audio release to usable transcript/draft.
- Peak benchmark process-tree and combined application RSS.
- Minimum system available RAM and system memory pressure.
- CPU utilization and paging/swap.
- Model/runtime install footprint.
- Offline operation after installation.

A developer laptop result is not a substitute for this test. The initial 1–2 second post-release draft target is a hypothesis to measure, not a guaranteed SLA.

## 7. Decision

**For now, proceed with Sherpa-ONNX as the lightweight development candidate and keep Whisper Base/Small as comparators. Do not install CMake/Visual Studio Build Tools. Do not integrate either engine into production until the complete corpus and i3/4 GB release gate are measured.**

See [the benchmark README](../../tools/voice-benchmark/README.md) for exact setup and run commands.
