import os
import pathlib
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

TMP = pathlib.Path(tempfile.mkdtemp(prefix="ytdlm-test-"))
KEY = "test-key-" + "x" * 30
(TMP / "test.env").write_text(f"API_KEY={KEY}\n", encoding="utf-8")
os.environ.update({
    "ENV_FILE": str(TMP / "test.env"),
    "DOWNLOAD_DIR": str(TMP / "downloads"),
    "DB_PATH": str(TMP / "history.sqlite3"),
    "MAX_CONCURRENT_DOWNLOADS": "2",
})

FAST_BODY = b"\x00\x00\x00\x18ftypmp42" + os.urandom(64 * 1024)
SLOW_CHUNKS = 200
SLOW_CHUNK = b"x" * 4096


def _make_tone() -> bytes:
    import shutil
    import subprocess
    if shutil.which("ffmpeg") is None:
        return b""
    out = TMP / "tone.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                    str(out)], check=True)
    return out.read_bytes()


TONE_BODY = _make_tone()


class MediaHandler(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self._headers(len(FAST_BODY) if self.path.startswith("/video") else SLOW_CHUNKS * len(SLOW_CHUNK))

    def do_GET(self):
        if self.path.startswith("/video.mp4"):
            self._headers(len(FAST_BODY))
            self.wfile.write(FAST_BODY)
        elif self.path.startswith("/tone.wav"):
            self._headers(len(TONE_BODY), "audio/wav")
            self.wfile.write(TONE_BODY)
        elif self.path.startswith("/slow.mp4"):
            self._headers(SLOW_CHUNKS * len(SLOW_CHUNK))
            for _ in range(SLOW_CHUNKS):
                self.wfile.write(SLOW_CHUNK)
                self.wfile.flush()
                time.sleep(0.05)
        else:
            self.send_response(404)
            self.end_headers()

    def _headers(self, length: int, content_type: str = "video/mp4"):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.fixture(scope="session")
def media_base_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), MediaHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def auth():
    return {"Authorization": f"Bearer {KEY}"}


def wait_for(client, auth, job_id, statuses, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/api/v1/downloads/{job_id}", headers=auth).json()
        if job["status"] in statuses:
            return job
        time.sleep(0.2)
    raise AssertionError(f"job {job_id} never reached {statuses}; last status {job['status']}")
