from __future__ import annotations

import argparse
import base64
import io
import json
import os
import time
from pathlib import Path
from typing import Any

import httpx
import yaml
from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageOps

from src.pipeline.cloudflare_ai import CloudflareQuotaError, cloudflare_ai_post
from src.pipeline.context import ChannelContext
from src.pipeline.env_loader import load_secret_value
from src.pipeline.model_config import FALLBACK_IMAGE_MODELS, resolve_model
from src.pipeline.synthesize_tts import load_gemini_api_key


def _extract_image_bytes(response: Any) -> bytes:
    candidates = getattr(response, "candidates", None) or []
    for cand in candidates:
        content = getattr(cand, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            inline = getattr(part, "inline_data", None)
            data = getattr(inline, "data", None) if inline is not None else None
            if data:
                return bytes(data)
    raise RuntimeError("Gemini image response contained no inline image bytes.")


def _save_vertical_jpeg(raw_bytes: bytes, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(io.BytesIO(raw_bytes)) as img:
        rgb = ImageOps.exif_transpose(img).convert("RGB")
        fitted = ImageOps.fit(rgb, (1080, 1920), method=Image.Resampling.LANCZOS)
        fitted.save(out_path, format="JPEG", quality=92, optimize=True)


def build_visual_prompt(
    scene_query: str,
    style_desc: str,
    scene_index: int,
    character_specs: dict[str, str] | None = None,
) -> str:
    extra_thumb = (
        "This is the opening hero frame and thumbnail background: show the topic's main subject or visual conflict "
        "immediately, bright and legible, with low-detail breathing room in the bottom 25%. "
        if scene_index == 0
        else ""
    )
    cast_notes = [
        f"{name}: {description}"
        for name, description in (character_specs or {}).items()
        if name.casefold() in scene_query.casefold()
    ]
    continuity = f"Character continuity: {'; '.join(cast_notes)}. " if cast_notes else ""
    return (
        f"Create a crisp full-bleed 9:16 vertical illustration tailored to the topic. "
        f"Art direction: {style_desc}. "
        f"Scene description: {scene_query}. {continuity}{extra_thumb}"
        "Choose a color palette, lighting, and setting that naturally fit this specific scene (do not force a fixed desk, studio, or recurring character unless named above). "
        "Strict rules: NO text, NO numbers, NO captions, NO watermarks, NO UI chrome frames, NO split borders, NO charts with labels, NO brand logos with gibberish letters. "
        "Keep the focal subject centered inside the middle 65% vertical safe zone."
    )


def _generate_image_cloudflare(
    prompt: str,
    api_token: str,
    account_id: str,
    *,
    model: str | None = None,
    steps: int = 6,
) -> bytes:
    model = resolve_model("image", "cloudflare", override=model)
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"
    data = cloudflare_ai_post(
        url,
        api_token,
        {"prompt": prompt[:2000], "steps": min(8, max(1, steps))},
        account_id=account_id,
        timeout=60.0,
        post_fn=httpx.post,
    )
    b64 = data.get("result", {}).get("image")
    if not b64:
        raise RuntimeError(f"Cloudflare Workers AI returned no image payload: {data.get('errors')}")
    return base64.b64decode(b64)


def _generate_mock_image(scene_index: int, out_path: Path) -> None:
    """Render a clean 1080x1920 Metro Tech placeholder JPEG locally (0 API calls)."""
    palettes = (
        ((10, 25, 47), (18, 181, 203)),
        ((15, 23, 42), (56, 189, 248)),
        ((17, 24, 39), (34, 211, 238)),
        ((12, 30, 52), (45, 212, 191)),
    )
    bg_top, accent = palettes[scene_index % len(palettes)]
    img = Image.new("RGB", (1080, 1920), bg_top)
    draw = ImageDraw.Draw(img)

    # Soft bottom shadow scrim so thumbnail/caption contrast matches real 9:16 assets
    for y in range(1380, 1920):
        t = (y - 1380) / 540.0
        r = max(4, int(bg_top[0] * (1.0 - 0.55 * t)))
        g = max(8, int(bg_top[1] * (1.0 - 0.55 * t)))
        b = max(18, int(bg_top[2] * (1.0 - 0.45 * t)))
        draw.line([(0, y), (1080, y)], fill=(r, g, b))

    cx, cy = 540, 820
    for idx, radius in enumerate((340, 250, 160)):
        color = tuple(min(255, int(bg_top[i] + (accent[i] - bg_top[i]) * (0.28 + idx * 0.22))) for i in range(3))
        draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline=color, width=10)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="JPEG", quality=90, optimize=True)


def generate_scene_images(
    ctx: ChannelContext,
    *,
    client: Any | None = None,
    model: str | None = None,
    overwrite: bool = False,
    provider: str = "auto",
) -> list[Path]:
    """Generate 1080x1920 2D JPEG scene assets into <project>/media/ and fail closed on missing scenes."""
    script = json.loads(ctx.script_path.read_text(encoding="utf-8"))
    ch_cfg = yaml.safe_load(ctx.channel_cfg_path.read_text(encoding="utf-8")) or {}
    style_desc = str(
        ch_cfg.get("channel", {}).get("rubric", {}).get("lead_character_style")
        or ch_cfg.get("rubric", {}).get("lead_character_style")
        or "Metro Tech / Editorial Desk 2D illustration (cool blues/teals)"
    )
    character_specs = {
        str(config.get("name", "")).strip(): str(config.get("style", "")).strip()
        for config in (ch_cfg.get("speakers") or {}).values()
        if str(config.get("name", "")).strip() and str(config.get("style", "")).strip()
    }

    prov = (provider or os.getenv("IMAGE_PROVIDER", "auto")).strip().lower()
    cf_token = ""
    cf_account = ""
    gemini_client = client
    use_gemini = False
    if prov != "mock":
        cf_token = load_secret_value(ctx.channel_cfg_path, "CLOUDFLARE_API_TOKEN", ("cloudflare.key",))
        cf_account = load_secret_value(ctx.channel_cfg_path, "CLOUDFLARE_ACCOUNT_ID")
        use_gemini = gemini_client is not None or prov in ("auto", "gemini")
        if gemini_client is None and use_gemini:
            api_key = load_gemini_api_key(ctx.channel_cfg_path)
            if api_key:
                gemini_client = genai.Client(api_key=api_key)
            elif prov == "gemini":
                raise EnvironmentError("Missing GEMINI_API_KEY in .env or secrets/.")
            else:
                use_gemini = False

        if prov == "cloudflare":
            use_gemini = False
        if not use_gemini and (not cf_token or not cf_account):
            raise EnvironmentError("Missing CLOUDFLARE_API_TOKEN / CLOUDFLARE_ACCOUNT_ID in .env.")

    ctx.media_dir.mkdir(parents=True, exist_ok=True)
    generated_paths: list[Path] = []
    gemini_primary = resolve_model("image", "gemini", ch_cfg=ch_cfg, override=model)
    cf_image_model = resolve_model("image", "cloudflare", ch_cfg=ch_cfg)
    models_to_try = [gemini_primary] + [m for m in FALLBACK_IMAGE_MODELS if m != gemini_primary]
    script_updated = False

    for idx, scene in enumerate(script.get("scenes", [])):
        asset_name = str(scene.get("local_asset") or f"scene_{idx + 1:02d}.jpg").strip()
        if not asset_name.lower().endswith((".jpg", ".jpeg")):
            asset_name = f"{Path(asset_name).stem}.jpg"
        if scene.get("local_asset") != asset_name or scene.get("visual_mode") != "local_image":
            scene["local_asset"] = asset_name
            scene["visual_mode"] = "local_image"
            script_updated = True

        out_path = ctx.media_dir / asset_name
        if out_path.exists() and not overwrite:
            generated_paths.append(out_path)
            continue

        if prov == "mock":
            _generate_mock_image(idx, out_path)
            generated_paths.append(out_path)
            print(f"[VISUALS] Generated mock placeholder {out_path.name}")
            continue

        prompt = build_visual_prompt(
            str(scene.get("visual_query", "")),
            style_desc,
            idx,
            character_specs=character_specs,
        )
        last_err: Exception | None = None
        saved = False

        if use_gemini and gemini_client is not None:
            for m_name in models_to_try:
                for attempt in range(2):
                    try:
                        resp = gemini_client.models.generate_content(
                            model=m_name,
                            contents=prompt,
                            config=types.GenerateContentConfig(
                                response_modalities=["IMAGE"],
                                image_config=types.ImageConfig(aspect_ratio="9:16"),
                            ),
                        )
                        raw_bytes = _extract_image_bytes(resp)
                        _save_vertical_jpeg(raw_bytes, out_path)
                        generated_paths.append(out_path)
                        saved = True
                        print(f"[VISUALS] Generated {out_path.name} via {m_name}")
                        break
                    except Exception as exc:
                        last_err = exc
                        err_txt = str(exc)
                        if any(x in err_txt for x in ("402", "429", "RESOURCE_EXHAUSTED", "403", "PERMISSION_DENIED")):
                            break
                        time.sleep(1.5 * (attempt + 1))
                if saved or (last_err and any(x in str(last_err) for x in ("402", "429", "RESOURCE_EXHAUSTED", "403", "PERMISSION_DENIED"))):
                    break
            if not saved and prov == "auto" and cf_token and cf_account:
                print(f"[WARN] Gemini image gen unavailable ({last_err}); switching remaining scenes to Cloudflare Workers AI.")
                use_gemini = False

        if not saved and not use_gemini:
            try:
                raw_bytes = _generate_image_cloudflare(
                    prompt, cf_token, cf_account, model=cf_image_model
                )
                _save_vertical_jpeg(raw_bytes, out_path)
                generated_paths.append(out_path)
                saved = True
                print(f"[VISUALS] Generated {out_path.name} via Cloudflare {cf_image_model}")
            except CloudflareQuotaError:
                raise
            except Exception as exc:
                last_err = exc

        if not saved:
            raise RuntimeError(f"Failed generating scene {idx} ({asset_name}): {last_err}")

    if script_updated:
        ctx.script_path.write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    return generated_paths


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate 9:16 2D scene illustrations for a project.")
    parser.add_argument("--channel", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--model", default=None)
    parser.add_argument("--provider", default="auto", choices=["auto", "gemini", "cloudflare", "mock"])
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    ctx = ChannelContext.from_id(args.channel, project=args.project)
    paths = generate_scene_images(ctx, model=args.model, overwrite=args.overwrite, provider=args.provider)
    print(f"[VISUALS] Ready: {len(paths)} 1080x1920 scenes in {ctx.media_dir}")


if __name__ == "__main__":
    main()
