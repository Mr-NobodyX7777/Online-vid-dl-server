"""Download engine: a bounded queue of yt-dlp jobs with real cancellation and persistence."""
import asyncio
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yt_dlp

from . import db
from .config import settings

ACTIVE = {"queued", "downloading", "cancelling", "processing"}
HAS_FFMPEG = shutil.which("ffmpeg") is not None
PARTIAL_SUFFIXES = {".part", ".ytdl", ".temp"}

jobs: dict[str, dict[str, Any]] = {}
tasks: dict[str, asyncio.Task] = {}
cancel_events: dict[str, threading.Event] = {}
_slots: asyncio.Semaphore | None = None


class DownloadCancelled(Exception):
    """Raised inside a yt-dlp hook to abort a download the user cancelled."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _slot() -> asyncio.Semaphore:
    global _slots
    if _slots is None:
        _slots = asyncio.Semaphore(settings.max_concurrent)
    return _slots


def _save(job_id: str) -> None:
    jobs[job_id]["updated_at"] = _now()
    db.save_job(jobs[job_id])


def restore_jobs() -> None:
    """Load history from SQLite. Jobs in flight when the server stopped cannot resume."""
    for job in db.list_jobs():
        if job["status"] in ACTIVE:
            job.update(status="failed", error="The server stopped before this download finished.", speed=None, eta=None)
            db.save_job(job)
        jobs[job["id"]] = job


def format_selector(quality: str, ffmpeg: bool = HAS_FFMPEG) -> str:
    height = None if quality == "best" else int(quality[:-1])
    if not ffmpeg:
        # Without FFmpeg yt-dlp cannot merge separate video and audio streams.
        return "b" if height is None else f"b[height<={height}]"
    if height is None:
        return "bv*+ba/b"
    return f"bv*[height<={height}]+ba/b[height<={height}]"


def _progress_hook(job_id: str, cancel: threading.Event):
    def hook(data: dict) -> None:
        if cancel.is_set():
            raise DownloadCancelled()
        job = jobs.get(job_id)
        if job is None or data.get("status") != "downloading":
            return
        total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
        done = data.get("downloaded_bytes") or 0
        if total:
            job["progress"] = round(min(done / total * 100, 99.9), 1)
        job["speed"] = data.get("_speed_str")
        job["eta"] = data.get("_eta_str")
    return hook


def _postprocess_hook(job_id: str, cancel: threading.Event):
    def hook(data: dict) -> None:
        job = jobs.get(job_id)
        if job and data.get("status") == "started" and not cancel.is_set():
            job["status"] = "processing"
    return hook


def _build_opts(job_id: str, options: dict, cancel: threading.Event) -> dict:
    opts: dict[str, Any] = {
        "format": "bestaudio/best" if options["media_type"] == "audio" else format_selector(options["quality"]),
        "outtmpl": str(settings.download_dir / job_id / "%(title).180B [%(id)s].%(ext)s"),
        "noplaylist": True,
        "restrictfilenames": True,
        "continuedl": True,
        "retries": 3,
        "socket_timeout": 30,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [_progress_hook(job_id, cancel)],
        "postprocessor_hooks": [_postprocess_hook(job_id, cancel)],
    }
    if options["media_type"] == "audio":
        opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": options["audio_format"]}]
    return opts


def _locate_output(ydl: yt_dlp.YoutubeDL, info: dict, options: dict) -> Path:
    expected = Path(ydl.prepare_filename(info))
    if options["media_type"] == "audio":
        expected = expected.with_suffix(f".{options['audio_format']}")
    if expected.exists():
        return expected
    # Merged or converted outputs can end in a different extension than expected; find the real file.
    candidates = [
        p for p in expected.parent.iterdir()
        if p.is_file() and p.name.startswith(expected.stem + ".") and p.suffix not in PARTIAL_SUFFIXES
    ]
    if not candidates:
        raise RuntimeError("The download finished, but the output file could not be found.")
    return max(candidates, key=lambda p: p.stat().st_mtime)


def _download_sync(url: str, opts: dict, options: dict) -> tuple[dict, Path]:
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        if not info:
            raise RuntimeError("yt-dlp returned no media information.")
        return info, _locate_output(ydl, info, options)


def _finish(job_id: str, status: str) -> None:
    job = jobs[job_id]
    job.update(status=status, speed=None, eta=None)
    if status != "completed":
        shutil.rmtree(settings.download_dir / job_id, ignore_errors=True)
    _save(job_id)


def _complete(job_id: str, info: dict, path: Path) -> None:
    job = jobs[job_id]
    job.update(
        status="completed",
        progress=100.0,
        title=info.get("title") or path.stem,
        filename=path.name,
        filepath=path.relative_to(settings.download_dir).as_posix(),
        filesize=path.stat().st_size,
        error=None,
    )
    _save(job_id)


async def _run_job(job_id: str) -> None:
    job = jobs[job_id]
    cancel = cancel_events[job_id]
    try:
        async with _slot():
            if cancel.is_set():
                _finish(job_id, "cancelled")
                return
            job["status"] = "downloading"
            _save(job_id)
            opts = _build_opts(job_id, job["options"], cancel)
            info, path = await asyncio.to_thread(_download_sync, job["url"], opts, job["options"])
            if cancel.is_set():
                _finish(job_id, "cancelled")
                return
            _complete(job_id, info, path)
    except Exception as exc:  # yt-dlp wraps DownloadCancelled, so check the flag instead of the type
        if cancel.is_set():
            _finish(job_id, "cancelled")
        else:
            job["error"] = str(exc)[:500]
            _finish(job_id, "failed")
    finally:
        tasks.pop(job_id, None)
        cancel_events.pop(job_id, None)


async def extract_info(url: str) -> dict:
    def run() -> dict:
        opts = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True}
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(url, download=False)
    return await asyncio.to_thread(run)


async def create_download(url: str, media_type: str, quality: str, audio_format: str) -> dict:
    if media_type == "audio" and not HAS_FFMPEG:
        raise ValueError("Audio downloads need FFmpeg on the server. Install FFmpeg or choose video.")
    job_id = uuid.uuid4().hex[:12]
    now = _now()
    jobs[job_id] = {
        "id": job_id, "url": url, "status": "queued", "progress": 0.0,
        "speed": None, "eta": None, "title": None, "filepath": None,
        "filename": None, "filesize": None, "error": None,
        "options": {"media_type": media_type, "quality": quality, "audio_format": audio_format},
        "created_at": now, "updated_at": now,
    }
    cancel_events[job_id] = threading.Event()
    _save(job_id)
    tasks[job_id] = asyncio.create_task(_run_job(job_id))
    return jobs[job_id]


def cancel_job(job_id: str) -> dict:
    job = jobs[job_id]
    if job["status"] == "queued":
        task = tasks.pop(job_id, None)
        if task:
            task.cancel()
        cancel_events.pop(job_id, None)
        _finish(job_id, "cancelled")
    elif job["status"] in ACTIVE:
        job["status"] = "cancelling"
        cancel_events[job_id].set()
        _save(job_id)
    return job


def remove_job(job_id: str) -> None:
    """Delete a finished job's record and files. Only call for non-active jobs."""
    jobs.pop(job_id, None)
    db.delete_job(job_id)
    shutil.rmtree(settings.download_dir / job_id, ignore_errors=True)


def resolve_file(job: dict) -> Path:
    root = settings.download_dir.resolve()
    path = (root / job["filepath"]).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Path escapes the download directory")
    return path
