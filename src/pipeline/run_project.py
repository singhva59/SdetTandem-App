from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from PIL import Image, ImageOps

from src.pipeline.context import ChannelContext
from src.pipeline.fetch_visuals import build_manifest
from src.pipeline.model_config import resolve_model
from src.pipeline.prepare_remotion import prepare_remotion_bundle
from src.pipeline.publish_youtube import post_project_comment_only, upload_short
from src.pipeline.qa_validator import validate_project_qa
from src.pipeline.review_state import REVIEW_STAGES, record_review_decision
from src.pipeline.script_quality import script_fingerprint
from src.pipeline.synthesize_tts import ffprobe_duration_sec, run_tts

REMOTION_DIR = Path("remotion")


def sanitize_title_filename(title: str, max_len: int = 80) -> str:
    """Turn a YouTube title into a safe, clean MP4 filename stem."""
    ascii_clean = re.sub(r"[^\w\s\-]", "", title, flags=re.ASCII)
    collapsed = re.sub(r"\s+", " ", ascii_clean).strip(" -_")
    return (collapsed or "short_video")[:max_len].strip()


def trim_tags_under_limit(tags: list[str], max_chars: int = 470) -> list[str]:
    """Keep tags in order while staying comfortably below YouTube's 500-char limit."""
    kept: list[str] = []
    used = 0
    for raw in tags:
        t = str(raw).strip()
        if not t or t in kept:
            continue
        extra = len(t) + (1 if kept else 0)
        if used + extra > max_chars:
            continue
        kept.append(t)
        used += extra
    return kept


def _run_remotion(args: list[str]) -> None:
    subprocess.run(["npx", "remotion", *args], cwd=str(REMOTION_DIR), check=True)


def _extract_frame(video_path: Path, timestamp_sec: float, out_jpg: Path) -> None:
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{timestamp_sec:.2f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            str(out_jpg),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _rel_to_remotion(path: Path) -> str:
    return os.path.relpath(path.resolve(), REMOTION_DIR.resolve())


def init_project(ctx: ChannelContext) -> None:
    """Scaffold project folders and starter script.json if absent."""
    if not ctx.project_id:
        raise ValueError("--project <YYYYMMDD>_<slug> is required for run_project.")
    ctx.ensure_project_dirs()
    ch_cfg = yaml.safe_load(ctx.channel_cfg_path.read_text(encoding="utf-8"))
    if not ctx.script_path.exists():
        starter = {
            "hook_kicker": ch_cfg["channel"].get("tagline", "INDIA TECH"),
            "hook_line_1": "",
            "hook_line_2": "",
            "bottom_pill": "",
            "thumbnail_headline": "",
            "youtube_title": "",
            "youtube_description": "",
            "tags": [],
            "pinned_comment": "",
            "archetype": {"id": "signal_vs_noise", "accent_hex": "#12B5CB"},
            "story": {"cluster_id": ctx.project_id, "category": "tech", "headline": "", "sources": []},
            "scenes": [],
            "channel_id": ctx.channel_id,
            "channel_handle": ch_cfg["channel"]["handle"],
        }
        ctx.script_path.write_text(json.dumps(starter, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[INIT] Project ready at {ctx.work_dir}")


def import_media_dir(import_dir: Path, media_dir: Path) -> int:
    """Convert/copy external images (e.g. PNG -> JPG) into project media/ without modifying originals."""
    if not import_dir.exists():
        raise FileNotFoundError(f"--import-dir does not exist: {import_dir}")
    media_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for src in sorted(import_dir.iterdir()):
        if not src.is_file():
            continue
        suf = src.suffix.lower()
        if suf in {".jpg", ".jpeg"}:
            shutil.copy2(src, media_dir / f"{src.stem}.jpg")
            count += 1
        elif suf in {".png", ".webp"}:
            dst = media_dir / f"{src.stem}.jpg"
            with Image.open(src) as img:
                transposed = ImageOps.exif_transpose(img)
                if transposed.mode in ("RGBA", "LA") or (
                    transposed.mode == "P" and "transparency" in transposed.info
                ):
                    rgba = transposed.convert("RGBA")
                    bg = Image.new("RGB", rgba.size, (255, 255, 255))
                    bg.paste(rgba, mask=rgba.split()[3])
                    rgb = bg
                else:
                    rgb = transposed.convert("RGB")
                rgb.save(dst, format="JPEG", quality=92, optimize=True)
            count += 1
        elif suf in {".mp4", ".mov"}:
            shutil.copy2(src, media_dir / src.name)
            count += 1
    print(f"[MEDIA] Imported {count} assets from {import_dir} into {media_dir}.")
    return count


def run_gate1(
    ctx: ChannelContext,
    *,
    provider_override: str | None = None,
    allow_unreviewed: bool = False,
) -> dict[str, Any]:
    """Gate 1: Synthesize project audio and list turn WAVs for listening review."""
    ctx.ensure_project_dirs()
    script = json.loads(ctx.script_path.read_text(encoding="utf-8"))
    if script.get("story", {}).get("is_mock") and provider_override == "mock":
        if ctx.script_qa_path.exists():
            qa = json.loads(ctx.script_qa_path.read_text(encoding="utf-8"))
            if not qa.get("skipped") or qa.get("passed") is not False:
                raise RuntimeError("Mock script QA must be explicitly marked skipped and not passed.")
        else:
            ctx.script_qa_path.write_text(
                json.dumps(
                    {
                        "status": "skipped",
                        "skipped": True,
                        "passed": False,
                        "reason": "Mock-generated content is not eligible for factual content review.",
                        "script_sha256": script_fingerprint(script),
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
        qa = json.loads(ctx.script_qa_path.read_text(encoding="utf-8"))
        if qa.get("script_sha256") != script_fingerprint(script):
            raise RuntimeError("Refusing TTS: mock script changed after its QA skip record.")
    else:
        if not ctx.script_qa_path.exists():
            raise RuntimeError("Refusing TTS: source-grounded script content QA is missing.")
        qa = json.loads(ctx.script_qa_path.read_text(encoding="utf-8"))
        unreviewed_fallback = allow_unreviewed and qa.get("accepted_fallback") is True
        if (qa.get("skipped") or qa.get("passed") is not True) and not unreviewed_fallback:
            raise RuntimeError("Refusing TTS: source-grounded script content QA did not pass.")
        if qa.get("script_sha256") != script_fingerprint(script):
            raise RuntimeError("Refusing TTS: script changed after source-grounded content QA.")
    meta = asyncio.run(
        run_tts(
            script_path=ctx.script_path,
            channel_cfg_path=ctx.channel_cfg_path,
            work_dir=ctx.audio_dir,
            provider_override=provider_override,
        )
    )
    turns = sorted(ctx.audio_dir.glob("turn_[0-9][0-9].wav"))
    print(f"[GATE1] Listen to {len(turns)} turn WAVs in {ctx.audio_dir} before moving to visuals:")
    for t in turns:
        print(f"  - {t}")
    return meta


def run_gate2(ctx: ChannelContext, import_dir: Path | None = None, skip_stills: bool = False) -> None:
    """Gate 2: Stage visuals + Remotion props and render representative scene/thumbnail stills."""
    ctx.ensure_project_dirs()
    if import_dir is not None:
        import_media_dir(import_dir, ctx.media_dir)
    build_manifest(
        script_path=ctx.script_path,
        audio_meta_path=ctx.audio_meta_path,
        media_dir=ctx.media_dir,
        manifest_path=ctx.manifest_path,
    )
    prepare_remotion_bundle(
        manifest_path=ctx.manifest_path,
        public_run_dir=REMOTION_DIR / "public" / "run",
        props_out=ctx.remotion_props_path,
    )
    if skip_stills:
        return

    props_rel = _rel_to_remotion(ctx.remotion_props_path)
    thumb_out = ctx.qa_frames_dir / "gate2_thumb.jpg"
    _run_remotion(
        [
            "still",
            "src/index.ts",
            "ShortsThumb",
            _rel_to_remotion(thumb_out),
            "--image-format=jpeg",
            "--jpeg-quality=92",
            f"--props={props_rel}",
        ]
    )
    audio_meta = json.loads(ctx.audio_meta_path.read_text(encoding="utf-8"))
    timings = audio_meta.get("scene_timings", [])
    pick_indices = sorted({0, len(timings) // 2, max(0, len(timings) - 1)}) if timings else []
    for idx in pick_indices:
        t = timings[idx]
        frame = max(0, round((t["start_sec"] + t["duration_sec"] * 0.5) * 30))
        still_out = ctx.qa_frames_dir / f"gate2_scene{idx + 1:02d}_f{frame}.png"
        _run_remotion(
            [
                "still",
                "src/index.ts",
                "NewsShort",
                _rel_to_remotion(still_out),
                f"--frame={frame}",
                f"--props={props_rel}",
            ]
        )
    print(f"[GATE2] Rendered QA stills in {ctx.qa_frames_dir}")


def run_gate4(ctx: ChannelContext) -> tuple[Path, Path]:
    """Gate 4: Render unique timestamped MP4 + thumbnail.jpg and extract verification frames."""
    ctx.ensure_project_dirs()
    props_rel = _rel_to_remotion(ctx.remotion_props_path)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_mp4 = ctx.work_dir / "renders" / f"short_remotion_{ts}.mp4"
    out_thumb = ctx.work_dir / "renders" / f"thumb_remotion_{ts}.jpg"

    _run_remotion(["render", "src/index.ts", "NewsShort", _rel_to_remotion(out_mp4), f"--props={props_rel}"])
    _run_remotion(
        [
            "still",
            "src/index.ts",
            "ShortsThumb",
            _rel_to_remotion(out_thumb),
            "--image-format=jpeg",
            "--jpeg-quality=92",
            f"--props={props_rel}",
        ]
    )
    root_thumb = ctx.work_dir / "thumbnail.jpg"
    shutil.copy2(out_thumb, root_thumb)

    dur = ffprobe_duration_sec(out_mp4)
    _extract_frame(out_mp4, min(2.5, max(0.2, dur * 0.1)), ctx.qa_frames_dir / f"final_{ts}_2_5s.jpg")
    _extract_frame(out_mp4, max(0.5, dur * 0.5), ctx.qa_frames_dir / f"final_{ts}_mid.jpg")
    print(f"[GATE4] Rendered {out_mp4} ({dur:.2f}s) + {root_thumb} and extracted QA frames in {ctx.qa_frames_dir}.")
    return out_mp4, root_thumb


def _latest_project_mp4(ctx: ChannelContext) -> Path:
    renders = sorted((ctx.work_dir / "renders").glob("short_remotion_*.mp4"), key=lambda p: p.name)
    if renders:
        return renders[-1]
    if ctx.final_video_path.exists():
        return ctx.final_video_path
    raise FileNotFoundError(f"No rendered MP4 found in {ctx.work_dir / 'renders'}")


def build_project_metadata(ctx: ChannelContext, privacy: str, video_src: Path) -> dict[str, Any]:
    """Build YouTube metadata dict from script.json + channel.yaml without overwriting custom edits."""
    script = json.loads(ctx.script_path.read_text(encoding="utf-8"))
    ch_cfg = yaml.safe_load(ctx.channel_cfg_path.read_text(encoding="utf-8"))
    audio_meta = json.loads(ctx.audio_meta_path.read_text(encoding="utf-8")) if ctx.audio_meta_path.exists() else {}

    title = str(script.get("youtube_title") or script["story"]["headline"]).strip()[:95]
    titled_name = f"{sanitize_title_filename(title)}.mp4"
    titled_path = ctx.work_dir / titled_name
    if video_src.resolve() != titled_path.resolve():
        shutil.copy2(video_src, titled_path)

    sources = script.get("story", {}).get("sources") or []
    return {
        "channel_id": ctx.channel_id,
        "video_file": titled_name,
        "thumbnail_file": "thumbnail.jpg",
        "youtube_title": title,
        "youtube_description": str(script.get("youtube_description", "")).strip(),
        "tags": trim_tags_under_limit(list(script.get("tags", []))),
        "category_id": str(script.get("category_id") or ch_cfg["channel"].get("category_id", "27")),
        "default_language": str(script.get("default_language") or ch_cfg["channel"].get("default_language", "hi")),
        "contains_synthetic_media": True,
        "privacy_status": privacy,
        "source_label": " / ".join(sources),
        "format": f"2-character-qa-{script.get('archetype', {}).get('id', 'news')}",
        "voices": [
            f"sarvam:{audio_meta.get('engine_used') or resolve_model('tts', 'sarvam', ch_cfg=ch_cfg)}:{audio_meta.get('voice', '')}"
        ],
        "pinned_comment": str(script.get("pinned_comment", "")).strip(),
        "story": script["story"],
    }


def prepare_gate5(
    ctx: ChannelContext,
    privacy: str = "unlisted",
    keep_metadata: bool = False,
    publish_at: str = "",
) -> dict[str, Any]:
    """Prepare titled MP4 + metadata.json/metadata.txt without contacting YouTube."""
    meta_path = ctx.work_dir / "metadata.json"
    if keep_metadata and meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if privacy:
            meta["privacy_status"] = privacy
        if publish_at.strip():
            meta["publish_at"] = publish_at.strip()
        meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        video_src = _latest_project_mp4(ctx)
        meta = build_project_metadata(ctx, privacy=privacy, video_src=video_src)
        if publish_at.strip():
            meta["publish_at"] = publish_at.strip()
        meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    txt_lines = [
        "TITLE:",
        meta["youtube_title"],
        "",
        "DESCRIPTION:",
        meta["youtube_description"],
        "",
        "TAGS:",
        ", ".join(meta["tags"]),
        "",
        "PINNED COMMENT:",
        meta.get("pinned_comment", ""),
        "",
        f"PRIVACY: {meta['privacy_status']}",
        f"CONTAINS_SYNTHETIC_MEDIA: {str(meta['contains_synthetic_media']).lower()}",
        f"CATEGORY_ID: {meta['category_id']}",
        f"LANGUAGE: {meta['default_language']}",
    ]
    (ctx.work_dir / "metadata.txt").write_text("\n".join(txt_lines) + "\n", encoding="utf-8")
    return meta


def run_gate5(
    ctx: ChannelContext,
    privacy: str = "unlisted",
    keep_metadata: bool = False,
    publish_at: str = "",
) -> dict[str, Any]:
    """Gate 5: Prepare packaging, then publish (hard-enforces script QA, programmatic QA, and non-mock guards)."""
    if privacy != "dry_run":
        script = json.loads(ctx.script_path.read_text(encoding="utf-8"))
        if script.get("story", {}).get("is_mock"):
            raise RuntimeError("Refusing live upload of a --mock-ai generated project.")
        if not ctx.script_qa_path.exists():
            raise RuntimeError("Refusing live upload: missing source-grounded script_qa.json.")
        sqa = json.loads(ctx.script_qa_path.read_text(encoding="utf-8"))
        if sqa.get("skipped") or (sqa.get("passed") is not True and sqa.get("accepted_fallback") is not True):
            raise RuntimeError(
                f"Refusing live upload because source-grounded script content QA did not pass: "
                f"{sqa.get('errors', [])[:3]}"
            )
        if sqa.get("script_sha256") != script_fingerprint(script):
            raise RuntimeError("Refusing live upload: script changed after source-grounded content QA.")
        report = validate_project_qa(ctx, require_media_files=True, require_render=True)
        if not report["passed"]:
            raise RuntimeError(f"Refusing live upload because project QA failed: {report['errors']}")
    meta = prepare_gate5(ctx, privacy=privacy, keep_metadata=keep_metadata, publish_at=publish_at)
    os.environ["PUBLISH_MODE"] = privacy
    if publish_at.strip():
        os.environ["PUBLISH_AT"] = publish_at.strip()
    else:
        os.environ.pop("PUBLISH_AT", None)
    return upload_short(ctx, project_dir=ctx.work_dir)


def main() -> None:
    parser = argparse.ArgumentParser(description="Unified gate-driven runner for project-isolated Shorts.")
    parser.add_argument("--channel", required=True, help="Channel ID under channels/<id>/")
    parser.add_argument("--project", required=True, help="Project folder under channels/<id>/projects/<project>/")
    parser.add_argument(
        "--gate",
        required=True,
        choices=["init", "gate1", "gate2", "gate3", "gate4", "prepare", "review", "gate5", "qa", "comment", "all"],
        help="Pipeline stage to run.",
    )
    parser.add_argument("--import-dir", default=None, help="Optional folder of PNG/JPG/MP4 assets to import into media/.")
    parser.add_argument("--skip-stills", action="store_true", help="Skip Remotion QA stills during gate2.")
    parser.add_argument("--privacy", default="unlisted", choices=["unlisted", "public", "private", "scheduled", "dry_run"])
    parser.add_argument("--publish-at", default="", help="Optional ISO-8601 publishAt timestamp when --privacy scheduled.")
    parser.add_argument("--keep-metadata", action="store_true", help="Reuse existing metadata.json during gate5.")
    parser.add_argument("--review-stage", choices=list(REVIEW_STAGES))
    parser.add_argument("--decision", choices=["approve", "reject"])
    parser.add_argument("--reviewer", default="", help="Human reviewer identifier; workflow runs use the dispatching actor.")
    parser.add_argument("--target-account", default="", help="Exact channel handle approved for packaging.")
    parser.add_argument("--auto-scheduled", action="store_true", help="Enforce programmatic QA pass before scheduled CI upload.")
    parser.add_argument("--allow-upload", action="store_true", help="--gate all: proceed to live gate5 upload instead of pausing before it.")
    parser.add_argument("--mock-ai", action="store_true", help="Zero-API mock TTS mode (dry_run only).")
    args = parser.parse_args()

    if args.mock_ai and args.privacy != "dry_run" and args.gate in ("gate5", "all"):
        raise SystemExit("[SAFETY] --mock-ai may only be used with --privacy dry_run.")

    ctx = ChannelContext.from_id(args.channel, project=args.project)
    imp = Path(args.import_dir) if args.import_dir else None
    tts_override = "mock" if args.mock_ai else None

    if args.gate == "init":
        init_project(ctx)
    elif args.gate == "gate1":
        run_gate1(ctx, provider_override="mock") if args.mock_ai else run_gate1(ctx)
    elif args.gate == "gate2":
        run_gate2(ctx, import_dir=imp, skip_stills=args.skip_stills)
    elif args.gate == "gate3":
        report = validate_project_qa(ctx)
        print(f"[GATE3] Review captions at {ctx.captions_path}")
        print(json.dumps(report, indent=2, ensure_ascii=False))
        if not report["passed"]:
            raise SystemExit(1)
    elif args.gate == "gate4":
        run_gate4(ctx)
    elif args.gate == "prepare":
        meta = prepare_gate5(ctx, privacy=args.privacy, keep_metadata=args.keep_metadata, publish_at=args.publish_at)
        print(f"[PREPARE] Metadata ready for human review: {ctx.work_dir / 'metadata.json'}")
        print(f"[PREPARE] Target channel: {meta['channel_id']}; visibility: {meta['privacy_status']}")
    elif args.gate == "review":
        if not args.review_stage or not args.decision or not args.reviewer:
            raise SystemExit("[REVIEW] --review-stage, --decision, and --reviewer are required.")
        if args.review_stage == "packaging":
            ch_cfg = yaml.safe_load(ctx.channel_cfg_path.read_text(encoding="utf-8")) or {}
            expected_account = str(ch_cfg.get("channel", {}).get("handle", "")).strip()
            if not args.target_account or args.target_account != expected_account:
                raise SystemExit(f"[REVIEW] --target-account must exactly match configured handle {expected_account!r}.")
        approval = record_review_decision(
            ctx,
            stage=args.review_stage,
            decision=args.decision,
            reviewer=args.reviewer,
            target_account=args.target_account,
            privacy=args.privacy if args.review_stage == "packaging" else "",
        )
        print(f"[REVIEW] {args.review_stage}: {approval['decision']} by {approval['reviewer']}")
    elif args.gate == "qa":
        report = validate_project_qa(ctx)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        if not report["passed"]:
            raise SystemExit(1)
    elif args.gate == "gate5":
        if args.auto_scheduled:
            report = validate_project_qa(ctx, require_render=True)
            if not report["passed"]:
                raise SystemExit(f"[QA] Refusing auto-scheduled upload: {report['errors']}")
        run_gate5(ctx, privacy=args.privacy, keep_metadata=args.keep_metadata, publish_at=args.publish_at)
    elif args.gate == "comment":
        post_project_comment_only(ctx, ctx.work_dir)
    elif args.gate == "all":
        run_gate1(ctx, provider_override="mock") if args.mock_ai else run_gate1(ctx)
        run_gate2(ctx, import_dir=imp, skip_stills=args.skip_stills)
        run_gate4(ctx)
        report = validate_project_qa(ctx, require_render=True)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        if not report["passed"]:
            raise SystemExit(1)
        if not args.allow_upload and args.privacy != "dry_run":
            print("[GATE] Pausing before gate5 upload. Re-run with --gate gate5 or pass --allow-upload.")
            return
        run_gate5(ctx, privacy=args.privacy, keep_metadata=args.keep_metadata, publish_at=args.publish_at)


if __name__ == "__main__":
    main()
