"""Central model registry: the single source of truth for provider model IDs.

Resolution precedence (highest first):
1. explicit ``override`` argument (CLI ``--model`` or caller argument)
2. ``models.<provider>.<role>`` in the channel's ``channel.yaml``
3. environment variable named in ``ENV_OVERRIDES``
4. ``BUILTIN_MODELS`` default

Resolution runs at call time so environment or channel-config changes made
after import take effect immediately.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

BUILTIN_MODELS: dict[tuple[str, str], str] = {
    ("gemini", "script"): "gemini-3.5-flash",
    ("gemini", "review"): "gemini-3.5-flash",
    ("gemini", "vision"): "gemini-3.5-flash",
    ("gemini", "image"): "gemini-3.1-flash-image",
    ("gemini", "tts"): "gemini-3.8-flash-tts",
    ("groq", "script"): "openai/gpt-oss-120b",
    ("groq", "review"): "openai/gpt-oss-20b",
    ("cloudflare", "script"): "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
    ("cloudflare", "review"): "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
    ("cloudflare", "image"): "@cf/black-forest-labs/flux-1-schnell",
    ("sarvam", "tts"): "bulbul:v4-flash",
}

ENV_OVERRIDES: dict[tuple[str, str], str] = {
    ("gemini", "script"): "GEMINI_SCRIPT_MODEL",
    ("gemini", "review"): "GEMINI_SCRIPT_REVIEW_MODEL",
    ("gemini", "vision"): "GEMINI_VISION_MODEL",
    ("gemini", "image"): "GEMINI_IMAGE_MODEL",
    ("groq", "script"): "GROQ_SCRIPT_MODEL",
    ("groq", "review"): "GROQ_REVIEW_MODEL",
    ("cloudflare", "script"): "CF_SCRIPT_MODEL",
    ("cloudflare", "review"): "CF_SCRIPT_REVIEW_MODEL",
    ("cloudflare", "image"): "CF_IMAGE_MODEL",
    ("sarvam", "tts"): "SARVAM_TTS_MODEL",
}

FALLBACK_IMAGE_MODELS: tuple[str, ...] = (
    "gemini-3.1-flash-image",
    "gemini-3.1-flash-lite-image",
    "gemini-3-pro-image",
)


def resolve_model(
    role: str,
    provider: str,
    *,
    ch_cfg: dict[str, Any] | None = None,
    override: str | None = None,
) -> str:
    """Resolve one model ID. See module docstring for precedence."""
    if override and str(override).strip():
        return str(override).strip()

    key = ((provider or "").strip().lower(), (role or "").strip().lower())

    models_cfg = (ch_cfg or {}).get("models") or {}
    if isinstance(models_cfg, dict):
        provider_cfg = models_cfg.get(key[0]) or {}
        if isinstance(provider_cfg, dict):
            channel_val = str(provider_cfg.get(key[1]) or "").strip()
            if channel_val:
                return channel_val

    env_name = ENV_OVERRIDES.get(key)
    if env_name:
        env_val = os.getenv(env_name, "").strip()
        if env_val:
            return env_val

    try:
        return BUILTIN_MODELS[key]
    except KeyError:
        raise ValueError(f"Unknown model role/provider: {key[1]}/{key[0]}") from None


def read_channel_cfg(channel_cfg_path: Path | None) -> dict[str, Any]:
    """Best-effort load of a channel.yaml for model overrides; never raises."""
    if channel_cfg_path is None:
        return {}
    path = Path(channel_cfg_path)
    if not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}
