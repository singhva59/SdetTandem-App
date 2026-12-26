from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

DEFAULT_DB_PATH = Path(os.getenv("BACKEND_DB_PATH", "data/app.db"))


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL DEFAULT '',
                password_hash TEXT NOT NULL,
                api_keys_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                channel_slug TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                handle TEXT NOT NULL DEFAULT '',
                niche TEXT NOT NULL DEFAULT 'SDET, QA & AI Testing',
                language_mode TEXT NOT NULL DEFAULT 'hinglish',
                narration_mode TEXT NOT NULL DEFAULT 'solo',
                schedule_time_ist TEXT NOT NULL DEFAULT '17:00',
                auto_publish_enabled INTEGER NOT NULL DEFAULT 0,
                feeds_json TEXT NOT NULL DEFAULT '[]',
                youtube_connected INTEGER NOT NULL DEFAULT 0,
                youtube_oauth_json TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS api_usage (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                provider TEXT NOT NULL,
                usage_date TEXT NOT NULL,
                used_count INTEGER NOT NULL DEFAULT 0,
                daily_limit INTEGER NOT NULL DEFAULT 0,
                plan_tier TEXT NOT NULL DEFAULT 'free',
                last_checked_at TEXT NOT NULL DEFAULT '',
                live_remaining TEXT NOT NULL DEFAULT '',
                UNIQUE(user_id, provider, usage_date)
            );

            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                channel_id INTEGER NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
                topic TEXT NOT NULL DEFAULT '',
                privacy_mode TEXT NOT NULL DEFAULT 'dry_run',
                mock_ai INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'queued',
                current_stage TEXT NOT NULL DEFAULT 'queued',
                progress_pct INTEGER NOT NULL DEFAULT 0,
                project_id TEXT NOT NULL DEFAULT '',
                youtube_title TEXT NOT NULL DEFAULT '',
                video_path TEXT NOT NULL DEFAULT '',
                thumb_path TEXT NOT NULL DEFAULT '',
                youtube_url TEXT NOT NULL DEFAULT '',
                error_message TEXT NOT NULL DEFAULT '',
                logs_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        cols = {row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "api_keys_json" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN api_keys_json TEXT NOT NULL DEFAULT '{}'")


@contextmanager
def get_conn(db_path: Path = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    init_db(db_path)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {k: row[k] for k in row.keys()}


def serialize_channel(row: sqlite3.Row) -> dict[str, Any]:
    data = row_to_dict(row) or {}
    feeds_raw = data.pop("feeds_json", "[]")
    data.pop("youtube_oauth_json", None)
    try:
        data["feeds"] = json.loads(feeds_raw) if feeds_raw else []
    except json.JSONDecodeError:
        data["feeds"] = []
    data["auto_publish_enabled"] = bool(data.get("auto_publish_enabled"))
    data["youtube_connected"] = bool(data.get("youtube_connected"))
    return data


def serialize_job(row: sqlite3.Row) -> dict[str, Any]:
    data = row_to_dict(row) or {}
    logs_raw = data.pop("logs_json", "[]")
    try:
        data["logs"] = json.loads(logs_raw) if logs_raw else []
    except json.JSONDecodeError:
        data["logs"] = []
    data["mock_ai"] = bool(data.get("mock_ai"))
    return data
