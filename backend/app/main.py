import mimetypes
import re
from contextlib import asynccontextmanager

import yt_dlp
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from . import db, engine
from .config import ensure_config, settings
from .models import DownloadRequest
from .security import require_api_key

VERSION = "0.2.0"
AUTH = [Depends(require_api_key)]


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_config()
    db.init_db()
    engine.restore_jobs()
    yield


app = FastAPI(
    title="YouTube DL Mobile API",
    version=VERSION,
    description="Local media extraction and download API. Use only for content you are authorized to save.",
    lifespan=lifespan,
)

# The native mobile app does not need CORS. Only enable it for browser clients you list explicitly.
if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )


def _error_text(exc: Exception) -> str:
    return re.sub(r"^ERROR:\s*", "", str(exc)).strip()[:400] or "Request failed"


def _get_job(download_id: str) -> dict:
    job = engine.jobs.get(download_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Download not found")
    return job


def _format_summary(f: dict) -> dict:
    return {
        "format_id": f.get("format_id"), "ext": f.get("ext"), "resolution": f.get("resolution"),
        "height": f.get("height"), "fps": f.get("fps"), "vcodec": f.get("vcodec"),
        "acodec": f.get("acodec"), "filesize": f.get("filesize") or f.get("filesize_approx"),
        "note": f.get("format_note"),
    }


@app.get("/api/v1/health")
async def health():
    return {"status": "ok", "service": "YouTube DL Mobile API", "version": VERSION}


@app.get("/api/v1/settings", dependencies=AUTH)
async def get_settings():
    return {
        "api_host": settings.api_host,
        "api_port": settings.api_port,
        "download_dir": str(settings.download_dir),
        "max_concurrent_downloads": settings.max_concurrent,
        "ffmpeg_available": engine.HAS_FFMPEG,
        "yt_dlp_version": yt_dlp.version.__version__,
    }


@app.get("/api/v1/info", dependencies=AUTH)
async def media_info(url: str = Query(..., min_length=8, max_length=2048)):
    try:
        info = await engine.extract_info(url)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=_error_text(exc))
    return {
        "title": info.get("title"), "thumbnail": info.get("thumbnail"),
        "duration": info.get("duration"), "uploader": info.get("uploader"),
        "webpage_url": info.get("webpage_url"),
        "formats": [_format_summary(f) for f in (info.get("formats") or [])[-80:]],
    }


@app.get("/api/v1/formats", dependencies=AUTH)
async def formats(url: str = Query(..., min_length=8, max_length=2048)):
    try:
        info = await engine.extract_info(url)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=_error_text(exc))
    return {"formats": [_format_summary(f) for f in (info.get("formats") or [])]}


@app.post("/api/v1/download", status_code=202, dependencies=AUTH)
async def start_download(request: DownloadRequest):
    try:
        job = await engine.create_download(str(request.url), request.media_type, request.quality, request.audio_format)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {**job, "download_id": job["id"]}


@app.get("/api/v1/downloads", dependencies=AUTH)
async def list_downloads():
    return sorted(engine.jobs.values(), key=lambda j: j["created_at"], reverse=True)


@app.get("/api/v1/downloads/{download_id}", dependencies=AUTH)
async def get_download(download_id: str):
    return _get_job(download_id)


@app.get("/api/v1/downloads/{download_id}/file", dependencies=AUTH)
async def download_file(download_id: str):
    job = _get_job(download_id)
    if job["status"] != "completed" or not job.get("filepath"):
        raise HTTPException(status_code=409, detail="Download is not complete")
    try:
        path = engine.resolve_file(job)
    except ValueError:
        raise HTTPException(status_code=404, detail="File not found")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File is no longer on disk")
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return FileResponse(path, filename=job["filename"], media_type=media_type)


@app.post("/api/v1/downloads/{download_id}/pause", dependencies=AUTH)
async def pause_download(download_id: str):
    _get_job(download_id)
    raise HTTPException(status_code=501, detail="Pause/resume is not supported yet.")


@app.post("/api/v1/downloads/{download_id}/resume", dependencies=AUTH)
async def resume_download(download_id: str):
    _get_job(download_id)
    raise HTTPException(status_code=501, detail="Pause/resume is not supported yet.")


@app.delete("/api/v1/downloads/{download_id}", dependencies=AUTH)
async def remove_download(download_id: str):
    job = _get_job(download_id)
    if job["status"] in engine.ACTIVE:
        return engine.cancel_job(download_id)
    engine.remove_job(download_id)
    return {"deleted": download_id}
