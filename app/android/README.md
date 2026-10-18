# RxPharma scanner (Android)

The phone side of RxPharma. It pairs with the shop PC by QR, reads strips on the phone, and works in the mode the PC screen is in:

| PC screen is... | The phone... |
|---|---|
| **Counter** (a sale) | becomes a point-and-trigger strip scanner |
| **Receiving a bill** | scans strip by strip against the bill's lines, or photographs a whole **mat** of strips |
| nothing open (**Idle**) | waits; scans are refused with "station idle" |

Modules: `:app` (Compose UI, CameraX, shop API, outbox) and `:ocr` (the on-phone strip reader, photo-quality and burst scoring, plain Kotlin).

## Build and install

**Android Studio:** open this folder (`app/android`), let Gradle sync, plug the phone in and press Run.

**Command line** (Windows; Android Studio's JDK is fine):

```bat
set JAVA_HOME=C:\Program Files\Android\Android Studio\jbr
set ANDROID_HOME=%LOCALAPPDATA%\Android\Sdk
gradlew.bat :app:assembleDebug
adb install -r app\build\outputs\apk\debug\app-debug.apk
```

`adb` is in `%LOCALAPPDATA%\Android\Sdk\platform-tools`. On the phone: Settings > About phone > tap *Build number* seven times, then Settings > Developer options > turn on **USB debugging**, connect by USB and accept the prompt. `adb devices` must list the phone.

Tests: `gradlew.bat :app:testDebugUnitTest :ocr:test`. If Gradle's JVM dies with "insufficient memory" on a busy PC, run with
`-Dorg.gradle.jvmargs="-Xmx2g -XX:+UseSerialGC" -Pkotlin.compiler.execution.strategy=in-process`.

Needs Android 8.0 (API 26) or newer and a back camera.

## Pair with the shop

1. On the shop PC open Settings > Phones > *Show pairing code* (the code names the PC screen - *station* - this phone will serve; the default is `main`).
2. Open the app, allow the camera, point it at the code, type your name, tap **Pair**.

The phone is bound to that station for good and only talks to the PC whose certificate fingerprint is in the QR. The station and its live mode show in the banner at the top of every screen (checked every 3 s while the app is on screen).

## Counter mode

When the PC screen is at the counter the phone shows the camera full screen. Point at a strip and press **Scan** or the **volume-down key**.

1. A burst of 3 stills is taken (the number is in Settings) with exposure and focus locked as far as the phone allows (see strategies). The sharpest one without glare is kept; if every photo is glared the sharpest is used and you are told.
2. The phone reads the text on the phone. The text (not the photo) goes to the PC. Only if the phone cannot read anything is the photo sent for the PC to read.
3. The answer shows medicine, batch and verdict, with different beeps/buzzes: one short beep = **OK** (exact batch and expiry), two beeps = **check** / which batch, long low tone = **not matched** or could not read.

Every scan is queued on the phone first and keeps one id, so a dropped Wi-Fi never loses a scan and a retry is never counted twice. If the PC screen is idle the scan is kept for 2 minutes, then handed back ("scan again").

## Receiving and mat mode

When the PC screen is receiving a bill, the usual bill list and strip-by-strip scanning still work. A **Mat** button appears (on the bill list and inside a bill).

1. Choose the sheet (**A4 - 6 strips** or **A3 - 20 strips**), lay the strips on it, one per slot, text up.
2. Aim so all four corner markers are in view. The status line reads *Detected n/4 markers - Ready*, or says what to fix: move closer (text must be at least 20 px high on the photo, 30 px is good), mat cut off, phone tilted more than 15 degrees, mat too small in the frame. Numbered slot boxes are drawn over the preview from the markers.
3. **Take mat photo**. A full-resolution still (the camera's maximum-resolution mode where it has one) is uploaded with its capture details. If the network is down the JPEG stays in the app's cache and is retried until the PC has it.
4. Every second the phone asks the PC how the slots read and shows a chip per slot: *pending, matched, check, not on bill, unread, empty*, with the bill line when known.
5. **Rescan slot n** re-shoots the same mat for just that slot (same mat id, `only=n`).

The phone never accepts anything: confirming slots happens on the PC.

### Print and place the mat

Download the true-scale sheet from the PC's shop server (`/station/mat-layouts/a4-6.pdf` or `a3-20.pdf`; `.png` also works). Print at **100% / actual size** (not "fit to page") on matte white paper, and check with a ruler that a corner marker is 20 mm wide. Lay it flat on a dark or plain table, away from reflections.

| Sheet | Slots | Phone height above the mat |
|---|---|---|
| A4 landscape (297 x 210 mm), 2 x 3 | 6 | about 35-40 cm |
| A3 landscape (420 x 297 mm), 5 x 4 | 20 | about 55 cm |

Hold the phone flat and parallel to the sheet. Turn the phone so the sheet's long side runs along the phone's long side to fill the frame. Keep the four corner markers clear of hands and strips.

## Capture strategies (chosen automatically)

The app reads the back camera's Camera2 capabilities once and picks:

* **A - full manual**: the phone has the MANUAL_SENSOR capability and adjustable focus. Exposure time, ISO and focus distance are fixed from what the camera's own auto settled on (exposure is capped near 1/125 s to avoid hand shake, ISO is raised instead).
* **B - locked auto**: only AE lock is available. Auto exposure and autofocus are locked, with an exposure compensation (see torch).
* **C - plain auto**: nothing can be locked; the camera runs as normal.

The strategy, the camera profile id, exposure, ISO and resolution are recorded with every scan (the `X-Capture-Meta` header / `meta` field).

## Torch, polariser film and lighting

Settings (bill list, counter and mat screens) has:

* **Torch**: *off*, *on*, or *torch + polariser film*. The last is the same torch setting but means your crossed polariser film is fitted over the torch and lens to cut glare off foil; the screen reminds you, and it is recorded as `polariser`. A bare torch is exposed 0.5 EV darker, the film 0.5 EV brighter.
* **Lighting** in the shop: daylight, tube, LED or dim - noted for the trial log.
* **Photos per scan** (burst size, default 3).

Settings are kept on the phone.

## Trial mode

Switch **Trial mode** on in Settings. Each scan then carries `trial: true` and the PC keeps a row in its strip-trial log (phone model/profile, strategy, torch, exposure, resolution, strips per photo, slot, lighting, attempt) so each strip can be judged afterwards and the best setup found. With it off nothing is logged.

## Troubleshooting

* **"Station: idle"** - nothing is open on the PC screen. Start a sale (counter) or open a bill in Receiving on the PC.
* **"Can't reach the shop PC"** - the phone must be on the shop Wi-Fi with RxPharma open on the PC. Scans and mat photos wait on the phone and are sent when it is back in range.
* **Wrong shop / "not found at its usual address"** - pair again from the PC's QR.
* **"Could not see all four corner markers"** (422) - hold the phone higher so the whole sheet shows, keep the markers clear, and check the sheet was printed at 100%.
* **Text too small** - the guide wants at least 20 px of text height; move closer (A4: 35-40 cm, A3: 55 cm) or use the A4 sheet for fewer strips.
* **"Glare in every photo"** - tilt the sheet or strip, turn the torch off, or use the polariser film.
* **Blurred** - hold steady, let it focus (tap the picture to focus), and keep light on the strips.
* **Volume key does nothing** - it only fires on the counter and mat screens.
* **Waiting scans after a restart** - scans and mat photos are kept on the phone and retried when the app is open again and the PC is in reach.
* Gradle crashes with "insufficient memory" - see the Tests note above.
