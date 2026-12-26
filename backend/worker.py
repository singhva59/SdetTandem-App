from __future__ import annotations

import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import yaml

from backend.db import DEFAULT_DB_PATH, get_conn, utc_now_iso
from src.pipeline.run_daily import run_daily_stage

_EXECUTOR = ThreadPoolExecutor(max_workers=1)

STAGES: list[tuple[str, int]] = [
    ("discover", 15),
    ("script", 30),
    ("tts", 45),
    ("visuals", 65),
    ("render", 82),
    ("qa", 92),
    ("publish", 100),
]

DEFAULT_FEEDS = [
    {
        "name": "Google News AI & Tech",
        "url": "https://news.google.com/rss/search?q=(AI+OR+%22software+testing%22+OR+%22test+automation%22)+when:5d&hl=en-IN&gl=IN&ceid=IN:en",
        "category": "tech",
        "authority": 6,
        "is_google_news": True,
    }
]


def _append_log(db_path: Path, job_id: int, message: str) -> None:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT logs_json FROM jobs WHERE id = ?", (job_id,)).fetchone()
        logs: list[str] = []
        if row and row["logs_json"]:
            try:
                logs = json.loads(row["logs_json"])
            except json.JSONDecodeError:
                logs = []
        logs.append(f"[{utc_now_iso()}] {message}")
        conn.execute(
            "UPDATE jobs SET logs_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(logs[-100:]), utc_now_iso(), job_id),
        )


def sync_channel_workspace(channel_row: dict[str, Any]) -> Path:
    """Materialize channels/<channel_slug>/ files from user DB settings."""
    slug = str(channel_row["channel_slug"])
    ch_dir = Path("channels") / slug
    (ch_dir / "state").mkdir(parents=True, exist_ok=True)
    (ch_dir / "secrets").mkdir(parents=True, exist_ok=True)

    template_dir = Path("channels") / "sdettanden"
    if not (template_dir / "channel.yaml").exists():
        template_dir = Path("channels") / "trendinshortsdaily"

    base_cfg: dict[str, Any] = {}
    if (template_dir / "channel.yaml").exists():
        base_cfg = yaml.safe_load((template_dir / "channel.yaml").read_text(encoding="utf-8")) or {}

    ch_block = base_cfg.setdefault("channel", {})
    ch_block["id"] = slug
    ch_block["handle"] = channel_row.get("handle") or f"@{slug}"
    ch_block["tagline"] = channel_row.get("niche") or "AI SIMPLIFIED"
    ch_block["language_mode"] = channel_row.get("language_mode") or "hinglish"
    ch_block["narration_mode"] = channel_row.get("narration_mode") or "solo"

    (ch_dir / "channel.yaml").write_text(yaml.safe_dump(base_cfg, sort_keys=False, allow_unicode=True), encoding="utf-8")

    feeds_list = channel_row.get("feeds") or DEFAULT_FEEDS
    if isinstance(feeds_list, str):
        try:
            feeds_list = json.loads(feeds_list)
        except json.JSONDecodeError:
            feeds_list = DEFAULT_FEEDS
    if not feeds_list:
        feeds_list = DEFAULT_FEEDS
    (ch_dir / "feeds.yaml").write_text(yaml.safe_dump({"feeds": feeds_list}, sort_keys=False), encoding="utf-8")

    evergreen_src = template_dir / "evergreen_topics.yaml"
    evergreen_dst = ch_dir / "evergreen_topics.yaml"
    if evergreen_src.exists() and not evergreen_dst.exists():
        shutil.copy2(evergreen_src, evergreen_dst)

    hist_path = ch_dir / "state" / "published_history.json"
    if not hist_path.exists():
        hist_path.write_text("[]", encoding="utf-8")

    oauth_json = str(channel_row.get("youtube_oauth_json") or "").strip()
    if oauth_json:
        (ch_dir / "secrets" / "youtube_oauth.json").write_text(oauth_json, encoding="utf-8")

    return ch_dir


def _run_job_sync(job_id: int, db_path: Path) -> None:
    with get_conn(db_path) as conn:
        job_row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not job_row:
            return
        ch_row = conn.execute("SELECT * FROM channels WHERE id = ?", (job_row["channel_id"],)).fetchone()
        if not ch_row:
            conn.execute(
                "UPDATE jobs SET status = 'failed', error_message = ?, updated_at = ? WHERE id = ?",
                ("Channel not found", utc_now_iso(), job_id),
            )
            return
        channel_dict = dict(ch_row)
        topic = str(job_row["topic"] or "")
        privacy = str(job_row["privacy_mode"] or "dry_run")
        mock_ai = bool(job_row["mock_ai"])

    try:
        with get_conn(db_path) as conn:
            conn.execute(
                "UPDATE jobs SET status = 'running', current_stage = 'discover', progress_pct = 5, updated_at = ? WHERE id = ?",
                (utc_now_iso(), job_id),
            )
        sync_channel_workspace(channel_dict)
        slug = str(channel_dict["channel_slug"])
        schedule_time = str(channel_dict.get("schedule_time_ist") or "17:00")
        project_id: str | None = None

        for stage_name, pct in STAGES:
            _append_log(db_path, job_id, f"Starting stage: {stage_name}")
            with get_conn(db_path) as conn:
                conn.execute(
                    "UPDATE jobs SET current_stage = ?, updated_at = ? WHERE id = ?",
                    (stage_name, utc_now_iso(), job_id),
                )

            res = run_daily_stage(
                channel_id=slug,
                stage=stage_name,
                project=project_id,
                topic=topic if stage_name == "discover" else None,
                privacy=privacy,
                mock_ai=mock_ai,
                publish_at_ist=schedule_time,
                allow_next_day=True,
                auto_scheduled=(privacy in {"scheduled", "public"}),
            )
            if res.get("project"):
                project_id = str(res["project"])
            _append_log(db_path, job_id, f"Completed stage: {stage_name} -> {json.dumps(res)[:240]}")

            with get_conn(db_path) as conn:
                conn.execute(
                    "UPDATE jobs SET progress_pct = ?, project_id = COALESCE(NULLIF(?, ''), project_id), updated_at = ? WHERE id = ?",
                    (pct, project_id or "", utc_now_iso(), job_id),
                )

            if stage_name == "render":
                with get_conn(db_path) as conn:
                    conn.execute(
                        "UPDATE jobs SET video_path = ?, thumb_path = ?, updated_at = ? WHERE id = ?",
                        (str(res.get("mp4", "")), str(res.get("thumb", "")), utc_now_iso(), job_id),
                    )
            elif stage_name == "publish":
                pub = res.get("publish_result") or {}
                with get_conn(db_path) as conn:
                    conn.execute(
                        "UPDATE jobs SET youtube_title = ?, youtube_url = ?, video_path = COALESCE(NULLIF(?, ''), video_path), thumb_path = COALESCE(NULLIF(?, ''), thumb_path), updated_at = ? WHERE id = ?",
                        (
                            str(pub.get("youtube_title", "")),
                            str(pub.get("url", "")),
                            str(pub.get("video_path", "")),
                            str(pub.get("thumb_path", "")),
                            utc_now_iso(),
                            job_id,
                        ),
                    )

        with get_conn(db_path) as conn:
            conn.execute(
                "UPDATE jobs SET status = 'completed', current_stage = 'done', progress_pct = 100, updated_at = ? WHERE id = ?",
                (utc_now_iso(), job_id),
            )
    except Exception as exc:
        _append_log(db_path, job_id, f"Job failed: {exc}")
        with get_conn(db_path) as conn:
            conn.execute(
                "UPDATE jobs SET status = 'failed', error_message = ?, updated_at = ? WHERE id = ?",
                (str(exc)[:1000], utc_now_iso(), job_id),
            )


def enqueue_job(job_id: int, db_path: Path = DEFAULT_DB_PATH) -> None:
    _EXECUTOR.submit(_run_job_sync, job_id, db_path)
