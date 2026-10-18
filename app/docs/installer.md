# Building the installer

The pharmacist is handed one installer. It carries everything the app needs, so nothing is installed first: no Python, no
version to pick, no environment variable to edit (ADR-031).

## What it carries

```
resources/python           embeddable Python 3.12 with the backend's packages already installed
resources/backend          the backend's source (no tests, no databases, no scanned bills, no certificates)
resources/frontend/dist    the built UI
```

The shell (`main.js`) uses the Python in `resources/python` and nothing else when installed. The shop's data (database,
bills, print output) lives in `%APPDATA%\rxpharma-desktop`, never in the install folder, so it survives an upgrade and an
uninstall. The installer is per user: it needs no administrator password.

## Build it

From `app/desktop`, on Windows with Node and internet access:

```
npm install
npm run dist
```

That runs `scripts/stage.cjs`, then `electron-builder`:

1. builds the UI if `app/frontend/dist` is missing (run `npm run build` in `app/frontend` first for a fresh one);
2. downloads Python 3.12 from python.org, **refusing it unless it matches the SHA-256 pinned in the script**;
3. installs `app/backend/requirements.txt` into it (without `pytest`; `requirements-ocr.txt` is never installed);
4. copies the backend and the UI;
5. writes `dist-installer\RxPharma Setup 1.0.0.exe` (about 130 MB).

`npm run pack` builds the unpacked app only (`dist-installer\win-unpacked\RxPharma.exe`), which is quicker for trying it.
`npm run stage -- --arch win32` stages a 32-bit Python for a 32-bit Windows 10 PC (Electron 43 is the last release with
a 32-bit build; build with `electron-builder --win --ia32` as well).

## Before handing it out

- **It is not code-signed.** Windows SmartScreen will warn the first time. A code-signing certificate fixes that; until
  then tell the pharmacist to choose "More info" then "Run anyway".
- **It has the default Electron icon.** Add one under `build-resources` and remove `signAndEditExecutable: false`.
- **Updating Python or Electron** means changing `PYTHON_VERSION` and its pinned checksums in `scripts/stage.cjs` (compare
  them with the python.org release page), or the `electron` version in `package.json`, and rebuilding.
- The install and uninstall of the `.exe` itself were not exercised on a clean PC; the unpacked app was (it started its
  own Python, served the UI and created its data in the user's profile).

## Optional: reading scanned PDF bills

Scanned (image-only) PDF bills need OCR, which is not in the default install. To add it to a PC:
`resources\python\python.exe -m pip install -r requirements-ocr.txt` (from the backend folder). Without it a scanned bill is
left for a person to type, and everything else works.
