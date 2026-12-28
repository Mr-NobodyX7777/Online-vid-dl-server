"""SQLite persistence for download history, so jobs survive a server restart."""
import sqlite3
from contextlib import closing

from .config import settings

JOB_COLUMNS = [
    "id", "url", "status", "progress", "speed", "eta", "title", "filepath",
    "filename", "filesize", "error", "created_at", "updated_at",
]
OPTION_COLUMNS = ["media_type", "quality", "audio_format"]


def _connect() -> sqlite3.Connection:
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(_connect()) as conn, conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS downloads (
                id TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                status TEXT NOT NULL,
                progress REAL NOT NULL DEFAULT 0,
                speed TEXT,
                eta TEXT,
                title TEXT,
                filepath TEXT,
                filename TEXT,
                filesize INTEGER,
                error TEXT,
                media_type TEXT NOT NULL,
                quality TEXT NOT NULL,
                audio_format TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )"""
        )


def save_job(job: dict) -> None:
    values = {c: job.get(c) for c in JOB_COLUMNS}
    values.update({c: job["options"][c] for c in OPTION_COLUMNS})
    columns = JOB_COLUMNS + OPTION_COLUMNS
    placeholders = ", ".join(f":{c}" for c in columns)
    with closing(_connect()) as conn, conn:
        conn.execute(
            f"INSERT OR REPLACE INTO downloads ({', '.join(columns)}) VALUES ({placeholders})",
            values,
        )


def _row_to_job(row: sqlite3.Row) -> dict:
    job = {c: row[c] for c in JOB_COLUMNS}
    job["options"] = {c: row[c] for c in OPTION_COLUMNS}
    return job


def list_jobs() -> list[dict]:
    with closing(_connect()) as conn:
        rows = conn.execute("SELECT * FROM downloads ORDER BY created_at DESC").fetchall()
    return [_row_to_job(r) for r in rows]


def delete_job(job_id: str) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM downloads WHERE id = ?", (job_id,))
