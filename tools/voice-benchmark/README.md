# RxPharma offline STT benchmark

An isolated engineering benchmark for selecting an offline speech-to-text engine. It is not imported by the RxPharma app and does not change production dependencies, packaging, database schema, or the current voice workflow.

## Current decision

- **Primary lightweight candidate:** AI4Bharat IndicConformer INT8 through Sherpa-ONNX.
- **Comparator:** Whisper.cpp through the already-tested `pywhispercpp` Python binding.
- **Do not install CMake or Visual Studio Build Tools for this stage.** The benchmark uses the Python binding, not a locally compiled `whisper-cli.exe`.
- Compare Whisper **Base Q5_1** and **Small Q5_1** against IndicConformer on the same local audio.
- No production engine is selected yet. Complete corpus accuracy and target-machine resource measurements are still required.

The previous Whisper measurements were made with `pywhispercpp`, not the CMake-built CLI. Keep those results labelled accordingly. A CLI build would be a separate implementation experiment and is not a prerequisite.

## Hardware and deployment target

- Target: Windows x64, Intel i3-class CPU, 4 GB RAM.
- CPU-only; do not assume a GPU is available.
- The developer laptop is useful for iteration but cannot establish the 4 GB release gate.
- Models and runtime assets must be bundled with the eventual desktop installer; pharmacy staff must not need to download models separately.
- Benchmark dependencies and model files stay inside this tool's isolated environment/directories.

## 1. Create the isolated environment

From the repository root in PowerShell:

```powershell
git checkout feature/voice-stt-python-whisper-no-cmake
cd tools/voice-benchmark
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If `pywhispercpp` installs from a compatible wheel, no CMake or Visual Studio Build Tools installation is needed. If pip attempts a source build or installation fails due to missing native build tools, **stop and report the exact error**. Do not install a large toolchain just to continue this benchmark.

These dependencies are benchmark-only. Do not add them to production backend requirements.

## 2. Download model artifacts

IndicConformer Hindi and Marathi INT8 models:

```powershell
python download_models.py --candidate indicconformer
```

Whisper Small Q5_1:

```powershell
python download_models.py --candidate whisper --whisper-size small
```

Whisper Base Q5_1:

```powershell
python download_models.py --candidate whisper --whisper-size base
```

Models are stored under the ignored `.models/` directory. The downloader records resolved revisions, file sizes and SHA-256 hashes in local lock files. Do not commit model weights or lock files containing machine-local paths.

Verify the upstream model, runtime and export licenses/attribution before commercial redistribution or bundling.

## 3. Prepare the identical test corpus

```powershell
Copy-Item corpus\manifest.example.json corpus\manifest.json
New-Item -ItemType Directory -Force corpus\audio
```

Record the missing clips listed in the manifest. The benchmark repository intentionally does not contain audio recordings. Do not fabricate replacement recordings or change reference transcripts to fit model output.

Audio requirements:
- WAV, mono, signed 16-bit PCM, 16 kHz.
- 10 seconds or shorter.
- Exact filename from the manifest, saved under `corpus/audio/`.
- Only synthetic or explicitly consenting speakers; no patient/customer names, phone numbers, prescriptions or other personal data.

The current corpus covers Hindi, Marathi, code-switching, English medicine names/units, symptom-only utterances and multi-item pharmacy orders. Use exactly the same WAVs and references for every candidate.

IndicConformer uses the manifest's dominant-language route (`hi` or `mr`) and is not a true multilingual code-switch decoder. Whisper uses automatic language detection.

## 4. Run comparable candidates

IndicConformer:

```powershell
python benchmark.py --adapter indicconformer --manifest corpus\manifest.json --threads 1
python benchmark.py --adapter indicconformer --manifest corpus\manifest.json --threads 2
```

Whisper Small Q5_1:

```powershell
python benchmark.py --adapter whisper_cpp --manifest corpus\manifest.json --threads 1
python benchmark.py --adapter whisper_cpp --manifest corpus\manifest.json --threads 2
```

Whisper Base Q5_1:

```powershell
python benchmark.py --adapter whisper_cpp --manifest corpus\manifest.json --threads 2 --whisper-model .models\whisper.cpp\ggml-base-q5_1.bin
```

The Whisper adapter loads the model once per benchmark process and reuses it across utterances. This is an in-process `pywhispercpp` run; there is no per-utterance CLI process startup.

## 5. Optional RxPharma + SQLite resource capture

With RxPharma open, identify the relevant desktop/backend PIDs:

```powershell
Get-Process | Where-Object { $_.ProcessName -match 'RxPharma|electron|python' } |
  Select-Object ProcessName, Id, WorkingSet64
```

Pass each relevant PID and the existing SQLite path:

```powershell
python benchmark.py --adapter indicconformer --manifest corpus\manifest.json --threads 2 --watch-pid 1234 --watch-pid 5678 --db-path "C:\path\to\RxPharma.db"
```

The benchmark only reads SQLite, WAL and SHM file sizes using file metadata; it does not open or modify the database. Omit `--db-path` if you do not want to provide a database path.

## 6. What gets measured

Each JSON/CSV run under ignored `results/` includes:

- Per-clip transcript, reference, WER, CER, audio duration, inference time, RTF and error status.
- Manual review fields for medicine, strength, quantity, unit and symptom-vs-order safety.
- Adapter/model initialization time and warm utterance latency p50/p95.
- Benchmark process-tree RSS/USS, including native child processes if any.
- Optional watched RxPharma process-tree and combined RSS.
- Total RAM, minimum sampled available RAM, system memory pressure and swap use.
- CPU utilization, model/runtime footprint, corpus size and result storage.
- Optional SQLite DB/WAL/SHM before/after file sizes and delta.
- OS, processor and CPU-count metadata.

The monitor samples periodically and can miss very short-lived peaks. Summed RSS can double-count shared pages; system available RAM is the more useful whole-machine signal.

## 7. Decision gates

Do not integrate or package any candidate until:

1. All manifest audio files exist and every candidate runs against the same complete corpus.
2. WER/CER and manual pharmacy-critical field accuracy are reviewed.
3. Symptom-only speech produces zero POS items; false medicine insertion is treated as a critical failure.
4. Medicine name, strength, quantity, unit and batch-related speech are evaluated separately.
5. Cold start, warm latency, CPU and combined app/model RAM are measured on an actual i3/4 GB Windows machine with RxPharma open.
6. Offline inference after installation and Windows packaging are verified.
7. Commercial redistribution rights and attribution are cleared.

Do not select a model based on the two-sample preliminary measurements. Sherpa-ONNX remains the lightweight candidate for the next stage, not a final production approval. Whisper Base and Small remain comparators until full evidence is available.

## 8. Troubleshooting

- Missing WAV: record the exact utterance and save it with the manifest filename; do not silently skip it.
- Missing model: rerun the corresponding downloader.
- Whisper import/model error: capture the full exception and package versions; do not install CMake/VS Build Tools as the first workaround.
- WAV rejected: resample the audio to mono 16 kHz PCM; changing only the file header is not resampling.
- 4 GB target becomes unresponsive: stop the run and record it as a failed memory gate.


## 9. Mandatory corpus preflight

Before **every** benchmark run, validate the manifest and all referenced WAV files:

```powershell
python .\\validate_manifest.py --manifest .\\corpus\\manifest.json --max-seconds 10
```

The preflight rejects empty references/expected fields, generic `lookup` scenarios, invalid language labels, duplicate IDs/files, missing recordings, non-mono/non-PCM16/non-16kHz audio, and recordings longer than the configured limit. Do not run a model benchmark unless preflight exits with code 0.

The committed active manifest restores the seven fully annotated scenarios from `manifest.example.json`. The extra local recording `hi_en_001.wav` is intentionally not scored yet because its human-verified transcript and expected pharmacy fields have not been added. Add it only after annotating those fields. The current `hi_mr_001.wav` recording previously measured 10.50 seconds; re-record it within 10 seconds, preserving the complete utterance, before running the corpus.

The Whisper Python adapter passes an empty language code plus `detect_language=True` for automatic detection, and explicitly disables translation on initialization and each transcription call. Check the terminal logs to confirm it no longer reports `unknown language 'auto'`.
