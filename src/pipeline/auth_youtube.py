from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from src.pipeline.context import ChannelContext

DEFAULT_SCOPES = [
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
CHROME_BINARY = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
CHROME_LOCAL_STATE = Path.home() / "Library/Application Support/Google/Chrome/Local State"


@dataclass(frozen=True)
class ChromeProfile:
    directory: str
    name: str
    email: str


@dataclass(frozen=True)
class OAuthClientInfo:
    client_type: str  # "installed" or "web"
    redirect_uris: list[str]
    suggested_port: int
    has_localhost_redirect: bool


def discover_chrome_profiles(local_state_path: Path = CHROME_LOCAL_STATE) -> list[ChromeProfile]:
    """Read Chrome profile directory names and emails from Local State (no cookies/secrets)."""
    try:
        data = json.loads(local_state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    info_cache = data.get("profile", {}).get("info_cache", {})
    if not isinstance(info_cache, dict):
        return []

    profiles: list[ChromeProfile] = []
    for directory, meta in info_cache.items():
        if not isinstance(meta, dict):
            continue
        name = str(meta.get("name") or directory).strip()
        email = str(meta.get("user_name") or "").strip()
        profiles.append(ChromeProfile(directory=str(directory), name=name, email=email))

    profiles.sort(key=lambda p: (0 if p.directory == "Default" else 1, p.directory))
    return profiles


def inspect_client_config(client_secrets_path: Path) -> OAuthClientInfo:
    """Inspect client secret type and whether a localhost redirect URI is available."""
    raw = json.loads(client_secrets_path.read_text(encoding="utf-8"))
    if "installed" in raw:
        uris = [str(u) for u in raw["installed"].get("redirect_uris", [])]
        return OAuthClientInfo(
            client_type="installed",
            redirect_uris=uris,
            suggested_port=0,
            has_localhost_redirect=True,
        )
    if "web" in raw:
        uris = [str(u) for u in raw["web"].get("redirect_uris", [])]
        for uri in uris:
            parsed = urlparse(uri)
            if parsed.hostname in {"localhost", "127.0.0.1"} and parsed.port:
                return OAuthClientInfo(
                    client_type="web",
                    redirect_uris=uris,
                    suggested_port=parsed.port,
                    has_localhost_redirect=True,
                )
        return OAuthClientInfo(
            client_type="web",
            redirect_uris=uris,
            suggested_port=8080,
            has_localhost_redirect=False,
        )
    raise ValueError(f"Unsupported OAuth client schema in {client_secrets_path}: expected 'installed' or 'web'.")


def choose_chrome_profile(profiles: list[ChromeProfile], explicit_profile: str | None) -> str | None:
    """Resolve target Chrome profile directory via CLI flag or interactive menu."""
    if explicit_profile is not None:
        return explicit_profile.strip() or None
    if not profiles:
        return None
    if not sys.stdin.isatty():
        return None

    print("\nAvailable Google Chrome profiles:")
    for idx, prof in enumerate(profiles, start=1):
        email_part = f" ({prof.email})" if prof.email else ""
        print(f"  {idx}. {prof.name}{email_part} [{prof.directory}]")
    print("  p. Open Chrome Profile Picker (paste printed URL into your chosen Chrome window)")
    print("  0. Use Chrome's currently active profile window")

    choice = input("Select Chrome profile [1..N / p / 0] (default 0): ").strip().lower()
    if choice in {"", "0"}:
        return None
    if choice == "p":
        return "__PROFILE_PICKER__"
    if choice.isdigit():
        index = int(choice) - 1
        if 0 <= index < len(profiles):
            return profiles[index].directory
    raise SystemExit(f"Invalid Chrome profile selection: {choice!r}")


def _chrome_binary_available() -> bool:
    try:
        return CHROME_BINARY.exists()
    except OSError:
        return False


class ChromeProfileBrowser(webbrowser.BaseBrowser):
    """Open an OAuth URL inside a chosen Google Chrome profile on macOS."""

    def __init__(self, profile_directory: str | None = None) -> None:
        super().__init__(name="chrome-custom")
        self.profile_directory = profile_directory

    def open(self, url: str, new: int = 0, autoraise: bool = True) -> bool:
        has_chrome_bin = _chrome_binary_available()
        if self.profile_directory == "__PROFILE_PICKER__":
            # Bring Chrome's profile picker forward; user opens the printed OAuth URL in the chosen profile.
            if has_chrome_bin:
                subprocess.Popen(
                    [str(CHROME_BINARY), "--new-window", "chrome://profile-picker/"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            elif shutil.which("open"):
                subprocess.Popen(["open", "-a", "Google Chrome"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True

        if has_chrome_bin:
            cmd = [str(CHROME_BINARY)]
            if self.profile_directory:
                cmd.append(f"--profile-directory={self.profile_directory}")
            cmd.append(url)
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True

        if shutil.which("open"):
            subprocess.Popen(["open", "-a", "Google Chrome", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True

        return webbrowser.open(url, new=new, autoraise=autoraise)


def write_channel_oauth_token(target_path: Path, creds: Any) -> None:
    """Persist refreshed/newly minted OAuth token JSON with 0600 permissions."""
    granted_scopes = list(creds.scopes or DEFAULT_SCOPES)
    payload = {
        "access_token": creds.token or "",
        "refresh_token": creds.refresh_token or "",
        "token_type": "Bearer",
        "scope": " ".join(granted_scopes),
        "token_uri": creds.token_uri or "https://oauth2.googleapis.com/token",
    }
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.chmod(target_path, 0o600)


def run_channel_auth(
    channel_id: str,
    chrome_profile: str | None = None,
    port: int | None = None,
    scopes: list[str] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Run local loopback OAuth in Chrome and store channel refresh credentials."""
    ctx = ChannelContext.from_id(channel_id)
    client_path = ctx.youtube_client_creds_path
    if not client_path.exists():
        raise FileNotFoundError(f"Missing OAuth client config at {client_path}")

    client_info = inspect_client_config(client_path)
    target_scopes = scopes or list(DEFAULT_SCOPES)
    resolved_port = port if port is not None else client_info.suggested_port
    profiles = discover_chrome_profiles()

    if dry_run:
        return {
            "channel_id": ctx.channel_id,
            "client_path": str(client_path),
            "target_token_path": str(ctx.youtube_creds_path),
            "client_type": client_info.client_type,
            "has_localhost_redirect": client_info.has_localhost_redirect,
            "redirect_uris": client_info.redirect_uris,
            "resolved_port": resolved_port,
            "scopes": target_scopes,
            "chrome_profiles_found": len(profiles),
            "chrome_profiles": [
                {"directory": p.directory, "name": p.name, "email": p.email} for p in profiles
            ],
        }

    if client_info.client_type == "web" and not client_info.has_localhost_redirect:
        print(
            f"[WARN] {client_path} does not list http://localhost:{resolved_port}/ locally "
            f"(redirect_uris={client_info.redirect_uris}). Proceeding on http://localhost:{resolved_port}/ "
            "assuming it is saved in Google Cloud Console."
        )

    selected_profile = choose_chrome_profile(profiles, chrome_profile)
    browser_name: str | None = None
    if _chrome_binary_available() or shutil.which("open"):
        browser_name = "chrome-custom"
        webbrowser.register(browser_name, None, instance=ChromeProfileBrowser(selected_profile), preferred=True)

    flow = InstalledAppFlow.from_client_secrets_file(str(client_path), scopes=target_scopes)
    # Google's oauthlib raises if granted scope order/subset varies unless relaxed.
    os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")
    creds = flow.run_local_server(
        host="localhost",
        port=resolved_port,
        browser=browser_name,
        open_browser=True,
        access_type="offline",
        prompt="select_account consent",
        include_granted_scopes="true",
        authorization_prompt_message=(
            "\n[AUTH] Chrome opened for OAuth login. If you switched Chrome profiles, paste this URL:\n{url}\n"
        ),
        success_message="YouTube OAuth succeeded! You may close this Chrome tab and return to the terminal.",
    )

    if not creds.refresh_token:
        raise RuntimeError(
            "Google did not return a refresh_token. Re-run and make sure you approve consent (or revoke old app access first)."
        )

    write_channel_oauth_token(ctx.youtube_creds_path, creds)

    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    ch_items = yt.channels().list(part="snippet", mine=True).execute().get("items", [])
    channel_title = ch_items[0]["snippet"]["title"] if ch_items else "unknown"
    channel_handle = ch_items[0]["snippet"].get("customUrl", "") if ch_items else ""
    print(f"[AUTH] Saved {ctx.youtube_creds_path} (chmod 600) for {channel_title} ({channel_handle}).")
    return {
        "channel_id": ctx.channel_id,
        "token_path": str(ctx.youtube_creds_path),
        "youtube_title": channel_title,
        "youtube_handle": channel_handle,
        "scopes": list(creds.scopes or target_scopes),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Authorize a YouTube channel via local Chrome OAuth.")
    parser.add_argument("--channel", required=True, help="Channel ID under channels/<id>/")
    parser.add_argument("--chrome-profile", default=None, help="Chrome profile directory (e.g. 'Default', 'Profile 1')")
    parser.add_argument("--port", type=int, default=None, help="Localhost callback port (default: 0 Desktop, 8080 Web)")
    parser.add_argument("--scopes", nargs="+", default=None, help="Override OAuth scope URLs")
    parser.add_argument("--dry-run", action="store_true", help="Inspect OAuth client and Chrome profiles without logging in")
    args = parser.parse_args()

    result = run_channel_auth(
        channel_id=args.channel,
        chrome_profile=args.chrome_profile,
        port=args.port,
        scopes=args.scopes,
        dry_run=args.dry_run,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
