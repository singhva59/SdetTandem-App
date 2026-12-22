from __future__ import annotations

import argparse
import asyncio
import json

import yaml

from src.pipeline.context import ChannelContext
from src.pipeline.fetch_visuals import build_manifest
from src.pipeline.render_ffmpeg import render_ffmpeg_short
from src.pipeline.synthesize_tts import run_tts

SAMPLE_SCRIPT = {
    "hook_kicker": "INDIA TECH",
    "thumbnail_headline": "UPI Hits Record 16 Billion Monthly Transactions",
    "youtube_title": "India's UPI Hit 16 Billion Transactions! अब 7 देशों में चलेगा UPI 🤯",
    "youtube_description": "भारत का UPI network हर महीने 16 billion+ transactions और 6,000+ payments/second के साथ world record तोड़ रहा है!\n\n#UPI #DigitalIndia #FintechIndia #IndiaTech #Shorts",
    "tags": ["UPI", "UPI record", "16 billion UPI transactions", "NPCI", "UPI Lite", "Digital India", "Fintech India"],
    "archetype": {
        "id": "numbers_breakdown",
        "accent_hex": "#12B5CB",
    },
    "story": {
        "category": "tech",
        "headline": "India's UPI crosses 16 billion monthly transactions",
        "sources": ["NPCI", "PIB India"],
    },
    "scenes": [
        {
            "narration": "हर एक second में छह हज़ार से ज़्यादा payments—भारत का UPI अब दुनिया भर में कितना बड़ा हो चुका है,",
            "visual_mode": "local_image",
            "local_asset": "cartoon_01.jpg",
            "visual_query": "Unified Payments Interface India QR code",
            "motion_effect": "zoom_in",
        },
        {
            "narration": "सिर्फ एक महीने में सोलह billion से भी ज़्यादा transactions clear हो गए हैं,",
            "visual_mode": "local_image",
            "local_asset": "cartoon_05.jpg",
            "visual_query": "digital payments india market",
            "motion_effect": "zoom_out",
        },
        {
            "narration": "जो हर second तेज़ी से बढ़ते instant digital transfers दिखाते हैं,",
            "visual_mode": "local_image",
            "local_asset": "cartoon_02.jpg",
            "visual_query": "india skyline payments",
            "motion_effect": "pan_right",
        },
        {
            "narration": "और कमाल की बात तो ये है कि आधे से ज़्यादा payments छोटे street vendors से आ रहे हैं,",
            "visual_mode": "local_image",
            "local_asset": "cartoon_06.jpg",
            "visual_query": "Indian street market vendor",
            "motion_effect": "zoom_in",
        },
        {
            "narration": "जहाँ UPI Lite के offline wallets ने छोटे payments को भी super fast बना दिया है,",
            "visual_mode": "local_image",
            "local_asset": "cartoon_03.jpg",
            "visual_query": "Smartphone payment India",
            "motion_effect": "pan_left",
        },
        {
            "narration": "और अब तो France, Singapore और UAE समेत सात देश पहले से ही UPI accept कर रहे हैं!",
            "visual_mode": "local_image",
            "local_asset": "cartoon_04.jpg",
            "visual_query": "global upi map",
            "motion_effect": "zoom_in",
        },
    ],
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a local sample Short for a configured channel.")
    parser.add_argument("--channel", default=None, help="Channel ID under channels/<id>/")
    args = parser.parse_args()

    ctx = ChannelContext.from_id(args.channel)
    ch_cfg = yaml.safe_load(ctx.channel_cfg_path.read_text(encoding="utf-8"))
    ctx.work_dir.mkdir(parents=True, exist_ok=True)

    script = dict(SAMPLE_SCRIPT)
    script["channel_id"] = ctx.channel_id
    script["channel_handle"] = ch_cfg["channel"]["handle"]
    ctx.script_path.write_text(json.dumps(script, indent=2), encoding="utf-8")

    asyncio.run(
        run_tts(
            script_path=ctx.script_path,
            channel_cfg_path=ctx.channel_cfg_path,
            work_dir=ctx.audio_dir,
        )
    )
    build_manifest(
        script_path=ctx.script_path,
        audio_meta_path=ctx.audio_meta_path,
        media_dir=ctx.media_dir,
        manifest_path=ctx.manifest_path,
    )
    render_ffmpeg_short(
        manifest_path=ctx.manifest_path,
        out_video=ctx.final_video_path,
        out_thumb=ctx.thumbnail_path,
    )


if __name__ == "__main__":
    main()
