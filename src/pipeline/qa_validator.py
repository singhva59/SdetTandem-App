from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

import yaml
from PIL import Image

from src.pipeline.context import ChannelContext

SHORTS_HASHTAG_RE = re.compile(r"#shorts(?:feed)?\b", re.IGNORECASE)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_project_qa(
    ctx: ChannelContext,
    *,
    require_media_files: bool = True,
    require_render: bool = False,
) -> dict[str, Any]:
    """Validate project artifacts, duration envelope, visuals, captions, thumbnail, and metadata."""
    errors: list[str] = []
    warnings: list[str] = []
    metrics: dict[str, Any] = {
        "channel_id": ctx.channel_id,
        "project_id": ctx.project_id or "",
    }

    if not ctx.channel_cfg_path.exists():
        errors.append(f"Missing channel config: {ctx.channel_cfg_path}")
        return {"passed": False, "errors": errors, "warnings": warnings, "metrics": metrics}

    ch_cfg = yaml.safe_load(ctx.channel_cfg_path.read_text(encoding="utf-8")) or {}
    channel_section = ch_cfg.get("channel", {})
    rubric = channel_section.get("rubric") or ch_cfg.get("rubric") or {}
    dur_min = float(rubric.get("target_duration_min", 20))
    dur_max = float(rubric.get("target_duration_max", 45))
    max_title_chars = int(rubric.get("max_title_chars", 95))

    script: dict[str, Any] = {}
    if not ctx.script_path.exists():
        errors.append(f"Missing script.json: {ctx.script_path}")
    else:
        script = _read_json(ctx.script_path)
        if not script.get("scenes"):
            errors.append("script.json has no scenes.")

    meta: dict[str, Any] = {}
    meta_path = ctx.work_dir / "metadata.json"
    if meta_path.exists():
        meta = _read_json(meta_path)

    title = str(meta.get("youtube_title") or script.get("youtube_title") or "").strip()
    metrics["title_length"] = len(title)
    if not title:
        errors.append("Missing youtube_title in script.json / metadata.json.")
    else:
        if len(title) > max_title_chars:
            errors.append(f"youtube_title exceeds {max_title_chars} chars ({len(title)}).")
        if SHORTS_HASHTAG_RE.search(title):
            errors.append("youtube_title must not contain #shorts / #shortsfeed clutter.")
        if "**" in title or "__" in title:
            errors.append("youtube_title contains raw markdown formatting.")

    thumb_hl = str(script.get("thumbnail_headline") or "").strip()
    if "**" in thumb_hl or "__" in thumb_hl:
        errors.append("thumbnail_headline contains raw markdown formatting.")

    category_id = str(
        meta.get("category_id")
        or script.get("category_id")
        or ch_cfg.get("channel", {}).get("category_id", "")
    ).strip()
    metrics["category_id"] = category_id
    if not category_id:
        errors.append("Missing category_id.")

    total_dur = 0.0
    if not ctx.audio_meta_path.exists():
        errors.append(f"Missing audio_meta.json: {ctx.audio_meta_path}")
    else:
        audio_meta = _read_json(ctx.audio_meta_path)
        total_dur = float(audio_meta.get("total_duration_sec", 0.0))
        metrics["total_duration_sec"] = total_dur
        if total_dur <= 0:
            errors.append("audio_meta.json total_duration_sec must be > 0.")
        elif total_dur < dur_min - 1.0:
            errors.append(f"Audio duration {total_dur:.2f}s is below minimum envelope ({dur_min:.1f}s - 1.0s).")
        elif total_dur > dur_max + 1.5:
            errors.append(f"Audio duration {total_dur:.2f}s exceeds maximum envelope ({dur_max:.1f}s + 1.5s).")
        elif total_dur > dur_max:
            warnings.append(f"Audio duration {total_dur:.2f}s slightly exceeds rubric max {dur_max:.1f}s (within 1.5s tolerance).")

    if not ctx.captions_path.exists():
        errors.append(f"Missing captions.json: {ctx.captions_path}")
    else:
        captions = _read_json(ctx.captions_path)
        if not isinstance(captions, list) or not captions:
            errors.append("captions.json must be a non-empty list.")
        else:
            metrics["caption_word_count"] = len(captions)
            previous_start_ms = -1.0
            previous_end_ms = -1.0
            for idx, caption in enumerate(captions):
                if not isinstance(caption, dict):
                    errors.append(f"Caption {idx} must be a JSON object.")
                    continue
                if not str(caption.get("text", "")).strip():
                    errors.append(f"Caption {idx} has empty text.")
                try:
                    start_ms = float(caption["startMs"])
                    end_ms = float(caption["endMs"])
                except (KeyError, TypeError, ValueError):
                    errors.append(f"Caption {idx} must have numeric startMs and endMs.")
                    continue
                if not math.isfinite(start_ms) or not math.isfinite(end_ms):
                    errors.append(f"Caption {idx} has non-finite timing.")
                    continue
                if start_ms < 0 or end_ms <= start_ms:
                    errors.append(f"Caption {idx} has invalid timing ({start_ms:.0f}–{end_ms:.0f}ms).")
                if start_ms < previous_start_ms:
                    errors.append(f"Caption {idx} starts before the previous caption.")
                if previous_end_ms >= 0 and start_ms < previous_end_ms - 100:
                    errors.append(f"Caption {idx} overlaps the previous caption by more than 100ms.")
                if total_dur > 0 and end_ms > total_dur * 1000.0 + 250:
                    errors.append(
                        f"Caption {idx} ends at {end_ms:.0f}ms, more than 250ms after audio duration "
                        f"({total_dur * 1000:.0f}ms)."
                    )
                previous_start_ms = start_ms
                previous_end_ms = end_ms

    if not ctx.manifest_path.exists():
        errors.append(f"Missing manifest.json: {ctx.manifest_path}")
    else:
        manifest = _read_json(ctx.manifest_path)
        scenes = manifest.get("scenes") or []
        metrics["scene_count"] = len(scenes)
        if not scenes:
            errors.append("manifest.json contains no scenes.")
        for idx, scene in enumerate(scenes):
            kind = str(scene.get("asset_kind", ""))
            asset_path = str(scene.get("asset_path", "")).strip()
            if kind == "data_card":
                errors.append(f"Scene {idx} uses banned 'data_card' fallback.")
            if not asset_path:
                errors.append(f"Scene {idx} is missing asset_path.")
            elif require_media_files and not Path(asset_path).exists():
                errors.append(f"Scene {idx} asset_path does not exist: {asset_path}")
            elif kind == "image" and Path(asset_path).suffix.lower() in {".jpg", ".jpeg", ".png"}:
                try:
                    with Image.open(asset_path) as image:
                        if image.size != (1080, 1920):
                            errors.append(
                                f"Scene {idx} image must be 1080x1920, got {image.width}x{image.height}."
                            )
                except Exception as exc:
                    errors.append(f"Scene {idx} image is invalid: {exc}")

    thumb_path = ctx.work_dir / "thumbnail.jpg"
    if not thumb_path.exists():
        errors.append(f"Missing thumbnail.jpg: {thumb_path}")
    else:
        try:
            with Image.open(thumb_path) as im:
                w, h = im.size
            metrics["thumbnail_size"] = [w, h]
            if (w, h) != (1080, 1920):
                errors.append(f"thumbnail.jpg must be 1080x1920, got {w}x{h}.")
        except Exception as exc:
            errors.append(f"Invalid thumbnail.jpg: {exc}")

    if require_render:
        renders = list((ctx.work_dir / "renders").glob("short_remotion_*.mp4"))
        if not renders:
            errors.append("No rendered MP4 found under renders/short_remotion_*.mp4.")
        qa_imgs = [
            p
            for p in ctx.qa_frames_dir.glob("*")
            if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
        ]
        metrics["qa_frame_count"] = len(qa_imgs)
        if len(qa_imgs) < 2:
            errors.append(f"Expected at least 2 QA frames in {ctx.qa_frames_dir}, found {len(qa_imgs)}.")

    report = {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "metrics": metrics,
    }
    if ctx.work_dir.exists():
        ctx.qa_report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report
