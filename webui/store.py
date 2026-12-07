"""SQLite persistence for the track library.

The upstream API keeps jobs in memory only, so every finished generation must be
recorded here to survive restarts. Each helper opens and closes its own
connection, which keeps the module safe under uvicorn's thread pool.
"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracks (
    id            TEXT PRIMARY KEY,
    task_id       TEXT,
    status        TEXT NOT NULL,
    source        TEXT NOT NULL DEFAULT 'generate',
    task_type     TEXT NOT NULL DEFAULT 'text2music',
    mode          TEXT,
    title         TEXT,
    caption       TEXT,
    lyrics        TEXT,
    bpm           INTEGER,
    key_scale     TEXT,
    time_signature TEXT,
    duration      REAL,
    model         TEXT,
    seed          TEXT,
    params_json   TEXT,
    audio_path    TEXT,
    audio_format  TEXT,
    cover_path    TEXT,
    error         TEXT,
    favorite      INTEGER NOT NULL DEFAULT 0,
    group_id      TEXT,
    stem_name     TEXT,
    lrc_text      TEXT,
    created_at    INTEGER NOT NULL,
    updated_at    INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tracks_created ON tracks(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tracks_status ON tracks(status);
"""

FIELDS = (
    "task_id", "status", "source", "task_type", "mode", "title", "caption", "lyrics",
    "bpm", "key_scale", "time_signature", "duration", "model", "seed",
    "params_json", "audio_path", "audio_format", "cover_path", "error", "favorite",
    "group_id", "stem_name", "lrc_text",
)

STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_SUCCEEDED = "succeeded"
STATUS_FAILED = "failed"


@contextmanager
def _connect(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Open a connection, commit on success, and always close it."""
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Path) -> None:
    """建表并做幂等迁移（老库缺列时补上），可重复执行。"""
    with _connect(db_path) as conn:
        conn.executescript(SCHEMA)
        columns = {row[1] for row in conn.execute("PRAGMA table_info(tracks)")}
        for name in ("cover_path", "title", "group_id", "stem_name", "lrc_text"):
            if name not in columns:
                conn.execute(f"ALTER TABLE tracks ADD COLUMN {name} TEXT")


def new_track_id() -> str:
    """Return a short random identifier used by the API and file names."""
    return uuid.uuid4().hex


def insert_track(db_path: Path, values: dict[str, Any]) -> str:
    """Insert one track row and return its id.

    Unknown keys are ignored so callers can pass request payloads directly.
    """
    track_id = values.get("id") or new_track_id()
    now = int(time.time() * 1000)
    row: dict[str, Any] = {field: values.get(field) for field in FIELDS}
    row["status"] = values.get("status") or STATUS_QUEUED
    row["source"] = values.get("source") or "generate"
    row["task_type"] = values.get("task_type") or "text2music"
    row["favorite"] = int(values.get("favorite") or 0)
    if isinstance(row.get("params_json"), (dict, list)):
        row["params_json"] = json.dumps(row["params_json"], ensure_ascii=False)
    with _connect(db_path) as conn:
        conn.execute(
            f"INSERT INTO tracks (id, {', '.join(FIELDS)}, created_at, updated_at) "
            f"VALUES (?, {', '.join('?' for _ in FIELDS)}, ?, ?)",
            [track_id, *[row[field] for field in FIELDS], now, now],
        )
    return track_id


def update_track(db_path: Path, track_id: str, **fields: Any) -> None:
    """Update the given columns of one track, refreshing ``updated_at``."""
    updates = {key: value for key, value in fields.items() if key in FIELDS}
    if not updates:
        return
    assignments = ", ".join(f"{key} = ?" for key in updates)
    with _connect(db_path) as conn:
        conn.execute(
            f"UPDATE tracks SET {assignments}, updated_at = ? WHERE id = ?",
            [*updates.values(), int(time.time() * 1000), track_id],
        )


def get_track(db_path: Path, track_id: str) -> dict | None:
    """Return one track as a plain dict, or ``None`` when missing."""
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM tracks WHERE id = ?", (track_id,)).fetchone()
    return dict(row) if row else None


def list_tracks(db_path: Path, limit: int = 50, offset: int = 0) -> list[dict]:
    """Return tracks ordered newest first."""
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM tracks ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


def list_by_group(db_path: Path, group_id: str) -> list[dict]:
    """Return every stem of one extraction group, in creation order."""
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM tracks WHERE group_id = ? ORDER BY created_at ASC, stem_name ASC",
            (group_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def delete_track(db_path: Path, track_id: str) -> dict | None:
    """Delete one track row and return the deleted record (for file cleanup)."""
    row = get_track(db_path, track_id)
    if row is None:
        return None
    with _connect(db_path) as conn:
        conn.execute("DELETE FROM tracks WHERE id = ?", (track_id,))
    return row
