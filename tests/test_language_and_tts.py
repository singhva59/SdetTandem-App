from __future__ import annotations

import asyncio
import base64
import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from src.pipeline.context import ChannelContext
from src.pipeline.generate_script import (
    GeneratedScript,
    _hint_suffix,
    build_script_prompt,
    generate_script_for_topic,
    validate_script_for_channel,
)
from src.pipeline.language_mode import resolve_language_mode
from src.pipeline.model_config import resolve_model
from src.pipeline.synthesize_tts import (
    run_tts,
    synthesize_mock_turn,
    synthesize_sarvam_turn,
)


def _english_scenes(*, with_devanagari: bool = False) -> list[dict[str, Any]]:
    topics = ["cloud", "apps", "deploy", "server", "hosting", "studio", "limits", "users"]
    scenes: list[dict[str, Any]] = []
    for i, topic in enumerate(topics):
        word = "क्या" if (with_devanagari and i == 0) else topic
        scenes.append(
            {
                "speaker": "curious" if i % 2 == 0 else "explainer",
                "narration": f"Scene {i} clearly explains {word} update for today",
                "caption_en": f"Scene {i} caption",
                "visual_query": "clean 2D editorial illustration for an English news short",
            }
        )
    return scenes


def _english_model(*, with_devanagari: bool = False) -> GeneratedScript:
    return GeneratedScript(
        slug="english-mode-test",
        thumbnail_headline="CLEAR ENGLISH UPDATE",
        youtube_title="Clear English Update For Daily Shorts Pipeline",
        youtube_description=(
            "Answer first English description line here.\n\n"
            "Which detail matters most to you? #Tech #Update"
        ),
        tags=["English test", "Shorts pipeline", "India tech", "Update", "Automation"],
        pinned_comment="Which detail matters most to you?",
        story_headline="English narration validation test story headline",
        scenes=_english_scenes(with_devanagari=with_devanagari),
    )


def test_resolve_language_mode_precedence() -> None:
    assert resolve_language_mode() == "hinglish"
    cfg = {"channel": {"language_mode": "english"}}
    script = {"story": {"language_mode": "hinglish"}}
    assert resolve_language_mode(ch_cfg=cfg) == "english"
    assert resolve_language_mode(ch_cfg=cfg, script=script) == "hinglish"
    assert resolve_language_mode(ch_cfg=cfg, script=script, override="english") == "english"
    assert resolve_language_mode(ch_cfg={}, script={}) == "hinglish"
    with pytest.raises(ValueError, match="Unsupported language_mode"):
        resolve_language_mode(override="hindi")


def test_english_prompt_and_retry_hints_avoid_devanagari_instructions() -> None:
    cfg = yaml.safe_load(
        Path("channels/trendinshortsdaily/channel.yaml").read_text(encoding="utf-8")
    )
    topic = {
        "headline": "Google Antigravity free apps update",
        "summary": "Users can deploy ten free apps.",
        "sources": ["News"],
    }
    prompt_en = build_script_prompt(topic, cfg, "", language_mode="english")
    assert "lead English Shorts writer" in prompt_en
    assert "natural conversational English" in prompt_en
    assert not re.search(r"[\u0900-\u097F]", prompt_en)

    prompt_default = build_script_prompt(topic, cfg, "")
    assert "lead Hinglish Shorts writer" in prompt_default
    assert "Hindi words in Devanagari" in prompt_default
    assert re.search(r"[\u0900-\u097F]", prompt_default)

    hint_en = _hint_suffix(["too short"], 62, 78, 8, language_mode="english")
    assert "English only" in hint_en
    assert "Hindi words in Devanagari" not in hint_en
    hint_hi = _hint_suffix(["too short"], 62, 78, 8)
    assert "Hindi words in Devanagari" in hint_hi


def test_english_validation_accepts_english_and_rejects_devanagari() -> None:
    cfg = {
        "channel": {
            "target_scenes": 8,
            "target_words_min": 62,
            "target_words_max": 78,
            "language_mode": "english",
            "rubric": {"target_duration_max": 35},
        }
    }
    assert validate_script_for_channel(_english_model(), cfg) == []

    cfg_missing_mode = {
        "channel": {
            "target_scenes": 8,
            "target_words_min": 62,
            "target_words_max": 78,
            "rubric": {"target_duration_max": 35},
        }
    }
    assert validate_script_for_channel(_english_model(), cfg_missing_mode, language_mode="english") == []
    hinglish_issues = validate_script_for_channel(_english_model(), cfg_missing_mode)
    assert any("Expected Hindi words written in Devanagari" in issue for issue in hinglish_issues)

    devanagari_issues = validate_script_for_channel(_english_model(with_devanagari=True), cfg)
    assert any("Devanagari in English mode" in issue for issue in devanagari_issues)


def test_english_generation_persists_language_mode_and_uses_english_prompt(tmp_path: Path) -> None:
    ch_dir = tmp_path / "channels" / "testchannel"
    ch_dir.mkdir(parents=True)
    proj_dir = ch_dir / "projects" / "20261218_test"
    (ch_dir / "channel.yaml").write_text(
        yaml.safe_dump(
            {
                "channel": {
                    "handle": "@testchannel",
                    "language_mode": "hinglish",
                    "target_words_min": 62,
                    "target_words_max": 78,
                    "target_scenes": 8,
                    "rubric": {"target_duration_min": 22, "target_duration_max": 35},
                },
                "speakers": {"curious": {"name": "Rohan"}, "explainer": {"name": "Aanya"}},
                "archetypes": [{"id": "signal_vs_noise", "accent_hex": "#12B5CB"}],
                "voices": {"tech": {}},
            }
        ),
        encoding="utf-8",
    )
    captured: dict[str, Any] = {}

    class _Models:
        def generate_content(self, **kwargs: Any) -> Any:
            captured["prompt"] = kwargs["contents"]
            return type("Resp", (), {"parsed": _english_model(), "text": ""})()

    client = type("Client", (), {"models": _Models()})()
    ctx = ChannelContext("testchannel", ch_dir, proj_dir, "20261218_test")
    script = generate_script_for_topic(
        ctx,
        {"headline": "Google Antigravity free apps update", "summary": "Free apps news"},
        client=client,
        provider="auto",
        article_context="Users can deploy ten free apps after the update.",
        language_mode="english",
    )
    assert script["story"]["language_mode"] == "english"
    assert "lead English Shorts writer" in captured["prompt"]
    assert not re.search(r"[\u0900-\u097F]", captured["prompt"])


def test_sarvam_payload_includes_temperature_pitch_loudness(monkeypatch, tmp_path: Path) -> None:
    captured: dict[str, Any] = {}

    class _FakeResp:
        status_code = 200
        text = ""

        def json(self) -> dict[str, Any]:
            return {"audios": [base64.b64encode(b"RIFF" + b"\x00" * 40).decode("ascii")]}

    class _FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        def __enter__(self) -> "_FakeClient":
            return self

        def __exit__(self, *args: Any) -> bool:
            return False

        def post(self, url: str, headers: Any = None, json: Any = None) -> _FakeResp:
            captured.update(url=url, headers=headers, json=json)
            return _FakeResp()

    monkeypatch.setattr("src.pipeline.synthesize_tts.httpx.Client", _FakeClient)
    out_wav = tmp_path / "out.wav"
    model = resolve_model("tts", "sarvam")
    synthesize_sarvam_turn(
        "Hello from the test",
        "aparna_en_companion",
        "test-key",
        model,
        1.0,
        out_wav,
        "en-IN",
        sample_rate=48000,
        temperature=0.25,
        pitch=0.1,
        loudness=1.2,
    )
    payload = captured["json"]
    assert payload["model"] == model
    assert payload["language_code"] == "en-IN"
    assert payload["speaker"] == "aparna_en_companion"
    assert payload["temperature"] == 0.25
    assert payload["pitch"] == 0.1
    assert payload["loudness"] == 1.2
    assert payload["enable_preprocessing"] is True
    assert out_wav.exists()


def _write_tts_project(
    root: Path,
    *,
    script_mode: str | None = "english",
    channel_mode: str = "hinglish",
) -> tuple[Path, Path, Path]:
    root.mkdir(parents=True, exist_ok=True)
    story: dict[str, Any] = {"category": "tech"}
    if script_mode is not None:
        story["language_mode"] = script_mode
    script = {
        "story": story,
        "archetype": {"accent_hex": "#12B5CB"},
        "scenes": [
            {
                "speaker": "curious",
                "narration": "Does this clear English update help every user today?",
                "caption_en": "Does this update help every user?",
            },
            {
                "speaker": "explainer",
                "narration": "Yes this clear English update helps every user today.",
                "caption_en": "Yes this update helps every user.",
            },
        ],
    }
    script_path = root / "script.json"
    script_path.write_text(json.dumps(script), encoding="utf-8")

    cfg = {
        "channel": {"id": "test-channel", "language_mode": channel_mode},
        "voices": {
            "india": {"voice": "hi-IN-SwaraNeural", "rate": "+8%", "pitch": "+0Hz"},
            "tech": {"voice": "hi-IN-SwaraNeural", "rate": "+8%", "pitch": "+0Hz"},
        },
        "speakers": {
            "curious": {
                "name": "Rohan",
                "sarvam_speaker": "shubh_enhi_ads",
                "sarvam_speaker_en": "dev_en_conversational",
                "sarvam_pace": 1.0,
                "sarvam_temperature": 0.35,
                "style": "curious",
                "voice": "hi-IN-MadhurNeural",
                "voice_en": "en-US-AndrewMultilingualNeural",
                "rate": "+18%",
                "rate_en": "+12%",
                "pitch": "+2Hz",
                "pitch_en": "+1Hz",
                "accent_hex": "#FFD400",
            },
            "explainer": {
                "name": "Aanya",
                "sarvam_speaker": "sanchita_enhi_companion",
                "sarvam_speaker_en": "aparna_en_companion",
                "sarvam_pace": 1.0,
                "style": "explainer",
                "voice": "hi-IN-SwaraNeural",
                "voice_en": "en-US-AvaMultilingualNeural",
                "rate": "+16%",
                "rate_en": "+14%",
                "pitch": "+0Hz",
                "pitch_en": "+0Hz",
                "accent_hex": "#12B5CB",
            },
        },
        "tts": {
            "provider": "sarvam",
            "sarvam_model": "bulbul:v4-flash",
            "sarvam_language": "hi-IN",
            "sarvam_language_en": "en-IN",
            "sarvam_sample_rate": 48000,
            "sarvam_pace": 1.0,
            "sarvam_temperature": 0.25,
            "sarvam_pitch": 0.0,
            "sarvam_loudness": 1.0,
            "trailing_pad_sec": 0.30,
        },
        "bgm_by_category": {"tech": ""},
    }
    cfg_path = root / "channel.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    return script_path, cfg_path, root / "audio"


def _fake_sarvam(calls: list[dict[str, Any]], *, fail_msg: str | None = None):
    def fake(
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
        calls.append(
            {
                "text": text,
                "speaker": speaker,
                "language_code": language_code,
                "temperature": temperature,
                "pitch": pitch,
                "loudness": loudness,
                "pace": pace,
            }
        )
        if fail_msg is not None:
            raise RuntimeError(fail_msg)
        synthesize_mock_turn(0.8, out_wav, sample_rate=sample_rate)

    return fake


def _fake_edge(calls: list[dict[str, Any]]):
    async def fake(text: str, voice: str, rate: str, pitch: str, out_mp3: Path):
        calls.append({"text": text, "voice": voice, "rate": rate, "pitch": pitch})
        synthesize_mock_turn(0.8, out_mp3, sample_rate=48000)
        tokens = [t for t in text.split() if t.strip()]
        return [
            {"raw": tok, "startMs": i * 100.0, "endMs": (i + 1) * 100.0}
            for i, tok in enumerate(tokens)
        ]

    return fake


def test_run_tts_english_mode_uses_english_sarvam_settings(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    sarvam_calls: list[dict[str, Any]] = []
    monkeypatch.setattr("src.pipeline.synthesize_tts.synthesize_sarvam_turn", _fake_sarvam(sarvam_calls))
    script_path, cfg_path, work_dir = _write_tts_project(
        tmp_path / "sarvam_en", script_mode="english", channel_mode="hinglish"
    )
    meta = asyncio.run(
        run_tts(script_path, cfg_path, work_dir, provider_override="sarvam")
    )
    assert len(sarvam_calls) == 2
    assert sarvam_calls[0]["speaker"] == "dev_en_conversational"
    assert sarvam_calls[1]["speaker"] == "aparna_en_companion"
    assert {c["language_code"] for c in sarvam_calls} == {"en-IN"}
    assert sarvam_calls[0]["temperature"] == pytest.approx(0.35)
    assert sarvam_calls[1]["temperature"] == pytest.approx(0.25)
    assert sarvam_calls[0]["pitch"] == pytest.approx(0.0)
    assert sarvam_calls[0]["loudness"] == pytest.approx(1.0)
    assert meta["engine_used"] == resolve_model("tts", "sarvam")
    assert meta["voice"] == "dev_en_conversational+aparna_en_companion"


def test_run_tts_english_mode_edge_uses_english_voice_and_rate(monkeypatch, tmp_path: Path) -> None:
    edge_calls: list[dict[str, Any]] = []
    monkeypatch.setattr("src.pipeline.synthesize_tts.synthesize_scene_edge", _fake_edge(edge_calls))
    script_path, cfg_path, work_dir = _write_tts_project(
        tmp_path / "edge_en", script_mode="english", channel_mode="hinglish"
    )
    meta = asyncio.run(run_tts(script_path, cfg_path, work_dir, provider_override="edge"))
    assert [c["voice"] for c in edge_calls] == [
        "en-US-AndrewMultilingualNeural",
        "en-US-AvaMultilingualNeural",
    ]
    assert [c["rate"] for c in edge_calls] == ["+12%", "+14%"]
    assert [c["pitch"] for c in edge_calls] == ["+1Hz", "+0Hz"]
    assert meta["voice"] == "en-US-AndrewMultilingualNeural+en-US-AvaMultilingualNeural"


def test_sarvam_quota_402_disables_sarvam_and_falls_back_to_edge(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    sarvam_calls: list[dict[str, Any]] = []
    edge_calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        "src.pipeline.synthesize_tts.synthesize_sarvam_turn",
        _fake_sarvam(
            sarvam_calls,
            fail_msg='Sarvam TTS HTTP 402: {"error":{"code":"insufficient_quota_error"}}',
        ),
    )
    monkeypatch.setattr("src.pipeline.synthesize_tts.synthesize_scene_edge", _fake_edge(edge_calls))
    script_path, cfg_path, work_dir = _write_tts_project(
        tmp_path / "fallback_402", script_mode="english", channel_mode="hinglish"
    )
    meta = asyncio.run(
        run_tts(script_path, cfg_path, work_dir, provider_override="sarvam")
    )
    assert len(sarvam_calls) == 1
    assert len(edge_calls) == 2
    assert meta["engine_used"] == "edge-tts"


def test_sarvam_429_retries_once_then_falls_back_for_remaining_turns(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    sarvam_calls: list[dict[str, Any]] = []
    edge_calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        "src.pipeline.synthesize_tts.synthesize_sarvam_turn",
        _fake_sarvam(sarvam_calls, fail_msg="Sarvam TTS HTTP 429: rate limit exceeded"),
    )
    monkeypatch.setattr("src.pipeline.synthesize_tts.synthesize_scene_edge", _fake_edge(edge_calls))
    script_path, cfg_path, work_dir = _write_tts_project(
        tmp_path / "fallback_429", script_mode="english", channel_mode="hinglish"
    )
    meta = asyncio.run(
        run_tts(script_path, cfg_path, work_dir, provider_override="sarvam")
    )
    assert len(sarvam_calls) == 2
    assert len(edge_calls) == 2
    assert meta["engine_used"] == "edge-tts"
