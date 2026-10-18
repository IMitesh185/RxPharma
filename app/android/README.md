# RxPharma phone app (Android)

The phone side of RxPharma. It does three things:

1. **Pairs** with the shop PC by QR code.
2. **Shows what the PC screen is doing** (the *station* banner: Counter, Receiving bill or Idle).
3. **Attaches a photo of a prescription** to the bill the PC is on. The photo is only stored with the bill. The phone never reads it.

The phone does not scan or read medicine strips. Receiving a distributor's bill is done by eye on the PC.

Single module: `:app` (Compose UI, CameraX, shop API, outbox).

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

Tests: `gradlew.bat :app:testDebugUnitTest`. If Gradle's JVM dies with "insufficient memory" on a busy PC, run with
`-Dorg.gradle.jvmargs="-Xmx2g -XX:+UseSerialGC" -Pkotlin.compiler.execution.strategy=in-process`.

Needs Android 8.0 (API 26) or newer and a back camera.

## Pair with the shop

1. On the shop PC open Settings > Phones > *Show pairing code* (the code names the PC screen - *station* - this phone will serve; the default is `main`).
2. Open the app, allow the camera, point it at the code, type your name, tap **Pair**.

The phone is bound to that station for good and only talks to the PC whose certificate fingerprint is in the QR. The station and its live mode show in the banner at the top of the screen (checked every 3 s while the app is on screen).

## Attach a prescription

1. On the main screen tap **Attach a prescription**.
2. Hold the phone flat over the prescription and tap **Take photo**. One still photo is taken with the back camera.
3. Check the picture. **Retake** takes it again. **Attach** sends it.

Which bill it goes to:

* If the PC screen is on a counter sale, the photo is attached to that sale's bill. The screen says so.
* If the PC is not on a bill, the screen asks you to **type the bill number**. One of the two is always needed.
* An optional note (up to 200 characters) can go with the photo.

The photo is made about 2400 px on its long side and saved as a JPEG well under the server's 4 MB limit, so the writing stays readable.

What you see afterwards:

* **Attached to bill ...** - the shop PC has it.
* **Saved. It will be sent when the shop PC is reachable.** - the photo is kept on the phone and sent on its own when the PC is back in range.
* **Not attached. ...** - the shop PC refused it (for example no such bill). Tap **Try again** to fix the bill number, or cancel.

The photo is saved on the phone first and keeps one id (a UUID made when the photo is taken), so a dropped Wi-Fi never loses it and a retry is never counted twice. Waiting photos are also retried in the background, even when the app is closed. At most 20 wait at once.

### What the phone sends

`POST /prescriptions` with the phone's device key, JSON `{prescriptionId, saleId, billNo, takenAt, note, photo}`. `saleId` comes from `GET /station/current` (only set when the PC is at the counter); `billNo` and `note` are left out when empty; `photo` is the base64 JPEG. The answer is `{prescriptionId, billNo, replayed}`; `422` means no bill was named and `400` a bad photo.

## Troubleshooting

* **"Station: idle"** - nothing is open on the PC screen. You can still attach a photo by typing the bill number.
* **"Can't reach the shop PC"** - the phone must be on the shop Wi-Fi with RxPharma open on the PC. Photos wait on the phone and are sent when it is back in range.
* **Wrong shop / "not found at its usual address"** - pair again from the PC's QR.
* **"Too many photos are waiting"** - get in range of the shop PC so the waiting photos can be sent.
* **Waiting photos after a restart** - they are kept on the phone and retried when the PC is in reach.
* Gradle crashes with "insufficient memory" - see the Tests note above.
