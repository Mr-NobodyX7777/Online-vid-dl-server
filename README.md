# YouTube DL Mobile

A personal media downloader made of two parts:

- **Engine** (`backend/`): a FastAPI service around yt-dlp and FFmpeg, with a SQLite job history
  and a bounded download queue. Runs on your computer or a home server.
- **App** (`mobile/`): a Flutter client for Android and iOS. It queues downloads, shows progress,
  receives links shared from other apps, and saves or shares finished files.

The engine stays on a machine with a real Python and FFmpeg. The phone is the controller.

## Status

- Backend: tested (16 tests, including real downloads, audio conversion, cancellation and restart
  recovery). Run `python -m pytest` from `backend/`.
- Mobile: code complete for the features listed below, **not yet compiled or run on a device**.
  Run `flutter analyze` and `flutter test` first; see "Build and test" below.

## Features

- Connect to the engine by LAN address and API key, tested before saving. The key lives in the
  Keychain or Keystore.
- Inspect a link, pick media type and quality (only qualities the source offers), and queue it.
- Share a link from another app into the app; it's queued with your default settings.
- Queue screen with live progress, speed and ETA; cancel, retry and remove.
- Library of finished downloads; "Save or share" fetches the file and opens the system share
  sheet (Save to Files on iOS, Drive or Files on Android).
- Works with the app in the foreground on iOS; downloads continue on the server regardless.

## Run the engine

Python 3.11+ and FFmpeg (optional; needed for audio and for merging best-quality video).

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m app
```

On first run it creates `backend/.env` with a random API key. Read the key from that file and
enter it in the app's Settings.

- API docs: `http://127.0.0.1:8765/docs`
- To reach it from your phone, set `API_HOST=0.0.0.0` in `.env`, allow the port through your
  firewall, and use `http://<computer LAN IP>:8765` in the app.

Configuration (`backend/.env`):

| Key | Default | Meaning |
|---|---|---|
| `API_HOST` | `127.0.0.1` | Bind address |
| `API_PORT` | `8765` | Port |
| `API_KEY` | generated | Bearer key, at least 24 characters |
| `DOWNLOAD_DIR` | `backend/downloads` | Where finished files live |
| `DB_PATH` | `backend/data/history.sqlite3` | Job history |
| `MAX_CONCURRENT_DOWNLOADS` | `2` | Jobs running at once |
| `CORS_ORIGINS` | empty | Comma-separated browser origins, if you add a web client |

## Build the app

Requires the Flutter SDK 3.33 or newer (the code uses `initialValue` on dropdowns and
`Color.withValues`).

```bash
cd mobile
flutter create . --platforms=android,ios     # generates platform folders
flutter pub get
flutter analyze
flutter test
```

Then follow **docs/PLATFORM_SETUP.md** for the manifest, Info.plist and iOS share-extension steps.
Those cannot be generated from Dart and are required for LAN access and sharing to work.

```bash
flutter run                          # on a connected device
flutter build apk --debug            # installable Android build
flutter build appbundle --release    # Play Store bundle (needs a signing key)
flutter build ipa                    # iOS (macOS + Xcode + Apple Developer account)
```

## Not included yet

- Android notifications and a foreground service for long transfers while the app is closed.
- Pause and resume (the engine returns `501` until it can be done safely).
- Playback inside the app; finished files open in the system share sheet.
- Store listings. App Store and Google Play policies restrict YouTube downloaders, and YouTube's
  terms forbid downloading outside its own features. This is most realistic as a personal or
  sideloaded app. Only download content you own or are licensed to save.

## Legal

Use this for content you own, have permission to save, or are otherwise legally entitled to
download. It does not bypass DRM, paywalls or access controls.
