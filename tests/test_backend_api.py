from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.db import init_db
from backend.main import app


def _client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "test_app.db"
    init_db(db_path)
    app.state.db_path = db_path
    return TestClient(app)


def test_auth_channels_jobs_and_account_deletion(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("backend.main.enqueue_job", lambda *a, **k: None)
    client = _client(tmp_path)

    me_anon = client.get("/api/me")
    assert me_anon.status_code == 200
    assert me_anon.json()["authenticated"] is False

    reg = client.post(
        "/api/auth/register",
        json={"email": "qa@example.com", "password": "StrongPassword!1", "name": "QA User"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me_auth = client.get("/api/me", headers=headers)
    assert me_auth.status_code == 200
    assert me_auth.json()["authenticated"] is True
    assert me_auth.json()["user"]["email"] == "qa@example.com"

    ch = client.post(
        "/api/channels",
        headers=headers,
        json={
            "title": "SDET Shorts",
            "handle": "@sdetshorts",
            "niche": "SDET & AI Testing",
            "language_mode": "hinglish",
            "narration_mode": "solo",
            "schedule_time_ist": "17:00",
        },
    )
    assert ch.status_code == 201
    channel_id = ch.json()["channel"]["id"]

    # Live job without user's own API keys must be rejected
    no_keys_job = client.post(
        "/api/jobs",
        headers=headers,
        json={"channel_id": channel_id, "topic": "Playwright", "privacy_mode": "dry_run", "mock_ai": False},
    )
    assert no_keys_job.status_code == 400

    # Publishing without connected YouTube must be rejected
    bad_job = client.post(
        "/api/jobs",
        headers=headers,
        json={"channel_id": channel_id, "topic": "Playwright", "privacy_mode": "scheduled", "mock_ai": False},
    )
    assert bad_job.status_code == 400

    # Dry-run job queues cleanly
    good_job = client.post(
        "/api/jobs",
        headers=headers,
        json={"channel_id": channel_id, "topic": "Playwright auto-waiting", "privacy_mode": "dry_run", "mock_ai": True},
    )
    assert good_job.status_code == 202
    assert good_job.json()["job"]["status"] == "queued"

    # API keys BYOK endpoints & daily limit tracking
    keys_res = client.put(
        "/api/keys",
        headers=headers,
        json={"GROQ_API_KEY": "gsk_test_123456"},
    )
    assert keys_res.status_code == 200
    groq_info = keys_res.json()["keys"]["GROQ_API_KEY"]
    assert groq_info["configured"] is True
    assert groq_info["masked"] == "••••3456"
    assert groq_info["daily_limit"] == 1000
    assert groq_info["remaining_today"] == 1000

    # Play Store mandatory account deletion removes user and cascades
    deleted = client.delete("/api/auth/me", headers=headers)
    assert deleted.status_code == 200
    assert client.get("/api/channels", headers=headers).status_code == 401
