from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.pipeline.context import ChannelContext

REVIEW_STAGES = ("audio", "visuals", "captions", "final_render", "packaging")
PUBLISH_REVIEW_STAGES = REVIEW_STAGES
SCHEMA_VERSION = 1


def _latest_render(ctx: ChannelContext) -> Path:
    renders = sorted((ctx.work_dir / "renders").glob("short_remotion_*.mp4"), key=lambda path: path.name)
    if not renders:
        raise FileNotFoundError(f"No rendered MP4 found in {ctx.work_dir / 'renders'}")
    return renders[-1]


def _stage_paths(ctx: ChannelContext, stage: str) -> list[Path]:
    if stage == "audio":
        return [ctx.script_path, ctx.audio_meta_path, ctx.audio_dir]
    if stage == "visuals":
        return [
            ctx.script_path,
            ctx.audio_meta_path,
            ctx.manifest_path,
            ctx.remotion_props_path,
            ctx.media_dir,
        ]
    if stage == "captions":
        return [ctx.script_path, ctx.audio_meta_path, ctx.captions_path]
    if stage == "final_render":
        return [
            ctx.script_path,
            ctx.audio_meta_path,
            ctx.audio_dir,
            ctx.captions_path,
            ctx.manifest_path,
            ctx.remotion_props_path,
            ctx.media_dir,
            ctx.work_dir / "renders",
            _latest_render(ctx),
            ctx.work_dir / "thumbnail.jpg",
            ctx.qa_frames_dir,
        ]
    if stage == "packaging":
        metadata_path = ctx.work_dir / "metadata.json"
        if not metadata_path.exists():
            raise FileNotFoundError(f"Missing review input: {metadata_path}")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        video_name = str(metadata.get("video_file", "")).strip()
        if not video_name or Path(video_name).name != video_name:
            raise RuntimeError(f"Invalid video_file in {metadata_path}.")
        return [
            ctx.script_path,
            ctx.audio_meta_path,
            ctx.captions_path,
            ctx.manifest_path,
            ctx.work_dir / "renders",
            ctx.work_dir / video_name,
            ctx.work_dir / "thumbnail.jpg",
            metadata_path,
            ctx.work_dir / "metadata.txt",
        ]
    raise ValueError(f"Unsupported review stage: {stage}")


def _iter_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(f"Missing review input: {path}")
        if path.is_file():
            files.append(path)
        else:
            files.extend(child for child in path.rglob("*") if child.is_file())
    return sorted(set(files), key=lambda path: path.as_posix())


def _fingerprint(ctx: ChannelContext, stage: str, *, target_account: str = "", privacy: str = "") -> str:
    digest = hashlib.sha256()
    digest.update(f"stage={stage}\nchannel={ctx.channel_id}\nproject={ctx.project_id or ''}\n".encode("utf-8"))
    digest.update(f"target={target_account}\nprivacy={privacy}\n".encode("utf-8"))

    for path in _iter_files(_stage_paths(ctx, stage)):
        try:
            relative = path.resolve().relative_to(ctx.work_dir.resolve()).as_posix()
        except ValueError:
            relative = path.name
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        digest.update(b"\0")
    return digest.hexdigest()


def _empty_state(ctx: ChannelContext) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "channel_id": ctx.channel_id,
        "project_id": ctx.project_id or "",
        "approvals": {},
    }


def _load_state(ctx: ChannelContext, *, create: bool = False) -> dict[str, Any]:
    path = ctx.review_state_path
    if not path.exists():
        if create:
            return _empty_state(ctx)
        raise RuntimeError(f"No project review state found at {path}.")
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not read review state at {path}: {exc}") from exc
    if not isinstance(state, dict) or state.get("schema_version") != SCHEMA_VERSION:
        raise RuntimeError(f"Unsupported or malformed review state at {path}.")
    if state.get("channel_id") != ctx.channel_id or state.get("project_id") != (ctx.project_id or ""):
        raise RuntimeError(f"Review state at {path} belongs to a different channel or project.")
    if not isinstance(state.get("approvals"), dict):
        raise RuntimeError(f"Malformed approvals map in {path}.")
    return state


def _save_state(ctx: ChannelContext, state: dict[str, Any]) -> None:
    ctx.work_dir.mkdir(parents=True, exist_ok=True)
    path = ctx.review_state_path
    temporary_path = path.with_name(f"{path.name}.tmp")
    temporary_path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary_path.replace(path)


def record_review_decision(
    ctx: ChannelContext,
    *,
    stage: str,
    decision: str,
    reviewer: str,
    target_account: str = "",
    privacy: str = "",
) -> dict[str, Any]:
    if stage not in REVIEW_STAGES:
        raise ValueError(f"Unsupported review stage {stage!r}; expected one of {REVIEW_STAGES}.")
    if decision not in ("approve", "reject"):
        raise ValueError("Review decision must be 'approve' or 'reject'.")
    if not reviewer.strip():
        raise ValueError("A reviewer identifier is required.")
    if stage == "packaging" and (not target_account.strip() or not privacy.strip()):
        raise ValueError("Packaging review requires the exact target account and publish visibility.")

    fingerprint = _fingerprint(
        ctx,
        stage,
        target_account=target_account.strip() if stage == "packaging" else "",
        privacy=privacy.strip() if stage == "packaging" else "",
    )
    state = _load_state(ctx, create=True)
    approval = {
        "decision": decision,
        "reviewer": reviewer.strip(),
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "fingerprint": fingerprint,
    }
    if stage == "packaging":
        approval["target_account"] = target_account.strip()
        approval["privacy"] = privacy.strip()
    state["approvals"][stage] = approval
    _save_state(ctx, state)
    return approval


def verify_publish_approvals(
    ctx: ChannelContext,
    *,
    target_account: str,
    privacy: str,
) -> None:
    state = _load_state(ctx)
    for stage in PUBLISH_REVIEW_STAGES:
        approval = state["approvals"].get(stage)
        if not isinstance(approval, dict) or approval.get("decision") != "approve":
            raise RuntimeError(f"Publishing blocked: review stage '{stage}' has not been approved.")
        expected = _fingerprint(
            ctx,
            stage,
            target_account=target_account if stage == "packaging" else "",
            privacy=privacy if stage == "packaging" else "",
        )
        if approval.get("fingerprint") != expected:
            raise RuntimeError(f"Publishing blocked: review stage '{stage}' is stale; review it again.")
        if stage == "packaging" and (
            approval.get("target_account") != target_account or approval.get("privacy") != privacy
        ):
            raise RuntimeError("Publishing blocked: approved account or visibility does not match this upload.")

