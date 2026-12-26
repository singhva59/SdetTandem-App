from __future__ import annotations

import json
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from pydantic import BaseModel, Field

from backend.auth import (
    create_access_token,
    get_current_user,
    get_optional_user,
    hash_password,
    verify_password,
)
from backend.db import DEFAULT_DB_PATH, get_conn, init_db, serialize_channel, serialize_job, utc_now_iso
from backend.worker import IST, PROVIDER_DEFAULT_LIMITS, enqueue_job
from src.pipeline.auth_youtube import DEFAULT_SCOPES
from src.pipeline.env_loader import load_project_env

load_project_env()

app = FastAPI(title="Shorts Pipeline API", version="1.0.0")
app.state.db_path = DEFAULT_DB_PATH
_OAUTH_STATES: dict[str, dict[str, Any]] = {}

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _on_startup() -> None:
    init_db(app.state.db_path)


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=8, max_length=128)
    name: str = Field(default="", max_length=120)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)


class ChannelCreateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=80)
    handle: str = Field(default="", max_length=60)
    niche: str = Field(default="SDET, QA & AI Testing", max_length=120)
    language_mode: str = Field(default="hinglish", pattern="^(hinglish|english)$")
    narration_mode: str = Field(default="solo", pattern="^(solo|dialogue)$")
    schedule_time_ist: str = Field(default="17:00", pattern="^\\d{2}:\\d{2}$")
    auto_publish_enabled: bool = False


class ChannelUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=80)
    handle: str | None = Field(default=None, max_length=60)
    niche: str | None = Field(default=None, max_length=120)
    language_mode: str | None = Field(default=None, pattern="^(hinglish|english)$")
    narration_mode: str | None = Field(default=None, pattern="^(solo|dialogue)$")
    schedule_time_ist: str | None = Field(default=None, pattern="^\\d{2}:\\d{2}$")
    auto_publish_enabled: bool | None = None


class JobCreateRequest(BaseModel):
    channel_id: int
    topic: str = Field(default="", max_length=300)
    privacy_mode: str = Field(default="dry_run", pattern="^(dry_run|unlisted|scheduled|public)$")
    mock_ai: bool = False


ALLOWED_API_KEY_FIELDS = (
    "SARVAM_API_KEY",
    "GROQ_API_KEY",
    "GEMINI_API_KEY",
    "CLOUDFLARE_API_TOKEN",
    "CLOUDFLARE_ACCOUNT_ID",
    "TAVILY_API_KEY",
)


class ApiKeysUpdateRequest(BaseModel):
    SARVAM_API_KEY: str | None = Field(default=None, max_length=300)
    GROQ_API_KEY: str | None = Field(default=None, max_length=300)
    GEMINI_API_KEY: str | None = Field(default=None, max_length=300)
    CLOUDFLARE_API_TOKEN: str | None = Field(default=None, max_length=300)
    CLOUDFLARE_ACCOUNT_ID: str | None = Field(default=None, max_length=300)
    TAVILY_API_KEY: str | None = Field(default=None, max_length=300)


def _slugify(value: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "channel"
    return f"{base[:24]}-{secrets.token_hex(3)}"


def _oauth_client_config() -> dict[str, Any]:
    client_id = os.getenv("YT_CLIENT_ID", "").strip()
    client_secret = os.getenv("YT_CLIENT_SECRET", "").strip()
    if client_id and client_secret:
        return {
            "web": {
                "client_id": client_id,
                "client_secret": client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        }
    client_path = Path("secrets/youtube_oauth_client.json")
    if client_path.exists():
        raw = json.loads(client_path.read_text(encoding="utf-8"))
        if "installed" in raw:
            return {"web": raw["installed"]}
        return raw
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="YouTube OAuth client is not configured on the server.",
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/privacy", response_class=HTMLResponse)
def privacy_policy() -> str:
    return """<!doctype html><html><head><meta charset="utf-8"><title>Shorts Pipeline Privacy Policy</title></head>
<body style="font-family:sans-serif;max-width:720px;margin:40px auto;line-height:1.6;padding:0 16px;">
<h1>Shorts Pipeline — Privacy Policy</h1>
<p>Shorts Pipeline collects only your account email, channel configuration, and YouTube OAuth tokens explicitly authorized by you to render and upload Shorts to your YouTube channel.</p>
<p>We do not sell or share your personal data or Google user data with third parties. You can delete your account and all stored YouTube tokens at any time inside the app (Settings → Delete Account).</p>
</body></html>"""


@app.get("/terms", response_class=HTMLResponse)
def terms_of_service() -> str:
    return """<!doctype html><html><head><meta charset="utf-8"><title>Shorts Pipeline Terms</title></head>
<body style="font-family:sans-serif;max-width:720px;margin:40px auto;line-height:1.6;padding:0 16px;">
<h1>Shorts Pipeline — Terms of Service</h1>
<p>You are responsible for the content published to your connected YouTube channels and compliance with YouTube Terms of Service.</p>
</body></html>"""


@app.get("/api/me")
def api_me(user: dict[str, Any] | None = Depends(get_optional_user)) -> dict[str, Any]:
    return {
        "authenticated": user is not None,
        "user": user,
        "impersonating": None,
        "trial": None,
    }


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(req: RegisterRequest, request: Request) -> dict[str, Any]:
    if " " in req.email or ".." in req.email or not re.match(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$", req.email.strip()):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid email format")
    pw = req.password
    if pw != pw.strip() or not re.search(r"[A-Z]", pw) or not re.search(r"[a-z]", pw) or not re.search(r"[^A-Za-z0-9\s]", pw):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must include upper, lower, special character, and no leading/trailing spaces",
        )
    email = req.email.strip().lower()
    db_path = request.app.state.db_path
    with get_conn(db_path) as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
        now = utc_now_iso()
        cur = conn.execute(
            "INSERT INTO users (email, name, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (email, req.name.strip(), hash_password(req.password), now),
        )
        user_id = int(cur.lastrowid)
        user = {"id": user_id, "email": email, "name": req.name.strip(), "created_at": now}
    return {"access_token": create_access_token(user_id, email), "token_type": "bearer", "user": user}


@app.post("/api/auth/login")
def login(req: LoginRequest, request: Request) -> dict[str, Any]:
    email = req.email.strip().lower()
    db_path = request.app.state.db_path
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not row or not verify_password(req.password, row["password_hash"]):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
        user = {"id": row["id"], "email": row["email"], "name": row["name"], "created_at": row["created_at"]}
    return {"access_token": create_access_token(int(row["id"]), email), "token_type": "bearer", "user": user}


@app.delete("/api/auth/me")
def delete_my_account(request: Request, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, str]:
    """Play Store compliance: permanently delete user account, channels, jobs, and OAuth tokens."""
    db_path = request.app.state.db_path
    with get_conn(db_path) as conn:
        conn.execute("DELETE FROM users WHERE id = ?", (user["id"],))
    return {"status": "deleted"}


def _load_user_api_keys(db_path: Path, user_id: int) -> dict[str, str]:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT api_keys_json FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row or not row["api_keys_json"]:
        return {}
    try:
        return json.loads(row["api_keys_json"])
    except json.JSONDecodeError:
        return {}


def _mask_api_keys(db_path: Path, user_id: int, raw_json: str | None) -> dict[str, dict[str, Any]]:
    stored: dict[str, str] = {}
    if raw_json:
        try:
            stored = json.loads(raw_json)
        except json.JSONDecodeError:
            stored = {}
    today_ist = datetime.now(IST).strftime("%Y-%m-%d")
    usage_rows: dict[str, dict[str, Any]] = {}
    with get_conn(db_path) as conn:
        for r in conn.execute(
            "SELECT provider, used_count, daily_limit, plan_tier, last_checked_at, live_remaining FROM api_usage WHERE user_id = ? AND usage_date = ?",
            (user_id, today_ist),
        ).fetchall():
            usage_rows[str(r["provider"])] = dict(r)

    summary: dict[str, dict[str, Any]] = {}
    for key in ALLOWED_API_KEY_FIELDS:
        val = str(stored.get(key) or "").strip()
        default_limit, unit = PROVIDER_DEFAULT_LIMITS.get(key, (0, "units/day"))
        u = usage_rows.get(key, {})
        used = int(u.get("used_count", 0))
        limit = int(u.get("daily_limit", default_limit) or default_limit)
        remaining = max(0, limit - used) if limit > 0 else 0
        summary[key] = {
            "configured": bool(val),
            "masked": f"••••{val[-4:]}" if len(val) >= 4 else ("Saved" if val else ""),
            "used_today": used,
            "daily_limit": limit,
            "remaining_today": remaining,
            "unit": unit,
            "plan_tier": str(u.get("plan_tier") or "free"),
            "live_status": str(u.get("live_remaining") or ""),
            "last_checked_at": str(u.get("last_checked_at") or ""),
        }
    return summary


@app.get("/api/keys")
def get_api_keys(request: Request, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    db_path = request.app.state.db_path
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT api_keys_json FROM users WHERE id = ?", (user["id"],)).fetchone()
    return {"keys": _mask_api_keys(db_path, int(user["id"]), row["api_keys_json"] if row else "{}")}


@app.put("/api/keys")
def update_api_keys(
    req: ApiKeysUpdateRequest,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    db_path = request.app.state.db_path
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT api_keys_json FROM users WHERE id = ?", (user["id"],)).fetchone()
        current: dict[str, str] = {}
        if row and row["api_keys_json"]:
            try:
                current = json.loads(row["api_keys_json"])
            except json.JSONDecodeError:
                current = {}
        updates = req.model_dump(exclude_none=True)
        for k, v in updates.items():
            cleaned = str(v).strip()
            if cleaned:
                current[k] = cleaned
            else:
                current.pop(k, None)
        serialized = json.dumps(current)
        conn.execute("UPDATE users SET api_keys_json = ? WHERE id = ?", (serialized, user["id"]))
    return {"keys": _mask_api_keys(db_path, int(user["id"]), serialized)}


@app.post("/api/keys/check")
def check_live_api_limits(request: Request, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Probe each configured user API key to verify status and read live daily rate-limit headers."""
    db_path = request.app.state.db_path
    user_id = int(user["id"])
    stored = _load_user_api_keys(db_path, user_id)
    today_ist = datetime.now(IST).strftime("%Y-%m-%d")

    def _save_probe(provider: str, limit: int, remaining: int, plan_tier: str, live_msg: str) -> None:
        used = max(0, limit - remaining) if limit > 0 else 0
        with get_conn(db_path) as conn:
            conn.execute(
                """
                INSERT INTO api_usage (user_id, provider, usage_date, used_count, daily_limit, plan_tier, last_checked_at, live_remaining)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, provider, usage_date)
                DO UPDATE SET used_count = ?, daily_limit = ?, plan_tier = ?, last_checked_at = ?, live_remaining = ?
                """,
                (user_id, provider, today_ist, used, limit, plan_tier, utc_now_iso(), live_msg, used, limit, plan_tier, utc_now_iso(), live_msg),
            )

    with httpx.Client(timeout=8.0) as client:
        if stored.get("GROQ_API_KEY"):
            try:
                r = client.get(
                    "https://api.groq.com/openai/v1/models",
                    headers={"Authorization": f"Bearer {stored['GROQ_API_KEY']}"},
                )
                if r.status_code == 200:
                    lim = int(r.headers.get("x-ratelimit-limit-requests") or 1000)
                    rem = int(r.headers.get("x-ratelimit-remaining-requests") or lim)
                    tier = "paid" if lim > 15000 else "free"
                    _save_probe("GROQ_API_KEY", lim, rem, tier, f"Active · {rem}/{lim} req remaining")
                else:
                    _save_probe("GROQ_API_KEY", 1000, 0, "free", f"Error HTTP {r.status_code}")
            except Exception as exc:
                _save_probe("GROQ_API_KEY", 1000, 1000, "free", f"Check failed: {str(exc)[:60]}")

        if stored.get("CLOUDFLARE_API_TOKEN"):
            try:
                r = client.get(
                    "https://api.cloudflare.com/client/v4/user/tokens/verify",
                    headers={"Authorization": f"Bearer {stored['CLOUDFLARE_API_TOKEN']}"},
                )
                ok = r.status_code == 200 and r.json().get("success")
                _save_probe("CLOUDFLARE_API_TOKEN", 10000, 10000 if ok else 0, "free", "Active · 10,000 neurons/day free tier" if ok else f"Invalid ({r.status_code})")
            except Exception as exc:
                _save_probe("CLOUDFLARE_API_TOKEN", 10000, 10000, "free", f"Check failed: {str(exc)[:60]}")

        if stored.get("GEMINI_API_KEY"):
            try:
                r = client.get(
                    "https://generativelanguage.googleapis.com/v1beta/models",
                    headers={"x-goog-api-key": stored["GEMINI_API_KEY"]},
                )
                if r.status_code == 200:
                    _save_probe("GEMINI_API_KEY", 50, 50, "free", "Active · Models accessible")
                elif r.status_code == 403:
                    _save_probe("GEMINI_API_KEY", 50, 0, "free", "Billing/Free-tier unavailable (403)")
                else:
                    _save_probe("GEMINI_API_KEY", 50, 0, "free", f"HTTP {r.status_code}")
            except Exception as exc:
                _save_probe("GEMINI_API_KEY", 50, 50, "free", f"Check failed: {str(exc)[:60]}")

        if stored.get("SARVAM_API_KEY"):
            try:
                r = client.post(
                    "https://api.sarvam.ai/text-to-speech",
                    headers={"api-subscription-key": stored["SARVAM_API_KEY"], "Content-Type": "application/json"},
                    json={"text": "test", "target_language_code": "hi-IN", "speaker": "shubh_enhi_companion", "model": "bulbul:v4-flash"},
                )
                if r.status_code == 200:
                    _save_probe("SARVAM_API_KEY", 100, 99, "paid", "Active · Bulbul v4-flash ready")
                elif r.status_code in {402, 429}:
                    _save_probe("SARVAM_API_KEY", 100, 0, "free", f"Quota exhausted ({r.status_code})")
                else:
                    _save_probe("SARVAM_API_KEY", 100, 0, "free", f"HTTP {r.status_code}")
            except Exception as exc:
                _save_probe("SARVAM_API_KEY", 100, 100, "free", f"Check failed: {str(exc)[:60]}")

        if stored.get("TAVILY_API_KEY"):
            _save_probe("TAVILY_API_KEY", 33, 33, "free", "Saved · ~1,000 searches/mo free tier")

    return {"keys": _mask_api_keys(db_path, user_id, json.dumps(stored))}


@app.get("/api/channels")
def list_channels(request: Request, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    db_path = request.app.state.db_path
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM channels WHERE user_id = ? ORDER BY id DESC", (user["id"],)).fetchall()
    return {"channels": [serialize_channel(r) for r in rows]}


@app.post("/api/channels", status_code=status.HTTP_201_CREATED)
def create_channel(req: ChannelCreateRequest, request: Request, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    db_path = request.app.state.db_path
    slug = _slugify(req.title)
    now = utc_now_iso()
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO channels (
                user_id, channel_slug, title, handle, niche, language_mode,
                narration_mode, schedule_time_ist, auto_publish_enabled, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user["id"],
                slug,
                req.title.strip(),
                req.handle.strip(),
                req.niche.strip(),
                req.language_mode,
                req.narration_mode,
                req.schedule_time_ist,
                int(req.auto_publish_enabled),
                now,
            ),
        )
        row = conn.execute("SELECT * FROM channels WHERE id = ?", (cur.lastrowid,)).fetchone()
    return {"channel": serialize_channel(row)}


@app.patch("/api/channels/{channel_id}")
def update_channel(
    channel_id: int,
    req: ChannelUpdateRequest,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    db_path = request.app.state.db_path
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM channels WHERE id = ? AND user_id = ?", (channel_id, user["id"])).fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found")
        updates = req.model_dump(exclude_none=True)
        if "auto_publish_enabled" in updates:
            updates["auto_publish_enabled"] = int(bool(updates["auto_publish_enabled"]))
        if updates:
            set_clause = ", ".join(f"{k} = ?" for k in updates.keys())
            conn.execute(f"UPDATE channels SET {set_clause} WHERE id = ?", (*updates.values(), channel_id))
        updated = conn.execute("SELECT * FROM channels WHERE id = ?", (channel_id,)).fetchone()
    return {"channel": serialize_channel(updated)}


@app.delete("/api/channels/{channel_id}")
def delete_channel(channel_id: int, request: Request, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, str]:
    db_path = request.app.state.db_path
    with get_conn(db_path) as conn:
        cur = conn.execute("DELETE FROM channels WHERE id = ? AND user_id = ?", (channel_id, user["id"]))
        if cur.rowcount == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found")
    return {"status": "deleted"}


@app.get("/api/channels/{channel_id}/youtube-auth-url")
def get_youtube_auth_url(
    channel_id: int,
    request: Request,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, str]:
    db_path = request.app.state.db_path
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT id FROM channels WHERE id = ? AND user_id = ?", (channel_id, user["id"])).fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found")
    redirect_uri = str(request.url_for("youtube_oauth_callback"))
    flow = Flow.from_client_config(_oauth_client_config(), scopes=DEFAULT_SCOPES, redirect_uri=redirect_uri)
    state_token = secrets.token_urlsafe(24)
    auth_url, _ = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="select_account consent",
        state=state_token,
    )
    _OAUTH_STATES[state_token] = {"channel_id": channel_id, "user_id": user["id"], "redirect_uri": redirect_uri}
    return {"auth_url": auth_url}


@app.get("/api/youtube/callback", name="youtube_oauth_callback", response_class=HTMLResponse)
def youtube_oauth_callback(state: str, code: str, request: Request) -> str:
    ctx = _OAUTH_STATES.pop(state, None)
    if not ctx:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired OAuth state")
    flow = Flow.from_client_config(_oauth_client_config(), scopes=DEFAULT_SCOPES, redirect_uri=ctx["redirect_uri"])
    flow.fetch_token(code=code)
    creds = flow.credentials
    yt = build("youtube", "v3", credentials=creds)
    resp = yt.channels().list(part="snippet", mine=True).execute()
    items = resp.get("items") or []
    handle = ""
    if items:
        handle = str(items[0].get("snippet", {}).get("customUrl") or "")
    token_json = json.dumps(
        {
            "access_token": creds.token,
            "refresh_token": creds.refresh_token,
            "token_type": "Bearer",
            "scope": " ".join(creds.scopes or DEFAULT_SCOPES),
            "token_uri": creds.token_uri,
        }
    )
    db_path = request.app.state.db_path
    with get_conn(db_path) as conn:
        conn.execute(
            "UPDATE channels SET youtube_connected = 1, youtube_oauth_json = ?, handle = COALESCE(NULLIF(?, ''), handle) WHERE id = ? AND user_id = ?",
            (token_json, handle, ctx["channel_id"], ctx["user_id"]),
        )
    return "<html><body style='font-family:sans-serif;text-align:center;margin-top:60px'><h2>YouTube Channel Connected!</h2><p>You can close this window and return to the Shorts Pipeline app.</p></body></html>"


@app.get("/api/jobs")
def list_jobs(request: Request, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    db_path = request.app.state.db_path
    with get_conn(db_path) as conn:
        rows = conn.execute("SELECT * FROM jobs WHERE user_id = ? ORDER BY id DESC LIMIT 50", (user["id"],)).fetchall()
    return {"jobs": [serialize_job(r) for r in rows]}


@app.post("/api/jobs", status_code=status.HTTP_202_ACCEPTED)
def create_job(req: JobCreateRequest, request: Request, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if req.mock_ai and req.privacy_mode != "dry_run":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="mock_ai=true requires privacy_mode=dry_run")
    db_path = request.app.state.db_path
    if not req.mock_ai:
        user_keys = _load_user_api_keys(db_path, int(user["id"]))
        has_llm = any(str(user_keys.get(k) or "").strip() for k in ("GROQ_API_KEY", "GEMINI_API_KEY", "CLOUDFLARE_API_TOKEN"))
        if not has_llm:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Add your own AI API keys in the API Keys tab before running a live generation.",
            )
    with get_conn(db_path) as conn:
        ch = conn.execute("SELECT id, youtube_connected FROM channels WHERE id = ? AND user_id = ?", (req.channel_id, user["id"])).fetchone()
        if not ch:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Channel not found")
        if req.privacy_mode != "dry_run" and not ch["youtube_connected"]:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Connect your YouTube channel before publishing")
        now = utc_now_iso()
        cur = conn.execute(
            """
            INSERT INTO jobs (user_id, channel_id, topic, privacy_mode, mock_ai, status, current_stage, progress_pct, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 'queued', 'queued', 0, ?, ?)
            """,
            (user["id"], req.channel_id, req.topic.strip(), req.privacy_mode, int(req.mock_ai), now, now),
        )
        job_id = int(cur.lastrowid)
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    enqueue_job(job_id, db_path=db_path)
    return {"job": serialize_job(row)}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: int, request: Request, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    db_path = request.app.state.db_path
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ? AND user_id = ?", (job_id, user["id"])).fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return {"job": serialize_job(row)}


@app.get("/api/jobs/{job_id}/video")
def get_job_video(job_id: int, request: Request, user: dict[str, Any] = Depends(get_current_user)) -> FileResponse:
    db_path = request.app.state.db_path
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT video_path FROM jobs WHERE id = ? AND user_id = ?", (job_id, user["id"])).fetchone()
    if not row or not row["video_path"] or not Path(row["video_path"]).exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rendered video not available")
    return FileResponse(row["video_path"], media_type="video/mp4", filename=Path(row["video_path"]).name)


@app.get("/api/jobs/{job_id}/thumbnail")
def get_job_thumbnail(job_id: int, request: Request, user: dict[str, Any] = Depends(get_current_user)) -> FileResponse:
    db_path = request.app.state.db_path
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT thumb_path FROM jobs WHERE id = ? AND user_id = ?", (job_id, user["id"])).fetchone()
    if not row or not row["thumb_path"] or not Path(row["thumb_path"]).exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thumbnail not available")
    return FileResponse(row["thumb_path"], media_type="image/jpeg", filename="thumbnail.jpg")
