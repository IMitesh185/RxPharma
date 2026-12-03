# RxPharma offline ASR comparison: IndicConformer vs Whisper

This is an **isolated benchmark tool**. It is not part of the RxPharma backend or packaged app. The current comparison keeps AI4Bharat IndicConformer as the baseline and adds whisper.cpp as a comparator, with special emphasis on Hindi-Marathi code-switching within a single utterance.

## Current status

- **Baseline:** AI4Bharat IndicConformer Hindi/Marathi CTC export through Sherpa-ONNX.
- **Comparator:** whisper.cpp CLI using multilingual Whisper GGML quantized models; language detection is set to `auto`.
- **Not production-ready:** neither candidate is integrated into RxPharma.
- **Not yet established:** accuracy, latency, peak memory, or suitability on the proposed Intel i3 / 8 GB Windows target. Run the same corpus on the same hardware.
- No model weights, audio, database files, machine identifiers or benchmark results are committed.
- Production requirements, schema, billing and existing voice workflow remain untouched.

## 1. Benchmark questions

1. Which candidate handles Hindi-to-Marathi and Marathi-to-Hindi switching inside one sentence?
2. Which preserves medicine names, strengths, quantities, dosage forms and units?
3. What is the complete process-tree RAM peak, including whisper-cli child processes?
4. How much system RAM remains available while inference runs?
5. What are CPU utilization, latency, model/runtime disk footprint and corpus/output storage costs?
6. Does the result remain usable with RxPharma open on the target PC?

Do not decide from WER alone. Manually review pharmacy-critical fields and all ambiguous Aaji/Azee-like cases.

## 2. Requirements

- Windows 10/11 x64 and Python 3.12 x64.
- Internet only for initial dependency/model downloads. Inference is local.
- Build or obtain a compatible Windows x64 `whisper-cli.exe` from [whisper.cpp](https://github.com/ggml-org/whisper.cpp). Keep the executable outside the repository or in an ignored local tools directory.
- Use the same mono, 16 kHz, signed 16-bit PCM WAV corpus for both candidates.
- Target product profile under evaluation: Intel i3-class CPU, 8 GB physical RAM minimum proposal, CPU-only. A 16 GB machine is recommended for comfortable use. A developer laptop result does not prove target-machine compatibility.

## 3. Install isolated benchmark dependencies

From repository root in PowerShell:

```powershell
git checkout feature/voice-whisper-comparator
cd tools/voice-benchmark
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

All Python dependencies stay inside `tools/voice-benchmark/.venv`. Nothing is added to production backend requirements.

## 4. Download model artifacts

Download the existing IndicConformer baseline:

```powershell
python download_models.py --candidate indicconformer
```

Download Whisper Small Q5_1:

```powershell
python download_models.py --candidate whisper --whisper-size small
```

Optional smaller Whisper Base Q5_1 comparator:

```powershell
python download_models.py --candidate whisper --whisper-size base
```

The downloader records file sizes and SHA-256 hashes in local lock files under `.models/`. Verify upstream model and runtime licenses/attribution before any commercial redistribution. Model weights and binaries are not committed.

## 5. Build whisper.cpp on Windows

Follow the current upstream Windows build instructions: [whisper.cpp build documentation](https://github.com/ggml-org/whisper.cpp). A typical CMake build from a Visual Studio Developer PowerShell is:

```powershell
git clone https://github.com/ggml-org/whisper.cpp.git
cd whisper.cpp
cmake -B build
cmake --build build --config Release -j
```

Locate the resulting `whisper-cli.exe`. The exact output path can vary by generator/build configuration. Run `whisper-cli.exe --help` and verify that it supports the CLI options used by this adapter: `-m`, `-f`, `-l`, `-t`, `-nt`, `-otxt`, `-of`, and `-np`.

## 6. Prepare a code-switching corpus

```powershell
Copy-Item corpus\manifest.example.json corpus\manifest.json
New-Item -ItemType Directory -Force corpus\audio
```

Record consented speakers using natural pharmacy-counter speech. Each clip must be:
- WAV, mono, signed PCM, 16 kHz, 10 seconds or shorter.
- Named exactly as the manifest `file` field and saved in `corpus/audio/`.
- Free of customer/patient names, phone numbers, prescriptions or other personal data.

**Code-switching is the primary test dimension.** Include:
- Hindi lead-in followed by Marathi phrase, and Marathi lead-in followed by Hindi phrase.
- Hindi/Marathi sentence with English medicine brands, molecules, strengths and units.
- Switching in the middle of a sentence, not just separate Hindi-only and Marathi-only recordings.
- Natural restarts, filler words, pauses and corrections.
- Similar-sounding non-medicine and medicine terms (especially Aaji vs Azee).
- Symptom statements, explicit purchase requests, ambiguous requests and multi-item orders.

Use the exact same audio and reference transcript for both candidates. For IndicConformer, set manifest `language` to the dominant route (`hi` or `mr`) for a mixed utterance; it is still a single-language model route, not a multilingual decoder. Whisper uses automatic language detection and ignores that routing hint.

## 7. Run both candidates

IndicConformer baseline (run 1 and 2 CPU threads):

```powershell
python benchmark.py --adapter indicconformer --manifest corpus\manifest.json --threads 1
python benchmark.py --adapter indicconformer --manifest corpus\manifest.json --threads 2
```

Whisper Small Q5_1 comparator:

```powershell
python benchmark.py --adapter whisper_cpp --manifest corpus\manifest.json --threads 1 --whisper-cli "C:\path\to\whisper-cli.exe"
python benchmark.py --adapter whisper_cpp --manifest corpus\manifest.json --threads 2 --whisper-cli "C:\path\to\whisper-cli.exe"
```

Whisper Base Q5_1 (after downloading it):

```powershell
python benchmark.py --adapter whisper_cpp --manifest corpus\manifest.json --threads 2 --whisper-cli "C:\path\to\whisper-cli.exe" --whisper-model ".models\whisper.cpp\ggml-base-q5_1.bin"
```

Optional full-app and SQLite footprint snapshot:

First, find the running RxPharma/Electron and backend PIDs in PowerShell:

```powershell
Get-Process | Where-Object { $_.ProcessName -match 'RxPharma|electron|python' } |
  Select-Object ProcessName, Id, WorkingSet64
```

Then pass the relevant desktop-main/renderer and backend PIDs (repeat `--watch-pid` for each) and the existing SQLite path:

```powershell
python benchmark.py --adapter whisper_cpp --manifest corpus\manifest.json --threads 2 --whisper-cli "C:\path\to\whisper-cli.exe" --watch-pid 1234 --watch-pid 5678 --db-path "C:\path\to\RxPharma.db"
```

The watcher samples each supplied PID and its descendants. System-wide available RAM remains the combined signal if Electron uses multiple processes. The DB option only stats the database, `-wal` and `-shm` files; it does not open or modify SQLite. Omit it if you do not want to provide a DB path; the report then marks DB metrics as not supplied.

## 8. What each result contains

JSON report and CSV rows are written under ignored `results/`.

- Per clip: reference, hypothesis, WER, CER, scenario, annotated language-switch sequence/reference segments, inference duration, RTF, status, errors and manual critical-field review placeholder.
- The CSV repeats run-level RAM, CPU, model/corpus disk and SQLite before/after/delta metrics on each row so runs can be compared in a spreadsheet.
- Process memory: Python + descendants' sampled peak RSS and USS, so whisper-cli is included; optional watched RxPharma PIDs and their descendants are reported separately and combined. Summed RSS can count shared pages more than once; use system available-RAM deltas as the overall physical-memory signal.
- System memory: total RAM, baseline and minimum sampled available RAM, memory percentage and swap usage.
- CPU: sampled process-tree CPU utilization.
- Storage: model/runtime file bytes, audio corpus bytes, result-directory bytes.
- Optional DB: SQLite database, WAL and SHM file sizes before and after the run, combined footprint and byte delta.
- Hardware: OS/platform, processor string and logical/physical CPU counts.

**Important latency caveat:** this first whisper.cpp adapter invokes the CLI for each utterance, so its measured utterance latency includes process startup, model load and decode. Do not compare that directly with IndicConformer's warm in-process latency as if they were equivalent. Treat it as CLI end-to-end latency. A persistent Whisper runtime/server adapter is a separate follow-up if accuracy and memory justify it.

The process-tree monitor samples every 100 ms and can miss very short-lived peaks. The adapter-initialization timer is not the Whisper model-load time: each CLI invocation loads the model, and that load is included in measured utterance latency. System RAM includes Windows and unrelated applications. For a release decision, repeat on the target PC with RxPharma open and close unrelated workloads.

WER/CER are text similarity metrics, not clinical or sales correctness. Manually inspect:
- medicine/brand and generic name
- strength and units (mg, ml, etc.)
- quantity and packaging (tablet, strip, bottle)
- negation, symptom vs purchase intent, and Aaji/Azee disambiguation
- each language-switch segment and whether words were omitted or hallucinated

## 9. Decision gates

Do not integrate or package either candidate until:
1. both have run on the same code-switch corpus;
2. critical pharmacy fields and false medicine insertions are manually reviewed;
3. total system RAM and process-tree peak are measured on target hardware with RxPharma open;
4. latency and CPU are acceptable under counter-like conditions;
5. offline operation and Windows x64 runtime are verified;
6. model/runtime commercial redistribution rights and attribution are cleared.

A low WER or a successful model load is not a pass. **No symptom-only or uncertain utterance may create a POS item.**
