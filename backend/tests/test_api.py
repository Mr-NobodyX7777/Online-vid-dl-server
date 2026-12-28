import shutil

import pytest

from app import db, engine
from app.config import settings
from conftest import wait_for


def test_health_is_public(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_auth_is_required(client):
    assert client.get("/api/v1/settings").status_code == 401
    assert client.get("/api/v1/settings", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_settings_reports_engine(client, auth):
    body = client.get("/api/v1/settings", headers=auth).json()
    assert isinstance(body["ffmpeg_available"], bool)
    assert body["yt_dlp_version"]


def test_info_reads_local_media(client, auth, media_base_url):
    r = client.get("/api/v1/info", params={"url": f"{media_base_url}/video.mp4"}, headers=auth)
    assert r.status_code == 200
    assert r.json()["formats"], "expected at least one format"


def test_info_error_is_422_not_500(client, auth):
    r = client.get("/api/v1/info", params={"url": "http://127.0.0.1:9/nothing.mp4"}, headers=auth)
    assert r.status_code == 422 and r.json()["detail"]


def test_invalid_quality_rejected(client, auth, media_base_url):
    r = client.post("/api/v1/download", json={"url": f"{media_base_url}/video.mp4", "quality": "9000p"}, headers=auth)
    assert r.status_code == 422


def test_download_completes_and_serves_file(client, auth, media_base_url):
    r = client.post("/api/v1/download", json={"url": f"{media_base_url}/video.mp4", "media_type": "video"}, headers=auth)
    assert r.status_code == 202
    job_id = r.json()["download_id"]
    job = wait_for(client, auth, job_id, {"completed", "failed"})
    assert job["status"] == "completed", job["error"]
    assert job["filename"].endswith(".mp4") and job["filesize"] > 0

    f = client.get(f"/api/v1/downloads/{job_id}/file", headers=auth)
    assert f.status_code == 200
    assert len(f.content) == job["filesize"]


def test_completed_job_survives_restart(client, auth, media_base_url):
    r = client.post("/api/v1/download", json={"url": f"{media_base_url}/video.mp4"}, headers=auth)
    job_id = r.json()["download_id"]
    wait_for(client, auth, job_id, {"completed"})

    stored = next(j for j in db.list_jobs() if j["id"] == job_id)
    assert stored["status"] == "completed"
    engine.jobs.pop(job_id)
    engine.restore_jobs()
    assert engine.jobs[job_id]["status"] == "completed"


def test_cancel_stops_download_and_cleans_up(client, auth, media_base_url):
    r = client.post("/api/v1/download", json={"url": f"{media_base_url}/slow.mp4"}, headers=auth)
    job_id = r.json()["download_id"]
    wait_for(client, auth, job_id, {"downloading"})

    d = client.delete(f"/api/v1/downloads/{job_id}", headers=auth)
    assert d.status_code == 200
    job = wait_for(client, auth, job_id, {"cancelled", "failed", "completed"})
    assert job["status"] == "cancelled"
    assert not (settings.download_dir / job_id).exists()
    assert client.get(f"/api/v1/downloads/{job_id}/file", headers=auth).status_code == 409


def test_delete_finished_removes_record_and_file(client, auth, media_base_url):
    r = client.post("/api/v1/download", json={"url": f"{media_base_url}/video.mp4"}, headers=auth)
    job_id = r.json()["download_id"]
    wait_for(client, auth, job_id, {"completed"})

    assert client.delete(f"/api/v1/downloads/{job_id}", headers=auth).json() == {"deleted": job_id}
    assert client.get(f"/api/v1/downloads/{job_id}", headers=auth).status_code == 404
    assert not (settings.download_dir / job_id).exists()
    assert all(j["id"] != job_id for j in db.list_jobs())


def test_pause_is_501_not_fake_success(client, auth, media_base_url):
    r = client.post("/api/v1/download", json={"url": f"{media_base_url}/slow.mp4"}, headers=auth)
    job_id = r.json()["download_id"]
    assert client.post(f"/api/v1/downloads/{job_id}/pause", headers=auth).status_code == 501
    client.delete(f"/api/v1/downloads/{job_id}", headers=auth)


@pytest.mark.skipif(shutil.which("ffmpeg") is not None, reason="only checks the no-FFmpeg path")
def test_audio_refused_without_ffmpeg(client, auth, media_base_url):
    r = client.post("/api/v1/download", json={"url": f"{media_base_url}/video.mp4", "media_type": "audio"}, headers=auth)
    assert r.status_code == 422 and "FFmpeg" in r.json()["detail"]


def test_restart_marks_in_flight_jobs_failed():
    db.init_db()
    job = {
        "id": "abc123def456", "url": "https://example.com/x", "status": "downloading", "progress": 40.0,
        "speed": "1MiB/s", "eta": "00:10", "title": None, "filepath": None, "filename": None,
        "filesize": None, "error": None, "options": {"media_type": "video", "quality": "best", "audio_format": "mp3"},
        "created_at": "2026-01-01T00:00:00+00:00", "updated_at": "2026-01-01T00:00:00+00:00",
    }
    db.save_job(job)
    engine.restore_jobs()
    restored = engine.jobs["abc123def456"]
    assert restored["status"] == "failed"
    assert "stopped" in restored["error"]


def test_resolve_file_blocks_traversal():
    job = {"filepath": "../../etc/passwd"}
    with pytest.raises(ValueError):
        engine.resolve_file(job)


def test_format_selector_without_ffmpeg_uses_single_files():
    assert engine.format_selector("720p", ffmpeg=False) == "b[height<=720]"
    assert engine.format_selector("best", ffmpeg=False) == "b"


def test_format_selector_with_ffmpeg_merges_streams():
    assert engine.format_selector("1080p", ffmpeg=True) == "bv*[height<=1080]+ba/b[height<=1080]"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs FFmpeg to convert audio")
def test_audio_extraction_produces_requested_format(client, auth, media_base_url):
    r = client.post("/api/v1/download", json={"url": f"{media_base_url}/tone.wav", "media_type": "audio", "audio_format": "mp3"}, headers=auth)
    job = wait_for(client, auth, r.json()["download_id"], {"completed", "failed"})
    assert job["status"] == "completed", job["error"]
    assert job["filename"].endswith(".mp3")
    f = client.get(f"/api/v1/downloads/{job['id']}/file", headers=auth)
    assert f.status_code == 200 and len(f.content) > 1000


def test_file_supports_range_requests_for_seeking(client, auth, media_base_url):
    r = client.post("/api/v1/download", json={"url": f"{media_base_url}/video.mp4"}, headers=auth)
    job_id = r.json()["download_id"]
    job = wait_for(client, auth, job_id, {"completed", "failed"})
    assert job["status"] == "completed", job["error"]
    part = client.get(f"/api/v1/downloads/{job_id}/file", headers={**auth, "Range": "bytes=0-99"})
    assert part.status_code == 206
    assert len(part.content) == 100
    assert part.headers["content-range"].startswith("bytes 0-99/")
