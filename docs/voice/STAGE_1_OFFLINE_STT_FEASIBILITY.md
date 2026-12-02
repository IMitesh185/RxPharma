# Voice STT Stage 1 — Offline Feasibility Plan

**Branch:** `feature/voice-stt-stage-1-feasibility`  
**Status:** Planning / benchmark gate only  
**Scope:** Prove an offline Hindi, Marathi and code-mixed pharmacy speech-to-text path on the minimum target PC before adding production dependencies or changing the existing voice workflow.

## 1. Decision

Build a standalone benchmark first. Do not implement the assistant API, deterministic intent parser, database resolver, or production microphone loop in this stage.

The benchmark must answer one question:

> Can a legally distributable, fully offline ASR model transcribe short Hindi, Marathi, English and code-mixed pharmacy utterances accurately and quickly enough on an 4 GB RAM / Intel Core i3 Windows machine?

A model loading successfully is not a pass.

## 2. Existing repository constraints

- Backend is Python 3.12+ and FastAPI.
- Backend dependencies are declared in `app/backend/requirements.txt`; the current list does not include ONNX Runtime, NumPy, SoundFile, Sherpa-ONNX, or a speech model.
- Pytest is configured in `app/backend/pyproject.toml`, with `pythonpath = ["."]` and `testpaths = ["tests"]`.
- The backend follows a composition-root / contexts architecture. The existing voice context records pharmacist outcomes and is not an ASR or command-execution service.
- Existing voice-to-counter behavior and medicine confirmation must remain untouched during this benchmark.
- No model files, large binaries, or machine-specific benchmark outputs should be committed to Git.

## 3. Candidate evaluation

### Primary ASR candidate family

Evaluate an AI4Bharat IndicConformer Hindi and Marathi ONNX export, prioritizing an INT8 CPU-compatible artifact. Before selecting a specific checkpoint, record:

- Exact Hugging Face repository and immutable revision / model file hashes.
- Supported language and dialect.
- Model architecture and quantization format.
- Required feature extraction, tokenizer / token list and decoder.
- Exact supported inference runtime and its Windows CPU support.
- Model and code licenses, including whether commercial redistribution inside a paid desktop product is permitted.
- Whether English medicine names and code-mixed utterances are supported or merely expected to work.

**Important:** an ONNX file is not a complete ASR implementation. Its feature pipeline, input/output tensor contract, vocabulary, decoder and runtime must be identified and tested together. Do not assume a generic `onnxruntime.InferenceSession` can decode every Conformer export.

### Secondary candidate

Evaluate an explicitly documented multilingual / Hinglish ASR candidate only if its Windows CPU runtime, license and memory footprint are compatible. Do not add Whisper or PyTorch; they are excluded by the product constraint.

### Language identification

Language identification is optional and must not be in the critical path initially.

- Do not bundle `onecxi/open-vakgyata` into a commercial build unless a separate commercial license is obtained; its non-commercial license is a release blocker.
- `onecxi/vakgyata-base` may be evaluated as an optional language-routing experiment after the ASR baseline. Verify its current model card, exact artifact, runtime contract and Apache-2.0 notices before distribution.
- The UI language selection remains the initial routing mechanism. A language-ID model must demonstrate a measurable improvement over this simpler baseline before it is adopted.

## 4. Minimum supported hardware profile

The product baseline is an **older Intel Core i3-class Windows PC with 4 GB system RAM**. This is a generic minimum-market target, not the developer's personal machine. Do not assume a recent i3, multiple high-performance cores, SSD, or spare memory.

Design and evaluate against this constrained profile:

- Windows 10/11, 64-bit, on an Intel Core i3-class CPU (older generations included).
- 4 GB total physical RAM shared by Windows, Electron, FastAPI, SQLite and the speech subsystem.
- CPU-only inference; no GPU/NPU requirement.
- One active transcription at a time; no background inference while idle.
- Keep the ASR model unloaded until voice input is activated where practical, then load once per active session and release it according to a measured memory policy. Model unload/reload costs must be measured.
- A model that leaves insufficient memory for normal POS operation is rejected even if its transcription accuracy is good.

The benchmark must report the available-memory headroom before model load, after model load, and at peak inference. Test with the desktop application and backend running together; isolated model-only measurements are insufficient.

## 5. Benchmark input contract

Use prerecorded test clips first; do not begin with a live microphone service.

- WAV, mono, signed PCM, 16 kHz.
- Maximum decoded duration: 10 seconds per utterance.
- Reject malformed files, unsupported encodings, empty audio and over-limit duration.
- Resampling must be explicit and tested. Do not relabel 44.1/48 kHz audio as 16 kHz.
- Keep original audio outside Git. Use synthetic or explicitly consented recordings; do not place identifiable customer/patient information in the benchmark corpus.
- Include quiet speech, normal counter speech, background counter noise, near/far microphone distance, and varied speakers.

## 6. Test corpus

Create a small versioned manifest (metadata only) with utterance IDs, expected language, transcript, duration and scenario. Audio can be stored locally and excluded from Git.

Include at least:

1. Hindi in Devanagari.
2. Marathi in Devanagari.
3. Indian English.
4. Hinglish: Hindi grammar with English medicine/product names.
5. Marathi-English code switching.
6. Medicine brand, molecule, strength and dosage-form vocabulary.
7. Quantity and packaging expressions: tablet, goli, strip, patta, bottle, half / aadha.
8. Similar-sounding names and numbers.
9. Short utterances, long utterances near the 10-second cap, pauses and clipped-end edge cases.

Do not treat a translated general-language sentence set as a pharmacy benchmark.

## 7. Runtime baseline

For ONNX Runtime candidates, start with:

```python
options.intra_op_num_threads = 2
options.inter_op_num_threads = 1
options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
```

Also measure with intra-op thread counts of 1 and 2. Thread limits are a tuning starting point, not a guarantee that inference cannot contend with FastAPI, SQLite or Electron.

The benchmark process must:
- Load the model once, not once per utterance.
- Run only one inference at a time.
- Avoid an unbounded work queue.
- Record cold-start and warm inference separately.
- Record process peak working set / RSS and CPU utilization.
- Record idle CPU after model load and after the benchmark.
- Record errors and timeouts rather than silently dropping utterances.

If the chosen model requires Sherpa-ONNX or another compatible runtime, document that explicitly. Do not force a generic ONNX Runtime-only implementation if the model's decoder contract requires a different supported runtime. Any dependency expansion needs a separate review.

## 8. Measurements and pass/fail gates

Report per-language and per-scenario results:

- Real-time factor (RTF = inference time / audio duration).
- p50 and p95 warm inference latency.
- Cold model-load time.
- Peak memory with model loaded and during inference.
- CPU utilization during inference and idle after load.
- Word error rate (WER), where meaningful.
- Pharmacy command exact-match accuracy.
- Medicine-name, strength, quantity and unit accuracy.
- Failure / timeout rate.

Initial engineering gates (to be validated on the actual target machine):

| Measure | Initial gate |
|---|---:|
| Idle CPU attributable to voice subsystem | Near zero; no polling / inference loop |
| Concurrent inferences | 1 |
| Utterance duration | <= 10 seconds |
| Warm latency | p95 <= utterance duration |
| Memory | Must leave practical headroom for Electron, FastAPI and SQLite within 4 GB total |
| Critical command fields | No silent corruption of medicine, strength or quantity; ambiguous output must be surfaced |
| Offline operation | Works with network disconnected after installation |
| License | Commercial redistribution permitted |

These are release gates, not claims about current model performance. A model that misses command-field accuracy is not acceptable even if its WER is attractive.

## 9. Deliverables

Stage 1 should produce:

- A standalone benchmark runner, isolated from the production backend import path.
- A machine-readable benchmark result (JSON/CSV) generated locally and not committed if it contains machine identifiers.
- A model evaluation record with exact revisions, hashes, licenses and runtime requirements.
- A short decision report: pass, conditional pass, or reject.
- A recommendation for the smallest viable ASR stack.

No production dependency changes, model downloads, API routes, database schema changes, or existing voice-path modifications are in scope until the benchmark gate passes.

## 10. Follow-on stages (not part of this branch's initial scope)

1. Audio capture spike in packaged Electron using raw PCM capture (not Web Speech API).
2. Optional VAD segmentation, tested for first/last-word clipping.
3. Deterministic transcript normalization and intent parsing.
4. SQLite entity resolution with ambiguity-first behavior.
5. API integration through existing application services and confirmation UI.
6. Offline Windows packaging and clean-machine verification.

## 11. Stage 1 completion checklist

- [ ] Exact candidate artifacts and immutable revisions recorded.
- [ ] Commercial license and redistribution rights verified.
- [ ] Windows CPU runtime verified on target hardware.
- [ ] Hindi, Marathi, English and code-mixed pharmacy corpus evaluated.
- [ ] p50/p95 latency, RTF, cold start, peak memory and CPU recorded.
- [ ] Critical command-field accuracy reviewed manually.
- [ ] Offline test passed.
- [ ] Decision report reviewed before production integration.
