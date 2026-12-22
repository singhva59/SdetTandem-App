from __future__ import annotations

from typing import Any

LANGUAGE_MODES = ("hinglish", "english")
DEFAULT_LANGUAGE_MODE = "hinglish"


def resolve_language_mode(
    ch_cfg: dict[str, Any] | None = None,
    script: dict[str, Any] | None = None,
    override: str | None = None,
) -> str:
    """Resolve narration language mode: override > script story > channel config > default."""
    story: Any = script.get("story") if isinstance(script, dict) else None
    script_mode = story.get("language_mode") if isinstance(story, dict) else None
    channel_sec: Any = ch_cfg.get("channel") if isinstance(ch_cfg, dict) else None
    channel_mode = channel_sec.get("language_mode") if isinstance(channel_sec, dict) else None

    for raw in (override, script_mode, channel_mode):
        if raw is None:
            continue
        value = str(raw).strip().lower()
        if not value:
            continue
        if value not in LANGUAGE_MODES:
            raise ValueError(
                f"Unsupported language_mode {raw!r}; expected one of {', '.join(LANGUAGE_MODES)}."
            )
        return value
    return DEFAULT_LANGUAGE_MODE
