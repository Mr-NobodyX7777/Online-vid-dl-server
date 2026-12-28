# OVDS - (Online Video Download Server)

A personal HTTP service that downloads media from supported websites using yt-dlp, converts audio with FFmpeg, and keeps a history of jobs and files. Any program on your network can use it, including the companion mobile app.

# How the server fits together:

<img width="750" alt="image" src="https://github.com/user-attachments/assets/d5c17137-3077-4601-9e19-1e936e9f0a00" />


The server runs on a computer you control. It is not a public service.

## Features

- Queue downloads from more than 1,000 sites supported by yt-dlp
- Video (best or a chosen maximum height) and audio (MP3, M4A, WAV, FLAC)
- Live progress, speed, and ETA for each job
- Cancel active jobs, delete finished ones, and stream finished files with seeking support
- Job history stored in SQLite, so it survives restarts
- Bounded queue (two concurrent downloads by default)
- One-click launcher for Windows that shows the address and API key

## Requirements

- Python 3.11 or newer
- FFmpeg, for audio downloads and for merging best-quality video
- Deno, recommended, for YouTube formats that need JavaScript challenges
- Windows is the tested platform for the launcher; the API itself runs anywhere Python does

## Quick start (Windows)

1. Put the `backend` folder somewhere permanent.
2. Double-click `backend\start_server.bat`.

The first run creates a Python environment, installs the dependencies, creates `backend\.env` with a random API key, and starts the server. The window shows:

- the **server address** to use in clients, for example `192.168.1.20:8765`
- the **API key**, which is also copied to the clipboard
- whether FFmpeg and Deno were found

Keep the window open while you use the server. Press Ctrl+C to stop it.

## Manual start

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows; use source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
python -m app
```

Interactive API documentation is available at `http://127.0.0.1:8765/docs` while the server runs.

## Configuration

Settings are read from `backend/.env`:

| Key | Default | Meaning |
|---|---|---|
| `API_HOST` | `127.0.0.1` | Address to listen on. Use `0.0.0.0` to accept connections from other devices |
| `API_PORT` | `8765` | Port |
| `API_KEY` | generated on first run | Bearer key. Must be at least 24 characters |
| `DOWNLOAD_DIR` | `backend/downloads` | Where finished files are stored |
| `DB_PATH` | `backend/data/history.sqlite3` | Job history database |
| `MAX_CONCURRENT_DOWNLOADS` | `2` | Jobs that run at once |
| `CORS_ORIGINS` | empty | Comma-separated browser origins allowed to call the API |

`.env.example` shows the format. Copy it to `.env` and set a real key if you configure the server by hand. Never commit `.env`.

## Using the API

- **Integration guide:** [`docs/SERVER_INTEGRATION_GUIDE.md`](docs/SERVER_INTEGRATION_GUIDE.md) covers authentication, every endpoint, the job lifecycle, errors, and examples in Python, JavaScript, and curl.
- **Endpoint reference:** [`docs/API_SPEC.md`](docs/API_SPEC.md) lists the routes and request formats.
- **Live reference:** `/docs` on a running server.

Every endpoint except `/api/v1/health` requires the header `Authorization: Bearer <API_KEY>`.

## Tests

```bash
cd backend
pip install pytest httpx
python -m pytest
```

The tests run real downloads against a local HTTP server, so they don't need internet access. The audio test runs only when FFmpeg is installed.

## Project layout

```
backend/
  app/            server code (FastAPI, yt-dlp engine, SQLite history)
  tests/          API and engine tests
  start_server.bat  one-click launcher (Windows)
  start_server.py   launcher logic
  requirements.txt
docs/
  SERVER_INTEGRATION_GUIDE.md   how to connect a program to the server
  API_SPEC.md                   endpoint reference
  PLATFORM_SETUP.md             notes for client apps
```

## Not included yet

- **Pause and resume.** The endpoints return `501` until they can be done safely.
- **Per-client keys.** There is one shared key and one shared history. Anyone with the key can list, download, and delete everything.
- **Notifications** when downloads finish while a client app is closed.
- **Automatic cleanup.** Files and history are kept until you delete them.
- **Remote access.** The server is designed for a home network. For access from outside, use a VPN such as Tailscale or WireGuard rather than port forwarding.

Sites change frequently. If a site stops working, update yt-dlp (`pip install -U yt-dlp`) before reporting a bug. Some sites, such as those with bot protection or DRM, cannot be downloaded by this server.

## Legal

Use this server only for content you own, have permission to save, or are otherwise legally entitled to download. It does not bypass DRM, paywalls, or access controls. Check each site's terms of service before downloading from it.

## License

Personal project. Add a license file before publishing if you want others to reuse the code.
