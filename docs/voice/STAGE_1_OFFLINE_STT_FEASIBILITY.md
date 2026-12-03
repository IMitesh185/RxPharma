# Voice STT Stage 1 — Offline ASR Feasibility

**Active benchmark branch:** `feature/voice-whisper-comparator`  
**Status:** Isolated benchmark only; no production integration  
**Scope:** Compare AI4Bharat IndicConformer with whisper.cpp on identical Hindi, Marathi and intra-utterance Hindi-Marathi code-switching pharmacy speech.

## 1. Decision being investigated

The product's proposed minimum hardware profile is now **8 GB total physical RAM**, with 16 GB recommended. This is a target to validate, not a claim that either model already passes. The developer's laptop is not the target PC.

The benchmark must answer whether a fully offline CPU inference path can accurately transcribe natural counter speech while RxPharma is open, with acceptable latency and sufficient system memory headroom.

## 2. Repository constraints

- Backend remains Python 3.12+ / FastAPI.
- Do not change production requirements, database schema, billing, current voice flow or Electron packaging.
- Benchmark dependencies, model downloads, audio and result files remain isolated under `tools/voice-benchmark`.
- Do not commit model weights, binaries, recordings, database files, machine identifiers or benchmark output.
- Benchmark DB metrics are read-only file-size snapshots; no DB is opened or modified.

## 3. Candidates

### A. AI4Bharat IndicConformer — existing baseline

- Community Sherpa-ONNX export: [parismitaglobalsolutions/indicconformer-sherpa-onnx](https://huggingface.co/parismitaglobalsolutions/indicconformer-sherpa-onnx)
- Hindi and Marathi INT8 CTC exports, with shared tokens.
- Runtime: Sherpa-ONNX Python API.
- Existing adapter routes one language model (`hi` or `mr`) per utterance. It is not a multilingual code-switch decoder.
- Verify upstream and community-export licenses and attribution before commercial redistribution.

### B. Whisper — new comparator

- Runtime: [whisper.cpp](https://github.com/ggml-org/whisper.cpp), CPU CLI.
- Initial models: multilingual `small Q5_1`; optional `base Q5_1` to measure the resource/accuracy trade-off.
- Language mode: automatic detection (`auto`).
- CLI process is invoked per utterance in this first feasibility adapter. Its measured latency includes process startup, model loading and decode; do not compare this directly with IndicConformer's warm in-process latency.
- Verify model and runtime licensing/attribution before any redistribution.

The benchmark compares actual local runs on the same WAV corpus. Published WER or timing from unrelated hardware is not an apples-to-apples result.

## 4. Hardware profile

- Proposed minimum: Intel Core i3-class Windows x64 PC with 8 GB physical RAM.
- Recommended: 16 GB RAM.
- CPU-only; no GPU/NPU requirement.
- One active utterance/inference at a time.
- Measure with RxPharma open; record total system RAM, process-tree peak, available-memory headroom, CPU, latency and paging/swap.
- A 4 GB system is not the target for the proposed LLM-first experience and is not a release gate for this stage.

## 5. Code-switching corpus

WAV format: mono, signed 16-bit PCM, 16 kHz, <=10 seconds. Record synthetic or explicitly consented speakers only; exclude identifying/patient data.

The corpus must include:
- Hindi-only and Marathi-only controls.
- Hindi-to-Marathi and Marathi-to-Hindi switches inside a sentence.
- Hindi/Marathi mixed with English medicine brands, molecules, strengths and units.
- Mid-sentence language changes, fillers, pauses, restarts and corrections.
- Aaji vs Azee phonetic trap.
- Symptom-only statements, explicit orders, ambiguous strength and multi-item orders.

Use the same recordings and exact reference transcripts for every candidate. For IndicConformer, set the manifest route to the dominant language (`hi` or `mr`) and retain the full mixed-language reference. This limitation must be visible in the results.

## 6. Metrics

Per utterance:
- Reference and hypothesis transcript.
- WER and CER (text similarity only).
- Warm/cold or end-to-end latency, audio duration and RTF.
- Status, error, and manual critical-field review.

Resource and storage:
- Python + child-process peak RSS/USS, including whisper-cli child process.
- Total physical RAM, minimum sampled available RAM, system memory pressure and swap use.
- Process-tree CPU utilization.
- Model/runtime files' disk footprint.
- Audio corpus and benchmark-results storage.
- Optional SQLite DB, WAL and SHM file sizes, measured by read-only file stat.
- Hardware/OS/CPU metadata.

The monitor samples process/system values periodically and may miss very short peaks. Final release-gate measurement must be repeated on the target PC with RxPharma open.

## 7. Acceptance criteria

- No silent medicine/strength/quantity corruption.
- Aaji/symptom-only utterance must never be treated as a purchase request; no POS item may be created from it.
- Code-switch segments must be manually reviewed, not hidden by aggregate WER.
- Warm/CLI end-to-end latency and CPU must be acceptable for counter use.
- Sufficient available RAM remains while RxPharma is open; no sustained paging-induced stalls.
- Offline inference works after artifacts are installed.
- Windows x64 runtime and commercial redistribution rights are verified.

## 8. Run instructions

See [tools/voice-benchmark/README.md](../../tools/voice-benchmark/README.md) for environment setup, model download, whisper.cpp build, corpus preparation, commands and output field definitions.

No candidate is selected for production by this stage. No production integration or packaging change is authorized by a benchmark pass alone.
