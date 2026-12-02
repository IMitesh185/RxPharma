# Voice STT Stage 1 — Offline Feasibility Plan

**Branch:** `feature/voice-stt-stage-1-feasibility`  
**Status:** Benchmark-only; no production integration  
**Scope:** Prove an offline Hindi, Marathi, English and code-mixed pharmacy speech-to-text path on the minimum target PC before adding production dependencies or changing the existing voice workflow.

## 1. Decision

Build and run a standalone benchmark before implementing the assistant API, deterministic intent parser, database resolver, or production microphone loop.

> Can a legally distributable, fully offline ASR stack transcribe short Hindi, Marathi, English and code-mixed pharmacy utterances accurately and quickly enough on an Intel Core i3-class Windows PC with 4 GB total RAM?

A model loading successfully is not a pass. The complete app + backend + SQLite + ASR memory footprint matters.

## 2. Existing repository constraints

- Backend is Python 3.12+ and FastAPI.
- Do not change `app/backend/requirements.txt`, database schema, billing, the existing voice path, or Electron packaging during this stage.
- Existing voice UI transcript interpretation and pharmacist confirmation remain untouched.
- No model weights, recorded audio, machine identifiers or benchmark outputs should be committed.
- Benchmark dependencies belong only in this isolated tool directory.

## 3. Candidates and what is actually being compared

### Candidate A — AI4Bharat IndicConformer (Hindi and Marathi)

Benchmark the community Sherpa-ONNX export:

- Repository: [parismitaglobalsolutions/indicconformer-sherpa-onnx](https://huggingface.co/parismitaglobalsolutions/indicconformer-sherpa-onnx)
- Model files: `hi/model.int8.onnx` and `mr/model.int8.onnx`; shared root `tokens.txt`.
- Runtime: Sherpa-ONNX Python API, `OfflineRecognizer.from_nemo_ctc`.
- The model card describes these as CTC-only exports from AI4Bharat IndicConformer checkpoints, with MatMul dynamic INT8 quantization. The reported per-language download is about 190 MB plus shared tokens.
- This is a **community export**, not an official AI4Bharat Sherpa package. Preserve source attribution and verify the exact upstream and export license notices before commercial redistribution.
- This candidate is a language-specific baseline. Do not assume that the Hindi or Marathi model handles English medicine names or code-switching correctly.

The same repository also provides an optional `hi-hinglish-swift` Whisper-base-derived model (~150 MB) and English model. These are separate model families, not IndicConformer. They can be evaluated as optional routing candidates, but do not silently combine their results with the IndicConformer score.

### Candidate B — SraVaani 1.0

- Official model: [ARTPARK-IISc/SraVaani-1.0](https://huggingface.co/ARTPARK-IISc/SraVaani-1.0).
- Official card describes a ~430M-parameter FastConformer hybrid TDT–CTC model, FP16 checkpoint around 900 MB, and fine-tuning across 65 Indian languages/dialects. Hugging Face access requires accepting the model conditions.
- The official usage path uses `torch` and `transformers`; that is not the deployment stack we want on 4 GB PCs.
- Community ONNX conversion: [killbanhar/sravaani-onnx](https://huggingface.co/killbanhar/sravaani-onnx). It is a separate conversion, not the official deployment artifact. Its card describes an FP32 encoder graph around 1.77 GB plus a ~43 MB decoder/joint graph, SentencePiece tokenizer, and a custom greedy TDT decode loop.
- The community conversion's sample feature pipeline uses Torch for the STFT frontend. Its reported CPU timing is from a mid-range Android phone, not an older Intel i3 Windows PC. It is not evidence of meeting this product's memory or latency gate.
- **SraVaani is not yet wired into the executable benchmark adapter.** Before doing so, the frontend and decoder must be ported/isolated, Windows CPU dependencies verified, and peak memory evaluated. Do not install its 1.8 GB ONNX graphs on a 4 GB target as an assumed-safe first step.

This distinction matters: comparing a published model-card WER or Android timing against an actual local IndicConformer run would not be an apples-to-apples benchmark. Both must eventually run against the same local WAV manifest on the same PC.

### Candidate licensing

The model cards' stated licenses are useful starting points, not a completed RxPharma legal review. Record exact repository commit IDs, file hashes, all upstream model licenses/attribution and redistribution obligations before bundling weights in a paid installer. Never treat a community conversion's license statement as proof that every upstream component is cleared.

## 4. Minimum supported hardware profile

The product baseline is an **older Intel Core i3-class Windows PC with 4 GB system RAM**. This is a generic minimum-market target, not the developer's personal machine.

- Windows 10/11, 64-bit; older i3 generations included.
- 4 GB total physical RAM shared by Windows, Electron, FastAPI, SQLite and speech inference.
- CPU-only; no GPU/NPU requirement.
- One active transcription at a time; no background inference while idle.
- Load the recognizer only when voice input is activated where practical.
- Measure memory headroom before load, after load and at inference peak, with the actual desktop app and backend running. Model-only measurements are insufficient.

## 5. Input and corpus contract

- WAV, mono, signed PCM, 16 kHz; maximum 10 seconds.
- Reject malformed files, unsupported encodings, empty audio and over-limit duration.
- Resampling must be explicit. Never relabel 44.1/48 kHz audio as 16 kHz.
- Keep audio local and out of Git. Use synthetic or explicitly consented speech; never include identifiable patient/customer information.
- Include Hindi, Marathi, Indian English, Hinglish, Marathi-English, medicine brands/molecules/strengths/forms, quantities/units, similar-sounding names, counter noise, near/far microphone distance and varied speakers.
- Use the exact same clips and reference transcripts for every candidate.

## 6. Metrics and acceptance

Record per utterance and per language:

- WER (with the normalization policy recorded).
- Pharmacy-critical exact match: medicine, strength, quantity and unit.
- Warm inference latency, p50/p95, real-time factor and cold model-load time.
- Peak process RSS/working set and CPU; memory with RxPharma open must be checked separately.
- Errors, timeouts and unsupported language routes.

Initial engineering gates:

| Measure | Initial gate |
|---|---:|
| Idle voice CPU | Near zero; no polling/inference loop |
| Concurrent inference | 1 |
| Utterance duration | <= 10 seconds |
| Warm latency | p95 <= utterance duration |
| Memory | POS remains responsive within 4 GB total |
| Critical fields | No silent medicine/strength/quantity corruption; ambiguous output is surfaced |
| Offline | Works without network after installation |
| License | Commercial redistribution rights verified |

A low WER alone is not a pass. Pharmacy-critical field accuracy is the priority.

## 7. Running the isolated benchmark

See [tools/voice-benchmark/README.md](../../tools/voice-benchmark/README.md). The benchmark has its own virtual environment and dependencies. It does not import the RxPharma backend and does not modify production dependencies.

The first executable adapter is IndicConformer via Sherpa-ONNX. SraVaani is documented as a gated follow-up until its custom ONNX frontend/decoder is implemented and its 4 GB memory risk is assessed. Results must not imply that SraVaani was tested when it was not.

## 8. Follow-on stages (not in this benchmark)

1. Benchmark both candidates on the same corpus and target PC.
2. Test app-loaded memory and responsiveness on the actual i3/4 GB profile.
3. Select and license-clear a model/runtime.
4. Add raw PCM capture in packaged Electron (not Web Speech API).
5. Add optional VAD only after clipping tests.
6. Integrate transcript into existing deterministic interpretation and pharmacist confirmation.
7. Package model/runtime inside a single offline Windows installer and verify on a clean machine.

## 9. Stage 1 completion checklist

- [ ] Exact candidate artifacts, revisions and hashes recorded.
- [ ] Commercial redistribution and attribution verified.
- [ ] Windows CPU runtime verified.
- [ ] Hindi, Marathi, English and code-mixed pharmacy corpus evaluated on the same clips.
- [ ] p50/p95 latency, RTF, cold start, peak memory and CPU recorded.
- [ ] Critical command-field accuracy reviewed manually.
- [ ] App-loaded 4 GB target test passed.
- [ ] Offline clean-install test passed.
- [ ] Decision report reviewed before production integration.
