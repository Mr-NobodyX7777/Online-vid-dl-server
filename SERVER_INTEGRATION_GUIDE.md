# Download Server: Integration Guide

This guide explains how to connect a program to the download server. It covers setup, authentication, every endpoint, the job lifecycle, file retrieval, errors, and examples in Python and JavaScript.

AKA this file is to make the proccess of integrating the server with whatever you are making easier :) Mr.NobodyX7777

The server downloads media from supported websites (YouTube and many others, via yt-dlp), converts audio with FFmpeg, and keeps a history of jobs and files. Your program sends it requests over HTTP and receives JSON and files back.

---

## 1. Requirements

- The server must be running on a computer you control. It is not a public service.
- Your program must be able to reach the server's address on the network.
- You need the server's **address** and **API key**. The key is a password. Treat it like one.

## 2. Addresses

| Where your program runs | Base address |
|---|---|
| Same computer as the server | `http://127.0.0.1:8765` |
| Another computer or phone on the same Wi-Fi | `http://<server LAN IP>:8765` (for example `http://192.168.1.20:8765`) |

All API routes start with `/api/v1`. For example, the download route is `http://127.0.0.1:8765/api/v1/download`.

The server is only reachable from other devices when it listens on the network. The launcher (`start_server.bat`) sets this automatically. If you run the server manually, `API_HOST=0.0.0.0` must be set in `backend/.env`.

The interactive API reference is available at `http://<address>:8765/docs` while the server runs. It lists every route and lets you try them.

## 3. Authentication

Every endpoint except `/health` requires a bearer token in the `Authorization` header:

```
Authorization: Bearer <API_KEY>
```

- Missing or wrong key: the server returns `401` with `{"detail": "Missing or invalid API key"}`.
- The key is stored in `backend/.env` on the server as `API_KEY=...`. It is created the first time the server starts and does not change unless someone edits that file.
- One key is shared by all clients. There are no per-user accounts.

**Never** put the key in code that is shared, published, or committed to version control. Load it from an environment variable or a local config file that is excluded from version control. Never ship it inside a mobile or desktop app that will be given to other people. Each installation should ask its user for their own server address and key.

## 4. Conventions

- Request and response bodies are JSON (`Content-Type: application/json`), except file downloads, which return the raw file bytes.
- Times are ISO 8601 strings in UTC, for example `2026-12-26T14:05:10+00:00`.
- Errors return JSON with a `detail` field: `{"detail": "message"}`.
- IDs are 12-character hexadecimal strings, for example `a1b2c3d4e5f6`.

## 5. Endpoints

### 5.1 Health (no key required)

`GET /api/v1/health`

```json
{"status": "ok", "service": "YouTube DL Mobile API", "version": "0.2.0"}
```

Use this to check that the server is reachable before trying anything else. It does not check the key.

### 5.2 Server settings

`GET /api/v1/settings`

```json
{
  "api_host": "0.0.0.0",
  "api_port": 8765,
  "download_dir": "C:\\...\\backend\\downloads",
  "max_concurrent_downloads": 2,
  "ffmpeg_available": true,
  "yt_dlp_version": "2026.12.12"
}
```

Use `ffmpeg_available` to decide whether to offer audio downloads. Audio downloads are refused when this is `false`.

### 5.3 Inspect a link (media details)

`GET /api/v1/info?url=<encoded link>`

Returns details about the media without downloading it:

```json
{
  "title": "Video title",
  "thumbnail": "https://...",
  "duration": 275,
  "uploader": "Channel name",
  "webpage_url": "https://...",
  "formats": [
    {"format_id": "137", "ext": "mp4", "resolution": "1920x1080", "height": 1080,
     "fps": 30, "vcodec": "avc1", "acodec": "none", "filesize": 123456789, "note": "1080p"}
  ]
}
```

- `duration` is in seconds (may be `null`).
- `formats` contains up to the last 80 formats. Use `height` to decide which qualities to offer.
- Returns `422` with a readable `detail` if the link can't be read.

### 5.4 List formats

`GET /api/v1/formats?url=<encoded link>`

Returns `{"formats": [...]}` with every available format, in the same shape as above.

### 5.5 Start a download

`POST /api/v1/download`

Request body:

```json
{
  "url": "https://www.youtube.com/watch?v=...",
  "media_type": "video",
  "quality": "1080p",
  "audio_format": "mp3"
}
```

| Field | Required | Values | Default |
|---|---|---|---|
| `url` | yes | a valid `http` or `https` URL | — |
| `media_type` | no | `video`, `audio` | `video` |
| `quality` | no | `best`, `2160p`, `1440p`, `1080p`, `720p`, `480p`, `360p` | `best` |
| `audio_format` | no | `mp3`, `m4a`, `wav`, `flac` | `mp3` |

Returns **`202 Accepted`** with the new job. The job's `id` is also returned as `download_id`:

```json
{
  "id": "a1b2c3d4e5f6",
  "download_id": "a1b2c3d4e5f6",
  "url": "https://...",
  "status": "queued",
  "progress": 0.0,
  "options": {"media_type": "video", "quality": "1080p", "audio_format": "mp3"},
  "created_at": "2026-12-26T14:05:10+00:00",
  "updated_at": "2026-12-26T14:05:10+00:00",
  "title": null,
  "filepath": null,
  "filename": null,
  "filesize": null,
  "error": null,
  "speed": null,
  "eta": null
}
```

Notes:

- The download runs in the background. The request returns immediately.
- Downloads run **two at a time** by default (`max_concurrent_downloads`). Others wait with status `queued`.
- Audio requests are refused with `422` when FFmpeg is not installed on the server.
- Invalid fields return `422`.

### 5.6 List jobs

`GET /api/v1/downloads`

Returns an array of all jobs, newest first. Each item has the same shape as the job above, with the fields filled in as the job progresses.

### 5.7 Get one job

`GET /api/v1/downloads/{id}`

Returns a single job. Poll this endpoint to track progress. Returns `404` if the ID is unknown.

### 5.8 Download the finished file

`GET /api/v1/downloads/{id}/file`

- Returns the file bytes with a sensible `Content-Type`.
- The file name is in the job's `filename` field.
- Only works when the job's `status` is `completed`. Otherwise returns `409`.
- Supports HTTP **range requests** (`Range: bytes=0-999`, responds `206 Partial Content`), so players can seek and you can resume reads. Use this for streaming previews.

### 5.9 Cancel or delete a job

`DELETE /api/v1/downloads/{id}`

Behaviour depends on the job's current state:

- **Active job** (`queued`, `downloading`, `processing`): the job is cancelled. Returns the job, with `status` `cancelling` (briefly) and then `cancelled`. Partial files are removed.
- **Finished job** (`completed`, `failed`, `cancelled`): the job record and its file are deleted. Returns `{"deleted": "<id>"}`.

### 5.10 Pause and resume

`POST /api/v1/downloads/{id}/pause` and `POST /api/v1/downloads/{id}/resume`

Not supported yet. They return `501`. Use cancel and retry instead.

## 6. Job lifecycle

```
queued ──► downloading ──► processing ──► completed
  │            │               │
  │            └───────────────┴──► failed     (see "error")
  └──► cancelling ──► cancelled
```

| Status | Meaning |
|---|---|
| `queued` | Waiting for a free download slot |
| `downloading` | Bytes are being fetched. `progress` (0–100), `speed`, and `eta` update |
| `processing` | Download finished; FFmpeg is converting or merging. Progress is not meaningful here |
| `completed` | `filename`, `filepath`, and `filesize` are set. The file can be fetched |
| `failed` | `error` explains why (for example, "Requested format is not available") |
| `cancelling` | Cancel was requested; cleanup in progress (transient) |
| `cancelled` | Stopped by the user |

**Progress display tips**

- Show a determinate progress bar only while `status` is `downloading` and `progress` is greater than 0.
- Show an indeterminate indicator for `queued` and `processing`.
- `speed` and `eta` are human-readable strings, such as `"2.1MiB/s"` and `"00:42"`. Show them as-is.

**Restarts:** if the server is restarted while a job is active, that job is marked `failed` with the message "The server stopped before this download finished." Retry it by creating a new download.

**Retention:** job history and finished files are kept until deleted with `DELETE`. Nothing is removed automatically.

## 7. Errors

| Code | When | Typical `detail` |
|---|---|---|
| `401` | Missing or wrong API key | `Missing or invalid API key` |
| `404` | Unknown job ID, or the file is no longer on disk | `Download not found` |
| `409` | File requested before the job completed | `Download is not complete` |
| `422` | Invalid request body, unreadable link, or audio without FFmpeg | Readable message |
| `501` | Pause or resume | `Pause/resume is not supported yet.` |

For `422` responses from `/info` and `/formats`, the `detail` text comes from yt-dlp. It is usually specific (for example, "Video unavailable" or "Private video") and is safe to show to the user.

Network errors (server not running, wrong address, or a different Wi-Fi network) appear as connection failures in your HTTP client. Show a message that tells the user to check that the server is running and that their device is on the same network.

## 8. Recommended integration flow

1. **Setup screen:** ask for the server address and API key. Call `GET /health` to confirm the address, then `GET /settings` with the key to confirm the key. Store the key securely.
2. **Inspect:** when the user pastes a link, call `GET /info`. Show the title, thumbnail, and available heights from `formats`.
3. **Queue:** call `POST /download` with the user's choices. Keep the returned `id`.
4. **Track:** poll `GET /downloads/{id}` about every 2 seconds while the job is active. Stop polling when `status` is `completed`, `failed`, or `cancelled`. Polling more often than every second is unnecessary.
5. **Retrieve:** when `completed`, call `GET /downloads/{id}/file` and save or stream it. Use the `filename` for the saved name.
6. **Clean up:** call `DELETE /downloads/{id}` when the user no longer needs the file on the server.

Don't poll in a tight loop. If your app is in the background, pause polling and refresh the job list when the app returns to the foreground.

## 9. Examples

### curl

```bash
KEY="your-api-key"
BASE="http://127.0.0.1:8765/api/v1"

# Start a download
curl -s -X POST "$BASE/download" \
  -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"url":"https://www.youtube.com/watch?v=VIDEO_ID","quality":"720p"}'

# Check a job
curl -s "$BASE/downloads/JOB_ID" -H "Authorization: Bearer $KEY"

# Download the file
curl -s -o video.mp4 "$BASE/downloads/JOB_ID/file" -H "Authorization: Bearer $KEY"
```

### Python (httpx)

Install with `pip install httpx`.

```python
import os
import time
import httpx

BASE = os.environ.get("DL_SERVER", "http://127.0.0.1:8765") + "/api/v1"
HEADERS = {"Authorization": f"Bearer {os.environ['DL_API_KEY']}"}
TERMINAL = {"completed", "failed", "cancelled"}


def download(url: str, media_type="video", quality="best", audio_format="mp3") -> str:
    """Queue a download, wait for it to finish, save the file, and return the saved name."""
    r = httpx.post(f"{BASE}/download", headers=HEADERS, timeout=30, json={
        "url": url, "media_type": media_type, "quality": quality, "audio_format": audio_format,
    })
    r.raise_for_status()
    job_id = r.json()["id"]

    while True:
        job = httpx.get(f"{BASE}/downloads/{job_id}", headers=HEADERS, timeout=30).json()
        if job["status"] in TERMINAL:
            break
        time.sleep(2)

    if job["status"] != "completed":
        raise RuntimeError(f"Download {job['status']}: {job.get('error')}")

    with httpx.stream("GET", f"{BASE}/downloads/{job_id}/file", headers=HEADERS, timeout=None) as res:
        res.raise_for_status()
        with open(job["filename"], "wb") as f:
            for chunk in res.iter_bytes():
                f.write(chunk)
    return job["filename"]


if __name__ == "__main__":
    print("Saved:", download("https://www.youtube.com/watch?v=VIDEO_ID", quality="720p"))
```

Run it with the key in an environment variable so it never appears in the script:

```bash
export DL_API_KEY="your-api-key"
python download.py
```

### JavaScript (Node 18+ or browser with fetch)

```javascript
const BASE = "http://127.0.0.1:8765/api/v1";
const KEY = process.env.DL_API_KEY;
const headers = { Authorization: `Bearer ${KEY}`, "Content-Type": "application/json" };

async function download(url, options = {}) {
  const start = await fetch(`${BASE}/download`, {
    method: "POST",
    headers,
    body: JSON.stringify({ url, ...options }),
  });
  if (!start.ok) throw new Error((await start.json()).detail);
  const { id } = await start.json();

  let job;
  do {
    await new Promise((r) => setTimeout(r, 2000));
    job = await (await fetch(`${BASE}/downloads/${id}`, { headers })).json();
    console.log(job.status, job.progress);
  } while (!["completed", "failed", "cancelled"].includes(job.status));

  if (job.status !== "completed") throw new Error(job.error || job.status);
  return { id, filename: job.filename };
}

// Usage: const { id, filename } = await download("https://...", { quality: "720p" });
// Then fetch `${BASE}/downloads/${id}/file` with the same headers to get the bytes.
```

Browser note: a browser calling the server from a web page will be blocked by CORS unless the server's `.env` lists your page's address in `CORS_ORIGINS` (for example `CORS_ORIGINS=http://localhost:5173`). Native apps (Flutter, Android, iOS, desktop, scripts) don't need this.

## 10. Platform notes for client apps

- **Android:** plain HTTP to a LAN address needs `android:usesCleartextTraffic="true"` on the `<application>` element. The app also needs the `INTERNET` permission.
- **iOS:** plain HTTP to a LAN address needs `NSAllowsLocalNetworking` in the App Transport Security settings, and `NSLocalNetworkUsageDescription` must explain why the app needs local network access.
- **Media players:** when streaming from `/file`, pass the `Authorization` header to the player. Most players (including Flutter's `video_player`) accept custom headers.
- **Background work:** the server keeps downloading when the client is closed. Clients only need to reconnect and check job status when they open.

## 11. Limits and behaviour to design for

- **Concurrent jobs:** 2 by default. Set `MAX_CONCURRENT_DOWNLOADS` in `.env` to change it.
- **No pause or resume.**
- **Single shared key and history.** All clients see the same jobs.
- **Site support changes.** Some sites or videos can stop working after yt-dlp updates. Show the `error` text to users.
- **Restricted content** (private, age-restricted, region-locked, or members-only) will fail with an error from the site. The server can't bypass access controls.
- **Local network only.** Don't expose the server to the internet. If remote access is needed, use a VPN such as Tailscale or WireGuard instead of port forwarding.

## 12. Quick reference

| Action | Method and path | Auth |
|---|---|---|
| Health check | `GET /api/v1/health` | No |
| Server settings | `GET /api/v1/settings` | Yes |
| Inspect a link | `GET /api/v1/info?url=` | Yes |
| List formats | `GET /api/v1/formats?url=` | Yes |
| Start a download | `POST /api/v1/download` | Yes |
| List jobs | `GET /api/v1/downloads` | Yes |
| Get a job | `GET /api/v1/downloads/{id}` | Yes |
| Get the file | `GET /api/v1/downloads/{id}/file` | Yes |
| Cancel or delete | `DELETE /api/v1/downloads/{id}` | Yes |
