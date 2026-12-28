import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = Path(os.getenv("ENV_FILE", BASE_DIR / ".env"))
load_dotenv(ENV_FILE)

PLACEHOLDER_KEY = "replace-with-a-long-random-secret"


class Settings:
    api_host = os.getenv("API_HOST", "127.0.0.1")
    api_port = int(os.getenv("API_PORT", "8765"))
    api_key = os.getenv("API_KEY", "")
    download_dir = Path(os.getenv("DOWNLOAD_DIR", str(BASE_DIR / "downloads"))).expanduser()
    db_path = Path(os.getenv("DB_PATH", str(BASE_DIR / "data" / "history.sqlite3"))).expanduser()
    max_concurrent = max(1, int(os.getenv("MAX_CONCURRENT_DOWNLOADS", "2")))
    cors_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]


settings = Settings()


def ensure_config() -> None:
    if not ENV_FILE.exists():
        key = secrets.token_urlsafe(36)
        ENV_FILE.parent.mkdir(parents=True, exist_ok=True)
        ENV_FILE.write_text(
            "API_HOST=127.0.0.1\nAPI_PORT=8765\nDOWNLOAD_DIR=downloads\n"
            "MAX_CONCURRENT_DOWNLOADS=2\nAPI_KEY=" + key + "\n",
            encoding="utf-8",
        )
        settings.api_key = key
    if not settings.api_key or settings.api_key == PLACEHOLDER_KEY or len(settings.api_key) < 24:
        raise RuntimeError("Set a strong API_KEY (at least 24 characters) in backend/.env before starting.")
    settings.download_dir.mkdir(parents=True, exist_ok=True)
