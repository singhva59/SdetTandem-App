from __future__ import annotations

import argparse
import asyncio
import base64
import io
import json
import math
import os
import re
import struct
import subprocess
import wave
from pathlib import Path
from typing import Any

import edge_tts
import httpx
import yaml

from src.pipeline.context import ChannelContext
from src.pipeline.env_loader import load_secret_value
from src.pipeline.language_mode import resolve_language_mode
from src.pipeline.model_config import resolve_model

TICKS_PER_MS = 10_000.0


def _load_secret(channel_cfg_path: Path, env_var: str, filenames: tuple[str, ...]) -> str:
    return load_secret_value(channel_cfg_path, env_var, filenames)


def load_gemini_api_key(channel_cfg_path: Path) -> str:
    val = _load_secret(channel_cfg_path, "GEMINI_API_KEY", ("gemini.key", "gemini_api_key.txt"))
    if val:
        return val
    oauth_path = channel_cfg_path.parent / "secrets" / "youtube_oauth.json"
    if oauth_path.exists():
        try:
            data = json.loads(oauth_path.read_text(encoding="utf-8"))
            for k in ("gemini-api-key", "gemini_api_key", "GEMINI_API_KEY"):
                val = str(data.get(k, "")).strip()
                if val:
                    return val
        except Exception:
            pass
    return ""


def load_sarvam_api_key(channel_cfg_path: Path) -> str:
    return _load_secret(channel_cfg_path, "SARVAM_API_KEY", ("sarvam.key", "sarvam_api_key.txt"))


def _ensure_wav_bytes(raw_audio: bytes, mime_type: str, default_rate: int = 24000) -> bytes:
    """Wrap raw headerless PCM audio in a WAV container when needed."""
    if raw_audio[:4] == b"RIFF":
        return raw_audio
    rate_match = re.search(r"rate=(\d+)", mime_type)
    sample_rate = int(rate_match.group(1)) if rate_match else default_rate
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(raw_audio)
    return buf.getvalue()


def synthesize_gemini_dialogue(
    turns: list[dict[str, str]],
    speakers_spec: list[dict[str, str]],
    api_key: str,
    model: str,
    out_wav: Path,
) -> None:
    """Single-pass expressive multi-speaker dialogue via Gemini generateContent AUDIO API."""
    style_lines = [
        f"- {s['speaker']}: {next((t['style'] for t in turns if t['speaker'] == s['speaker'] and t.get('style')), 'energetic natural Hinglish')}"
        for s in speakers_spec
    ]
    dialogue_body = "\n".join(f"{t['speaker']}: {t['text']}" for t in turns)
    prompt = (
        "Perform this natural, fast-paced, energetic Hinglish Q&A dialogue aloud verbatim with crisp comic timing "
        "and expressive vocal reactions (<gasp>, <laugh> where written). Keep pauses tight for a YouTube Short.\n"
        + "\n".join(style_lines)
        + "\n\nDialogue:\n"
        + dialogue_body
    )

    speaker_voice_configs = [
        {
            "speaker": s["speaker"],
            "voiceConfig": {
                "prebuiltVoiceConfig": {
                    "voiceName": s["voice"],
                }
            },
        }
        for s in speakers_spec
    ]

    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "multiSpeakerVoiceConfig": {
                    "speakerVoiceConfigs": speaker_voice_configs,
                }
            },
        },
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    with httpx.Client(timeout=180.0) as client:
        resp = client.post(
            url,
            headers={
                "x-goog-api-key": api_key,
                "Content-Type": "application/json",
            },
            json=payload,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Gemini TTS HTTP {resp.status_code}: {resp.text[:400]}")
        body = resp.json()

    audio_b64 = ""
    mime_type = "audio/wav"
    for cand in body.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                audio_b64 = inline["data"]
                mime_type = inline.get("mimeType") or inline.get("mime_type") or "audio/wav"
                break
        if audio_b64:
            break
    if not audio_b64:
        raise RuntimeError(f"Gemini TTS response contained no audio inlineData: {str(body)[:300]}")
    out_wav.write_bytes(_ensure_wav_bytes(base64.b64decode(audio_b64), mime_type))


def synthesize_sarvam_turn(
    text: str,
    speaker: str,
    api_key: str,
    model: str,
    pace: float,
    out_wav: Path,
    language_code: str = "hi-IN",
    sample_rate: int = 48000,
    enable_preprocessing: bool = True,
    temperature: float = 0.25,
    pitch: float = 0.0,
    loudness: float = 1.0,
) -> None:
    """Synthesize expressive code-mixed Hinglish speech via Sarvam AI Bulbul TTS REST API."""
    clean_text = re.sub(r"<[^>]+>", "", text).strip()
    eff_rate = min(sample_rate, 24000) if "v3" in model else sample_rate
    payload = {
        "text": clean_text,
        "language_code": language_code,
        "model": model,
        "speaker": speaker,
        "pace": round(max(0.5, min(2.0, pace)), 2),
        "temperature": round(float(temperature), 2),
        "pitch": round(float(pitch), 2),
        "loudness": round(float(loudness), 2),
        "speech_sample_rate": eff_rate,
        "enable_preprocessing": enable_preprocessing,
    }
    with httpx.Client(timeout=60.0) as client:
        resp = client.post(
            "https://api.sarvam.ai/text-to-speech",
            headers={
                "api-subscription-key": api_key,
                "Content-Type": "application/json",
            },
            json=payload,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Sarvam TTS HTTP {resp.status_code}: {resp.text[:400]}")
        body = resp.json()

    audios = body.get("audios") or []
    if not audios:
        raise RuntimeError(f"Sarvam TTS response contained no audio: {str(body)[:300]}")
    out_wav.write_bytes(_ensure_wav_bytes(base64.b64decode(audios[0]), "audio/wav", default_rate=eff_rate))


def _sarvam_error_kind(exc: Exception) -> str:
    """Classify Sarvam failures: terminal quota/auth errors, rate limits, or other."""
    msg = str(exc).lower()
    if "insufficient_quota" in msg or re.search(r"\bhttp (401|402|403)\b", msg):
        return "terminal"
    if re.search(r"\bhttp 429\b", msg) or "too many requests" in msg or "rate limit" in msg:
        return "rate_limit"
    return "other"


def _synthesize_sarvam_turn_with_policy(
    *,
    text: str,
    speaker: str,
    api_key: str,
    model: str,
    pace: float,
    out_wav: Path,
    language_code: str,
    sample_rate: int,
    temperature: float,
    pitch: float,
    loudness: float,
) -> tuple[bool, bool]:
    """Synthesize one Sarvam turn with a single 429 retry.

    Returns ``(ok, keep_sarvam_enabled)``. Terminal quota/auth failures and a
    failed 429 retry disable Sarvam for the rest of the run.
    """
    for attempt in range(2):
        try:
            synthesize_sarvam_turn(
                text,
                speaker,
                api_key,
                model,
                pace,
                out_wav,
                language_code,
                sample_rate=sample_rate,
                temperature=temperature,
                pitch=pitch,
                loudness=loudness,
            )
            return True, True
        except Exception as exc:
            kind = _sarvam_error_kind(exc)
            if kind == "rate_limit" and attempt == 0:
                print(f"[WARN] Sarvam TTS rate limited ({exc}); retrying once.")
                continue
            print(f"[WARN] Sarvam TTS failed ({exc}); falling back to edge-tts.")
            if kind == "terminal" or kind == "rate_limit":
                return False, False
            return False, True
    return False, False


def _turn_declick_filter(trim_edges: bool, is_final: bool, trailing_pad_sec: float) -> str:
    """Build de-clicked, loudness-matched FFmpeg filter chain for smooth speaker transitions."""
    parts: list[str] = []
    if trim_edges:
        parts.append("silenceremove=start_periods=1:start_duration=0.015:start_threshold=-50dB")
    parts.append("afade=t=in:ss=0:d=0.015")
    if is_final:
        parts.append(f"apad=pad_dur={trailing_pad_sec:.2f}")
    else:
        if trim_edges:
            parts.append("areverse,silenceremove=start_periods=1:start_duration=0.02:start_threshold=-50dB,afade=t=in:ss=0:d=0.025,areverse")
        else:
            parts.append("areverse,afade=t=in:ss=0:d=0.025,areverse")
    parts.append("loudnorm=I=-16:TP=-1.5:LRA=7")
    return ",".join(parts)


def normalize_tts_pronunciation(text: str, pronunciation_map: dict[str, str] | None) -> str:
    """Replace acronyms/tokens with spoken phonetics using exact word boundaries."""
    if not pronunciation_map:
        return text
    out = text
    for term in sorted(pronunciation_map, key=len, reverse=True):
        spoken = str(pronunciation_map[term]).strip()
        if term and spoken:
            out = re.sub(rf"\b{re.escape(term)}\b", spoken, out)
    return out


def _spoken_scene_text(scene: dict[str, Any], pronunciation_map: dict[str, str] | None) -> str:
    """Return cleaned spoken text for TTS, honoring optional tts_narration override."""
    raw = str(scene.get("tts_narration") or scene["narration"])
    cleaned = re.sub(r"<[^>]+>", "", raw).strip()
    return normalize_tts_pronunciation(cleaned, pronunciation_map)


def _append_proportional_captions(
    all_captions: list[dict[str, Any]],
    scene: dict[str, Any],
    start_sec: float,
    speech_win_sec: float,
    sp_key: str | None,
    sp_color: str | None,
) -> None:
    cap_source = (scene.get("caption_en") or re.sub(r"<[^>]+>", "", scene["narration"])).strip()
    cap_source = re.sub(r"\s*—\s*", ", ", cap_source)
    tokens = [t for t in cap_source.split() if t.strip()]
    if not tokens:
        return
    weights = [
        max(2, len(re.sub(r"[^A-Za-z0-9\u0900-\u097F]", "", tok)))
        + (2 if tok.endswith((",", ".", "?", "!")) else 0)
        for tok in tokens
    ]
    total_w = max(1, sum(weights))
    total_ms = max(0.4, speech_win_sec) * 1000.0
    cursor_ms = start_sec * 1000.0
    for tok, w in zip(tokens, weights):
        dur_ms = (w / total_w) * total_ms
        prefix = " " if all_captions else ""
        s_ms = round(cursor_ms, 1)
        e_ms = round(cursor_ms + dur_ms, 1)
        entry: dict[str, Any] = {
            "text": f"{prefix}{tok}",
            "startMs": s_ms,
            "endMs": max(s_ms + 40.0, e_ms),
            "timestampMs": round((s_ms + max(s_ms + 40.0, e_ms)) / 2.0, 1),
            "confidence": 1.0,
        }
        if sp_key:
            entry["speaker"] = sp_key
        if sp_color:
            entry["speakerColor"] = sp_color
        all_captions.append(entry)
        cursor_ms += dur_ms


def ffprobe_duration_sec(media_path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        text=True,
    ).strip()
    return float(out)


async def synthesize_scene_edge(
    text: str,
    voice: str,
    rate: str,
    pitch: str,
    out_mp3: Path,
) -> list[dict[str, Any]]:
    comm = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=rate,
        pitch=pitch,
        boundary="WordBoundary",
    )
    words: list[dict[str, Any]] = []
    audio_bytes = bytearray()
    async for chunk in comm.stream():
        ctype = chunk.get("type")
        if ctype == "audio":
            audio_bytes.extend(chunk["data"])
        elif ctype == "WordBoundary":
            start_ms = chunk["offset"] / TICKS_PER_MS
            end_ms = (chunk["offset"] + chunk["duration"]) / TICKS_PER_MS
            words.append(
                {
                    "raw": chunk["text"],
                    "startMs": round(start_ms, 1),
                    "endMs": round(end_ms, 1),
                }
            )
    if not audio_bytes:
        raise RuntimeError("edge-tts returned zero audio bytes.")
    out_mp3.write_bytes(bytes(audio_bytes))
    return words


def fallback_macos_say(text: str, out_mp3: Path) -> list[dict[str, Any]]:
    """Local macOS fallback if edge-tts is unreachable."""
    aiff_tmp = out_mp3.with_suffix(".aiff")
    subprocess.run(["say", "-o", str(aiff_tmp), text], check=True)
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(aiff_tmp), "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    aiff_tmp.unlink(missing_ok=True)
    dur_ms = ffprobe_duration_sec(out_mp3) * 1000.0
    tokens = [t for t in text.split() if t.strip()]
    if not tokens:
        return []
    step = dur_ms / len(tokens)
    return [
        {
            "raw": tok,
            "startMs": round(i * step, 1),
            "endMs": round((i + 1) * step, 1),
        }
        for i, tok in enumerate(tokens)
    ]


def master_audio_with_ducked_bgm(
    voice_wav: Path,
    bgm_path: Path | None,
    out_m4a: Path,
    duration_sec: float,
) -> None:
    """Sidechain-duck BGM under voiceover and apply two-pass EBU R128 (-14 LUFS) mastering."""
    pre_mix = out_m4a.with_name("pre_mix.wav")
    fade_start = max(0.0, duration_sec - 1.5)
    if bgm_path and bgm_path.exists():
        filter_complex = (
            "[0:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            "highpass=f=85,asplit=2[voice_main][voice_sc];"
            "[1:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"volume=0.18,afade=t=in:st=0:d=0.6,afade=t=out:st={fade_start:.2f}:d=1.5[bgm_bed];"
            "[bgm_bed][voice_sc]sidechaincompress=threshold=0.020:ratio=6:attack=15:release=350[bgm_ducked];"
            "[voice_main][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[mixed]"
        )
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(voice_wav),
                "-stream_loop",
                "-1",
                "-i",
                str(bgm_path),
                "-filter_complex",
                filter_complex,
                "-map",
                "[mixed]",
                "-t",
                f"{duration_sec:.3f}",
                "-c:a",
                "pcm_s16le",
                str(pre_mix),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(voice_wav),
                "-af",
                "aformat=sample_rates=48000:channel_layouts=stereo,highpass=f=85",
                "-c:a",
                "pcm_s16le",
                str(pre_mix),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    probe = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(pre_mix),
            "-af",
            "loudnorm=I=-14:TP=-1.0:LRA=7:print_format=json",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    match = re.search(r"\{[\s\S]*\"input_i\"[\s\S]*?\}", probe.stderr)
    if match:
        stats = json.loads(match.group(0))
        ln_filter = (
            f"loudnorm=I=-14:TP=-1.0:LRA=7:linear=true:"
            f"measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
            f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
            f"offset={stats['target_offset']}"
        )
    else:
        ln_filter = "loudnorm=I=-14:TP=-1.0:LRA=7"

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(pre_mix),
            "-af",
            ln_filter,
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(out_m4a),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    pre_mix.unlink(missing_ok=True)


def synthesize_mock_turn(
    duration_sec: float,
    out_wav: Path,
    *,
    sample_rate: int = 48000,
    freq_hz: float = 220.0,
) -> None:
    """Write a deterministic low-level PCM WAV for zero-API mock smoke runs."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    n_frames = max(1, int(round(max(0.5, duration_sec) * sample_rate)))
    amp = 480  # ~ -36 dBFS soft tone so FFmpeg loudnorm never sees flat zero-division
    step = 2.0 * math.pi * freq_hz / sample_rate
    frames = bytearray()
    for idx in range(n_frames):
        sample = int(amp * math.sin(step * idx))
        frames.extend(struct.pack("<h", sample))
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))


async def run_tts(
    script_path: Path = Path("work/script.json"),
    channel_cfg_path: Path = Path("config/channel.yaml"),
    work_dir: Path = Path("work/audio"),
    provider_override: str | None = None,
) -> dict[str, Any]:
    script = json.loads(script_path.read_text(encoding="utf-8"))
    ch_cfg = yaml.safe_load(channel_cfg_path.read_text(encoding="utf-8"))
    category = script["story"]["category"]
    language_mode = resolve_language_mode(ch_cfg=ch_cfg, script=script)
    speakers_cfg = ch_cfg.get("speakers", {})
    tts_cfg = ch_cfg.get("tts", {})
    v_cfg = ch_cfg["voices"].get(category, ch_cfg["voices"]["india"])
    explainer_sp_cfg = speakers_cfg.get("explainer", {})
    if language_mode == "english":
        voice = (
            os.getenv("VOICE_OVERRIDE")
            or explainer_sp_cfg.get("voice_en")
            or v_cfg.get("voice_en")
            or v_cfg["voice"]
        )
        rate = explainer_sp_cfg.get("rate_en") or v_cfg.get("rate_en") or v_cfg.get("rate", "+10%")
        pitch = explainer_sp_cfg.get("pitch_en") or v_cfg.get("pitch_en") or v_cfg.get("pitch", "+0Hz")
    else:
        voice = os.getenv("VOICE_OVERRIDE") or v_cfg["voice"]
        rate = v_cfg.get("rate", "+10%")
        pitch = v_cfg.get("pitch", "+0Hz")
    bgm_rel = ch_cfg["bgm_by_category"].get(category, "")
    bgm_path = Path(bgm_rel) if bgm_rel else None
    work_dir.mkdir(parents=True, exist_ok=True)
    scenes = script["scenes"]
    pronunciation_map = tts_cfg.get("pronunciation_map") or {}
    provider = (provider_override or os.getenv("TTS_PROVIDER") or tts_cfg.get("provider", "edge")).strip().lower()
    speed = float(os.getenv("TTS_SPEED") or tts_cfg.get("speed", 1.0))
    trailing_pad_sec = float(tts_cfg.get("trailing_pad_sec", 0.45))

    scene_speakers = [s.get("speaker", "") for s in scenes]
    is_dialogue = len({sp for sp in scene_speakers if sp}) > 1

    voice_master_wav = work_dir / "voice_master.wav"
    engine_used = "edge-tts"
    all_captions: list[dict[str, Any]] = []
    scene_timings: list[dict[str, Any]] = []

    gemini_key = "" if provider == "mock" else load_gemini_api_key(channel_cfg_path)
    sarvam_key = "" if provider == "mock" else load_sarvam_api_key(channel_cfg_path)
    sarvam_model = str(tts_cfg.get("sarvam_model") or resolve_model("tts", "sarvam", ch_cfg=ch_cfg))
    sarvam_language_hi = str(tts_cfg.get("sarvam_language", "hi-IN"))
    sarvam_lang = (
        str(tts_cfg.get("sarvam_language_en") or sarvam_language_hi)
        if language_mode == "english"
        else sarvam_language_hi
    )
    sarvam_default_pace = float(tts_cfg.get("sarvam_pace", 1.0))
    sarvam_temperature = float(tts_cfg.get("sarvam_temperature", 0.25))
    sarvam_pitch = float(tts_cfg.get("sarvam_pitch", 0.0))
    sarvam_loudness = float(tts_cfg.get("sarvam_loudness", 1.0))
    sarvam_sample_rate = int(tts_cfg.get("sarvam_sample_rate", 48000))
    used_gemini = False
    use_sarvam = (provider == "sarvam" and bool(sarvam_key))

    if is_dialogue and provider == "gemini" and gemini_key:
        try:
            gemini_model = tts_cfg.get("gemini_model") or resolve_model("tts", "gemini", ch_cfg=ch_cfg)
            seen_sp: list[str] = []
            speakers_spec: list[dict[str, str]] = []
            turns: list[dict[str, str]] = []
            for s in scenes:
                sp_key = s.get("speaker") or "explainer"
                sp_cfg = speakers_cfg.get(sp_key, {})
                sp_name = sp_cfg.get("name", sp_key.title())
                if sp_key not in seen_sp:
                    seen_sp.append(sp_key)
                    speakers_spec.append(
                        {
                            "speaker": sp_name,
                            "voice": sp_cfg.get("gemini_voice", "Kore" if sp_key == "explainer" else "Puck"),
                        }
                    )
                turns.append(
                    {
                        "speaker": sp_name,
                        "text": _spoken_scene_text(s, pronunciation_map),
                        "style": sp_cfg.get(
                            "style",
                            "fast-paced, energetic, natural young Indian conversational Hinglish",
                        ),
                    }
                )

            raw_gemini_wav = work_dir / "gemini_dialogue_raw.wav"
            synthesize_gemini_dialogue(turns, speakers_spec, gemini_key, gemini_model, raw_gemini_wav)

            af_parts = []
            if abs(speed - 1.0) > 0.01:
                af_parts.append(f"atempo={speed:.3f}")
            af_parts.append(f"apad=pad_dur={trailing_pad_sec:.2f}")
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", str(raw_gemini_wav),
                    "-af", ",".join(af_parts),
                    "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(voice_master_wav),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            total_duration_sec = ffprobe_duration_sec(voice_master_wav)
            speech_total_sec = max(1.0, total_duration_sec - trailing_pad_sec)

            clean_lens = [
                max(8, len(re.sub(r"<[^>]+>", "", s["narration"]).strip()))
                for s in scenes
            ]
            total_chars = sum(clean_lens)
            cursor_sec = 0.0
            for idx, s in enumerate(scenes):
                is_last = idx == len(scenes) - 1
                sp_key = s.get("speaker") or "explainer"
                sp_color = speakers_cfg.get(sp_key, {}).get("accent_hex", script["archetype"]["accent_hex"])
                share = (clean_lens[idx] / total_chars) * speech_total_sec
                dur_sec = (total_duration_sec - cursor_sec) if is_last else max(0.8, share)
                speech_win = (speech_total_sec - cursor_sec) if is_last else dur_sec
                scene_timings.append(
                    {
                        "scene_index": idx,
                        "start_sec": round(cursor_sec, 3),
                        "duration_sec": round(dur_sec, 3),
                        "speech_duration_sec": round(max(0.5, speech_win), 3),
                    }
                )
                cap_source = (s.get("caption_en") or re.sub(r"<[^>]+>", "", s["narration"])).strip()
                tokens = [t for t in cap_source.split() if t.strip()]
                if tokens:
                    step_ms = (max(0.5, speech_win) * 1000.0) / len(tokens)
                    for t_i, tok in enumerate(tokens):
                        prefix = " " if all_captions else ""
                        s_ms = round(cursor_sec * 1000.0 + t_i * step_ms, 1)
                        e_ms = round(cursor_sec * 1000.0 + (t_i + 1) * step_ms, 1)
                        all_captions.append(
                            {
                                "text": f"{prefix}{tok}",
                                "startMs": s_ms,
                                "endMs": max(s_ms + 40.0, e_ms),
                                "timestampMs": round((s_ms + max(s_ms + 40.0, e_ms)) / 2.0, 1),
                                "confidence": 1.0,
                                "speaker": sp_key,
                                "speakerColor": sp_color,
                            }
                        )
                cursor_sec += dur_sec

            engine_used = gemini_model
            voice = "+".join(f"{x['speaker']}:{x['voice']}" for x in speakers_spec)
            used_gemini = True
        except Exception as exc:
            print(f"[WARN] Gemini TTS failed ({exc}); falling back to next TTS provider.")
            if sarvam_key:
                use_sarvam = True

    if not used_gemini and is_dialogue:
        gap_sec = 0.09 if use_sarvam else 0.07
        gap_wav = work_dir / "turn_gap.wav"
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
                "-t", f"{gap_sec:.3f}", "-c:a", "pcm_s16le", str(gap_wav),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        groups: list[tuple[str, list[int]]] = []
        for idx, sp in enumerate(scene_speakers):
            sp_key = sp or "explainer"
            if groups and groups[-1][0] == sp_key:
                groups[-1][1].append(idx)
            else:
                groups.append((sp_key, [idx]))

        concat_entries: list[str] = []
        cursor_sec = 0.0
        voices_used: list[str] = []

        for g_idx, (sp_key, idx_list) in enumerate(groups):
            sp_cfg = speakers_cfg.get(sp_key, {})
            if language_mode == "english":
                sp_voice = sp_cfg.get("voice_en") or sp_cfg.get("voice") or voice
                sp_rate = sp_cfg.get("rate_en") or sp_cfg.get("rate") or rate
                sp_pitch = sp_cfg.get("pitch_en") or sp_cfg.get("pitch") or pitch
            else:
                sp_voice = sp_cfg.get("voice", voice)
                sp_rate = sp_cfg.get("rate", rate)
                sp_pitch = sp_cfg.get("pitch", pitch)
            sp_color = sp_cfg.get("accent_hex", script["archetype"]["accent_hex"])
            group_text = " ".join(_spoken_scene_text(scenes[i], pronunciation_map) for i in idx_list)

            turn_src: Path
            words: list[dict[str, Any]] = []
            turn_wav = work_dir / f"turn_{g_idx:02d}.wav"
            sarvam_ok = False

            if provider == "mock":
                mock_raw_wav = work_dir / f"turn_{g_idx:02d}_mock.wav"
                mock_dur = max(2.4, min(3.4, len(group_text.split()) * 0.25))
                synthesize_mock_turn(mock_dur, mock_raw_wav, sample_rate=sarvam_sample_rate)
                turn_src = mock_raw_wav
                engine_used = "mock-tts"
                mock_label = f"mock:{sp_key}"
                if mock_label not in voices_used:
                    voices_used.append(mock_label)
                sarvam_ok = True
            elif use_sarvam:
                default_sarvam = "rohan" if sp_key == "curious" else "simran"
                if language_mode == "english":
                    sp_sarvam = str(
                        sp_cfg.get("sarvam_speaker_en")
                        or sp_cfg.get("sarvam_speaker")
                        or default_sarvam
                    )
                else:
                    sp_sarvam = str(sp_cfg.get("sarvam_speaker", default_sarvam))
                sp_pace = float(sp_cfg.get("sarvam_pace", sarvam_default_pace))
                sp_temperature = float(sp_cfg.get("sarvam_temperature", sarvam_temperature))
                sp_sarvam_pitch = float(sp_cfg.get("sarvam_pitch", sarvam_pitch))
                sp_sarvam_loudness = float(sp_cfg.get("sarvam_loudness", sarvam_loudness))
                sarvam_raw_wav = work_dir / f"turn_{g_idx:02d}_sarvam.wav"
                sarvam_ok, keep_sarvam = _synthesize_sarvam_turn_with_policy(
                    text=group_text,
                    speaker=sp_sarvam,
                    api_key=sarvam_key,
                    model=sarvam_model,
                    pace=sp_pace,
                    out_wav=sarvam_raw_wav,
                    language_code=sarvam_lang,
                    sample_rate=sarvam_sample_rate,
                    temperature=sp_temperature,
                    pitch=sp_sarvam_pitch,
                    loudness=sp_sarvam_loudness,
                )
                if sarvam_ok:
                    turn_src = sarvam_raw_wav
                    engine_used = sarvam_model
                    if sp_sarvam not in voices_used:
                        voices_used.append(sp_sarvam)
                elif not keep_sarvam:
                    use_sarvam = False

            if not sarvam_ok:
                if sp_voice not in voices_used:
                    voices_used.append(sp_voice)
                turn_mp3 = work_dir / f"turn_{g_idx:02d}.mp3"
                try:
                    words = await synthesize_scene_edge(group_text, sp_voice, sp_rate, sp_pitch, turn_mp3)
                    if not words:
                        dur_ms = ffprobe_duration_sec(turn_mp3) * 1000.0
                        tokens = [t for t in group_text.split() if t.strip()]
                        step = dur_ms / max(1, len(tokens))
                        words = [
                            {"raw": tok, "startMs": round(i * step, 1), "endMs": round((i + 1) * step, 1)}
                            for i, tok in enumerate(tokens)
                        ]
                except Exception as exc:
                    print(f"[WARN] edge-tts failed for turn {g_idx} ({exc}); falling back to macOS say.")
                    engine_used = "macos-say"
                    words = fallback_macos_say(group_text, turn_mp3)
                turn_src = turn_mp3

            is_final_group = g_idx == len(groups) - 1
            af_filter = _turn_declick_filter(sarvam_ok, is_final_group, trailing_pad_sec)
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", str(turn_src),
                    "-af", af_filter,
                    "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(turn_wav),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            turn_dur_sec = ffprobe_duration_sec(turn_wav)
            g_counts = [len([t for t in _spoken_scene_text(scenes[i], pronunciation_map).split() if t.strip()]) for i in idx_list]
            g_total = max(1, sum(g_counts))
            w_cursor = 0
            local_prev = 0.0
            for pos, scene_idx in enumerate(idx_list):
                is_last_in_group = pos == len(idx_list) - 1
                if words:
                    mapped = max(1, round(len(words) * (g_counts[pos] / g_total)))
                    end_idx = len(words) - 1 if is_last_in_group else min(len(words) - 1, w_cursor + mapped - 1)
                    local_end = turn_dur_sec if is_last_in_group else min(turn_dur_sec, words[end_idx]["endMs"] / 1000.0)
                    w_cursor = min(len(words) - 1, end_idx + 1)
                else:
                    local_end = turn_dur_sec if is_last_in_group else local_prev + ((turn_dur_sec - (trailing_pad_sec if is_final_group else 0.0)) * (g_counts[pos] / g_total))
                dur_sec = max(0.5, local_end - local_prev)
                extra_gap = gap_sec if (is_last_in_group and not is_final_group) else 0.0
                scene_start = cursor_sec + local_prev
                scene_timings.append(
                    {
                        "scene_index": scene_idx,
                        "start_sec": round(scene_start, 3),
                        "duration_sec": round(dur_sec + extra_gap, 3),
                        "speech_duration_sec": round(dur_sec, 3),
                    }
                )
                speech_win = dur_sec - (trailing_pad_sec if (is_final_group and is_last_in_group) else 0.0)
                _append_proportional_captions(all_captions, scenes[scene_idx], scene_start, speech_win, sp_key, sp_color)
                local_prev = local_end

            concat_entries.append(f"file '{turn_wav.resolve()}'")
            cursor_sec += turn_dur_sec
            if not is_final_group:
                concat_entries.append(f"file '{gap_wav.resolve()}'")
                cursor_sec += gap_sec

        concat_file = work_dir / "concat_dialogue.txt"
        concat_file.write_text("\n".join(concat_entries) + "\n", encoding="utf-8")
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
                "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(voice_master_wav),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        total_duration_sec = ffprobe_duration_sec(voice_master_wav)
        voice = "+".join(voices_used)
    elif not used_gemini:
        full_text = " ".join(_spoken_scene_text(s, pronunciation_map) for s in scenes)
        sarvam_single_ok = False
        if provider == "mock":
            mock_solo_wav = work_dir / "voice_mock_raw.wav"
            mock_dur = max(24.0, min(33.0, len(full_text.split()) * 0.36))
            synthesize_mock_turn(mock_dur, mock_solo_wav, sample_rate=sarvam_sample_rate)
            subprocess.run(
                [
                    "ffmpeg", "-y", "-i", str(mock_solo_wav),
                    "-af", _turn_declick_filter(True, True, trailing_pad_sec),
                    "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(voice_master_wav),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            total_duration_sec = ffprobe_duration_sec(voice_master_wav)
            speech_total_sec = max(1.0, total_duration_sec - trailing_pad_sec)
            clean_lens = [max(8, len(re.sub(r"<[^>]+>", "", s["narration"]).strip())) for s in scenes]
            total_chars = sum(clean_lens)
            cursor_sec = 0.0
            for idx, s in enumerate(scenes):
                is_last = idx == len(scenes) - 1
                share = (clean_lens[idx] / total_chars) * speech_total_sec
                dur_sec = (total_duration_sec - cursor_sec) if is_last else max(0.8, share)
                speech_win = (speech_total_sec - cursor_sec) if is_last else dur_sec
                scene_timings.append(
                    {
                        "scene_index": idx,
                        "start_sec": round(cursor_sec, 3),
                        "duration_sec": round(dur_sec, 3),
                        "speech_duration_sec": round(max(0.5, speech_win), 3),
                    }
                )
                _append_proportional_captions(all_captions, s, cursor_sec, speech_win, None, None)
                cursor_sec += dur_sec
            engine_used = "mock-tts"
            voice = "mock:solo"
            sarvam_single_ok = True
        elif use_sarvam:
            sp_cfg = speakers_cfg.get("explainer", {})
            if language_mode == "english":
                solo_speaker = str(
                    v_cfg.get("sarvam_speaker_en")
                    or v_cfg.get("sarvam_speaker")
                    or sp_cfg.get("sarvam_speaker_en")
                    or sp_cfg.get("sarvam_speaker")
                    or "simran"
                )
            else:
                solo_speaker = str(
                    v_cfg.get("sarvam_speaker") or sp_cfg.get("sarvam_speaker") or "simran"
                )
            solo_pace = float(sp_cfg.get("sarvam_pace", sarvam_default_pace))
            solo_temperature = float(sp_cfg.get("sarvam_temperature", sarvam_temperature))
            solo_sarvam_pitch = float(sp_cfg.get("sarvam_pitch", sarvam_pitch))
            solo_sarvam_loudness = float(sp_cfg.get("sarvam_loudness", sarvam_loudness))
            solo_raw_wav = work_dir / "voice_sarvam_raw.wav"
            sarvam_single_ok, _keep_sarvam = _synthesize_sarvam_turn_with_policy(
                text=full_text,
                speaker=solo_speaker,
                api_key=sarvam_key,
                model=sarvam_model,
                pace=solo_pace,
                out_wav=solo_raw_wav,
                language_code=sarvam_lang,
                sample_rate=sarvam_sample_rate,
                temperature=solo_temperature,
                pitch=solo_sarvam_pitch,
                loudness=solo_sarvam_loudness,
            )
            if sarvam_single_ok:
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-i", str(solo_raw_wav),
                        "-af", _turn_declick_filter(True, True, trailing_pad_sec),
                        "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(voice_master_wav),
                    ],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                total_duration_sec = ffprobe_duration_sec(voice_master_wav)
                speech_total_sec = max(1.0, total_duration_sec - trailing_pad_sec)
                clean_lens = [max(8, len(re.sub(r"<[^>]+>", "", s["narration"]).strip())) for s in scenes]
                total_chars = sum(clean_lens)
                cursor_sec = 0.0
                for idx, s in enumerate(scenes):
                    is_last = idx == len(scenes) - 1
                    share = (clean_lens[idx] / total_chars) * speech_total_sec
                    dur_sec = (total_duration_sec - cursor_sec) if is_last else max(0.8, share)
                    speech_win = (speech_total_sec - cursor_sec) if is_last else dur_sec
                    scene_timings.append(
                        {
                            "scene_index": idx,
                            "start_sec": round(cursor_sec, 3),
                            "duration_sec": round(dur_sec, 3),
                            "speech_duration_sec": round(max(0.5, speech_win), 3),
                        }
                    )
                    _append_proportional_captions(all_captions, s, cursor_sec, speech_win, None, None)
                    cursor_sec += dur_sec
                engine_used = sarvam_model
                voice = solo_speaker
                sarvam_single_ok = True

        if not sarvam_single_ok:
            scene_word_counts = [len([t for t in s["narration"].split() if t.strip()]) for s in scenes]
            full_mp3 = work_dir / "voice_full.mp3"
            try:
                words = await synthesize_scene_edge(full_text, voice, rate, pitch, full_mp3)
                if not words:
                    dur_ms = ffprobe_duration_sec(full_mp3) * 1000.0
                    tokens = [t for t in full_text.split() if t.strip()]
                    step = dur_ms / max(1, len(tokens))
                    words = [
                        {"raw": tok, "startMs": round(i * step, 1), "endMs": round((i + 1) * step, 1)}
                        for i, tok in enumerate(tokens)
                    ]
            except Exception as exc:
                print(f"[WARN] edge-tts failed ({exc}); falling back to macOS say.")
                engine_used = "macos-say"
                words = fallback_macos_say(full_text, full_mp3)

            subprocess.run(
                ["ffmpeg", "-y", "-i", str(full_mp3), "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(voice_master_wav)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            total_duration_sec = ffprobe_duration_sec(voice_master_wav)

            for w in words:
                prefix = " " if all_captions else ""
                all_captions.append(
                    {
                        "text": f"{prefix}{w['raw']}",
                        "startMs": round(w["startMs"], 1),
                        "endMs": round(w["endMs"], 1),
                        "timestampMs": round((w["startMs"] + w["endMs"]) / 2.0, 1),
                        "confidence": 1.0,
                    }
                )

            # Map each scene's start/duration cleanly from the continuous word stream
            total_expected = max(1, sum(scene_word_counts))
            w_cursor = 0
            prev_end_sec = 0.0
            for idx, w_count in enumerate(scene_word_counts):
                is_last = idx == len(scenes) - 1
                if words:
                    mapped_count = max(1, round(len(words) * (w_count / total_expected)))
                    end_idx = len(words) - 1 if is_last else min(len(words) - 1, w_cursor + mapped_count - 1)
                    start_sec = prev_end_sec
                    end_sec = total_duration_sec if is_last else min(total_duration_sec, words[end_idx]["endMs"] / 1000.0)
                    w_cursor = min(len(words) - 1, end_idx + 1)
                else:
                    start_sec = prev_end_sec
                    end_sec = total_duration_sec if is_last else start_sec + (total_duration_sec / len(scenes))
                dur_sec = max(0.6, end_sec - start_sec)
                scene_timings.append(
                    {
                        "scene_index": idx,
                        "start_sec": round(start_sec, 3),
                        "duration_sec": round(dur_sec, 3),
                        "speech_duration_sec": round(dur_sec, 3),
                    }
                )
                prev_end_sec = start_sec + dur_sec

    final_audio_m4a = work_dir / "master_audio.m4a"
    master_audio_with_ducked_bgm(voice_master_wav, bgm_path, final_audio_m4a, total_duration_sec)

    captions_path = work_dir.parent / "captions.json"
    captions_path.write_text(json.dumps(all_captions, indent=2), encoding="utf-8")
    audio_meta = {
        "engine_used": engine_used,
        "voice": voice,
        "total_duration_sec": round(total_duration_sec, 3),
        "master_audio_path": str(final_audio_m4a.resolve()),
        "captions_path": str(captions_path.resolve()),
        "scene_timings": scene_timings,
    }
    (work_dir.parent / "audio_meta.json").write_text(json.dumps(audio_meta, indent=2), encoding="utf-8")
    print(f"[TTS] Engine={engine_used} | Voice={voice} | Duration={total_duration_sec:.2f}s | Words={len(all_captions)}")
    return audio_meta


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthesize TTS and captions for a channel.")
    parser.add_argument("--channel", default=None, help="Channel ID under channels/<id>/")
    parser.add_argument("--project", default=None, help="Project folder under channels/<id>/projects/<project>/")
    args = parser.parse_args()
    if args.channel or args.project:
        ctx = ChannelContext.from_id(args.channel, project=args.project)
        ctx.ensure_project_dirs()
        asyncio.run(run_tts(ctx.script_path, ctx.channel_cfg_path, ctx.audio_dir))
    else:
        asyncio.run(run_tts())


if __name__ == "__main__":
    main()
