from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.pipeline.context import ChannelContext
from src.pipeline.publish_youtube import upload_short
from src.pipeline.review_state import REVIEW_STAGES, record_review_decision, verify_publish_approvals
from src.pipeline.run_project import prepare_gate5, run_gate5
from src.pipeline.script_quality import script_fingerprint


def _reviewable_project(root: Path) -> ChannelContext:
    channel_dir = root / "channels" / "trendinshortsloop"
    project_dir = channel_dir / "projects" / "20261217_fan-inertia"
    ctx = ChannelContext(
        channel_id="trendinshortsloop",
        channel_dir=channel_dir,
        work_dir=project_dir,
        project_id="20261217_fan-inertia",
    )
    ctx.ensure_project_dirs()
    files = {
        ctx.script_path: json.dumps(
            {
                "youtube_title": "Fan Inertia Explained",
                "youtube_description": "Why a ceiling fan keeps moving briefly after switch-off.",
                "tags": ["ceiling fan", "inertia", "physics", "India", "everyday science"],
                "pinned_comment": "Have you noticed this before?",
                "category_id": "27",
                "story": {
                    "headline": "Fan inertia",
                    "slug": "fan-inertia",
                    "cluster_id": "20261217_fan-inertia",
                    "category": "science",
                    "sources": ["OpenStax"],
                    "keywords": ["fan", "inertia"],
                },
                "scenes": [{"speaker": "curious", "narration": "Fan inertia", "caption_en": "Fan inertia"}],
            }
        ),
        ctx.audio_meta_path: json.dumps(
            {"total_duration_sec": 32.0, "engine_used": "test", "voice": "test"}
        ),
        ctx.audio_dir / "turn_01.wav": "audio-one",
        ctx.captions_path: json.dumps([{"text": "The fan keeps moving", "startMs": 0, "endMs": 1000}]),
        ctx.manifest_path: json.dumps({"scenes": [{"asset_path": str(ctx.media_dir / "scene.jpg")}]}),
        ctx.media_dir / "scene.jpg": "scene-one",
        ctx.remotion_props_path: json.dumps({"project": ctx.project_id}),
        ctx.work_dir / "renders" / "short_remotion_20261217.mp4": "render-one",
        ctx.work_dir / "Fan Inertia.mp4": "titled-video",
        ctx.work_dir / "thumbnail.jpg": "thumbnail-one",
        ctx.qa_frames_dir / "final_mid.jpg": "qa-frame",
        ctx.work_dir / "metadata.json": json.dumps({"privacy_status": "public", "video_file": "Fan Inertia.mp4"}),
        ctx.work_dir / "metadata.txt": "TITLE:\nFan inertia\n",
    }
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    script_data = json.loads(ctx.script_path.read_text(encoding="utf-8"))
    ctx.script_qa_path.write_text(
        json.dumps(
            {
                "passed": True,
                "score": 90,
                "script_sha256": script_fingerprint(script_data),
            }
        ),
        encoding="utf-8",
    )
    channel_dir.mkdir(parents=True, exist_ok=True)
    ctx.channel_cfg_path.write_text(
        "channel:\n  id: trendinshortsloop\n  handle: '@trendinshortsloop'\n  category_id: '27'\n  default_language: hi\n",
        encoding="utf-8",
    )
    return ctx


def _approve_all(ctx: ChannelContext, *, target: str = "@trendinshortsloop", privacy: str = "public") -> None:
    for stage in REVIEW_STAGES:
        record_review_decision(
            ctx,
            stage=stage,
            decision="approve",
            reviewer="test-reviewer",
            target_account=target if stage == "packaging" else "",
            privacy=privacy if stage == "packaging" else "",
        )


def test_publish_reviews_accept_current_matching_artifacts(tmp_path: Path) -> None:
    ctx = _reviewable_project(tmp_path)
    _approve_all(ctx)

    verify_publish_approvals(ctx, target_account="@trendinshortsloop", privacy="public")


def test_changed_script_makes_audio_review_stale(tmp_path: Path) -> None:
    ctx = _reviewable_project(tmp_path)
    _approve_all(ctx)
    ctx.script_path.write_text(json.dumps({"story": {"headline": "Edited after review"}}), encoding="utf-8")

    with pytest.raises(RuntimeError, match="review stage 'audio' is stale"):
        verify_publish_approvals(ctx, target_account="@trendinshortsloop", privacy="public")


@pytest.mark.parametrize(
    ("target", "privacy"),
    [("@another-channel", "public"), ("@trendinshortsloop", "unlisted")],
)
def test_publish_approval_is_bound_to_account_and_visibility(
    tmp_path: Path, target: str, privacy: str
) -> None:
    ctx = _reviewable_project(tmp_path)
    _approve_all(ctx)

    with pytest.raises(RuntimeError, match="review stage 'packaging' is stale"):
        verify_publish_approvals(ctx, target_account=target, privacy=privacy)


def test_rejected_review_blocks_publishing(tmp_path: Path) -> None:
    ctx = _reviewable_project(tmp_path)
    _approve_all(ctx)
    record_review_decision(
        ctx,
        stage="captions",
        decision="reject",
        reviewer="test-reviewer",
    )

    with pytest.raises(RuntimeError, match="review stage 'captions' has not been approved"):
        verify_publish_approvals(ctx, target_account="@trendinshortsloop", privacy="public")


def test_packaging_review_requires_exact_target_and_visibility(tmp_path: Path) -> None:
    ctx = _reviewable_project(tmp_path)

    with pytest.raises(ValueError, match="requires the exact target account"):
        record_review_decision(
            ctx,
            stage="packaging",
            decision="approve",
            reviewer="test-reviewer",
        )


def test_direct_upload_does_not_require_reviews(tmp_path: Path, monkeypatch) -> None:
    ctx = _reviewable_project(tmp_path)
    meta = {
        "video_file": "fan.mp4",
        "thumbnail_file": "thumbnail.jpg",
        "story": {"headline": "Fan inertia", "category": "science"},
        "youtube_title": "Fan inertia explained",
        "youtube_description": "A ceiling fan keeps moving briefly after switch-off.",
        "tags": ["fan", "inertia"],
        "privacy_status": "public",
    }
    (ctx.work_dir / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    monkeypatch.setenv("PUBLISH_MODE", "public")
    called = {"client": False}

    def client_created(_ctx):
        called["client"] = True
        raise RuntimeError("client-constructed-sentinel")

    monkeypatch.setattr("src.pipeline.publish_youtube.build_youtube_client", client_created)

    with pytest.raises(RuntimeError, match="client-constructed-sentinel"):
        upload_short(ctx, project_dir=ctx.work_dir)
    assert called["client"] is True


def test_dry_run_does_not_require_reviews_or_construct_youtube_client(tmp_path: Path, monkeypatch) -> None:
    ctx = _reviewable_project(tmp_path)
    meta = {
        "video_file": "fan.mp4",
        "thumbnail_file": "thumbnail.jpg",
        "story": {"headline": "Fan inertia", "category": "science"},
        "youtube_title": "Fan inertia explained",
        "youtube_description": "A ceiling fan keeps moving briefly after switch-off.",
        "tags": ["fan", "inertia"],
        "privacy_status": "dry_run",
    }
    (ctx.work_dir / "metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    monkeypatch.setenv("PUBLISH_MODE", "dry_run")
    monkeypatch.setattr(
        "src.pipeline.publish_youtube.build_youtube_client",
        lambda _ctx: (_ for _ in ()).throw(AssertionError("dry run must not create YouTube client")),
    )

    result = upload_short(ctx, project_dir=ctx.work_dir)

    assert result["status"] == "dry_run"
    assert result["video_id"] == ""


def test_gate5_uploads_without_human_review_approvals_after_programmatic_qa(
    tmp_path: Path, monkeypatch
) -> None:
    ctx = _reviewable_project(tmp_path)
    monkeypatch.setattr(
        "src.pipeline.run_project.validate_project_qa",
        lambda *args, **kwargs: {"passed": True, "errors": []},
    )
    called = {"upload": False}
    monkeypatch.setattr(
        "src.pipeline.run_project.upload_short",
        lambda *args, **kwargs: called.__setitem__("upload", True) or {"status": "uploaded"},
    )

    result = run_gate5(ctx, privacy="public")
    assert result["status"] == "uploaded"
    assert called["upload"] is True


def test_gate5_uploads_only_after_all_current_reviews_match(tmp_path: Path, monkeypatch) -> None:
    ctx = _reviewable_project(tmp_path)
    monkeypatch.setattr(
        "src.pipeline.run_project.validate_project_qa",
        lambda *args, **kwargs: {"passed": True, "errors": []},
    )
    called = {"upload": False}
    monkeypatch.setattr(
        "src.pipeline.run_project.upload_short",
        lambda *args, **kwargs: called.__setitem__("upload", True) or {"status": "uploaded"},
    )
    prepare_gate5(ctx, privacy="public")
    _approve_all(ctx)

    result = run_gate5(ctx, privacy="public", keep_metadata=True)

    assert result["status"] == "uploaded"
    assert called["upload"] is True
