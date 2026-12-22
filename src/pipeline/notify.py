from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import httpx

from src.pipeline.context import ChannelContext


def send_telegram_preview(video_path: Path, caption: str) -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return
    caption = caption[:1000]
    with httpx.Client(timeout=90.0) as client:
        if video_path.exists() and video_path.stat().st_size <= 49 * 1024 * 1024:
            with video_path.open("rb") as fh:
                resp = client.post(
                    f"https://api.telegram.org/bot{token}/sendVideo",
                    data={"chat_id": chat_id, "caption": caption, "supports_streaming": "true"},
                    files={"video": (video_path.name, fh, "video/mp4")},
                )
        else:
            resp = client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": caption, "disable_web_page_preview": True},
            )
        data = resp.json()
        if not data.get("ok"):
            print(f"[WARN] Telegram API returned ok=false: {data.get('description')}")


def send_discord_preview(video_path: Path, message: str) -> None:
    webhook = os.getenv("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook:
        return
    message = message[:1950]
    with httpx.Client(timeout=90.0) as client:
        if video_path.exists() and video_path.stat().st_size <= 19.5 * 1024 * 1024:
            with video_path.open("rb") as fh:
                resp = client.post(
                    webhook,
                    data={"payload_json": json.dumps({"content": message})},
                    files={"files[0]": (video_path.name, fh, "video/mp4")},
                )
        else:
            resp = client.post(webhook, json={"content": message})
        if resp.status_code >= 400:
            print(f"[WARN] Discord webhook error {resp.status_code}: {resp.text[:200]}")


def notify_success(ctx: ChannelContext) -> None:
    manifest = json.loads(ctx.manifest_path.read_text(encoding="utf-8"))
    pub = json.loads(ctx.publish_result_path.read_text(encoding="utf-8"))
    video_path = ctx.final_video_path
    size_mb = video_path.stat().st_size / (1024 * 1024) if video_path.exists() else 0.0
    text = (
        f"{manifest['channel_handle']} Ready ({pub['privacy'].upper()})\n"
        f"Title: {manifest['youtube_title']}\n"
        f"Duration: {manifest['total_duration_sec']:.1f}s | Size: {size_mb:.1f} MB\n"
        f"Link: {pub.get('url') or 'dry_run'}"
    )
    send_telegram_preview(video_path, text)
    send_discord_preview(video_path, text)
    print(f"[NOTIFY] Dispatched preview summary for {ctx.channel_id}.")


def notify_failure(ctx: ChannelContext, reason: str) -> None:
    run_url = (
        f"{os.getenv('GITHUB_SERVER_URL', 'https://github.com')}/"
        f"{os.getenv('GITHUB_REPOSITORY', '')}/actions/runs/{os.getenv('GITHUB_RUN_ID', '')}"
    )
    text = f"[ALERT] {ctx.channel_id} pipeline FAILED.\nReason: {reason}\nRun: {run_url}"
    send_telegram_preview(Path("/nonexistent"), text)
    send_discord_preview(Path("/nonexistent"), text)


def main() -> None:
    parser = argparse.ArgumentParser(description="Send pipeline preview or failure notifications.")
    parser.add_argument("--channel", default=None, help="Channel ID under channels/<id>/")
    parser.add_argument("--failure", default=None, help="Failure reason if notifying an error.")
    args = parser.parse_args()
    ctx = ChannelContext.from_id(args.channel)
    if args.failure is not None:
        notify_failure(ctx, args.failure)
    else:
        notify_success(ctx)


if __name__ == "__main__":
    main()
