from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import feedparser
import httpx
import yaml

from src.pipeline.context import ChannelContext
from src.pipeline.publish_youtube import build_youtube_client

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have",
    "how", "in", "india", "indian", "into", "is", "it", "its", "may", "new", "news",
    "not", "now", "of", "on", "or", "over", "report", "reports", "says", "that",
    "the", "their", "this", "to", "today", "update", "updates", "what", "why", "will",
    "with", "you", "your", "amid", "after", "before", "soon", "here",
}

EXCLUDED_PATTERNS = (
    r"\b(?:top\s*\d+|news\s*wrap|morning\s*digest|daily\s*roundup|live\s*updates)\b",
    r"\b(?:bigg\s*boss|red\s*carpet|paparazzi|blind\s*item)\b",
    r"\b(?:passes\s*away|passed\s*away|found\s*dead|dies\s*at|died\s*at|funeral|obituary|suicide|murdered)\b",
    r"\b(?:death\s+toll|dead\s+bodies|mine\s+explosion|ndrf|killed\s+in|bodies\s+recovered)\b",
    r"\b(?:election\s*rally|seat\s*share|exit\s*poll|miracle\s*cure)\b",
    r"\b(?:live\s+stream|broadcasting\s+the\s+match|match\s+live|scorecard|innings|playing\s+xi|dax\s+forecast)\b",
    r"\bvs\.?\b.*\b(?:preview|live|highlights|match|ifl|ipl|isl|odi|t20)\b",
)

# Speculation-heavy headlines make poor scripts: the writer has no hard facts to
# ground claims in, so the source-grounded review rejects them. Down-rank, don't drop.
SPECULATIVE_PATTERNS = re.compile(
    r"\b(?:in\s+talks|sources?\s+say|exclusive|may\s+be|might|could\s+be|reportedly|"
    r"rumou?r|speculat\w*|eyeing|likely\s+to|set\s+to\s+consider)\b"
)

NICHE_BOOST_KEYWORDS = {
    "upi", "rbi", "npci", "dot", "trai", "sebi", "gst", "fastag", "metro", "rail",
    "railway", "airport", "flight", "indigo", "airlines", "jio", "airtel", "bsnl",
    "whatsapp", "telegram", "sim", "aadhaar", "pan", "cyber", "scam", "fraud", "ai",
    "cloud", "outage", "server", "ev", "isro", "5g", "bank", "fintech", "tax", "emi",
    "sip", "app", "rule", "ban", "fee", "charge", "toll", "telecom", "digital", "payment",
    "data", "privacy", "battery", "chip", "iphone", "android", "google", "microsoft",
    "software", "tech", "startup", "rupee", "economy", "inflation", "loan", "credit",
    "tariff", "nvidia", "openai", "cyberattack", "hack", "broadband", "satellite",
}

LOOP_BOOST_KEYWORDS = {
    "why", "how", "secret", "science", "space", "moon", "sun", "earth", "ocean",
    "water", "rain", "heat", "summer", "cold", "milk", "food", "sugar", "salt",
    "train", "rail", "metro", "flight", "airplane", "car", "road", "bridge", "gold",
    "coin", "electric", "power", "ac", "fan", "fridge", "lpg", "gas", "petrol",
    "plastic", "brain", "sleep", "eye", "heart", "animal", "bird", "viral",
    "design", "color", "sound", "light", "battery", "phone", "internet", "isro",
    "nasa", "climate", "weather", "river", "mountain", "human", "body", "india",
}

CHANNEL_TREND_PROFILES: dict[str, dict[str, Any]] = {
    "trendinshortsdaily": {
        "keywords": NICHE_BOOST_KEYWORDS,
        "base_categories": {"tech", "economy", "policy", "entertainment", "india"},
    },
    "trendinshortsloop": {
        "keywords": LOOP_BOOST_KEYWORDS,
        "base_categories": {"science", "viral", "india", "world", "money", "tech"},
    },
    "vaibhavsingh": {
        "keywords": {
            "ai", "llm", "gpt", "openai", "gemini", "claude", "anthropic", "meta",
            "llama", "deepseek", "mistral", "groq", "nvidia", "gpu", "npu", "tpu",
            "chip", "agent", "agents", "agentic", "model", "models", "reasoning",
            "benchmark", "open", "weights", "multimodal", "voice", "video", "sora",
            "veo", "copilot", "cursor", "coding", "robot", "robotics", "automation",
            "artificial", "intelligence", "neural", "transformer", "rag", "mcp",
            "api", "startup", "google", "microsoft", "apple", "tesla", "india",
            "cyber", "privacy", "data", "cloud", "quantum", "tech", "software",
        },
        "base_categories": {"ai", "tech", "science", "economy"},
    },
}


def tokenize_headline(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words if len(w) >= 2 and w not in STOPWORDS}


def parse_approx_traffic(raw: str) -> int:
    cleaned = (raw or "").strip().upper().replace(",", "").replace("+", "")
    if not cleaned:
        return 0
    mult = 1
    if cleaned.endswith("K"):
        mult = 1_000
        cleaned = cleaned[:-1]
    elif cleaned.endswith("M"):
        mult = 1_000_000
        cleaned = cleaned[:-1]
    try:
        return int(float(cleaned) * mult)
    except ValueError:
        return 0


def parse_entry_timestamp(entry: Any) -> datetime:
    if getattr(entry, "published_parsed", None):
        return datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
    if getattr(entry, "updated_parsed", None):
        return datetime(*entry.updated_parsed[:6], tzinfo=timezone.utc)
    raw = str(entry.get("published") or entry.get("updated") or "").strip()
    if raw:
        try:
            dt = parsedate_to_datetime(raw)
            return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            pass
    return datetime.now(timezone.utc)


def clean_headline_title(title: str) -> str:
    # Google News titles commonly end with " - Publisher Name"
    cleaned = re.sub(r"\s+-\s+[^-]{2,50}$", "", (title or "").strip())
    return re.sub(r"\s+", " ", cleaned).strip()


def is_excluded_by_niche(title: str, summary: str = "") -> bool:
    combined = f"{title} {summary}".lower()
    return any(re.search(pat, combined) for pat in EXCLUDED_PATTERNS)


def compute_niche_boost(
    title: str,
    summary: str = "",
    category: str = "",
    channel_id: str = "trendinshortsdaily",
) -> tuple[int, float]:
    profile = CHANNEL_TREND_PROFILES.get(channel_id, CHANNEL_TREND_PROFILES["trendinshortsdaily"])
    tokens = tokenize_headline(f"{title} {summary}")
    hits = len(tokens & profile["keywords"])
    cat_bonus = 1.5 if category in profile["base_categories"] else 0.5
    return hits, min(6.0, hits * 1.4) + cat_bonus


def decode_news_url(url: str) -> str:
    if not url or "news.google.com" not in url:
        return url
    try:
        from googlenewsdecoder import new_decoderv1

        decoded = new_decoderv1(url, interval=None)
        if isinstance(decoded, dict) and decoded.get("status") and decoded.get("decoded_url"):
            return str(decoded["decoded_url"])
    except Exception:
        pass
    return url


def fetch_google_trends_india(url: str, client: httpx.Client) -> list[dict[str, Any]]:
    if not url:
        return []
    items: list[dict[str, Any]] = []
    try:
        resp = client.get(url, timeout=15.0, headers={"User-Agent": "TrendInShortsDailyBot/1.0"})
        resp.raise_for_status()
        parsed = feedparser.parse(resp.text)
        for entry in parsed.entries[:25]:
            title = str(entry.get("title") or "").strip()
            if not title:
                continue
            traffic = parse_approx_traffic(str(entry.get("ht_approx_traffic") or ""))
            news_title = str(entry.get("ht_news_item_title") or "").strip()
            headline = clean_headline_title(news_title or title)
            items.append(
                {
                    "headline": headline,
                    "trend_query": title,
                    "summary": re.sub(r"<[^>]+>", " ", str(entry.get("summary") or "")).strip(),
                    "url": str(entry.get("ht_news_item_url") or entry.get("link") or ""),
                    "source": "Google Trends IN",
                    "category": "india",
                    "authority": 4.0,
                    "approx_traffic": traffic,
                    "is_google_news": False,
                    "published_at": parse_entry_timestamp(entry).isoformat(),
                }
            )
    except Exception as exc:
        print(f"[WARN] Google Trends fetch failed: {exc}")
    return items


def fetch_rss_stories(feeds_cfg: dict[str, Any], client: httpx.Client, per_feed_limit: int = 12) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for feed in feeds_cfg.get("feeds", []):
        url = str(feed.get("url") or "").strip()
        if not url:
            continue
        try:
            resp = client.get(url, timeout=15.0, headers={"User-Agent": "TrendInShortsDailyBot/1.0"})
            resp.raise_for_status()
            parsed = feedparser.parse(resp.text)
            for entry in parsed.entries[:per_feed_limit]:
                raw_title = str(entry.get("title") or "").strip()
                headline = clean_headline_title(raw_title)
                if not headline:
                    continue
                summary = re.sub(r"<[^>]+>", " ", str(entry.get("summary") or "")).strip()
                items.append(
                    {
                        "headline": headline,
                        "trend_query": "",
                        "summary": summary[:400],
                        "url": str(entry.get("link") or ""),
                        "source": str(feed.get("name") or "RSS"),
                        "category": str(feed.get("category") or "india"),
                        "authority": float(feed.get("authority") or 4.0),
                        "approx_traffic": 0,
                        "is_google_news": bool(feed.get("is_google_news", False)),
                        "published_at": parse_entry_timestamp(entry).isoformat(),
                    }
                )
        except Exception as exc:
            print(f"[WARN] RSS feed '{feed.get('name', url)}' failed: {exc}")
    return items


def _is_similar_headline(tokens_a: set[str], tokens_b: set[str]) -> bool:
    if not tokens_a or not tokens_b:
        return False
    overlap = len(tokens_a & tokens_b)
    if overlap >= 3:
        return True
    union = len(tokens_a | tokens_b)
    return (overlap / union) >= 0.48 if union else False


def _load_history_entries(ctx: ChannelContext) -> list[dict[str, Any]]:
    if not ctx.history_path.exists():
        return []
    try:
        data = json.loads(ctx.history_path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _load_existing_project_tokens(ctx: ChannelContext) -> list[set[str]]:
    proj_root = ctx.channel_dir / "projects"
    if not proj_root.exists():
        return []
    sets: list[set[str]] = []
    for pdir in proj_root.iterdir():
        if not pdir.is_dir():
            continue
        slug = re.sub(r"^\d{8}_", "", pdir.name).replace("-", " ")
        toks = tokenize_headline(slug)
        if toks:
            sets.append(toks)
    return sets


def cluster_and_dedupe_topics(
    raw_items: list[dict[str, Any]],
    history_entries: list[dict[str, Any]],
    project_token_sets: list[set[str]] | None = None,
    now: datetime | None = None,
    *,
    channel_id: str = "trendinshortsdaily",
) -> list[dict[str, Any]]:
    now = now or datetime.now(timezone.utc)
    hist_hashes = {str(h.get("url_hash", "")).strip() for h in history_entries if h.get("url_hash")}
    hist_token_sets: list[set[str]] = [
        tokenize_headline(str(h.get("headline", "")) + " " + " ".join(h.get("keywords", [])))
        for h in history_entries
    ]
    if project_token_sets:
        hist_token_sets.extend(project_token_sets)

    dropped = {
        "excluded_niche": 0,
        "duplicate_hash": 0,
        "too_short": 0,
        "duplicate_title": 0,
        "stale_72h": 0,
        "off_category": 0,
    }
    clusters: list[dict[str, Any]] = []
    for item in raw_items:
        headline = item["headline"]
        if is_excluded_by_niche(headline, item.get("summary", "")):
            dropped["excluded_niche"] += 1
            continue

        canonical_url = item.get("url", "")
        url_hash = hashlib.sha256(canonical_url.encode("utf-8")).hexdigest()[:16] if canonical_url else ""
        if url_hash and url_hash in hist_hashes:
            dropped["duplicate_hash"] += 1
            continue

        tokens = tokenize_headline(headline)
        if len(tokens) < 2:
            dropped["too_short"] += 1
            continue
        if any(_is_similar_headline(tokens, htok) for htok in hist_token_sets):
            dropped["duplicate_title"] += 1
            continue

        pub_dt = datetime.fromisoformat(item["published_at"])
        age_hours = max(0.5, (now - pub_dt).total_seconds() / 3600.0)
        if age_hours > 72.0:
            dropped["stale_72h"] += 1
            continue

        matched_cluster = None
        for cl in clusters:
            if _is_similar_headline(tokens, cl["_tokens"]):
                matched_cluster = cl
                break

        traffic_score = min(2.0, math.log10(max(10, item["approx_traffic"])) * 0.6) if item["approx_traffic"] > 0 else 0.0
        recency_score = max(0.0, 5.0 - (age_hours / 12.0))
        niche_hits, niche_score = compute_niche_boost(
            headline, item.get("summary", ""), item.get("category", ""), channel_id=channel_id
        )
        profile = CHANNEL_TREND_PROFILES.get(channel_id, CHANNEL_TREND_PROFILES["trendinshortsdaily"])
        if item.get("category", "india") not in profile["base_categories"] and niche_hits == 0:
            dropped["off_category"] += 1
            continue
        item_base = item["authority"] * 0.6 + traffic_score + recency_score + niche_score
        if item.get("source") == "Google Trends IN" and niche_hits == 0:
            item_base -= 3.0
        if SPECULATIVE_PATTERNS.search(headline.lower()):
            item_base -= 2.0

        if matched_cluster is None:
            clusters.append(
                {
                    "headline": headline,
                    "trend_query": item.get("trend_query") or " ".join(sorted(tokens)[:5]),
                    "summary": item.get("summary", ""),
                    "url": canonical_url,
                    "url_hash": url_hash,
                    "is_google_news": item.get("is_google_news", False),
                    "category": item.get("category", "india"),
                    "sources": [item["source"]],
                    "approx_traffic": item["approx_traffic"],
                    "published_at": item["published_at"],
                    "base_score": round(item_base, 3),
                    "_tokens": set(tokens),
                }
            )
        else:
            if item["source"] not in matched_cluster["sources"]:
                matched_cluster["sources"].append(item["source"])
                matched_cluster["base_score"] = round(matched_cluster["base_score"] + 1.5, 3)
            matched_cluster["approx_traffic"] = max(matched_cluster["approx_traffic"], item["approx_traffic"])
            if item.get("trend_query") and not matched_cluster.get("trend_query"):
                matched_cluster["trend_query"] = item["trend_query"]
            matched_cluster["_tokens"] |= tokens

    for cl in clusters:
        cl.pop("_tokens", None)
    clusters.sort(key=lambda c: c["base_score"], reverse=True)
    print(f"[DISCOVER] Filtered drops: {dropped} -> {len(clusters)} unique clusters")
    return clusters


def _build_search_query(cluster: dict[str, Any]) -> str:
    raw = cluster.get("trend_query") or cluster["headline"]
    words = re.findall(r"[A-Za-z0-9₹]+", raw)
    kept = [w for w in words if w.lower() not in STOPWORDS]
    return " ".join((kept or words)[:6])


def score_youtube_view_velocity(
    candidates: list[dict[str, Any]],
    youtube: Any | None,
    *,
    max_yt_queries: int = 4,
    cache_dir: Path = Path(".cache/yt_trends"),
    cache_ttl_sec: int = 4 * 3600,
    now: datetime | None = None,
) -> tuple[list[dict[str, Any]], str, int]:
    now = now or datetime.now(timezone.utc)
    capped_queries = min(max(0, max_yt_queries), 5)
    if youtube is None or capped_queries == 0:
        for cand in candidates:
            cand["yt_max_views"] = 0
            cand["yt_top_velocity"] = 0.0
            cand["yt_total_views"] = 0
            cand["yt_sample_titles"] = []
            cand["final_score"] = cand["base_score"]
        return candidates, "rss_trends_only", 0

    cache_dir.mkdir(parents=True, exist_ok=True)
    published_after = (now - timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M:%SZ")
    yt_queries_used = 0
    quota_units = 0
    scoring_mode = "youtube_view_velocity"

    for cand in candidates[:capped_queries]:
        query = _build_search_query(cand)
        if not query:
            continue
        cache_key = hashlib.sha256(f"{query.lower()}|{published_after[:13]}".encode("utf-8")).hexdigest()[:16]
        cache_file = cache_dir / f"{cache_key}.json"
        vid_items: list[dict[str, Any]] | None = None

        if cache_file.exists() and (time.time() - cache_file.stat().st_mtime) < cache_ttl_sec:
            vid_items = json.loads(cache_file.read_text(encoding="utf-8"))
        else:
            try:
                sresp = (
                    youtube.search()
                    .list(
                        part="snippet",
                        q=query,
                        type="video",
                        regionCode="IN",
                        order="viewCount",
                        publishedAfter=published_after,
                        maxResults=8,
                    )
                    .execute()
                )
                yt_queries_used += 1
                quota_units += 100
                vid_ids = [
                    it["id"]["videoId"]
                    for it in sresp.get("items", [])
                    if it.get("id", {}).get("videoId")
                ]
                if vid_ids:
                    vresp = (
                        youtube.videos()
                        .list(part="statistics,snippet,contentDetails", id=",".join(vid_ids))
                        .execute()
                    )
                    quota_units += 1
                    vid_items = vresp.get("items", [])
                else:
                    vid_items = []
                cache_file.write_text(json.dumps(vid_items, ensure_ascii=False), encoding="utf-8")
            except Exception as exc:
                print(f"[WARN] YouTube velocity query '{query}' failed: {exc}")
                scoring_mode = "rss_trends_fallback"
                vid_items = []
                break

        velocities: list[float] = []
        views_list: list[int] = []
        sample_titles: list[str] = []
        for v in vid_items or []:
            stats = v.get("statistics", {})
            snip = v.get("snippet", {})
            views = int(stats.get("viewCount", 0) or 0)
            pub_raw = str(snip.get("publishedAt") or "").replace("Z", "+00:00")
            try:
                v_pub = datetime.fromisoformat(pub_raw)
                age_h = max(1.0, (now - v_pub).total_seconds() / 3600.0)
            except Exception:
                age_h = 24.0
            views_list.append(views)
            velocities.append(views / age_h)
            if snip.get("title"):
                sample_titles.append(str(snip["title"]))

        yt_max_views = max(views_list) if views_list else 0
        yt_top_vel = max(velocities) if velocities else 0.0
        yt_total = sum(sorted(views_list, reverse=True)[:5])
        vel_score = math.log10(max(1.0, yt_top_vel)) * 3.0 if yt_top_vel > 0 else 0.0
        vol_score = math.log10(max(1, yt_max_views)) * 1.2 if yt_max_views > 0 else 0.0

        cand["search_query"] = query
        cand["yt_max_views"] = yt_max_views
        cand["yt_top_velocity"] = round(yt_top_vel, 1)
        cand["yt_total_views"] = yt_total
        cand["yt_sample_titles"] = sample_titles[:3]
        cand["final_score"] = round(cand["base_score"] + vel_score + vol_score, 3)

    for cand in candidates:
        if "final_score" not in cand:
            cand["yt_max_views"] = 0
            cand["yt_top_velocity"] = 0.0
            cand["yt_total_views"] = 0
            cand["yt_sample_titles"] = []
            cand["final_score"] = cand["base_score"]

    candidates.sort(key=lambda c: c["final_score"], reverse=True)
    return candidates, scoring_mode, quota_units


def _mock_trends_payload(ctx: ChannelContext) -> dict[str, Any]:
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "channel_id": ctx.channel_id,
        "scoring_mode": "mock",
        "yt_quota_units_est": 0,
        "raw_item_count": 1,
        "candidate_count": 1,
        "candidates": [
            {
                "cluster_id": "mock-metro-tech",
                "headline": "India Digital Infrastructure Update: Mock Smoke Test Topic",
                "summary": "Deterministic zero-API mock topic used to verify Remotion rendering and QA without external calls.",
                "category": "tech",
                "sources": ["Mock Fixture"],
                "url": "https://example.com/mock-metro-tech",
                "canonical_url": "https://example.com/mock-metro-tech",
                "url_hash": "mock000000000001",
                "is_google_news": False,
                "base_score": 100.0,
                "yt_max_views": 0,
                "yt_top_velocity": 0.0,
                "yt_total_views": 0,
                "yt_sample_titles": [],
                "final_score": 100.0,
            }
        ],
    }


def ingest_channel_trends(
    ctx: ChannelContext,
    *,
    use_youtube: bool = True,
    max_yt_queries: int = 4,
    out_path: Path | None = None,
    decode_top_urls: bool = True,
    mock_ai: bool = False,
) -> dict[str, Any]:
    if mock_ai:
        payload = _mock_trends_payload(ctx)
        if out_path is not None:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return payload

    feeds_cfg = yaml.safe_load(ctx.feeds_cfg_path.read_text(encoding="utf-8")) or {}
    trends_url = str(feeds_cfg.get("trends", {}).get("india_daily") or "").strip()

    raw_items: list[dict[str, Any]] = []
    raw_counts: dict[str, int] = {}
    with httpx.Client(follow_redirects=True) as client:
        if trends_url:
            trends_items = fetch_google_trends_india(trends_url, client)
            raw_counts["Google Trends IN"] = len(trends_items)
            raw_items.extend(trends_items)
        rss_items = fetch_rss_stories(feeds_cfg, client)
        for it in rss_items:
            src = str(it.get("source") or "RSS")
            raw_counts[src] = raw_counts.get(src, 0) + 1
        raw_items.extend(rss_items)
    print(f"[DISCOVER] Fetched {len(raw_items)} raw items: {raw_counts}")

    history = _load_history_entries(ctx)
    channels_root = ctx.channel_dir.parent
    if channels_root.exists():
        for sibling_hist in channels_root.glob("*/state/published_history.json"):
            if sibling_hist.parent.parent != ctx.channel_dir:
                try:
                    sib_data = json.loads(sibling_hist.read_text(encoding="utf-8"))
                    if isinstance(sib_data, list):
                        history.extend(sib_data)
                except Exception:
                    pass
    proj_tokens = _load_existing_project_tokens(ctx)
    clusters = cluster_and_dedupe_topics(
        raw_items, history, project_token_sets=proj_tokens, channel_id=ctx.channel_id
    )

    yt_client = None
    if use_youtube:
        try:
            yt_client = build_youtube_client(ctx)
        except Exception as exc:
            print(f"[WARN] YouTube client unavailable ({exc}); falling back to RSS/Trends.")

    ranked, scoring_mode, quota_units = score_youtube_view_velocity(
        clusters,
        yt_client,
        max_yt_queries=max_yt_queries,
    )
    print(
        f"[DISCOVER] Clustered={len(clusters)} scoring_mode={scoring_mode} "
        f"yt_quota_est={quota_units}"
    )
    for rank, cand in enumerate(ranked[:10], start=1):
        print(
            f"[DISCOVER]   #{rank} final={cand.get('final_score', 0):.2f} "
            f"base={cand.get('base_score', 0):.2f} yt_max={cand.get('yt_max_views', 0)} "
            f"vel={cand.get('yt_top_velocity', 0):.1f}/hr cat={cand.get('category', '')} "
            f"| {cand.get('headline', '')} [{', '.join(cand.get('sources') or [])}]"
        )
    top_candidates = ranked[:10]
    if decode_top_urls:
        for cand in top_candidates:
            if cand.get("is_google_news") and cand.get("url"):
                decoded = decode_news_url(cand["url"])
                cand["canonical_url"] = decoded
                cand["url_hash"] = hashlib.sha256(decoded.encode("utf-8")).hexdigest()[:16]
            else:
                cand["canonical_url"] = cand.get("url", "")

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "channel_id": ctx.channel_id,
        "scoring_mode": scoring_mode,
        "yt_quota_units_est": quota_units,
        "raw_item_count": len(raw_items),
        "candidate_count": len(top_candidates),
        "candidates": top_candidates,
    }
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Discover & rank high-velocity trending topics for a channel.")
    parser.add_argument("--channel", default="trendinshortsdaily", help="Channel ID under channels/<id>/")
    parser.add_argument("--max-yt-queries", type=int, default=4, help="Max YouTube search queries (capped at 5).")
    parser.add_argument("--no-youtube", action="store_true", help="Skip YouTube Data API view-velocity scoring.")
    parser.add_argument("--mock-ai", action="store_true", help="Return offline mock topic fixture (0 API/network calls).")
    parser.add_argument("--dry-run", action="store_true", help="Print summary without writing default output file.")
    parser.add_argument("--out", default="", help="Optional JSON output path.")
    args = parser.parse_args()

    ctx = ChannelContext.from_id(args.channel)
    out_path = Path(args.out) if args.out else (None if args.dry_run else (ctx.channel_dir / "state" / "topic_candidates.json"))
    result = ingest_channel_trends(
        ctx,
        use_youtube=not args.no_youtube,
        max_yt_queries=args.max_yt_queries,
        out_path=out_path,
        mock_ai=args.mock_ai,
    )
    print(
        f"[TRENDS] channel={result['channel_id']} mode={result['scoring_mode']} "
        f"raw={result['raw_item_count']} candidates={result['candidate_count']} "
        f"yt_quota_est={result['yt_quota_units_est']}"
    )
    for idx, c in enumerate(result["candidates"][:5], start=1):
        print(
            f"  #{idx} score={c['final_score']} (base={c['base_score']}, yt_max={c['yt_max_views']}, "
            f"vel={c['yt_top_velocity']}/hr) | {c['headline']} [{', '.join(c['sources'])}]"
        )


if __name__ == "__main__":
    main()
