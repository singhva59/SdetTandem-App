from __future__ import annotations

import re
from pathlib import Path

import pytest

from src.pipeline.model_config import (
    BUILTIN_MODELS,
    ENV_OVERRIDES,
    FALLBACK_IMAGE_MODELS,
    read_channel_cfg,
    resolve_model,
)


def test_defaults_resolve_for_every_role(monkeypatch) -> None:
    for (provider, role), expected in BUILTIN_MODELS.items():
        env_name = ENV_OVERRIDES.get((provider, role))
        if env_name:
            monkeypatch.delenv(env_name, raising=False)
        assert resolve_model(role, provider) == expected


def test_env_override_is_read_at_call_time(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_SCRIPT_MODEL", "env-model-x")
    assert resolve_model("script", "gemini") == "env-model-x"
    monkeypatch.setenv("GEMINI_SCRIPT_MODEL", "env-model-y")
    assert resolve_model("script", "gemini") == "env-model-y"


def test_channel_config_beats_env_and_default(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_IMAGE_MODEL", "env-model")
    ch_cfg = {"models": {"gemini": {"image": "channel-image-model"}}}
    assert resolve_model("image", "gemini", ch_cfg=ch_cfg) == "channel-image-model"
    # Other roles/providers still fall through to env/default.
    assert resolve_model("script", "gemini") == BUILTIN_MODELS[("gemini", "script")]


def test_explicit_override_beats_everything(monkeypatch) -> None:
    monkeypatch.setenv("GROQ_SCRIPT_MODEL", "env-model")
    ch_cfg = {"models": {"groq": {"script": "channel-model"}}}
    assert resolve_model("script", "groq", ch_cfg=ch_cfg, override="explicit-model") == "explicit-model"
    assert resolve_model("script", "groq", ch_cfg=ch_cfg, override="  ") == "channel-model"


def test_unknown_role_or_provider_raises() -> None:
    with pytest.raises(ValueError, match="Unknown model role/provider"):
        resolve_model("nonexistent", "gemini")
    with pytest.raises(ValueError, match="Unknown model role/provider"):
        resolve_model("script", "nonexistent")


def test_fallback_image_models_start_with_builtin_gemini_image_model() -> None:
    assert FALLBACK_IMAGE_MODELS[0] == BUILTIN_MODELS[("gemini", "image")]


def test_read_channel_cfg_never_raises(tmp_path: Path) -> None:
    missing = tmp_path / "nope.yaml"
    assert read_channel_cfg(missing) == {}
    broken = tmp_path / "broken.yaml"
    broken.write_text("models: [unclosed", encoding="utf-8")
    assert read_channel_cfg(broken) == {}
    good = tmp_path / "channel.yaml"
    good.write_text("models:\n  gemini:\n    script: custom-model\n", encoding="utf-8")
    assert read_channel_cfg(good)["models"]["gemini"]["script"] == "custom-model"


def test_no_provider_model_literals_outside_registry() -> None:
    pipeline_dir = Path(__file__).resolve().parents[1] / "src" / "pipeline"
    pattern = re.compile(r"gemini-\d|@cf/|gpt-oss-|bulbul:")
    offenders = []
    for path in sorted(pipeline_dir.glob("*.py")):
        if path.name == "model_config.py":
            continue
        if pattern.search(path.read_text(encoding="utf-8")):
            offenders.append(path.name)
    assert offenders == [], f"Hardcoded provider model IDs found outside model_config.py: {offenders}"
