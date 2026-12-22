from __future__ import annotations

import os
from pathlib import Path

_LOADED_PATHS: set[Path] = set()


def load_project_env(env_path: Path | None = None, *, force: bool = False) -> Path | None:
    """Load key=value secrets from root .env without overriding existing environment variables."""
    target = (env_path or (Path.cwd() / ".env")).resolve()
    if not target.exists():
        return None
    if not force and target in _LOADED_PATHS:
        return target

    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {"'", '"'}:
            val = val[1:-1]
        if key:
            os.environ.setdefault(key, val)

    _LOADED_PATHS.add(target)
    return target


def load_secret_value(
    channel_cfg_path: Path | None,
    env_var: str,
    legacy_filenames: tuple[str, ...] = (),
) -> str:
    """Resolve a secret from env / .env first, falling back to legacy secrets/*.key files."""
    load_project_env()
    env_val = os.getenv(env_var, "").strip()
    if env_val:
        return env_val

    search_dirs: list[Path] = []
    if channel_cfg_path is not None:
        search_dirs.append(channel_cfg_path.parent / "secrets")
    search_dirs.append(Path("secrets"))

    for sdir in search_dirs:
        for name in legacy_filenames:
            cand = sdir / name
            if cand.exists():
                val = cand.read_text(encoding="utf-8").strip()
                if val:
                    return val
    return ""
