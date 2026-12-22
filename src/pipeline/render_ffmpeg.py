from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

WIDTH = 1080
HEIGHT = 1920
FPS = 30
TRANS_SEC = 0.25


def load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates: list[tuple[str, int]] = [
        # Linux CI paths (Devanagari + Latin)
        ("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf", 0),
        ("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", 0),
        # macOS local paths (Devanagari + Latin)
        ("/System/Library/Fonts/Kohinoor.ttc", 1 if bold else 0),
        ("/System/Library/Fonts/Supplemental/Devanagari Sangam MN.ttc", 1 if bold else 0),
        ("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf", 0),
        ("/System/Library/Fonts/Helvetica.ttc", 0),
    ]
    for path, idx in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size, index=idx)
            except Exception:
                return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def hex_to_rgb(hx: str) -> tuple[int, int, int]:
    hx = hx.lstrip("#")
    return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16))


def hex_to_ass_bgr(hx: str) -> str:
    r, g, b = hex_to_rgb(hx)
    return f"&H00{b:02X}{g:02X}{r:02X}"


def wrap_lines(draw: ImageDraw.ImageDraw, text: str, font: Any, max_w: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur: list[str] = []
    for w in words:
        trial = " ".join(cur + [w])
        bbox = draw.textbbox((0, 0), trial, font=font)
        if (bbox[2] - bbox[0]) <= max_w or not cur:
            cur.append(w)
        else:
            lines.append(" ".join(cur))
            cur = [w]
    if cur:
        lines.append(" ".join(cur))
    return lines


def create_data_card_png(stat: str, label: str, accent_hex: str, out_png: Path) -> None:
    img = Image.new("RGB", (WIDTH, HEIGHT), (13, 17, 23))
    draw = ImageDraw.Draw(img)
    accent = hex_to_rgb(accent_hex)
    card_box = (60, 420, WIDTH - 150, 1000)
    draw.rounded_rectangle(card_box, radius=28, fill=(20, 27, 40), outline=accent, width=5)
    stat_font = load_font(88, bold=True)
    label_font = load_font(38, bold=False)
    stat_lines = wrap_lines(draw, stat, stat_font, (card_box[2] - card_box[0]) - 60)
    y = card_box[1] + 90
    for line in stat_lines[:2]:
        bb = draw.textbbox((0, 0), line, font=stat_font)
        x = (card_box[0] + card_box[2] - (bb[2] - bb[0])) // 2
        draw.text((x, y), line, font=stat_font, fill=accent)
        y += 100
    y += 24
    for line in wrap_lines(draw, label, label_font, (card_box[2] - card_box[0]) - 80)[:3]:
        bb = draw.textbbox((0, 0), line, font=label_font)
        x = (card_box[0] + card_box[2] - (bb[2] - bb[0])) // 2
        draw.text((x, y), line, font=label_font, fill=(243, 244, 246))
        y += 52
    img.save(out_png)


def create_hud_overlay_png(kicker: str, handle: str, source_label: str, accent_hex: str, out_png: Path) -> None:
    """Clean 1080x1920 legibility scrim only (no top badge, handle, or Source footer per AGENTS.md)."""
    img = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for y in range(0, 320):
        alpha = int(75 * (1.0 - y / 320.0))
        draw.line([(0, y), (WIDTH, y)], fill=(8, 12, 20, alpha))
    for y in range(1180, HEIGHT):
        alpha = int(175 * ((y - 1180) / (HEIGHT - 1180)))
        draw.line([(0, y), (WIDTH, y)], fill=(8, 12, 20, alpha))
    img.save(out_png)


def create_thumbnail_jpg(manifest: dict[str, Any], out_jpg: Path) -> None:
    hero_img = next((s["asset_path"] for s in manifest["scenes"] if s["asset_kind"] == "image" and s["asset_path"]), "")
    if hero_img and Path(hero_img).exists():
        base = Image.open(hero_img).convert("RGB")
        scale = max(WIDTH / base.width, HEIGHT / base.height)
        nw, nh = int(base.width * scale), int(base.height * scale)
        base = base.resize((nw, nh), Image.Resampling.LANCZOS)
        left, top = (nw - WIDTH) // 2, (nh - HEIGHT) // 2
        base = base.crop((left, top, left + WIDTH, top + HEIGHT))
    else:
        base = Image.new("RGB", (WIDTH, HEIGHT), (13, 17, 23))
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (10, 14, 22, 135))
    canvas = Image.alpha_composite(base.convert("RGBA"), overlay)
    draw = ImageDraw.Draw(canvas)
    t_font = load_font(86, bold=True)
    lines = wrap_lines(draw, manifest["thumbnail_headline"].upper(), t_font, WIDTH - 144)[:4]
    total_h = len(lines) * 108
    y = (HEIGHT - total_h) // 2
    for line in lines:
        draw.text((76, y + 5), line, font=t_font, fill=(0, 0, 0, 220))
        draw.text((72, y), line, font=t_font, fill=(255, 255, 255, 255))
        y += 108
    canvas.convert("RGB").save(out_jpg, quality=92)


def fmt_ass_time(ms: float) -> str:
    cs = max(0, int(round(ms / 10.0)))
    h = cs // 360000
    cs %= 360000
    m = cs // 6000
    cs %= 6000
    s = cs // 100
    c = cs % 100
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def build_karaoke_ass(captions: list[dict[str, Any]], accent_hex: str, out_ass: Path) -> None:
    """Group word timestamps into 2-4 word pages and emit active-word highlight ASS events."""
    pages: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    for cap in captions:
        if cur:
            gap = cap["startMs"] - cur[-1]["endMs"]
            span = cap["endMs"] - cur[0]["startMs"]
            chars = sum(len(x["text"]) for x in cur) + len(cap["text"])
            if len(cur) >= 4 or span > 1050 or gap > 450 or chars > 24:
                pages.append(cur)
                cur = []
        cur.append(cap)
    if cur:
        pages.append(cur)
    accent_bgr = hex_to_ass_bgr(accent_hex)
    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {WIDTH}\n"
        f"PlayResY: {HEIGHT}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,Arial,54,&H00FFFFFF,&H00FFFFFF,&H000C1018,&HC00C1018,"
        "-1,0,0,0,100,100,0,0,3,6,2,2,60,150,620,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    events: list[str] = []
    for page in pages:
        for active_i, tok in enumerate(page):
            st = tok["startMs"]
            en = page[active_i + 1]["startMs"] if active_i + 1 < len(page) else tok["endMs"] + 60
            if en <= st:
                en = st + 40
            parts = []
            for j, w in enumerate(page):
                clean = w["text"].strip().replace("{", "").replace("}", "")
                if j == active_i:
                    parts.append(f"{{\\c{accent_bgr}}}{clean}{{\\c&H00FFFFFF&}}")
                else:
                    parts.append(clean)
            line_text = " ".join(parts)
            events.append(f"Dialogue: 0,{fmt_ass_time(st)},{fmt_ass_time(en)},Default,,0,0,0,,{line_text}")
    out_ass.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def build_karaoke_overlay_mov(
    captions: list[dict[str, Any]],
    accent_hex: str,
    tmp_dir: Path,
    total_duration_sec: float,
    out_mov: Path,
) -> None:
    """Render word-highlighted karaoke caption strip (1080x280 RGBA) via Pillow + FFmpeg concat."""
    band_w, band_h = WIDTH, 280
    cap_dir = tmp_dir / "cap_frames"
    cap_dir.mkdir(parents=True, exist_ok=True)
    blank_png = cap_dir / "blank.png"
    Image.new("RGBA", (band_w, band_h), (0, 0, 0, 0)).save(blank_png)

    pages: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    for cap in captions:
        if cur:
            gap = cap["startMs"] - cur[-1]["endMs"]
            span = cap["endMs"] - cur[0]["startMs"]
            chars = sum(len(x["text"]) for x in cur) + len(cap["text"])
            if len(cur) >= 4 or span > 1050 or gap > 450 or chars > 24:
                pages.append(cur)
                cur = []
        cur.append(cap)
    if cur:
        pages.append(cur)

    accent = hex_to_rgb(accent_hex)
    font = load_font(54, bold=True)
    concat_lines: list[str] = []
    cursor_sec = 0.0
    frame_idx = 0

    for page in pages:
        for active_i, tok in enumerate(page):
            st_sec = tok["startMs"] / 1000.0
            en_sec = (page[active_i + 1]["startMs"] if active_i + 1 < len(page) else tok["endMs"] + 60) / 1000.0
            if en_sec <= st_sec:
                en_sec = st_sec + 0.04
            if st_sec > cursor_sec + 0.01:
                concat_lines.append(f"file '{blank_png.resolve()}'")
                concat_lines.append(f"duration {st_sec - cursor_sec:.4f}")
                cursor_sec = st_sec

            img = Image.new("RGBA", (band_w, band_h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            tok_accent = hex_to_rgb(tok.get("speakerColor") or accent_hex)
            words = [w["text"].strip() for w in page]
            full_text = " ".join(words)
            bb = draw.textbbox((0, 0), full_text, font=font)
            tw, th = bb[2] - bb[0], bb[3] - bb[1]
            safe_left, safe_right = 60, WIDTH - 150
            safe_w = safe_right - safe_left
            start_x = safe_left + max(24, (safe_w - tw) // 2)
            y = (band_h - th) // 2
            pad_x, pad_y = 26, 16
            box_l = max(safe_left, start_x - pad_x)
            box_r = min(safe_right, start_x + tw + pad_x)
            draw.rounded_rectangle(
                (box_l, y - pad_y, box_r, y + th + pad_y),
                radius=18,
                fill=(12, 16, 24, 212),
            )
            draw.rectangle(
                (box_l, y - pad_y + 10, box_l + 6, y + th + pad_y - 10),
                fill=(*tok_accent, 255),
            )
            x = start_x
            space_w = draw.textlength(" ", font=font)
            for j, word in enumerate(words):
                color = (*tok_accent, 255) if j == active_i else (255, 255, 255, 255)
                draw.text((x + 2, y + 3), word, font=font, fill=(0, 0, 0, 220))
                draw.text((x, y), word, font=font, fill=color)
                x += int(draw.textlength(word, font=font) + space_w)

            png_path = cap_dir / f"cap_{frame_idx:04d}.png"
            img.save(png_path)
            frame_idx += 1
            dur = max(0.04, en_sec - cursor_sec)
            concat_lines.append(f"file '{png_path.resolve()}'")
            concat_lines.append(f"duration {dur:.4f}")
            cursor_sec += dur

    if total_duration_sec > cursor_sec + 0.01:
        concat_lines.append(f"file '{blank_png.resolve()}'")
        concat_lines.append(f"duration {total_duration_sec - cursor_sec:.4f}")
    concat_lines.append(f"file '{blank_png.resolve()}'")

    concat_txt = tmp_dir / "captions_concat.txt"
    concat_txt.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-vf", f"fps={FPS},format=rgba", "-c:v", "png", str(out_mov),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


COUNTRY_PINS = [
    ("INDIA", 585, 1035, True),
    ("FRANCE", 175, 650, False),
    ("UAE", 235, 975, False),
    ("NEPAL", 615, 895, False),
    ("BHUTAN", 790, 985, False),
    ("SRI LANKA", 605, 1365, False),
    ("SINGAPORE", 895, 1360, False),
    ("MAURITIUS", 350, 1560, False),
]


def burn_country_pins_if_globe(asset: Path, accent_hex: str, out_png: Path) -> Path:
    if "cartoon_04" not in asset.name:
        return asset
    base = Image.open(asset).convert("RGB")
    scale = max(WIDTH / base.width, HEIGHT / base.height)
    nw, nh = int(base.width * scale), int(base.height * scale)
    base = base.resize((nw, nh), Image.Resampling.LANCZOS)
    left, top = (nw - WIDTH) // 2, (nh - HEIGHT) // 2
    canvas = base.crop((left, top, left + WIDTH, top + HEIGHT)).convert("RGBA")
    draw = ImageDraw.Draw(canvas)
    accent = hex_to_rgb(accent_hex)
    for name, cx, cy, primary in COUNTRY_PINS:
        font = load_font(34 if primary else 29, bold=True)
        bb = draw.textbbox((0, 0), name, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pw, ph = tw + 56, th + 22
        x0, y0 = cx - pw // 2, cy - ph // 2
        fill = (*accent, 245) if primary else (15, 23, 42, 235)
        outline = (255, 255, 255, 255) if primary else (*accent, 255)
        draw.rounded_rectangle((x0, y0, x0 + pw, y0 + ph), radius=999, fill=fill, outline=outline, width=3)
        dot_color = (255, 255, 255, 255) if primary else (*accent, 255)
        draw.ellipse((x0 + 16, cy - 6, x0 + 28, cy + 6), fill=dot_color)
        draw.text((x0 + 38, y0 + (ph - th) // 2 - 2), name, font=font, fill=(255, 255, 255, 255))
    canvas.convert("RGB").save(out_png)
    return out_png


def render_scene_clip(scene: dict[str, Any], duration_sec: float, accent_hex: str, out_mp4: Path) -> None:
    n_frames = max(15, int(math.ceil(duration_sec * FPS)))
    kind = scene["asset_kind"]
    asset = Path(scene["asset_path"]) if scene["asset_path"] else None
    if kind == "data_card" or not asset or not asset.exists():
        card_png = out_mp4.with_suffix(".png")
        create_data_card_png(scene["card_stat"], scene["card_label"], accent_hex, card_png)
        asset = card_png
        kind = "image"
    elif kind == "image" and "cartoon_04" in asset.name:
        asset = burn_country_pins_if_globe(asset, accent_hex, out_mp4.with_name(f"{out_mp4.stem}_pins.png"))
    if kind == "video":
        vf = (
            f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
            f"crop={WIDTH}:{HEIGHT},fps={FPS},setsar=1"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(asset),
                "-t", f"{duration_sec:.3f}", "-vf", vf,
                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                str(out_mp4),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    else:
        eff = scene["motion_effect"]
        denom = max(1, n_frames - 1)
        if eff == "zoom_in":
            z_expr = f"1+0.16*(1-cos(PI*on/{denom}))/2"
            x_expr = "iw/2-(iw/zoom/2)"
        elif eff == "zoom_out":
            z_expr = f"1.16-0.16*(1-cos(PI*on/{denom}))/2"
            x_expr = "iw/2-(iw/zoom/2)"
        elif eff == "pan_right":
            z_expr = "1.14"
            x_expr = f"(iw-iw/zoom)*on/{denom}"
        else:
            z_expr = "1.14"
            x_expr = f"(iw-iw/zoom)*(1-on/{denom})"
        vf = (
            "scale=4320:7680:force_original_aspect_ratio=increase,"
            "crop=4320:7680,"
            f"zoompan=z='{z_expr}':x='{x_expr}':y='ih/2-(ih/zoom/2)':d={n_frames}:s={WIDTH}x{HEIGHT}:fps={FPS},"
            "setsar=1"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(asset),
                "-vf", vf, "-frames:v", str(n_frames),
                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                str(out_mp4),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )


def render_ffmpeg_short(
    manifest_path: Path = Path("work/manifest.json"),
    out_video: Path = Path("work/final_short.mp4"),
    out_thumb: Path = Path("work/thumbnail.jpg"),
) -> Path:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    captions = json.loads(Path(manifest["captions_path"]).read_text(encoding="utf-8"))
    tmp_dir = out_video.parent / "ffmpeg_clips"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    hud_png = tmp_dir / "hud.png"
    create_hud_overlay_png(
        manifest["hook_kicker"],
        manifest["channel_handle"],
        manifest["source_label"],
        manifest["accent_hex"],
        hud_png,
    )
    create_thumbnail_jpg(manifest, out_thumb)
    cap_mov = tmp_dir / "captions_overlay.mov"
    build_karaoke_overlay_mov(
        captions,
        manifest["accent_hex"],
        tmp_dir,
        float(manifest["total_duration_sec"]),
        cap_mov,
    )

    scenes = manifest["scenes"]
    clip_paths: list[Path] = []
    exact_durations: list[float] = []
    for i, scene in enumerate(scenes):
        d = float(scene["duration_sec"])
        exact_durations.append(d)
        render_d = d + TRANS_SEC if i < len(scenes) - 1 else d
        clip = tmp_dir / f"clip_{i:02d}.mp4"
        render_scene_clip(scene, render_d, manifest["accent_hex"], clip)
        clip_paths.append(clip)

    cmd = ["ffmpeg", "-y"]
    for cp in clip_paths:
        cmd += ["-i", str(cp)]
    hud_idx = len(clip_paths)
    cap_idx = hud_idx + 1
    audio_idx = cap_idx + 1
    cmd += ["-i", str(hud_png), "-i", str(cap_mov), "-i", manifest["audio_path"]]

    transitions = ["fade", "smoothleft", "smoothright", "wipeleft"]
    fc_parts: list[str] = []
    prev_label = "[0:v]"
    offset = 0.0
    for i in range(len(clip_paths) - 1):
        offset += exact_durations[i]
        out_label = f"[vx{i}]"
        tr = transitions[i % len(transitions)]
        fc_parts.append(f"{prev_label}[{i + 1}:v]xfade=transition={tr}:duration={TRANS_SEC:.2f}:offset={offset:.3f}{out_label}")
        prev_label = out_label

    fc_parts.append(f"{prev_label}[{hud_idx}:v]overlay=0:0[vhud]")
    fc_parts.append(f"[vhud][{cap_idx}:v]overlay=0:1020[vout]")

    cmd += [
        "-filter_complex", ";".join(fc_parts),
        "-map", "[vout]", "-map", f"{audio_idx}:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-maxrate", "3500k", "-bufsize", "7000k",
        "-profile:v", "high", "-level", "4.2", "-pix_fmt", "yuv420p",
        "-c:a", "copy", "-movflags", "+faststart", "-shortest",
        str(out_video),
    ]
    subprocess.run(cmd, check=True)
    size_mb = out_video.stat().st_size / (1024 * 1024)
    print(f"[FFMPEG] Rendered {out_video} ({size_mb:.2f} MB) and thumbnail {out_thumb}.")
    return out_video


if __name__ == "__main__":
    render_ffmpeg_short()
