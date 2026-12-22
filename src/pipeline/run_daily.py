from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml
from google import genai
from google.genai import types
from pydantic import BaseModel

from src.pipeline.cloudflare_ai import CloudflareQuotaError
from src.pipeline.context import ChannelContext
from src.pipeline.env_loader import load_secret_value
from src.pipeline.generate_script import (
    count_script_words,
    fetch_article_context,
    fetch_tavily_context,
    generate_script_for_topic,
)
from src.pipeline.generate_visuals import generate_scene_images
from src.pipeline.ingest_trends import ingest_channel_trends
from src.pipeline.model_config import read_channel_cfg, resolve_model
from src.pipeline.notify import notify_failure, send_discord_preview, send_telegram_preview
from src.pipeline.publish_youtube import build_youtube_client, post_project_comment_only
from src.pipeline.qa_validator import validate_project_qa
from src.pipeline.run_project import init_project, run_gate1, run_gate2, run_gate4, run_gate5
from src.pipeline.script_quality import review_script_content, script_fingerprint
from src.pipeline.synthesize_tts import load_gemini_api_key

IST = timezone(timedelta(hours=5, minutes=30))
STAGE_CHOICES = ("discover", "script", "tts", "visuals", "render", "qa", "publish", "comment-today", "all")


def _daily_state_path(channel_id: str) -> Path:
    return Path("work") / channel_id / "daily_stage_state.json"


def _save_daily_state(channel_id: str, state: dict[str, Any]) -> Path:
    path = _daily_state_path(channel_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def _load_daily_state(channel_id: str) -> dict[str, Any]:
    path = _daily_state_path(channel_id)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _resolve_stage_project(channel_id: str, explicit_project: str = "") -> ChannelContext:
    proj_id = explicit_project.strip() or str(_load_daily_state(channel_id).get("project_id", "")).strip()
    if not proj_id:
        raise RuntimeError(
            f"No --project specified and no active project in {_daily_state_path(channel_id)}. Run --stage script first."
        )
    return ChannelContext.from_id(channel_id, project=proj_id)


class VisionQAResult(BaseModel):
    passed: bool
    issues: list[str] = []


def resolve_publish_at_ist(
    hour: int = 20,
    minute: int = 0,
    *,
    allow_next_day: bool = False,
    now_utc: datetime | None = None,
) -> str:
    """Compute target IST publish timestamp formatted as UTC 'Z', failing if target window passed."""
    now_utc = now_utc or datetime.now(timezone.utc)
    now_ist = now_utc.astimezone(IST)
    target_ist = now_ist.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if now_ist >= target_ist - timedelta(minutes=10):
        if not allow_next_day:
            raise ValueError(
                f"Target IST slot {target_ist.isoformat()} is already past or <10m away (now={now_ist.isoformat()}). "
                "Pass --allow-next-day to schedule tomorrow."
            )
        target_ist = target_ist + timedelta(days=1)
    return target_ist.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_vision_qa(
    ctx: ChannelContext,
    *,
    client: Any | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """Inspect generated thumbnail + final QA frames with Gemini Vision."""
    model = resolve_model(
        "vision",
        "gemini",
        ch_cfg=read_channel_cfg(getattr(ctx, "channel_cfg_path", None)),
        override=model,
    )
    frame_paths: list[Path] = []
    thumb_qa = ctx.qa_frames_dir / "gate2_thumb.jpg"
    if thumb_qa.exists():
        frame_paths.append(thumb_qa)
    elif (ctx.work_dir / "thumbnail.jpg").exists():
        frame_paths.append(ctx.work_dir / "thumbnail.jpg")

    final_frames = sorted(ctx.qa_frames_dir.glob("final_*.jpg"))
    frame_paths.extend(final_frames[-2:])
    if len(frame_paths) < 2:
        return {"passed": False, "issues": ["Fewer than 2 QA frames available for vision inspection."]}

    if client is None:
        api_key = load_gemini_api_key(ctx.channel_cfg_path)
        if not api_key:
            result = {"passed": True, "skipped": True, "issues": [], "reason": "No GEMINI_API_KEY configured"}
            (ctx.work_dir / "vision_qa.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
            return result
        client = genai.Client(api_key=api_key)

    contents: list[Any] = [
        "Inspect these YouTube Shorts QA frames (first is thumbnail, next are rendered video frames). "
        "Reject ONLY for severe defects: blank/corrupt image, unreadable or heavily overlapping caption words, "
        "text clipped off the screen edge, or giant unwanted watermark/badge clutter. "
        "Return JSON {passed: bool, issues: list[str]}."
    ]
    for fp in frame_paths:
        contents.append(types.Part.from_bytes(data=fp.read_bytes(), mime_type="image/jpeg"))

    try:
        resp = client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=VisionQAResult,
                temperature=0.1,
            ),
        )
    except Exception as exc:
        err_txt = str(exc)
        if any(tok in err_txt for tok in ("402", "429", "RESOURCE_EXHAUSTED")):
            print(f"[WARN] Vision QA skipped due to Gemini quota ({err_txt[:120]}); programmatic QA remains enforced.")
            result = {"passed": True, "skipped": True, "issues": [], "reason": err_txt[:200]}
            (ctx.work_dir / "vision_qa.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
            return result
        raise
    parsed = resp.parsed or VisionQAResult.model_validate_json(resp.text)
    result = {"passed": bool(parsed.passed), "issues": list(parsed.issues), "frames_checked": [p.name for p in frame_paths]}
    (ctx.work_dir / "vision_qa.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def find_today_uploaded_project(channel_id: str, date_prefix: str | None = None) -> Path | None:
    prefix = date_prefix or datetime.now(IST).strftime("%Y%m%d")
    proj_root = Path("channels") / channel_id / "projects"
    if not proj_root.exists():
        return None
    for pdir in sorted(proj_root.glob(f"{prefix}_*")):
        pub_path = pdir / "publish_result.json"
        if not pub_path.exists():
            continue
        try:
            pub = json.loads(pub_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if pub.get("status") == "uploaded" and pub.get("video_id"):
            return pdir
    return None


def find_pending_comment_project(channel_id: str, date_prefix: str | None = None) -> Path | None:
    now_ist = datetime.now(IST)
    today_prefix = date_prefix or now_ist.strftime("%Y%m%d")
    yesterday_prefix = (datetime.strptime(today_prefix, "%Y%m%d") - timedelta(days=1)).strftime("%Y%m%d")
    proj_root = Path("channels") / channel_id / "projects"
    if not proj_root.exists():
        return None
    for prefix in (today_prefix, yesterday_prefix):
        for pdir in sorted(proj_root.glob(f"{prefix}_*")):
            pub_path = pdir / "publish_result.json"
            if not pub_path.exists():
                continue
            try:
                pub = json.loads(pub_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if pub.get("status") == "uploaded" and pub.get("video_id") and not str(pub.get("comment_id", "")).strip():
                publish_at = str(pub.get("publish_at", "")).strip()
                if publish_at:
                    try:
                        pub_ist_date = datetime.fromisoformat(publish_at.replace("Z", "+00:00")).astimezone(IST).strftime("%Y%m%d")
                        if pub_ist_date > today_prefix:
                            continue
                    except Exception:
                        pass
                return pdir
    return None


def post_comment_for_today(channel_id: str, wait_sec: int = 180) -> str | None:
    pdir = find_pending_comment_project(channel_id)
    if pdir is None:
        print(f"[COMMENT-TODAY] No pending comment project for {channel_id} today.")
        return None
    pub = json.loads((pdir / "publish_result.json").read_text(encoding="utf-8"))
    video_id = str(pub["video_id"])
    ctx = ChannelContext.from_id(channel_id, project=pdir.name)
    yt = build_youtube_client(ctx)

    deadline = time.time() + max(0, wait_sec)
    is_public = False
    while True:
        vresp = yt.videos().list(part="status", id=video_id).execute()
        items = vresp.get("items") or []
        privacy = items[0].get("status", {}).get("privacyStatus", "") if items else ""
        if privacy == "public":
            is_public = True
            break
        if time.time() >= deadline:
            raise RuntimeError(f"Video {video_id} is still '{privacy}' (not public); cannot post comment yet.")
        time.sleep(15)

    if is_public:
        cid = post_project_comment_only(ctx, pdir)
        pin_msg = (
            f"{channel_id} comment posted ({cid}).\n"
            f"Tap ⋮ -> Pin in Studio: https://studio.youtube.com/video/{video_id}/comments"
        )
        send_telegram_preview(Path("/nonexistent"), pin_msg)
        send_discord_preview(Path("/nonexistent"), pin_msg)
        return cid
    return None


def _dispatch_preview(ctx: ChannelContext, pub: dict[str, Any]) -> None:
    meta_path = ctx.work_dir / "metadata.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    audio_meta = json.loads(ctx.audio_meta_path.read_text(encoding="utf-8")) if ctx.audio_meta_path.exists() else {}
    video_name = str(meta.get("video_file") or "")
    video_path = (ctx.work_dir / video_name) if video_name else ctx.final_video_path
    size_mb = video_path.stat().st_size / (1024 * 1024) if video_path.exists() else 0.0
    text = (
        f"{ctx.channel_id} Ready ({str(pub.get('privacy', '')).upper()})\n"
        f"Title: {meta.get('youtube_title', '')}\n"
        f"Duration: {float(audio_meta.get('total_duration_sec', 0.0)):.1f}s | Size: {size_mb:.1f} MB\n"
        f"PublishAt: {pub.get('publish_at') or 'immediate'}\n"
        f"Link: {pub.get('url') or 'dry_run'}"
    )
    send_telegram_preview(video_path, text)
    send_discord_preview(video_path, text)


def _build_manual_topic_payload(
    base_ctx: ChannelContext,
    ch_cfg: dict[str, Any],
    topic_override: str,
    *,
    out_path: Path,
) -> dict[str, Any]:
    """Write a single manual-topic candidate JSON when --topic is supplied."""
    voice_cats = list((ch_cfg.get("voices") or {}).keys())
    default_cat = voice_cats[0] if voice_cats else "india"
    headline = topic_override.strip()
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "channel_id": base_ctx.channel_id,
        "scoring_mode": "manual",
        "yt_quota_units_est": 0,
        "raw_item_count": 1,
        "candidate_count": 1,
        "candidates": [
            {
                "cluster_id": "manual-topic",
                "headline": headline,
                "summary": f"Manual topic requested for {base_ctx.channel_id}: {headline}",
                "category": default_cat,
                "sources": ["Manual Input"],
                "url": "",
                "canonical_url": "",
                "url_hash": "",
                "is_google_news": False,
                "base_score": 100.0,
                "yt_max_views": 0,
                "yt_top_velocity": 0.0,
                "yt_total_views": 0,
                "yt_sample_titles": [],
                "final_score": 100.0,
            }
        ],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


def _generate_reviewed_script(
    ctx: ChannelContext,
    topic: dict[str, Any],
    *,
    provider: str,
    language_mode: str = "",
) -> tuple[dict[str, Any], dict[str, Any]]:
    is_mock = provider.strip().lower() == "mock"
    article_context = ""
    evidence_src = "summary"
    if not is_mock:
        article_context = fetch_article_context(
            str(topic.get("canonical_url") or topic.get("url") or "")
        )
        if article_context:
            evidence_src = "article"
        available_source = " ".join(
            part.strip()
            for part in (str(topic.get("headline", "")), str(topic.get("summary", "")), article_context)
            if part.strip()
        )
        if len(available_source) < 600:
            tavily_key = load_secret_value(ctx.channel_cfg_path, "TAVILY_API_KEY")
            if tavily_key:
                tavily_context = fetch_tavily_context(
                    str(topic.get("headline", "")), api_key=tavily_key
                )
                if tavily_context:
                    article_context = tavily_context
                    evidence_src = "tavily"
                available_source = " ".join(
                    part.strip()
                    for part in (str(topic.get("headline", "")), str(topic.get("summary", "")), article_context)
                    if part.strip()
                )
        preview = article_context[:120].replace("\n", " ")
        print(
            f"[SCRIPT] Candidate: {topic.get('headline', '')} | url={topic.get('canonical_url') or topic.get('url', '')}"
        )
        print(
            f"[SCRIPT] Evidence source={evidence_src} len={len(available_source)} preview={preview!r}"
        )
        if len(available_source) < 160:
            raise RuntimeError("Source-grounded content review failed: source evidence is too short.")

    feedback = ""
    final_review: dict[str, Any] | None = None
    script: dict[str, Any] | None = None
    review_attempts: list[dict[str, Any]] = []
    best_script: dict[str, Any] | None = None
    best_review: dict[str, Any] | None = None
    best_score = -1.0
    for attempt in range(2 if not is_mock else 1):
        gen_kwargs: dict[str, Any] = {
            "provider": provider,
            "article_context": article_context,
            "content_feedback": feedback,
        }
        if language_mode.strip() and not is_mock:
            gen_kwargs["language_mode"] = language_mode.strip()
        script = generate_script_for_topic(ctx, topic, **gen_kwargs)
        script.setdefault("story", {})
        if article_context:
            script["story"]["source_evidence"] = article_context[:6000]
        if is_mock:
            script["story"]["is_mock"] = True
            final_review = {
                "status": "skipped",
                "skipped": True,
                "passed": False,
                "reason": "Mock-generated content is not eligible for factual content review.",
                "reviewed_at": datetime.now(timezone.utc).isoformat(),
            }
            break

        review = review_script_content(
            script,
            topic,
            article_context,
            channel_cfg_path=ctx.channel_cfg_path,
        )
        review["attempt"] = attempt + 1
        review["status"] = "passed" if review.get("passed") else "failed"
        review["script_sha256"] = script_fingerprint(script)
        print(
            f"[SCRIPT:QA] Attempt {review['attempt']}: passed={review['passed']} "
            f"score={review.get('score')} errors={review.get('errors', [])[:3]}"
        )
        review_attempts.append(
            {
                "attempt": review["attempt"],
                "passed": review["passed"],
                "score": review.get("score"),
                "errors": review.get("errors", []),
                "feedback": review.get("feedback", ""),
                "script_sha256": review["script_sha256"],
            }
        )
        final_review = review
        score = float(review.get("score") or 0.0)
        if best_script is None or score >= best_score:
            best_script, best_review, best_score = script, review, score
        if review.get("passed"):
            break
        feedback = "\n".join(
            [str(review.get("feedback", "")), *(str(error) for error in review.get("errors", []))]
        ).strip()

    if script is None or final_review is None:
        raise RuntimeError("Script generation did not produce a content review result.")
    if not is_mock and final_review.get("passed") is not True:
        if best_script is not None and best_review is not None:
            script, final_review = best_script, best_review
        final_review["status"] = "best_effort"
        final_review["accepted_fallback"] = True
        print(
            f"[WARN] Content review did not pass after {len(review_attempts)} attempt(s) "
            f"(best score {best_score:g}); keeping the best draft for manual review. "
            "It is NOT eligible for automatic publishing."
        )
    final_review["script_sha256"] = script_fingerprint(script)
    if not is_mock:
        final_review["reviewed_at"] = datetime.now(timezone.utc).isoformat()
        final_review["attempts"] = review_attempts
    return script, final_review


def _run_project_gate1(
    ctx: ChannelContext,
    *,
    mock_ai: bool = False,
    tts_provider: str = "",
    allow_unreviewed: bool = False,
) -> dict[str, Any]:
    if mock_ai:
        return run_gate1(ctx, provider_override="mock", allow_unreviewed=allow_unreviewed)
    if tts_provider:
        return run_gate1(ctx, provider_override=tts_provider, allow_unreviewed=allow_unreviewed)
    return run_gate1(ctx, allow_unreviewed=allow_unreviewed)


def run_daily_pipeline(
    channel_id: str,
    *,
    privacy: str = "dry_run",
    auto_scheduled: bool = False,
    publish_ist_hm: str = "20:00",
    allow_next_day: bool = False,
    max_topic_attempts: int = 3,
    max_yt_queries: int = 4,
    skip_vision_qa: bool = False,
    force: bool = False,
    llm_provider: str = "auto",
    image_provider: str = "auto",
    mock_ai: bool = False,
    topic_override: str = "",
    language_mode: str = "",
    tts_provider: str = "",
) -> dict[str, Any]:
    if mock_ai and privacy != "dry_run":
        raise ValueError("Refusing non-dry_run upload when --mock-ai is enabled.")
    if privacy in ("scheduled", "public") and not auto_scheduled:
        raise ValueError("Refusing scheduled/public upload without --auto-scheduled.")

    date_prefix = datetime.now(IST).strftime("%Y%m%d")
    if privacy != "dry_run" and not force:
        existing = find_today_uploaded_project(channel_id, date_prefix=date_prefix)
        if existing is not None:
            print(f"[DAILY] Skipping: today's upload already exists at {existing}")
            return {"status": "skipped_existing", "project": existing.name}

    publish_at_utc = ""
    if privacy == "scheduled":
        hh, mm = (int(x) for x in publish_ist_hm.split(":"))
        publish_at_utc = resolve_publish_at_ist(hour=hh, minute=mm, allow_next_day=allow_next_day)

    base_ctx = ChannelContext.from_id(channel_id)
    ch_cfg = yaml.safe_load(base_ctx.channel_cfg_path.read_text(encoding="utf-8")) or {}
    rubric = ch_cfg.get("channel", {}).get("rubric") or {}
    dur_min = float(rubric.get("target_duration_min", 22))
    dur_max = float(rubric.get("target_duration_max", 35))

    cand_out = base_ctx.channel_dir / "state" / "topic_candidates.json"
    if topic_override.strip():
        trends_payload = _build_manual_topic_payload(base_ctx, ch_cfg, topic_override, out_path=cand_out)
    else:
        trends_payload = ingest_channel_trends(
            base_ctx,
            use_youtube=(False if mock_ai else True),
            max_yt_queries=max_yt_queries,
            out_path=cand_out,
            mock_ai=mock_ai,
        )
    candidates = trends_payload.get("candidates") or []
    if not candidates:
        raise RuntimeError("No eligible trending candidates found for today.")

    eff_llm = "mock" if mock_ai else llm_provider
    eff_img = "mock" if mock_ai else image_provider
    last_err: Exception | None = None
    for idx, topic in enumerate(candidates[:max_topic_attempts]):
        try:
            gen_kwargs: dict[str, Any] = {"provider": eff_llm}
            if language_mode.strip() and not mock_ai:
                gen_kwargs["language_mode"] = language_mode.strip()
            script, script_qa = _generate_reviewed_script(base_ctx, topic, **gen_kwargs)
            proj_id = f"{date_prefix}_{script['story']['slug']}"
            proj_ctx = ChannelContext.from_id(channel_id, project=proj_id)
            if proj_ctx.work_dir.exists() and not force:
                proj_id = f"{proj_id}-{idx + 1}"
                proj_ctx = ChannelContext.from_id(channel_id, project=proj_id)

            script["story"]["cluster_id"] = proj_id
            if mock_ai:
                script["story"]["is_mock"] = True
            script_qa["script_sha256"] = script_fingerprint(script)
            init_project(proj_ctx)
            proj_ctx.script_path.write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
            proj_ctx.script_qa_path.write_text(json.dumps(script_qa, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"[DAILY] Candidate #{idx + 1}: {proj_id} ({count_script_words(script['scenes'])} words)")

            audio_meta = _run_project_gate1(
                proj_ctx,
                mock_ai=mock_ai,
                tts_provider=tts_provider,
                allow_unreviewed=(privacy == "dry_run"),
            )
            dur = float(audio_meta.get("total_duration_sec", 0.0))
            if dur < dur_min - 1.0 or dur > dur_max + 1.5:
                raise RuntimeError(
                    f"Synthesized audio {dur:.2f}s outside envelope ({dur_min - 1.0:.1f}s..{dur_max + 1.5:.1f}s)"
                )

            generate_scene_images(proj_ctx, provider=eff_img)
            run_gate2(proj_ctx)
            run_gate4(proj_ctx)

            qa_report = validate_project_qa(proj_ctx, require_media_files=True, require_render=True)
            if not qa_report["passed"]:
                raise RuntimeError(f"Programmatic QA failed: {qa_report['errors']}")

            if not skip_vision_qa and not mock_ai:
                vqa = run_vision_qa(proj_ctx)
                if not vqa["passed"]:
                    raise RuntimeError(f"Vision QA failed: {vqa['issues']}")

            pub_res = run_gate5(
                proj_ctx,
                privacy=privacy,
                publish_at=publish_at_utc,
            )
            _dispatch_preview(proj_ctx, pub_res)
            return {
                "status": pub_res.get("status", privacy),
                "project": proj_id,
                "publish_result": pub_res,
            }
        except CloudflareQuotaError:
            raise
        except Exception as exc:
            last_err = exc
            print(f"[WARN] Candidate #{idx + 1} failed ({exc}); trying next candidate if available.")

    notify_failure(base_ctx, f"All {max_topic_attempts} daily candidates failed: {last_err}")
    raise RuntimeError(f"Daily pipeline failed: {last_err}")


def run_daily_stage(
    channel_id: str,
    *,
    stage: str,
    project: str = "",
    candidate_index: int = 0,
    privacy: str = "dry_run",
    auto_scheduled: bool = False,
    publish_ist_hm: str = "20:00",
    allow_next_day: bool = False,
    max_topic_attempts: int = 3,
    max_yt_queries: int = 4,
    skip_vision_qa: bool = False,
    force: bool = False,
    llm_provider: str = "auto",
    image_provider: str = "auto",
    mock_ai: bool = False,
    topic_override: str = "",
    language_mode: str = "",
    tts_provider: str = "",
) -> dict[str, Any]:
    """Execute one modular daily stage or the full end-to-end pipeline."""
    if mock_ai and privacy != "dry_run":
        raise ValueError("Refusing non-dry_run execution when --mock-ai is enabled.")
    if stage == "all":
        return run_daily_pipeline(
            channel_id,
            privacy=privacy,
            auto_scheduled=auto_scheduled,
            publish_ist_hm=publish_ist_hm,
            allow_next_day=allow_next_day,
            max_topic_attempts=max_topic_attempts,
            max_yt_queries=max_yt_queries,
            skip_vision_qa=skip_vision_qa,
            force=force,
            llm_provider=llm_provider,
            image_provider=image_provider,
            mock_ai=mock_ai,
            topic_override=topic_override,
            language_mode=language_mode,
            tts_provider=tts_provider,
        )
    if stage == "comment-today":
        cid = post_comment_for_today(channel_id)
        return {"stage": stage, "comment_id": cid or ""}

    date_prefix = datetime.now(IST).strftime("%Y%m%d")
    base_ctx = ChannelContext.from_id(channel_id)
    state = _load_daily_state(channel_id)
    if stage != "discover" and state.get("skipped_existing") and not force and not project:
        print(f"[DAILY:{stage.upper()}] Skipping: already uploaded today ({state.get('project_id', '')}).")
        return {"stage": stage, "status": "skipped_existing", "project": state.get("project_id", "")}

    if stage == "discover":
        if privacy != "dry_run" and not force:
            existing = find_today_uploaded_project(channel_id, date_prefix=date_prefix)
            if existing is not None:
                _save_daily_state(channel_id, {"project_id": existing.name, "skipped_existing": True})
                print(f"[DAILY:DISCOVER] Skipping: today's upload already exists at {existing}")
                return {"stage": stage, "status": "skipped_existing", "project": existing.name}

        cand_out = base_ctx.channel_dir / "state" / "topic_candidates.json"
        if topic_override.strip():
            ch_cfg = yaml.safe_load(base_ctx.channel_cfg_path.read_text(encoding="utf-8")) or {}
            payload = _build_manual_topic_payload(base_ctx, ch_cfg, topic_override, out_path=cand_out)
        else:
            payload = ingest_channel_trends(
                base_ctx,
                use_youtube=(False if mock_ai else True),
                max_yt_queries=max_yt_queries,
                out_path=cand_out,
                mock_ai=mock_ai,
            )
        candidates = payload.get("candidates") or []
        evergreen_path = base_ctx.channel_dir / "evergreen_topics.yaml"
        if evergreen_path.exists() and not topic_override.strip():
            try:
                eg_data = yaml.safe_load(evergreen_path.read_text(encoding="utf-8")) or {}
                used_headlines: set[str] = set()
                if base_ctx.history_path.exists():
                    for item in json.loads(base_ctx.history_path.read_text(encoding="utf-8")) or []:
                        if isinstance(item, dict) and item.get("headline"):
                            used_headlines.add(str(item["headline"]).strip().casefold())
                for eg in eg_data.get("topics") or []:
                    hl = str((eg or {}).get("headline") or "").strip()
                    sm = str((eg or {}).get("summary") or "").strip()
                    if not hl or not sm or hl.casefold() in used_headlines:
                        continue
                    candidates.append(
                        {
                            "cluster_id": f"evergreen-{len(candidates)}",
                            "headline": hl,
                            "summary": sm,
                            "category": str(eg.get("category") or "ai"),
                            "sources": ["Evergreen AI Guide"],
                            "url": "",
                            "canonical_url": "",
                            "url_hash": "",
                            "is_google_news": False,
                            "base_score": 10.0,
                            "final_score": 10.0,
                            "evergreen": True,
                        }
                    )
                payload["candidates"] = candidates
                payload["candidate_count"] = len(candidates)
                cand_out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
            except Exception as exc:
                print(f"[WARN] Could not append evergreen topics: {exc}")
        if not candidates:
            raise RuntimeError("No eligible trending candidates found for today.")
        _save_daily_state(
            channel_id,
            {"project_id": "", "skipped_existing": False, "candidate_count": len(candidates), "mock_ai": mock_ai},
        )
        return {"stage": stage, "status": "ok", "candidate_count": len(candidates), "top_headline": candidates[0]["headline"]}

    if stage == "script":
        cand_path = base_ctx.channel_dir / "state" / "topic_candidates.json"
        if not cand_path.exists():
            raise FileNotFoundError(f"Missing {cand_path}. Run --stage discover first.")
        candidates = (json.loads(cand_path.read_text(encoding="utf-8"))).get("candidates") or []
        if not candidates:
            raise RuntimeError("topic_candidates.json contains 0 candidates.")

        eff_llm = "mock" if mock_ai else llm_provider
        last_err: Exception | None = None
        for offset in range(max_topic_attempts):
            idx = candidate_index + offset
            if idx >= len(candidates):
                break
            topic = candidates[idx]
            try:
                gen_kwargs: dict[str, Any] = {"provider": eff_llm}
                if language_mode.strip() and not mock_ai:
                    gen_kwargs["language_mode"] = language_mode.strip()
                script, script_qa = _generate_reviewed_script(base_ctx, topic, **gen_kwargs)
                if not mock_ai and privacy != "dry_run" and script_qa.get("passed") is not True:
                    raise RuntimeError(
                        f"Source-grounded script content QA did not pass "
                        f"(score={script_qa.get('score')}): {script_qa.get('errors', [])[:2]}"
                    )
                proj_id = project.strip() or f"{date_prefix}_{script['story']['slug']}"
                proj_ctx = ChannelContext.from_id(channel_id, project=proj_id)
                if proj_ctx.work_dir.exists() and not force and not project:
                    proj_id = f"{proj_id}-{idx + 1}"
                    proj_ctx = ChannelContext.from_id(channel_id, project=proj_id)
                script["story"]["cluster_id"] = proj_id
                if mock_ai:
                    script["story"]["is_mock"] = True
                script_qa["script_sha256"] = script_fingerprint(script)
                init_project(proj_ctx)
                proj_ctx.script_path.write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
                proj_ctx.script_qa_path.write_text(json.dumps(script_qa, indent=2, ensure_ascii=False), encoding="utf-8")
                _save_daily_state(
                    channel_id,
                    {"project_id": proj_id, "skipped_existing": False, "candidate_index": idx, "mock_ai": mock_ai},
                )
                print(f"[DAILY:SCRIPT] Ready {proj_id} ({count_script_words(script['scenes'])} words)")
                return {"stage": stage, "status": "ok", "project": proj_id, "words": count_script_words(script["scenes"])}
            except CloudflareQuotaError:
                raise
            except Exception as exc:
                last_err = exc
                print(f"[WARN] Script candidate #{idx} failed ({exc}); trying next candidate.")
        raise RuntimeError(f"Script stage failed across candidates: {last_err}")

    proj_ctx = _resolve_stage_project(channel_id, project)
    if stage == "tts":
        ch_cfg = yaml.safe_load(base_ctx.channel_cfg_path.read_text(encoding="utf-8")) or {}
        rubric = ch_cfg.get("channel", {}).get("rubric") or {}
        dur_min = float(rubric.get("target_duration_min", 22))
        dur_max = float(rubric.get("target_duration_max", 35))
        audio_meta = _run_project_gate1(
            proj_ctx,
            mock_ai=mock_ai,
            tts_provider=tts_provider,
            allow_unreviewed=(privacy == "dry_run"),
        )
        dur = float(audio_meta.get("total_duration_sec", 0.0))
        if dur < dur_min - 1.0 or dur > dur_max + 1.5:
            raise RuntimeError(
                f"Synthesized audio {dur:.2f}s outside envelope ({dur_min - 1.0:.1f}s..{dur_max + 1.5:.1f}s)"
            )
        return {"stage": stage, "status": "ok", "project": proj_ctx.project_id, "duration_sec": dur}

    if stage == "visuals":
        eff_img = "mock" if mock_ai else image_provider
        paths = generate_scene_images(proj_ctx, provider=eff_img)
        return {"stage": stage, "status": "ok", "project": proj_ctx.project_id, "image_count": len(paths)}

    if stage == "render":
        run_gate2(proj_ctx)
        mp4, thumb = run_gate4(proj_ctx)
        return {"stage": stage, "status": "ok", "project": proj_ctx.project_id, "mp4": str(mp4), "thumb": str(thumb)}

    if stage == "qa":
        qa_report = validate_project_qa(proj_ctx, require_media_files=True, require_render=True)
        if not qa_report["passed"]:
            raise RuntimeError(f"Programmatic QA failed: {qa_report['errors']}")
        if skip_vision_qa or mock_ai:
            vqa = {"passed": True, "skipped": True, "reason": "mock-ai mode" if mock_ai else "skip-vision-qa"}
            if mock_ai:
                (proj_ctx.work_dir / "vision_qa.json").write_text(json.dumps(vqa, indent=2), encoding="utf-8")
        else:
            vqa = run_vision_qa(proj_ctx)
        if not vqa["passed"]:
            raise RuntimeError(f"Vision QA failed: {vqa['issues']}")
        return {"stage": stage, "status": "ok", "project": proj_ctx.project_id, "qa": qa_report, "vision_qa": vqa}

    if stage == "publish":
        if privacy in ("scheduled", "public") and not auto_scheduled:
            raise ValueError("Refusing scheduled/public upload without --auto-scheduled.")
        is_mock_project = bool(state.get("mock_ai"))
        if proj_ctx.script_path.exists():
            try:
                is_mock_project = is_mock_project or bool(
                    json.loads(proj_ctx.script_path.read_text(encoding="utf-8")).get("story", {}).get("is_mock")
                )
            except Exception:
                pass
        if is_mock_project and privacy != "dry_run":
            raise ValueError("Refusing to upload a --mock-ai generated project to YouTube.")
        publish_at_utc = ""
        if privacy == "scheduled":
            hh, mm = (int(x) for x in publish_ist_hm.split(":"))
            publish_at_utc = resolve_publish_at_ist(hour=hh, minute=mm, allow_next_day=allow_next_day)
        pub_res = run_gate5(proj_ctx, privacy=privacy, publish_at=publish_at_utc)
        _dispatch_preview(proj_ctx, pub_res)
        return {"stage": stage, "status": pub_res.get("status", privacy), "project": proj_ctx.project_id, "publish_result": pub_res}

    raise ValueError(f"Unsupported stage: {stage}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Automated daily Short runner for a channel.")
    parser.add_argument("--channel", default="trendinshortsdaily")
    parser.add_argument("--stage", default="all", choices=list(STAGE_CHOICES), help="Run one modular stage or 'all'.")
    parser.add_argument("--project", default="", help="Optional project folder (<YYYYMMDD>_<slug>) for stage runs.")
    parser.add_argument("--candidate-index", type=int, default=0, help="Starting topic candidate index for --stage script.")
    parser.add_argument("--privacy", default="dry_run", choices=["dry_run", "unlisted", "scheduled", "public"])
    parser.add_argument("--auto-scheduled", action="store_true", help="Required for scheduled/public CI runs.")
    parser.add_argument("--publish-at-ist", default="20:00", help="Target IST HH:MM for scheduled upload.")
    parser.add_argument("--allow-next-day", action="store_true")
    parser.add_argument("--max-topic-attempts", type=int, default=3)
    parser.add_argument("--max-yt-queries", type=int, default=4)
    parser.add_argument("--skip-vision-qa", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--llm-provider", default="auto", choices=["auto", "gemini", "groq", "cloudflare", "mock"])
    parser.add_argument("--image-provider", default="auto", choices=["auto", "gemini", "cloudflare", "mock"])
    parser.add_argument("--mock-ai", action="store_true", help="Zero-API mock mode (dry_run only: 0 external AI/YouTube calls).")
    parser.add_argument("--topic", default="", help="Optional manual topic headline override for discover/all.")
    parser.add_argument(
        "--language-mode",
        default="",
        choices=["", "hinglish", "english"],
        help="Narration language mode override (default: channel.yaml).",
    )
    parser.add_argument(
        "--tts-provider",
        default="",
        choices=["", "sarvam", "edge", "gemini"],
        help="Per-run TTS provider override (default: TTS_PROVIDER env or channel.yaml).",
    )
    parser.add_argument("--comment-today", action="store_true", help="Post pinned_comment on today's scheduled Short once public.")
    args = parser.parse_args()

    stage = "comment-today" if args.comment_today else args.stage
    res = run_daily_stage(
        args.channel,
        stage=stage,
        project=args.project,
        candidate_index=args.candidate_index,
        privacy=args.privacy,
        auto_scheduled=args.auto_scheduled,
        publish_ist_hm=args.publish_at_ist,
        allow_next_day=args.allow_next_day,
        max_topic_attempts=args.max_topic_attempts,
        max_yt_queries=args.max_yt_queries,
        skip_vision_qa=args.skip_vision_qa,
        force=args.force,
        llm_provider=args.llm_provider,
        image_provider=args.image_provider,
        mock_ai=args.mock_ai,
        topic_override=args.topic,
        language_mode=args.language_mode,
        tts_provider=args.tts_provider,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
