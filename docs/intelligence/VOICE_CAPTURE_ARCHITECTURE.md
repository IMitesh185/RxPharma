# RxPharma Voice Capture Architecture Investigation

**Stage:** 2 - investigation and documentation only

**Verified:** 2026-12-02 against the current working tree

**Authority for repository context:** [RXPHARMA_ENGINEERING_CONTEXT.md](../engineering/RXPHARMA_ENGINEERING_CONTEXT.md)

**Status labels:** **Implemented.**, **Partially implemented.**, **Missing.**, **Unknown / not verified.**

## 1. Executive conclusion

The existing desktop voice path is a thin controller around Chromium's
`SpeechRecognition`/`webkitSpeechRecognition`. The browser recognition service owns microphone
capture and speech recognition internally. RxPharma receives interim/final text, not raw audio.

Therefore:

- Microphone permission is **Implemented.**
- Push-to-talk speech recognition is **Partially implemented.**
- Application-managed microphone capture is **Missing.**
- Wake-word detection, application-owned VAD, and conversation mode are **Missing.**
- Transcript delivery to the existing counter interpreter is **Implemented.**

The smallest practical incremental direction is to prove an application-owned renderer capture
service using `navigator.mediaDevices.getUserMedia({ audio: true })`, Web Audio, and an
`AudioWorklet`, while retaining the current permission boundary, sandboxed renderer design, text
fallback, transcript confirmation UI, and deterministic backend interpretation. This direction
does not select a wake-word, VAD, or STT engine. Those choices require separate language, privacy,
licensing, target-hardware, and recorded-corpus evidence.

A native Windows WASAPI helper is the fallback capture path if a bounded spike shows that renderer
capture cannot meet required focus, minimize, or long-lived wake-word behavior. It is not the first
increment because it adds a native executable, IPC, packaging, and failure-isolation work.

No dependency, model, or implementation is approved by this document.

## 2. Existing desktop voice implementation

### 2.1 Source components

| Component | Current responsibility | Status |
|---|---|---|
| `app/frontend/src/hooks/useSpeech.ts` | Creates and controls one browser `SpeechRecognition` instance | **Partially implemented.** |
| `app/frontend/src/components/RequestLine.tsx` | Sales push-to-talk/F9 input, transcript interpretation, confirmation, outcome recording | **Implemented.** for current counter requests |
| `app/frontend/src/components/OrderLine.tsx` | Buying push-to-talk input and confirmation | **Implemented.** for current order lines |
| `app/frontend/src/screens/Counter.tsx` | Handles a small deterministic set of spoken counter commands | **Partially implemented.** |
| `app/desktop/main.js` | Grants origin-scoped audio permission and relays a focused-window headset media key | **Implemented.** |
| `app/desktop/preload.js` | Exposes only an `onToggle` headset event bridge | **Implemented.** |
| `app/backend/rxpharma/contexts/inventory/spoken.py` | Interprets transcript text into medicine candidates and quantity/batch plans | **Implemented.** |
| `app/backend/rxpharma/contexts/voice/__init__.py` | Records transcript outcomes and exposes aggregate voice metrics | **Implemented.** |

No repository dependency currently provides raw microphone capture, a wake-word detector, VAD, or
local STT.

### 2.2 Recognition configuration

`useSpeech`:

- selects `window.SpeechRecognition` or `window.webkitSpeechRecognition`;
- sets `continuous = false`;
- enables interim results;
- asks for one recognition alternative;
- defaults the recognition language to `en-IN`;
- creates one recognizer per utterance;
- stores the latest transcript in a function-local `heard` value;
- delivers that text only from the recognizer's `onend` callback.

The hook exports Hindi (`hi-IN`), Marathi (`mr-IN`), and English (`en-IN`) options and a `setLang`
function, but no current component calls `setLang` or renders a language selector. The local-storage
key is written but never read. Current desktop recognition therefore operates as `en-IN` only.

### 2.3 Activation paths

| Activation | Start | Stop | Scope |
|---|---|---|---|
| Pointer | Pointer down on the Talk button | Pointer up or pointer leave | Sales and Buying |
| F9 | Non-repeating keydown | Keyup | Sales `RequestLine` only |
| Headset media key | First focused-window `MediaPlayPause` press | Second press | Any mounted `useSpeech` consumer |
| Engine endpoint | Recognition service starts internally | Service ends itself | Browser-controlled |

The headset shortcut is registered only while the Electron window is focused. The preload bridge
delivers a narrow event; it does not expose Node.js or microphone APIs to React.

## 3. Verified end-to-end lifecycle

### 3.1 Desktop sales request

```text
Pointer/F9/headset activation
  -> useSpeech.start()
  -> new browser SpeechRecognition instance
  -> browser recognition service requests/uses microphone internally
  -> interim transcript updates the input display
  -> pointer/F9/headset stop, or engine ends
  -> SpeechRecognition.onend
  -> RequestLine receives final text
  -> deterministic Counter command parser is tried
  -> otherwise POST /query: inventory.interpretSpoken
  -> candidate/result is shown
  -> pharmacist confirms, cancels, or chooses another candidate
  -> approved existing backend command is invoked by the owning screen
  -> spoken outcome may be recorded with voice.recordOutcome
```

The transcript never bypasses existing business commands and queries. A spoken medicine is not
added merely because the recognition engine returned text.

### 3.2 Buying request

`OrderLine` uses the same `useSpeech` hook and `inventory.interpretSpoken` query. It presents the
understood product and quantity and requires confirmation before adding the item to the buying
list.

### 3.3 Deterministic counter commands

Before medicine interpretation, `Counter.tsx` recognizes a small fixed English command set:

- show the current total;
- remove the last item;
- cancel the draft;
- show batch choices;
- change the selected quantity;
- check medicine stock.

This is not a general intent pipeline.

### 3.4 Transcript outcome data

Confirmed/cancelled spoken sales requests may emit `voice.recordOutcome`. The backend stores:

- transcript text;
- language tag;
- outcome;
- suggested and final product IDs;
- whether explicit confirmation was required;
- elapsed decision time.

No raw audio is stored by this context. Typed requests are not included in these metrics.

## 4. Permission, capture, and Electron findings

### 4.1 What is implemented

Electron installs both a permission request handler and a permission check handler on the default
session.

The current policy grants access only when:

- the permission is `media`;
- every requested media type is `audio`;
- at least one media type was requested;
- the requesting origin equals the local backend origin.

Camera, combined audio/video, geolocation, notifications, other origins, and other localhost ports
are refused. Desktop tests cover these decisions.

The renderer runs with:

- `contextIsolation: true`;
- `nodeIntegration: false`;
- a narrow preload bridge.

The app is served from `http://127.0.0.1:<port>`. Loopback origins are potentially trustworthy
secure contexts, so web media APIs can be available there. Actual availability in the pinned
Electron runtime still needs a Windows runtime spike.

### 4.2 What is not implemented

No source reference was found to:

- `navigator.mediaDevices.getUserMedia`;
- `MediaRecorder`;
- `AudioContext`;
- `MediaStreamAudioSourceNode`;
- `AudioWorklet`;
- microphone device enumeration;
- device-change handling;
- a native Windows capture API.

The application never receives PCM frames or an audio stream. `SpeechRecognition` starts listening
without an application-supplied audio track, so capture is owned by the browser recognition
service.

### 4.3 Can application capture be added without exposing Node?

Yes, as a practical integration path, but it is **Unknown / not verified.** in this Electron build.

A renderer can request an audio `MediaStream` using `getUserMedia`, connect it to Web Audio with
`createMediaStreamSource`, and process frames in an `AudioWorklet`. These are browser APIs and do not
require `nodeIntegration`.

If a local native/Python component later needs PCM:

- keep capture control in an app-level voice controller;
- expose only typed start/stop/state/frame or transcript messages through a narrow bridge;
- never expose `ipcRenderer`, filesystem, process, or arbitrary channels to page code;
- prefer a separate helper process over loading untrusted native code into the renderer.

## 5. Lifecycle findings

| Event | Verified current behavior | Confidence/status |
|---|---|---|
| Recognition starts | Pointer, F9, headset toggle, or `start()` call creates one recognizer | Source and tests: **Implemented.** |
| Recognition stops | Pointer/F9 release, second headset press, or engine endpoint calls/causes stop | Source and tests: **Implemented.** |
| Navigation away | Routed component unmounts; hook cleanup calls `abort`; F9/headset/SSE listeners are removed | Source: **Implemented.**; abort invocation is not directly tested |
| Window loses focus | Electron releases the headset shortcut only | Recognition itself is not stopped: **Partially implemented.** |
| Minimize/hide | No voice-specific handler; default background throttling was not changed | **Unknown / not verified.** |
| Window closes | Headset shortcut is released and renderer/process termination should release browser resources | Explicit audio cleanup is **Missing.** because RxPharma does not own a stream |
| App quits | Global shortcuts are unregistered; backend is stopped | Source: **Implemented.**; microphone release is browser/OS-owned |
| Microphone absent/disconnected | Recognition maps `audio-capture` to "No microphone was found" | Source: **Partially implemented.**; no disconnect test |
| Recognition provider unavailable | `network`, `service-not-allowed`, or `language-not-supported` hides the mic | Source and one network-error test: **Implemented.** |
| Text fallback | Input remains usable when the engine is missing/unavailable | Source and tests: **Implemented.** |

Important current gaps:

- A recognition session is not explicitly stopped on window blur.
- If focus changes between F9 keydown and keyup, the keyup may not reach the renderer.
- Releasing the headset shortcut on blur prevents a second headset press from stopping a session.
- No minimize, visibility, suspend, device-change, or microphone-track-ended policy exists.
- `RequestLine` does not render `speech.error`; `OrderLine` does.
- A synchronous `recognizer.start()` exception is swallowed and produces no user-visible reason.

## 6. Responsibility separation

| Responsibility | Meaning | Current owner | Status |
|---|---|---|---|
| Microphone permission | Decide which origin may request audio input | Electron session handlers | **Implemented.** |
| Microphone capture | Open the default input and receive audio frames | Browser recognition service, not RxPharma | Application ownership **Missing.** |
| Wake-word detection | Inspect local frames for an activation phrase | None | **Missing.** |
| VAD/segmentation | Detect request speech start/end and create an utterance | Browser recognition service internally; no app component | Application ownership **Missing.** |
| STT | Convert an utterance to text | Chromium recognition provider | **Partially implemented.** |
| Transcript delivery | Deliver text to a screen callback | `useSpeech` and phone relay hooks | **Implemented.** |
| Intent interpretation | Convert transcript to candidates/limited commands | `inventory.interpretSpoken` and Counter regexes | **Partially implemented.** |
| Business execution | Execute verified pharmacy operations | Existing backend command/query capabilities | **Implemented.** |

Wake-word detection is not transcription. VAD is not wake-word detection. Permission is not
capture. The existing `SpeechRecognition` call combines hidden capture, hidden endpointing, and STT
behind a provider API and cannot be treated as application-managed raw audio.

## 7. Android comparison

The Android companion:

- uses Android `SpeechRecognizer`;
- lets the user select Hindi, Marathi, or English;
- asks the recognizer to prefer an offline language pack;
- captures partial and final transcript alternatives;
- sends transcript text and alternatives to `/voice/heard`;
- never sends raw audio to RxPharma;
- discloses that the phone speech service may use the internet.

The backend keeps phone transcript items in memory for up to two minutes, deduplicates them, limits
rate, announces availability, and permits only a shop PC to take them. Tests verify that relayed
words do not create bill or stock events.

This is useful precedent for transcript confirmation and provider disclosure. It is not the desktop
hardware solution because it depends on a separate phone and its speech service.

## 8. Candidate capture approaches

### 8.1 Chromium `getUserMedia` plus Web Audio

| Dimension | Finding |
|---|---|
| Responsibility | Application-managed microphone stream and PCM processing |
| Local/offline behavior | Capture itself is local; downstream wake/VAD/STT determines network use |
| Windows compatibility | Chromium web media is a normal Windows path; pinned Electron behavior is **Unknown / not verified.** |
| Electron integration | Persistent renderer controller, `MediaStreamAudioSourceNode`, `AudioWorklet`; no unrestricted Node access |
| Dependencies | No new capture dependency |
| Operational complexity | Lowest of the application-managed options |
| Privacy | Audio stays in the renderer until explicitly passed elsewhere; no persistence is required |
| Failure behavior | `NotAllowedError`, `NotFoundError`, `NotReadableError`, track `ended`; text remains available |
| Existing-code reuse | Current Electron permission policy, UI state, confirmation, transcript callbacks, and tests |

**Assessment:** Most practical first capture spike. Do not infer reliable minimized/background
behavior until tested. An app-level service must stop every `MediaStreamTrack` explicitly.

### 8.2 Native Windows WASAPI helper

| Dimension | Finding |
|---|---|
| Responsibility | Explicit capture from the Windows default `eCapture` endpoint |
| Local/offline behavior | Local |
| Windows compatibility | Official Win32 desktop API; default endpoint and packet capture are documented |
| Electron integration | Spawn a narrow helper from Electron/backend and communicate over bounded IPC/stdin/stdout |
| Dependencies | New native or .NET executable and build/packaging path |
| Operational complexity | High relative to renderer capture |
| Privacy | Local unless helper forwards audio; application controls buffers |
| Failure behavior | Helper/device crash, default-device changes, IPC failure; must degrade to text |
| Existing-code reuse | Electron lifecycle/spawn patterns and a possible worker-process pattern; current `useSpeech` capture cannot be reused |

**Assessment:** Strong fallback when explicit Windows endpoint control or background reliability is
required. Not the smallest first step.

### 8.3 Existing `SpeechRecognition`

| Dimension | Finding |
|---|---|
| Responsibility | Provider-owned capture, endpointing, and STT |
| Local/offline behavior | Server processing is common; on-device APIs exist but Electron support is **Unknown / not verified.** |
| Windows compatibility | Current code and mocked tests exist; real Electron operation is **Unknown / not verified.** |
| Electron integration | Already integrated |
| Dependencies | None |
| Operational complexity | Low |
| Privacy | Provider may receive audio; behavior is not established by repository source |
| Failure behavior | Missing engine, network, permission, no-speech, audio-capture errors |
| Existing-code reuse | Entire hook can be retained behind a transcript-source abstraction |

**Assessment:** Reusable as an optional transcription adapter or fallback, not as the
application-managed capture foundation.

## 9. Wake-word candidates

These are evaluation candidates, not approved dependencies.

| Approach | Local/offline and Windows evidence | Integration/dependencies | Language/privacy/operational trade-offs | Status |
|---|---|---|---|---|
| openWakeWord | Local 16 kHz PCM inference; Windows uses ONNX Runtime | Python/ONNX model; frames could come from renderer or helper | Included models are English-only; included-model licensing needs product review; custom training adds process and data work | RxPharma integration: **Missing.** |
| Picovoice Porcupine | On-device Windows x64/arm64 Node SDK and custom keywords | Node/native SDK, model file, secret AccessKey, commercial terms | Vendor states audio stays on device; published language list does not include Hindi or Marathi; access-key lifecycle and licensing add operational work | RxPharma integration: **Missing.** |
| sherpa-onnx keyword spotting | Offline ONNX runtime with Windows builds; open-vocabulary keyword decoder | Native/Python runtime plus KWS model/token files | Current documented pretrained KWS examples are English/Chinese; Hindi/Marathi model suitability is **Unknown / not verified.** | RxPharma integration: **Missing.** |

The wake phrase, accepted languages/pronunciations, false-activation target, noise environment, and
commercial licensing must be decided before choosing an engine. A wake detector must receive only
short PCM frames and must not trigger STT until its threshold is met.

## 10. VAD candidates

| Approach | Local/offline behavior | Integration and dependencies | Trade-offs/failure behavior | Status |
|---|---|---|---|---|
| WebRTC-style VAD | Local, non-language-specific speech decision | Native/WASM/wrapper; fixed mono 16-bit PCM frames and supported sample rates | Small responsibility and deterministic framing; wrapper/platform packaging must be verified | RxPharma integration: **Missing.** |
| Silero VAD | Local PyTorch or ONNX; documented 8/16 kHz support | Model plus ONNX Runtime or PyTorch; app provides I/O and post-processing | Broader model dependency; endpoint thresholds/noise behavior need pharmacy recordings | RxPharma integration: **Missing.** |
| Simple energy threshold | Local, no model | Can run in an `AudioWorklet` | Low complexity but fragile with fans, traffic, shop conversation, and microphone gain; useful only as a diagnostic baseline | RxPharma implementation: **Missing.** |

VAD should segment only after a wake trigger or while explicit conversation mode is active. It must
not continuously transcribe ambient speech.

## 11. STT candidates

| Approach | Local/offline behavior | Windows/Electron integration | Language evidence | Privacy/failure/complexity | Status |
|---|---|---|---|---|---|
| Existing Web Speech | Often server-backed; experimental on-device language-pack APIs exist | Already in renderer; application does not own audio | Current RxPharma path uses `en-IN` only; Electron pack support unknown | Lowest change, but provider/network/privacy behavior unknown | Existing adapter: **Partially implemented.** |
| Windows `Windows.Media.SpeechRecognition` | Free-text dictation uses a remote service; list/SRGS grammar can run on-device with installed packs | Requires MSIX package identity; current Electron installer is NSIS | Device-supported language list must be queried; Hinglish not established | Large packaging change and no general offline dictation benefit | RxPharma integration: **Missing.** |
| Vosk | Local model inference | Python/Node/native path and downloaded models | Official models include Hindi and Indian English; no official Marathi model was found; Hinglish unknown | Per-language models; model size/runtime/accuracy need target evidence | RxPharma integration: **Missing.** |
| whisper.cpp | Local Windows CPU/native inference with downloadable multilingual models | Native helper/library or possible WASM; explicit model packaging | Multilingual Whisper token set includes Hindi and Marathi; Hinglish accuracy unknown | Published model memory varies widely; no 4 GB suitability claim is made | RxPharma integration: **Missing.** |
| sherpa-onnx ASR | Offline Windows runtime with multiple model families | Native/Python helper and model files; could share runtime with KWS/VAD | Model catalogue is broad, but a validated Hindi/Marathi/Hinglish choice was not established | One ecosystem can cover several stages, but model/runtime complexity remains | RxPharma integration: **Missing.** |
| Explicit cloud STT | Network service | New configured adapter and credential management | Provider-dependent | Audio leaves device; requires opt-in, disclosure, outage fallback, and data-governance review | Optional candidate only: **Missing.** |

No candidate has been validated with real pharmacy speech, Hindi/Marathi/Hinglish code-switching,
background noise, or representative hardware.

## 12. Intended activation modes

### 12.1 Wake-word mode

Recommended lifecycle contract:

```text
Disabled
  -> explicitly enable wake-word mode
  -> open default microphone
  -> WakeArmed (local detector only, persistent visible indicator)
  -> wake detected
  -> CaptureRequest (bounded in-memory pre-roll plus new speech)
  -> VAD ends utterance
  -> STT
  -> transcript callback
  -> future shared intent pipeline
  -> discard audio buffers
  -> WakeArmed
```

Requirements:

- Wake detection is local by default.
- STT is not running while merely armed.
- Any pre-roll buffer is bounded, memory-only, and immediately discarded.
- A visible state distinguishes `Disabled`, `Wake word ready`, `Listening`, and `Transcribing`.
- Mute/disable stops every audio track and disposes worklet/worker/helper state.
- Focus loss, minimize, device loss, and quit have explicit transitions.

Whether wake-word mode remains armed while the window is unfocused or minimized is a product and
privacy decision. The safest initial policy is to disarm on blur/minimize and require a visible,
intentional re-arm. Current source provides no evidence for background reliability.

### 12.2 Explicit conversation mode

Conversation mode must use the same capture, VAD, STT, and transcript callback. It changes only the
activation/session policy:

```text
Disabled
  -> user explicitly enables ConversationActive
  -> visible persistent microphone state
  -> VAD captures one utterance
  -> STT and transcript callback
  -> return to ConversationActive
  -> explicit Stop/Mute, focus loss, minimize, timeout, device loss, or quit
  -> Disabled
```

It must never silently survive a stop request, error, or application close. Navigation behavior
must be global and visible rather than tied to one routed component. An inactivity timeout and the
exact navigation policy remain product decisions.

## 13. Privacy and safety constraints

1. The application must distinguish "wake detector armed" from "transcribing".
2. No raw audio file, database row, event, analytics payload, crash log, or debug log should be
   created by default.
3. A short in-memory ring buffer may be necessary for wake-word pre-roll, but it must be bounded and
   zeroed/discarded after each attempt.
4. Wake-word mode must run the detector locally by default.
5. VAD/STT must receive audio only after wake or during explicitly enabled conversation mode.
6. Cloud/provider STT must be separately configured, disclosed, and disabled by default.
7. Provider behavior must not be called private or offline without provider documentation and
   runtime verification.
8. `MediaStreamTrack.stop()` (or native equivalent), worklet/worker disposal, helper termination,
   and callback unsubscription must be one idempotent cleanup operation.
9. Microphone denial, absence, disconnection, provider failure, and helper crash must leave typed
   input operational.
10. No voice component should query the customer database. Only the transcript enters the future
    shared intent layer, which then invokes approved backend capabilities.

## 14. Language findings

| Area | Finding | Status |
|---|---|---|
| Desktop Web Speech | Hook defines `hi-IN`, `mr-IN`, `en-IN`, but current components expose no selector and always start at `en-IN` | English path **Implemented.**; Hindi/Marathi selection **Missing.** |
| Android | User can choose Hindi, Marathi, or English; language tag and alternatives reach the PC | **Implemented.** |
| Backend phone endpoint | Accepts only `hi-IN`, `mr-IN`, `en-IN` | **Implemented.** |
| Medicine interpreter | Receives transcript and alternatives, not a language tag | Language/STT separation **Implemented.** |
| Hinglish | No dedicated language mode or validated STT behavior | **Unknown / not verified.** |
| Candidate local STT | Coverage differs; no engine covers the requirement by evidence alone | **Unknown / not verified.** until corpus testing |

Language selection belongs to STT configuration. Intent interpretation should continue to receive
plain transcript text and should not become a second speech engine or translation layer.

## 15. Recommended incremental direction

This is an architecture sequence, not authorization to implement it:

1. **Define one transcript-source contract.** It should expose state, start/stop/mute, errors,
   language, and final-transcript callbacks. Wrap the current Web Speech hook as a legacy adapter.
2. **Make voice lifecycle app-level.** A controller above routed screens should own activation and
   cleanup so route changes cannot strand a microphone session.
3. **Prove renderer-managed capture first.** In a later bounded spike, request the default microphone
   with `getUserMedia`, convert it to ephemeral PCM through Web Audio/`AudioWorklet`, and verify
   permission, device loss, blur, minimize, navigation, and close behavior on Windows/Electron 43.
4. **Keep processing interfaces separate.** `WakeDetector`, `SpeechSegmenter`, and `Transcriber`
   should consume/produce narrow data shapes. Do not bind capture to one model vendor.
5. **Use one capture stream.** Wake mode sends frames only to a local wake detector until activation;
   conversation mode bypasses wake detection but uses the same VAD/STT path.
6. **Converge at transcript.** Feed final text to the same input boundary as typed text and later to
   the approved shared intent pipeline. Do not create voice-specific business execution.
7. **Retain text and current confirmation safeguards.** Voice unavailability must not reduce core
   application function.
8. **Select engines only after evidence.** Use real pharmacy recordings, licensing review, language
   coverage, false activations, accuracy, failure recovery, packaging, and representative hardware.
9. **Fall back to WASAPI only if needed.** Choose a native helper if renderer capture cannot meet
   lifecycle/background requirements; do not expose arbitrary Node APIs.

The first later implementation decision is therefore renderer capture versus native capture, not
which STT model is popular.

## 16. Reuse map

| Existing element | Reuse |
|---|---|
| Electron origin-scoped audio permission | Reuse unchanged initially |
| `contextIsolation` and no Node integration | Preserve |
| Talk/F9/headset activation UI | Reuse as explicit activation controls |
| `useSpeech` | Wrap as optional Web Speech transcript adapter; do not reuse as raw capture |
| `RequestLine`/`OrderLine` transcript callbacks | Reuse at transcript boundary |
| "heard -> understood -> confirm" UI | Reuse |
| `inventory.interpretSpoken` | Reuse for current medicine text interpretation only |
| `voice.recordOutcome` and replay tooling | Reuse to compare transcript outcomes; add no audio |
| Phone transcript relay | Keep optional and separate from desktop capture |
| Existing backend business commands/queries | Reuse exclusively for execution |

## 17. Unresolved questions

1. Does `getUserMedia` plus `AudioWorklet` behave reliably in Electron 43 on the target Windows
   versions when focused, blurred, minimized, restored, and navigated?
2. Which Windows default endpoint role should RxPharma follow if WASAPI is needed: console,
   multimedia, or communications?
3. Should wake-word mode disarm on blur/minimize, or remain armed with a persistent OS/app
   indication?
4. What wake phrase and pronunciations are required in English, Hindi, Marathi, and Hinglish?
5. What false-activation and missed-activation rates are acceptable in a pharmacy?
6. Which real microphones are present on deployment PCs, and how do default-device changes behave?
7. Which STT engine accurately handles medicine brands, quantities, batch tails, and code-switching?
8. Which candidate licenses and commercial terms permit deployment?
9. How are model files packaged, updated, integrity-checked, and removed without making AI
   mandatory?
10. What maximum in-memory pre-roll and conversation inactivity timeout are acceptable?
11. Does the current Chromium on-device Web Speech implementation expose required language packs in
    Electron, or is it unavailable despite browser documentation?
12. Can any candidate meet target constraints on representative 4 GB hardware? This stage provides
    no answer and ran no benchmark.

## 18. Source references

### 18.1 Repository sources inspected

- `app/frontend/src/hooks/useSpeech.ts`
- `app/frontend/src/hooks/usePhoneVoice.ts`
- `app/frontend/src/components/RequestLine.tsx`
- `app/frontend/src/components/OrderLine.tsx`
- `app/frontend/src/screens/Counter.tsx`
- `app/frontend/src/App.tsx`
- `app/frontend/src/ipc.ts`
- `app/frontend/package.json`
- `app/frontend/tests/RequestLineVoice.test.tsx`
- `app/frontend/tests/OrderLine.test.tsx`
- `app/desktop/main.js`
- `app/desktop/preload.js`
- `app/desktop/package.json`
- `app/desktop/tests/voice.test.cjs`
- `app/backend/rxpharma/api/voice_api.py`
- `app/backend/rxpharma/kernel/voice_inbox.py`
- `app/backend/rxpharma/contexts/voice/__init__.py`
- `app/backend/rxpharma/contexts/inventory/spoken.py`
- `app/backend/tests/test_voice_relay.py`
- `app/backend/tests/test_voice_metrics.py`
- `app/backend/requirements.txt`
- Android comparison sources already indexed in the master context:
  `device/Dictation.kt`, `shop/Voice.kt`, and `ui/VoiceCard.kt`.

### 18.2 External technical references

- Electron session permission handling:
  <https://www.electronjs.org/docs/latest/api/session>
- Electron `MediaAccessPermissionRequest`:
  <https://www.electronjs.org/docs/latest/api/structures/media-access-permission-request>
- MDN `getUserMedia`:
  <https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia>
- MDN secure loopback contexts:
  <https://developer.mozilla.org/en-US/docs/Web/Security/Defenses/Secure_Contexts>
- MDN `AudioWorklet`:
  <https://developer.mozilla.org/en-US/docs/Web/API/AudioWorklet>
- MDN `MediaStreamAudioSourceNode`:
  <https://developer.mozilla.org/en-US/docs/Web/API/MediaStreamAudioSourceNode>
- MDN `MediaStreamTrack.stop`:
  <https://developer.mozilla.org/en-US/docs/Web/API/MediaStreamTrack/stop>
- MDN `SpeechRecognition`:
  <https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition>
- Microsoft WASAPI stream capture:
  <https://learn.microsoft.com/en-us/windows/win32/coreaudio/capturing-a-stream>
- Microsoft default audio endpoint API:
  <https://learn.microsoft.com/en-us/windows/win32/api/mmdeviceapi/nf-mmdeviceapi-immdeviceenumerator-getdefaultaudioendpoint>
- Windows app speech recognition and language behavior:
  <https://learn.microsoft.com/en-us/windows/apps/develop/input/speech-recognition>
  and
  <https://learn.microsoft.com/en-us/windows/apps/develop/input/specify-the-speech-recognizer-language>
- openWakeWord:
  <https://github.com/dscripka/openWakeWord/blob/main/README.md>
- Picovoice Porcupine:
  <https://picovoice.ai/docs/quick-start/porcupine-nodejs/>
- sherpa-onnx:
  <https://k2-fsa.github.io/sherpa/onnx/index.html>
  and
  <https://k2-fsa.github.io/sherpa/onnx/kws/index.html>
- Silero VAD:
  <https://github.com/snakers4/silero-vad/blob/master/README.md>
- Vosk models:
  <https://alphacephei.com/vosk/models>
- whisper.cpp:
  <https://github.com/ggml-org/whisper.cpp/blob/master/README.md>
- OpenAI Whisper language table:
  <https://github.com/openai/whisper/blob/main/whisper/tokenizer.py>

## 19. Stage boundary

This document does not authorize code changes, dependencies, models, benchmarks, wake-word
implementation, VAD implementation, STT implementation, or intent architecture.

The next roadmap stage is **Stage 3 - Pharmacist Intent Catalogue**, and it begins only when
explicitly requested.
