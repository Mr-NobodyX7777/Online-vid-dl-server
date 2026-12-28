# API Specification — v0.2

Base path: `/api/v1`. Every endpoint except `/health` requires `Authorization: Bearer <API_KEY>`.

## Access modes

- Local only: `API_HOST=127.0.0.1`.
- Local network: `API_HOST=0.0.0.0`; clients use the computer's LAN IPv4 address.
- Never forward the API port from a router to the public internet.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness check (no auth) |
| GET | `/settings` | Server capabilities: FFmpeg, yt-dlp version, concurrency |
| GET | `/info?url=` | Title, thumbnail, duration, uploader, compact format list |
| GET | `/formats?url=` | Compact format list |
| POST | `/download` | Queue a download. Returns `202` with the job (includes `download_id`) |
| GET | `/downloads` | All jobs, newest first |
| GET | `/downloads/{id}` | One job |
| GET | `/downloads/{id}/file` | Stream the finished file (`409` until complete) |
| POST | `/downloads/{id}/pause` | Not supported yet — `501` |
| POST | `/downloads/{id}/resume` | Not supported yet — `501` |
| DELETE | `/downloads/{id}` | Active job: cancel (status becomes `cancelling`, then `cancelled`). Finished job: delete record and file |

Errors use `{"detail": "..."}`. Invalid input is `422`; unknown ids are `404`; a bad or missing
key is `401`.

## Download request

```json
{
  "url": "https://example.com/media",
  "media_type": "video",
  "quality": "1080p",
  "audio_format": "mp3"
}
```

- `media_type`: `video` or `audio`.
- `quality`: `best`, `2160p`, `1440p`, `1080p`, `720p`, `480p`, `360p`.
- `audio_format`: `mp3`, `m4a`, `wav`, `flac`. Audio requires FFmpeg on the server; without it the
  request is refused with `422`.

## Job status

`queued` → `downloading` → `processing` → `completed`

Other terminal states: `failed` (with `error`), `cancelled`. `cancelling` is transient.

Jobs are stored in SQLite. A job that was in flight when the server stopped is marked `failed`
with an explanation on the next start, because yt-dlp cannot resume across process restarts.

## Concurrency

At most `MAX_CONCURRENT_DOWNLOADS` (default 2) jobs run at once; the rest wait as `queued`.
