# RxPharma offline speech benchmark

This is an **isolated engineering tool**, not part of the RxPharma backend or packaged app. It lets us measure a local ASR candidate against a fixed pharmacy utterance corpus before touching production code.

## Current status (read this first)

- **Executable:** community AI4Bharat IndicConformer Hindi/Marathi CTC export through Sherpa-ONNX.
- **Not executable yet:** SraVaani 1.0 community ONNX export. It has a custom TDT decoder, a ~1.77 GB FP32 encoder and a sample frontend that uses Torch. The adapter deliberately reports this as not implemented; it does not fake a result.
- **Not yet established:** accuracy, speed, RAM usage or suitability on an Intel i3 / 4 GB Windows PC. Those require running this on the target hardware with RxPharma open.
- No model files or audio are checked into Git. Production `requirements.txt`, schema, billing and current voice workflow are untouched.

## 1. Requirements

- Windows 10/11 x64.
- Python 3.12 x64.
- Internet only for the initial benchmark dependency/model download. Inference itself is local/offline.
- A separate Intel i3 + 4 GB target PC is needed for the release-gate measurement. Do not treat a developer laptop result as proof of minimum-spec compatibility.

## 2. Install the benchmark environment

From the repository root in PowerShell:

```powershell
git checkout feature/voice-stt-stage-1-feasibility
cd tools/voice-benchmark
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks activation, use the venv interpreter directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

This installs packages into `tools/voice-benchmark/.venv` only. It does not install anything into the RxPharma backend.

## 3. Download the Hindi and Marathi models

From `tools/voice-benchmark`:

```powershell
python download_models.py --candidate indicconformer
```

The downloader resolves the Hugging Face repository's current main revision to a commit SHA, downloads only Hindi, Marathi and shared tokens, and writes the resolved revision/file hashes to `.models/model-lock.json`. The lock file is local and not committed. This makes the exact downloaded artifact reproducible; review the license/attribution before any redistribution.

Model source: https://huggingface.co/parismitaglobalsolutions/indicconformer-sherpa-onnx

Optional Hinglish model files are not included in the default download because they are a separate Whisper-derived candidate and should be scored separately:

```powershell
python download_models.py --candidate indicconformer --include-hinglish
```

Do not download SraVaani's ~1.8 GB ONNX graphs on a 4 GB PC at this stage. Its custom adapter is not ready and the encoder alone creates a material memory risk.

## 4. Prepare the corpus

Copy the example manifest and create the audio folder:

```powershell
Copy-Item corpus\manifest.example.json corpus\manifest.json
New-Item -ItemType Directory -Force corpus\audio
```

Record the utterances yourself or with explicitly consenting speakers. Each clip must be:
- WAV, mono, signed PCM, 16 kHz.
- 10 seconds or shorter.
- Named exactly as the `file` field in the manifest and placed in `corpus/audio/`.
- Recorded without customer/patient names, phone numbers, prescriptions or other personal data.

Use the same WAV files and reference transcripts for every model. Add enough examples to cover real counter conditions: Hindi, Marathi, Indian English, Hinglish, Marathi-English, medicine brand/molecule, strength, form, quantities, strips/tablets/bottles, similar-sounding names, pauses and background noise. The sample manifest is only a format example, not a meaningful evaluation corpus.

## 5. Run the baseline

```powershell
python benchmark.py --adapter indicconformer --manifest corpus\manifest.json --threads 1
python benchmark.py --adapter indicconformer --manifest corpus\manifest.json --threads 2
```

The runner reports unsupported language routes instead of passing them through the wrong model. The Hindi and Marathi clips are the initial IndicConformer comparison set. Hinglish/English rows will be marked unsupported until a matching adapter is added; do not count them as model failures or silently exclude them from the final comparison.

Outputs are written under `results/`:
- `results-<timestamp>.json`: per-clip transcript, WER, latency, RTF, load time and process memory.
- `results-<timestamp>.csv`: flat per-clip results.

WER uses a simple whitespace tokenization and lowercase normalization. For Devanagari, punctuation is stripped; do not compare WER across scripts as the sole decision metric. Manually review medicine, strength, quantity and unit fields against the reference.

## 6. SraVaani comparison status

SraVaani is a separate candidate and is not yet runnable through this harness. Sources:
- Official model card: https://huggingface.co/ARTPARK-IISc/SraVaani-1.0
- Community ONNX conversion: https://huggingface.co/killbanhar/sravaani-onnx

The community export's encoder is approximately 1.77 GB FP32 and its decoder/joint graph ~43 MB. The reference greedy TDT loop and feature extraction need a custom adapter. The published Android CPU timing is not an Intel i3/Windows benchmark. The next engineering task is to implement a low-overhead feature frontend and decoder, then measure its real memory peak before even attempting the full corpus. Until then, SraVaani's row in the decision report is **not tested**, not pass/fail.

## 7. What the results do and do not prove

This runner measures the benchmark Python process. It does not yet measure the combined Electron + FastAPI + SQLite + ASR working set. After a candidate is executable, repeat the test on the actual i3/4 GB PC with RxPharma open and capture total system memory, responsiveness and available-memory headroom. Also test with network disconnected after model download.

Do not integrate or package any candidate until:
1. the same local corpus has been run on each candidate;
2. critical pharmacy fields are reviewed;
3. cold/warm latency and combined memory fit the target;
4. Windows x64 runtime and commercial redistribution rights are verified.

## 8. Troubleshooting

- **Model download fails:** retry on a stable connection. The model lock is written only after successful download.
- **Missing model files:** rerun the downloader; do not manually rename files.
- **Audio rejected:** ensure the WAV is mono PCM at exactly 16 kHz and <=10 seconds. Resample explicitly in an audio editor; do not change only the WAV header.
- **No Hindi/Marathi model route:** the manifest language must be exactly `hi` or `mr` for this adapter.
- **4 GB machine becomes unresponsive:** stop the run. That is a failed memory gate, not a reason to increase swap and declare success.
