from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from src.pipeline.context import ChannelContext

RETRIABLE_STATUS_CODES = {500, 502, 503, 504}
SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]


def load_oauth_values(ctx: ChannelContext) -> tuple[str, str, str, list[str]]:
    client_id = os.getenv("YT_CLIENT_ID", "").strip()
    client_secret = os.getenv("YT_CLIENT_SECRET", "").strip()
    refresh_token = os.getenv("YT_REFRESH_TOKEN", "").strip()

    token_data: dict[str, Any] = {}
    if ctx.youtube_creds_path.exists():
        token_data = json.loads(ctx.youtube_creds_path.read_text(encoding="utf-8"))
        refresh_token = refresh_token or str(token_data.get("refresh_token", "")).strip()

    raw_scope = str(token_data.get("scope", "")).strip()
    token_scopes = raw_scope.split() if raw_scope else list(SCOPES)

    client_sub: dict[str, Any] = token_data.get("web") or token_data.get("installed") or {}
    if (not client_sub.get("client_id") or not client_sub.get("client_secret")) and ctx.youtube_client_creds_path.exists():
        shared = json.loads(ctx.youtube_client_creds_path.read_text(encoding="utf-8"))
        client_sub = shared.get("web") or shared.get("installed") or shared

    client_id = client_id or str(client_sub.get("client_id", token_data.get("client_id", ""))).strip()
    client_secret = client_secret or str(client_sub.get("client_secret", token_data.get("client_secret", ""))).strip()

    if client_id and client_secret and refresh_token:
        return client_id, client_secret, refresh_token, token_scopes
    raise EnvironmentError(
        f"Missing YouTube OAuth credentials in env, {ctx.youtube_client_creds_path}, or {ctx.youtube_creds_path}."
    )


def load_oauth_credentials(ctx: ChannelContext, scopes: list[str] | None = None) -> Credentials:
    """Build and refresh OAuth2 Credentials preserving the channel token's granted scopes."""
    client_id, client_secret, refresh_token, token_scopes = load_oauth_values(ctx)
    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=scopes or token_scopes,
    )
    creds.refresh(Request())
    return creds


def build_youtube_client(ctx: ChannelContext):
    creds = load_oauth_credentials(ctx)
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def truncate_utf8(text: str, max_bytes: int = 4900) -> str:
    cleaned = re.sub(r"[<>]", "", text)
    encoded = cleaned.encode("utf-8")
    if len(encoded) <= max_bytes:
        return cleaned
    return encoded[:max_bytes].decode("utf-8", errors="ignore").rstrip()


def compute_scheduled_publish_iso(delay_minutes: int = 90, publish_at: str = "") -> str:
    """Resolve an explicit ISO-8601 publishAt timestamp to UTC 'Z', or schedule delay_minutes ahead."""
    raw = publish_at.strip()
    if raw:
        normalized = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
        target = datetime.fromisoformat(normalized)
        if target.tzinfo is None:
            target = target.replace(tzinfo=timezone.utc)
        target_utc = target.astimezone(timezone.utc)
    else:
        target_utc = datetime.now(timezone.utc) + timedelta(minutes=delay_minutes)
    return target_utc.replace(second=0, microsecond=0).isoformat().replace("+00:00", "Z")


def post_top_level_comment(youtube, video_id: str, comment_text: str) -> str:
    """Post a top-level engagement comment on a video (YouTube Data API v3 cannot pin)."""
    resp = (
        youtube.commentThreads()
        .insert(
            part="snippet",
            body={
                "snippet": {
                    "videoId": video_id,
                    "topLevelComment": {
                        "snippet": {"textOriginal": comment_text.strip()},
                    },
                }
            },
        )
        .execute()
    )
    comment_id = str(resp.get("id", ""))
    print(f"[YOUTUBE] Posted top-level comment {comment_id} on {video_id} (pin manually in YouTube Studio).")
    return comment_id


def upload_short(ctx: ChannelContext, project_dir: Path | None = None) -> dict[str, Any]:
    ch_cfg = yaml.safe_load(ctx.channel_cfg_path.read_text(encoding="utf-8"))
    if project_dir is not None:
        meta = json.loads((project_dir / "metadata.json").read_text(encoding="utf-8"))
        video_path = project_dir / meta["video_file"]
        thumb_path = project_dir / meta.get("thumbnail_file", "thumbnail.jpg")
        story = meta["story"]
        youtube_title = meta["youtube_title"]
        youtube_description = meta["youtube_description"]
        tags = meta["tags"]
        default_lang = meta.get("default_language", ch_cfg["channel"].get("default_language", "en-IN"))
        category_id = str(meta.get("category_id", ch_cfg["channel"].get("category_id", "25")))
        attributions = meta.get("attributions", [])
        source_label = meta.get("source_label", "NPCI / PIB India")
        default_synthetic = "true" if meta.get("contains_synthetic_media") else "false"
        default_privacy = meta.get("privacy_status", "unlisted")
        default_publish_at = str(meta.get("publish_at", "")).strip()
        pinned_comment = str(meta.get("pinned_comment", "")).strip()
        result_path = project_dir / "publish_result.json"
    else:
        manifest = json.loads(ctx.manifest_path.read_text(encoding="utf-8"))
        script = json.loads(ctx.script_path.read_text(encoding="utf-8"))
        story = script["story"]
        video_path = ctx.final_video_path
        thumb_path = ctx.thumbnail_path
        youtube_title = manifest["youtube_title"]
        youtube_description = manifest["youtube_description"]
        tags = manifest["tags"]
        default_lang = ch_cfg["channel"].get("default_language", "en-IN")
        category_id = str(ch_cfg["channel"].get("category_id", "25"))
        attributions = manifest.get("attributions", [])
        source_label = manifest["source_label"]
        default_synthetic = "false"
        default_privacy = "unlisted"
        default_publish_at = ""
        pinned_comment = str(script.get("pinned_comment", "")).strip()
        result_path = ctx.publish_result_path

    publish_mode = os.getenv("PUBLISH_MODE", default_privacy).strip().lower()
    contains_synthetic = os.getenv("CONTAINS_SYNTHETIC_MEDIA", default_synthetic).lower() == "true"

    if publish_mode == "dry_run":
        result = {
            "status": "dry_run",
            "channel_id": ctx.channel_id,
            "video_path": str(video_path),
            "thumb_path": str(thumb_path),
            "youtube_title": youtube_title,
            "video_id": "",
            "url": "",
            "privacy": "dry_run",
        }
        result_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[YOUTUBE] Dry-run enabled; skipping upload for {video_path.name}.")
        return result

    if project_dir is None:
        raise RuntimeError("Live YouTube uploads require a project directory.")
    if project_dir.resolve() != ctx.work_dir.resolve():
        raise RuntimeError("Live YouTube upload project directory does not match the channel context.")

    credits_block = ""
    if attributions:
        credits_block = "\n\nVisual Credits:\n" + "\n".join(f"- {c}" for c in attributions)

    canonical_url = story.get("canonical_url", "")
    ref_line = f"\nReference: {canonical_url}" if canonical_url else ""
    sources_line = (
        f"\n\nReporting Sources: {source_label}"
        if "Reporting Sources:" not in youtube_description
        else ""
    )
    shorts_tag = "\n#Shorts" if "#shorts" not in youtube_description.lower() else ""
    description = truncate_utf8(
        f"{youtube_description}{shorts_tag}{sources_line}{ref_line}{credits_block}",
        max_bytes=4900,
    )

    status_block: dict[str, Any] = {
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": contains_synthetic,
    }
    if publish_mode == "scheduled":
        status_block["privacyStatus"] = "private"
        publish_at_raw = os.getenv("PUBLISH_AT", default_publish_at).strip()
        status_block["publishAt"] = compute_scheduled_publish_iso(90, publish_at=publish_at_raw)
    elif publish_mode in ("public", "unlisted", "private"):
        status_block["privacyStatus"] = publish_mode
    else:
        status_block["privacyStatus"] = "unlisted"

    body = {
        "snippet": {
            "title": re.sub(r"[<>]", "", youtube_title)[:95],
            "description": description,
            "tags": tags,
            "categoryId": category_id,
            "defaultLanguage": default_lang,
            "defaultAudioLanguage": default_lang,
        },
        "status": status_block,
        # Mandatory explicit false since Nov 16, 2026 YouTube Data API revision
        "paidProductPlacementDetails": {
            "hasPaidProductPlacement": False,
        },
    }

    youtube = build_youtube_client(ctx)
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=5 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(
        part="snippet,status,paidProductPlacementDetails",
        body=body,
        media_body=media,
    )
    response = None
    retry = 0
    while response is None:
        try:
            _, response = request.next_chunk()
        except HttpError as err:
            code = err.resp.status
            if code in RETRIABLE_STATUS_CODES and retry < 6:
                retry += 1
                time.sleep(random.random() * (2**retry))
                continue
            raise

    video_id = response["id"]
    video_url = f"https://youtube.com/shorts/{video_id}"
    print(f"[YOUTUBE] Uploaded {video_url} (mode={publish_mode})")

    thumb_applied = False
    if thumb_path.exists():
        for _ in range(12):
            time.sleep(10)
            check = youtube.videos().list(part="processingDetails", id=video_id).execute()
            items = check.get("items") or []
            p_status = items[0].get("processingDetails", {}).get("processingStatus") if items else ""
            if p_status == "succeeded":
                try:
                    youtube.thumbnails().set(
                        videoId=video_id,
                        media_body=MediaFileUpload(str(thumb_path), mimetype="image/jpeg"),
                    ).execute()
                    thumb_applied = True
                    print(f"[YOUTUBE] Custom Shorts thumbnail applied to {video_id}.")
                except HttpError as exc:
                    print(f"[WARN] thumbnails.set skipped: {exc}")
                break

    comment_id = ""
    if pinned_comment:
        try:
            comment_id = post_top_level_comment(youtube, video_id, pinned_comment)
        except HttpError as exc:
            print(f"[WARN] commentThreads.insert skipped: {exc}")

    ctx.history_path.parent.mkdir(parents=True, exist_ok=True)
    history = json.loads(ctx.history_path.read_text(encoding="utf-8")) if ctx.history_path.exists() else []
    history.append(
        {
            "published_at": datetime.now(timezone.utc).isoformat(),
            "cluster_id": story.get("cluster_id", "sample"),
            "url_hash": hashlib.sha256(canonical_url.encode("utf-8")).hexdigest()[:16] if canonical_url else "",
            "headline": story["headline"],
            "keywords": story.get("keywords", []),
            "category": story["category"],
            "video_id": video_id,
            "publish_mode": publish_mode,
        }
    )
    ctx.history_path.write_text(json.dumps(history[-200:], indent=2), encoding="utf-8")

    result = {
        "status": "uploaded",
        "channel_id": ctx.channel_id,
        "video_id": video_id,
        "url": video_url,
        "privacy": status_block["privacyStatus"],
        "publish_at": status_block.get("publishAt", ""),
        "thumb_applied": thumb_applied,
        "comment_id": comment_id,
        "pin_manual_required": bool(comment_id),
    }
    result_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def post_project_comment_only(ctx: ChannelContext, project_dir: Path) -> str:
    """Post metadata.json's pinned_comment onto an already-uploaded video in publish_result.json."""
    meta = json.loads((project_dir / "metadata.json").read_text(encoding="utf-8"))
    result_path = project_dir / "publish_result.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    video_id = str(result.get("video_id", "")).strip()
    comment_text = str(meta.get("pinned_comment", "")).strip()
    if not video_id or not comment_text:
        raise ValueError("Missing video_id in publish_result.json or pinned_comment in metadata.json.")
    youtube = build_youtube_client(ctx)
    comment_id = post_top_level_comment(youtube, video_id, comment_text)
    result["comment_id"] = comment_id
    result["pin_manual_required"] = True
    result_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return comment_id


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload rendered Short to YouTube.")
    parser.add_argument("--channel", default=None, help="Channel ID under channels/<id>/")
    parser.add_argument("--project-dir", default=None, help="Optional per-video project folder.")
    parser.add_argument("--comment-only", action="store_true", help="Post pinned_comment to an already uploaded project video.")
    args = parser.parse_args()
    pdir = Path(args.project_dir) if args.project_dir else None
    ctx = ChannelContext.from_id(args.channel, project=pdir.name if pdir else None)
    if pdir and pdir.resolve() != ctx.work_dir.resolve():
        raise SystemExit("--project-dir must be the selected channel's project folder.")
    if args.comment_only:
        if pdir is None:
            raise SystemExit("--comment-only requires --project-dir")
        post_project_comment_only(ctx, pdir)
        return
    upload_short(ctx, project_dir=pdir)


if __name__ == "__main__":
    main()
