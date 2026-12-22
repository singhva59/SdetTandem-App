from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any

import httpx

from src.pipeline.context import ChannelContext

WIKIMEDIA_UA = (
    os.getenv("WIKIMEDIA_USER_AGENT")
    or "TrendInShortsDailyBot/1.0 (https://github.com/trendinshortsdaily; contact@trendinshortsdaily.example)"
)
ALLOW_SHARE_ALIKE = os.getenv("ALLOW_CC_BY_SA", "false").lower() == "true"
BASE_ALLOWED_WM = ("public domain", "cc0", "cc by ", "cc-by-")
FORBIDDEN_WM_MARKERS = ("nc", "nd", "noncommercial", "noderivs", "fair use")


def strip_html(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text or "")).strip()


def is_permitted_wm_license(lic_short: str) -> bool:
    low = lic_short.lower()
    if any(bad in low for bad in FORBIDDEN_WM_MARKERS):
        return False
    if not ALLOW_SHARE_ALIKE and ("by-sa" in low or "share-alike" in low or "gfdl" in low):
        return False
    return any(ok in low for ok in BASE_ALLOWED_WM)


def pixabay_cached_search(
    client: httpx.Client,
    query: str,
    media_type: str,
    cache_dir: Path,
) -> dict[str, Any] | None:
    api_key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not api_key:
        return None
    cache_dir.mkdir(parents=True, exist_ok=True)
    key_hash = hashlib.sha256(f"{media_type}:{query.lower()}".encode()).hexdigest()[:16]
    cache_file = cache_dir / f"{key_hash}.json"
    if cache_file.exists() and (time.time() - cache_file.stat().st_mtime) < 86400:
        return json.loads(cache_file.read_text(encoding="utf-8"))
    endpoint = "https://pixabay.com/api/videos/" if media_type == "video" else "https://pixabay.com/api/"
    params: dict[str, Any] = {
        "key": api_key,
        "q": query[:90],
        "safesearch": "true",
        "per_page": 8,
        "lang": "en",
    }
    if media_type == "photo":
        params["orientation"] = "vertical"
        params["image_type"] = "photo"
    try:
        resp = client.get(endpoint, params=params, timeout=15.0)
        if resp.status_code == 200:
            data = resp.json()
            cache_file.write_text(json.dumps(data), encoding="utf-8")
            return data
    except Exception as exc:
        print(f"[WARN] Pixabay {media_type} query '{query}' failed: {exc}")
    return None


def search_wikimedia_image(client: httpx.Client, query: str) -> dict[str, str] | None:
    """Keyless Wikimedia Commons search with compliant User-Agent and strict commercial license filter."""
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": f"{query} filetype:bitmap",
        "gsrnamespace": "6",
        "gsrlimit": "8",
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": "1440",
        "format": "json",
    }
    try:
        resp = client.get(
            "https://commons.wikimedia.org/w/api.php",
            params=params,
            headers={"User-Agent": WIKIMEDIA_UA},
            timeout=15.0,
        )
        if resp.status_code != 200:
            return None
        pages = resp.json().get("query", {}).get("pages", {})
        for page in pages.values():
            infos = page.get("imageinfo") or []
            if not infos:
                continue
            info = infos[0]
            if info.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
                continue
            if int(info.get("width", 0)) < 720 or int(info.get("height", 0)) < 500:
                continue
            ext = info.get("extmetadata", {})
            lic_short = strip_html(ext.get("LicenseShortName", {}).get("value", ""))
            if not is_permitted_wm_license(lic_short):
                continue
            artist = strip_html(ext.get("Artist", {}).get("value", "Wikimedia Contributor"))[:60]
            download_url = info.get("thumburl") or info.get("url")
            if download_url:
                return {
                    "url": download_url,
                    "credit": f"Image: {artist} ({lic_short.upper()}) via Wikimedia Commons",
                    "provider": "wikimedia",
                }
    except Exception as exc:
        print(f"[WARN] Wikimedia search '{query}' failed: {exc}")
    return None


def download_file(client: httpx.Client, url: str, dest: Path, ua: str | None = None) -> Path:
    headers = {"User-Agent": ua} if ua else {}
    with client.stream("GET", url, headers=headers, timeout=30.0) as r:
        r.raise_for_status()
        with dest.open("wb") as fh:
            for chunk in r.iter_bytes(65536):
                fh.write(chunk)
    return dest


def build_manifest(
    script_path: Path = Path("work/script.json"),
    audio_meta_path: Path = Path("work/audio_meta.json"),
    media_dir: Path = Path("work/media"),
    cache_dir: Path = Path(".cache/pixabay"),
    manifest_path: Path = Path("work/manifest.json"),
) -> dict[str, Any]:
    script = json.loads(script_path.read_text(encoding="utf-8"))
    audio_meta = json.loads(audio_meta_path.read_text(encoding="utf-8"))
    media_dir.mkdir(parents=True, exist_ok=True)
    timings_by_idx = {t["scene_index"]: t for t in audio_meta["scene_timings"]}
    attributions: list[str] = []
    manifest_scenes: list[dict[str, Any]] = []
    used_urls: set[str] = set()

    with httpx.Client(follow_redirects=True) as client:
        for idx, scene in enumerate(script["scenes"]):
            timing = timings_by_idx[idx]
            mode = scene["visual_mode"]
            query = scene["visual_query"]
            asset_kind = "data_card"
            asset_path = ""
            credit = ""

            if mode == "local_image" and scene.get("local_asset"):
                cand = Path(scene["local_asset"])
                if not cand.is_absolute():
                    cand = media_dir / cand
                if cand.exists():
                    asset_kind = "image"
                    asset_path = str(cand.resolve())

            if asset_kind == "data_card" and mode == "wikimedia_editorial":
                wm = search_wikimedia_image(client, query)
                if wm and wm["url"] not in used_urls:
                    ext = ".png" if ".png" in wm["url"].lower() else ".jpg"
                    local = media_dir / f"scene_{idx:02d}{ext}"
                    try:
                        download_file(client, wm["url"], local, ua=WIKIMEDIA_UA)
                        asset_kind = "image"
                        asset_path = str(local.resolve())
                        credit = wm["credit"]
                        used_urls.add(wm["url"])
                    except Exception as exc:
                        print(f"[WARN] Wikimedia download failed for scene {idx}: {exc}")

            if asset_kind == "data_card" and mode in ("stock_video", "wikimedia_editorial"):
                vdata = pixabay_cached_search(client, query, "video", cache_dir)
                chosen_vid = None
                for hit in (vdata or {}).get("hits", []):
                    vids = hit.get("videos", {})
                    cand = vids.get("medium") or vids.get("large") or vids.get("small")
                    if cand and cand.get("url") and cand["url"] not in used_urls:
                        chosen_vid = (cand["url"], hit.get("user", "Pixabay"))
                        break
                if chosen_vid:
                    local = media_dir / f"scene_{idx:02d}.mp4"
                    try:
                        download_file(client, chosen_vid[0], local)
                        asset_kind = "video"
                        asset_path = str(local.resolve())
                        credit = f"Video by {chosen_vid[1]} via Pixabay"
                        used_urls.add(chosen_vid[0])
                    except Exception as exc:
                        print(f"[WARN] Pixabay video download failed: {exc}")
                elif mode == "stock_video":
                    # Keyless fallback to Wikimedia image when Pixabay key is not set
                    wm = search_wikimedia_image(client, query)
                    if wm and wm["url"] not in used_urls:
                        ext = ".png" if ".png" in wm["url"].lower() else ".jpg"
                        local = media_dir / f"scene_{idx:02d}{ext}"
                        try:
                            download_file(client, wm["url"], local, ua=WIKIMEDIA_UA)
                            asset_kind = "image"
                            asset_path = str(local.resolve())
                            credit = wm["credit"]
                            used_urls.add(wm["url"])
                        except Exception:
                            pass

            if credit and credit not in attributions:
                attributions.append(credit)

            manifest_scenes.append(
                {
                    "scene_index": idx,
                    "speaker": scene.get("speaker", ""),
                    "narration": scene["narration"],
                    "start_sec": timing["start_sec"],
                    "duration_sec": timing["duration_sec"],
                    "asset_kind": asset_kind,
                    "asset_path": asset_path,
                    "motion_effect": scene["motion_effect"],
                    "card_stat": scene.get("card_stat") or script["hook_kicker"],
                    "card_label": scene.get("card_label") or scene["narration"][:64],
                    "credit": credit,
                }
            )

    manifest = {
        "channel_id": script.get("channel_id", "trendinshortsdaily"),
        "channel_handle": script.get("channel_handle", "@trendinshortsdaily"),
        "fps": 30,
        "width": 1080,
        "height": 1920,
        "total_duration_sec": audio_meta["total_duration_sec"],
        "audio_path": audio_meta["master_audio_path"],
        "captions_path": audio_meta["captions_path"],
        "hook_kicker": script["hook_kicker"],
        "headline": script["story"]["headline"],
        "source_label": " / ".join(script["story"]["sources"][:2]),
        "accent_hex": script["archetype"]["accent_hex"],
        "thumbnail_headline": script["thumbnail_headline"],
        "youtube_title": script["youtube_title"],
        "youtube_description": script["youtube_description"],
        "tags": script["tags"],
        "attributions": attributions,
        "scenes": manifest_scenes,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[VISUALS] Built manifest with {len(manifest_scenes)} scenes ({len(attributions)} credited assets).")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Resolve scene visuals and build manifest.")
    parser.add_argument("--channel", default=None, help="Channel ID under channels/<id>/")
    parser.add_argument("--project", default=None, help="Project folder under channels/<id>/projects/<project>/")
    args = parser.parse_args()
    if args.channel or args.project:
        ctx = ChannelContext.from_id(args.channel, project=args.project)
        ctx.ensure_project_dirs()
        build_manifest(
            script_path=ctx.script_path,
            audio_meta_path=ctx.audio_meta_path,
            media_dir=ctx.media_dir,
            cache_dir=Path(".cache/pixabay"),
            manifest_path=ctx.manifest_path,
        )
    else:
        build_manifest()


if __name__ == "__main__":
    main()
