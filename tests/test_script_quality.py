from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.pipeline.context import ChannelContext
from src.pipeline.run_daily import _generate_reviewed_script
from src.pipeline.run_project import run_gate1
from src.pipeline.script_quality import (
    ClaimCheck,
    ScriptReviewAssessment,
    assess_script_review,
    review_script_content,
    script_fingerprint,
)


SOURCE = (
    "Meta introduced Muse as the new Meta AI experience in WhatsApp. "
    "The company is winding down support for third-party AI assistants on WhatsApp "
    "under its platform policy. The two changes have different causes and timelines. "
    "Users can continue using Meta AI through the app's updated interface."
)


def _assessment(**overrides) -> ScriptReviewAssessment:
    data = {
        "score": 91,
        "all_claims_identified": True,
        "hook_specific": True,
        "viewer_consequence": True,
        "narrative_progression": True,
        "concrete_payoff": True,
        "generic_or_repetitive": False,
        "claim_checks": [
            {
                "claim": "Meta introduced Muse as the new Meta AI experience in WhatsApp.",
                "supported": True,
                "evidence_quote": "Meta introduced Muse as the new Meta AI experience in WhatsApp.",
                "reason": "",
            }
        ],
        "feedback": "The script is specific, sourced, and has a useful ending.",
    }
    data.update(overrides)
    return ScriptReviewAssessment.model_validate(data)


def test_content_review_rejects_unsupported_claims_and_generic_scripts() -> None:
    good = assess_script_review(_assessment(), SOURCE)
    assert good["passed"] is True

    bad = _assessment(
        score=74,
        hook_specific=False,
        generic_or_repetitive=True,
        claim_checks=[
            ClaimCheck(
                claim="Muse replaces every third-party assistant.",
                supported=False,
                evidence_quote="Muse replaces every third-party assistant.",
                reason="The source describes separate changes.",
            )
        ],
    )
    result = assess_script_review(bad, SOURCE)
    assert result["passed"] is False
    assert any("below the required 80" in error for error in result["errors"])
    assert any("hook is not specific" in error for error in result["errors"])
    assert any("generic or repetitive" in error for error in result["errors"])
    assert any("source describes separate changes" in error for error in result["errors"])
    assert any("does not match" in error for error in result["errors"])


def test_script_review_allows_one_feedback_rewrite_and_binds_final_script(tmp_path: Path, monkeypatch) -> None:
    channel_dir = tmp_path / "channels" / "trendinshortsdaily"
    channel_dir.mkdir(parents=True)
    (channel_dir / "channel.yaml").write_text("channel:\n  id: trendinshortsdaily\n", encoding="utf-8")
    ctx = ChannelContext("trendinshortsdaily", channel_dir, channel_dir / "projects")
    monkeypatch.setattr("src.pipeline.run_daily.fetch_article_context", lambda url: SOURCE)
    monkeypatch.setattr("src.pipeline.run_daily.fetch_tavily_context", lambda *a, **k: "")

    generated: list[dict] = []

    def generate(_ctx, _topic, **kwargs):
        generated.append(kwargs)
        return {
            "youtube_title": "Muse on WhatsApp",
            "scenes": [{"speaker": "curious", "narration": "Test dialogue"}],
            "story": {"slug": "muse-whatsapp"},
        }

    reviews = iter(
        [
            {"passed": False, "score": 60, "feedback": "Be precise.", "errors": ["Unsupported claim."]},
            {"passed": True, "score": 90, "feedback": "Good.", "errors": []},
        ]
    )
    monkeypatch.setattr("src.pipeline.run_daily.generate_script_for_topic", generate)
    monkeypatch.setattr("src.pipeline.run_daily.review_script_content", lambda *a, **k: next(reviews))

    script, qa = _generate_reviewed_script(ctx, {"headline": "Muse update", "summary": SOURCE}, provider="cloudflare")

    assert len(generated) == 2
    assert generated[0]["content_feedback"] == ""
    assert "Unsupported claim." in generated[1]["content_feedback"]
    assert script["story"]["source_evidence"] == SOURCE
    assert qa["passed"] is True
    assert qa["attempt"] == 2
    assert qa["script_sha256"] == script_fingerprint(script)


def test_script_review_keeps_best_effort_after_single_rewrite(tmp_path: Path, monkeypatch) -> None:
    channel_dir = tmp_path / "channels" / "trendinshortsdaily"
    channel_dir.mkdir(parents=True)
    (channel_dir / "channel.yaml").write_text("channel:\n  id: trendinshortsdaily\n", encoding="utf-8")
    ctx = ChannelContext("trendinshortsdaily", channel_dir, channel_dir / "projects")
    monkeypatch.setattr("src.pipeline.run_daily.fetch_article_context", lambda url: SOURCE)
    monkeypatch.setattr("src.pipeline.run_daily.fetch_tavily_context", lambda *a, **k: "")
    monkeypatch.setattr(
        "src.pipeline.run_daily.generate_script_for_topic",
        lambda *a, **k: {"story": {"slug": "weak-script"}, "scenes": []},
    )
    scores = iter([55, 72])
    monkeypatch.setattr(
        "src.pipeline.run_daily.review_script_content",
        lambda *a, **k: {
            "passed": False,
            "score": next(scores),
            "errors": ["Missing evidence."],
            "feedback": "Add evidence.",
        },
    )

    script, qa = _generate_reviewed_script(
        ctx, {"headline": "A story", "summary": SOURCE}, provider="cloudflare"
    )

    assert script["story"]["slug"] == "weak-script"
    assert qa["passed"] is False
    assert qa["status"] == "best_effort"
    assert qa["accepted_fallback"] is True
    assert qa["score"] == 72
    assert len(qa["attempts"]) == 2


def test_gate1_blocks_best_effort_script_without_explicit_allow(tmp_path: Path) -> None:
    from src.pipeline.run_project import run_gate1

    channel_dir = tmp_path / "channels" / "trendinshortsdaily"
    channel_dir.mkdir(parents=True)
    (channel_dir / "channel.yaml").write_text("channel:\n  id: trendinshortsdaily\n", encoding="utf-8")
    ctx = ChannelContext("trendinshortsdaily", channel_dir, channel_dir / "projects" / "20261218_weak")
    ctx.ensure_project_dirs()
    script = {"story": {}, "scenes": []}
    ctx.script_path.write_text(json.dumps(script), encoding="utf-8")
    ctx.script_qa_path.write_text(
        json.dumps(
            {
                "passed": False,
                "accepted_fallback": True,
                "status": "best_effort",
                "script_sha256": script_fingerprint(script),
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError, match="did not pass"):
        run_gate1(ctx)


def test_content_reviewer_uses_mocked_cloudflare_response(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "test-token")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "test-account")
    monkeypatch.setattr("src.pipeline.script_quality.load_gemini_api_key", lambda path: None)

    from src.pipeline.env_loader import load_secret_value as _real_secret_value

    monkeypatch.setattr(
        "src.pipeline.script_quality.load_secret_value",
        lambda path, name, *a, **k: None if name == "GROQ_API_KEY" else _real_secret_value(path, name, *a, **k),
    )
    monkeypatch.setattr(
        "src.pipeline.script_quality.cloudflare_ai_post",
        lambda *args, **kwargs: {"result": {"response": _assessment().model_dump()}},
    )

    result = review_script_content(
        {"youtube_title": "Muse update", "scenes": []},
        {"headline": "Muse update", "summary": SOURCE},
        "",
        channel_cfg_path=tmp_path / "channel.yaml",
    )

    assert result["passed"] is True
    assert result["provider"] == "cloudflare"


def test_gate1_rejects_missing_or_stale_content_qa_before_tts(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    channel_dir = tmp_path / "channels" / "trendinshortsdaily"
    project_dir = channel_dir / "projects" / "20261217_story"
    project_dir.mkdir(parents=True)
    (channel_dir / "channel.yaml").write_text("channel:\n  id: trendinshortsdaily\n", encoding="utf-8")
    ctx = ChannelContext("trendinshortsdaily", channel_dir, project_dir, "20261217_story")
    script = {"story": {"slug": "story"}, "scenes": []}
    ctx.script_path.write_text(json.dumps(script), encoding="utf-8")

    with pytest.raises(RuntimeError, match="content QA is missing"):
        run_gate1(ctx)

    ctx.script_qa_path.write_text(
        json.dumps({"passed": True, "script_sha256": "stale-fingerprint"}),
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="script changed"):
        run_gate1(ctx)

    monkeypatch.setattr(
        "src.pipeline.run_project.run_tts",
        lambda **kwargs: _fake_tts_result(),
    )
    ctx.script_qa_path.write_text(
        json.dumps({"passed": True, "script_sha256": script_fingerprint(script)}),
        encoding="utf-8",
    )
    assert run_gate1(ctx)["total_duration_sec"] == 28.0


def test_mock_gate1_records_skipped_not_passed_content_qa(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    channel_dir = tmp_path / "channels" / "trendinshortsdaily"
    project_dir = channel_dir / "projects" / "20261217_mock"
    project_dir.mkdir(parents=True)
    (channel_dir / "channel.yaml").write_text("channel:\n  id: trendinshortsdaily\n", encoding="utf-8")
    ctx = ChannelContext("trendinshortsdaily", channel_dir, project_dir, "20261217_mock")
    script = {"story": {"slug": "mock", "is_mock": True}, "scenes": []}
    ctx.script_path.write_text(json.dumps(script), encoding="utf-8")

    async def fake_tts(**kwargs):
        return {"total_duration_sec": 28.0}

    monkeypatch.setattr("src.pipeline.run_project.run_tts", fake_tts)
    result = run_gate1(ctx, provider_override="mock")

    qa = json.loads(ctx.script_qa_path.read_text(encoding="utf-8"))
    assert result["total_duration_sec"] == 28.0
    assert qa["skipped"] is True
    assert qa["passed"] is False
    assert qa["script_sha256"] == script_fingerprint(script)


async def _fake_tts_result() -> dict[str, float]:
    return {"total_duration_sec": 28.0}


def test_content_review_uses_groq_when_gemini_unavailable(monkeypatch) -> None:
    class _Resp:
        status_code = 200
        text = "{}"

        def json(self):
            return {"choices": [{"message": {"content": _assessment().model_dump_json()}}]}

    seen: dict = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        seen.update(url=url, headers=headers, json=json)
        return _Resp()

    monkeypatch.setattr("src.pipeline.script_quality.load_gemini_api_key", lambda path: None)
    monkeypatch.setattr(
        "src.pipeline.script_quality.load_secret_value",
        lambda path, name, *a, **k: "gsk_test" if name == "GROQ_API_KEY" else None,
    )
    monkeypatch.setattr("src.pipeline.script_quality.httpx.post", fake_post)
    script = {"youtube_title": "Meta Muse WhatsApp Update", "youtube_description": "desc", "scenes": []}
    result = review_script_content(
        script,
        {"headline": "Meta Muse arrives in WhatsApp", "summary": ""},
        SOURCE,
        channel_cfg_path=Path("channel.yaml"),
    )
    assert result["provider"] == "groq"
    assert result["passed"] is True
    assert seen["url"].endswith("/chat/completions")
    assert seen["json"]["model"] == "openai/gpt-oss-20b"
