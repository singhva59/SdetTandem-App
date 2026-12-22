from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.pipeline.ingest_trends import (
    cluster_and_dedupe_topics,
    score_youtube_view_velocity,
)


class _FakeReq:
    def __init__(self, payload: dict):
        self._payload = payload

    def execute(self) -> dict:
        return self._payload


class _FakeSearchResource:
    def __init__(self, parent: "_FakeYouTube"):
        self.parent = parent

    def list(self, **kwargs):
        self.parent.search_calls += 1
        if self.parent.raise_on_search:
            raise RuntimeError("quotaExceeded")
        q = kwargs.get("q", "").lower()
        if "upi" in q or "fastag" in q:
            return _FakeReq({"items": [{"id": {"videoId": "vid_fast"}}]})
        return _FakeReq({"items": [{"id": {"videoId": "vid_slow"}}]})


class _FakeVideosResource:
    def __init__(self, parent: "_FakeYouTube"):
        self.parent = parent

    def list(self, **kwargs):
        self.parent.videos_calls += 1
        vid_id = kwargs.get("id", "")
        now = datetime.now(timezone.utc)
        if "vid_fast" in vid_id:
            return _FakeReq(
                {
                    "items": [
                        {
                            "id": "vid_fast",
                            "snippet": {
                                "title": "FASTag New Toll Rule Explained",
                                "publishedAt": (now - timedelta(hours=5)).isoformat().replace("+00:00", "Z"),
                            },
                            "statistics": {"viewCount": "250000"},
                        }
                    ]
                }
            )
        return _FakeReq(
            {
                "items": [
                    {
                        "id": "vid_slow",
                        "snippet": {
                            "title": "Minor Update",
                            "publishedAt": (now - timedelta(hours=40)).isoformat().replace("+00:00", "Z"),
                        },
                        "statistics": {"viewCount": "400"},
                    }
                ]
            }
        )


class _FakeYouTube:
    def __init__(self, raise_on_search: bool = False):
        self.search_calls = 0
        self.videos_calls = 0
        self.raise_on_search = raise_on_search

    def search(self):
        return _FakeSearchResource(self)

    def videos(self):
        return _FakeVideosResource(self)


def test_cluster_and_dedupe_filters_history_and_excluded_niche() -> None:
    now = datetime.now(timezone.utc)
    seen_url = "https://example.com/seen-story"
    seen_hash = hashlib.sha256(seen_url.encode("utf-8")).hexdigest()[:16]
    history = [
        {"headline": "Microsoft Azure global outage grounds 287 IndiGo flights across India", "url_hash": seen_hash},
    ]
    raw_items = [
        {
            "headline": "Microsoft Azure outage grounds IndiGo flights",
            "trend_query": "",
            "summary": "",
            "url": "https://example.com/other",
            "source": "RSS",
            "category": "tech",
            "authority": 9.0,
            "approx_traffic": 0,
            "published_at": now.isoformat(),
        },
        {
            "headline": "Seen URL Story",
            "trend_query": "",
            "summary": "",
            "url": seen_url,
            "source": "RSS",
            "category": "tech",
            "authority": 9.0,
            "approx_traffic": 0,
            "published_at": now.isoformat(),
        },
        {
            "headline": "Top 10 Bollywood Celebrity Wedding Highlights",
            "trend_query": "",
            "summary": "",
            "url": "https://example.com/bolly",
            "source": "RSS",
            "category": "india",
            "authority": 5.0,
            "approx_traffic": 50000,
            "published_at": now.isoformat(),
        },
        {
            "headline": "Al Ahli vs Al-Ettifaq Preview, Live Stream",
            "trend_query": "",
            "summary": "",
            "url": "https://example.com/football",
            "source": "Google Trends IN",
            "category": "india",
            "authority": 7.0,
            "approx_traffic": 200000,
            "published_at": now.isoformat(),
        },
        {
            "headline": "NHAI rolls out barrier-free FASTag ANPR tolling across highways",
            "trend_query": "FASTag ANPR tolling",
            "summary": "New automatic camera toll rules",
            "url": "https://example.com/fastag",
            "source": "PIB",
            "category": "policy",
            "authority": 10.0,
            "approx_traffic": 20000,
            "published_at": now.isoformat(),
        },
    ]

    clusters = cluster_and_dedupe_topics(raw_items, history, now=now)
    assert len(clusters) == 1
    assert "FASTag" in clusters[0]["headline"]


def test_score_youtube_view_velocity_ranks_high_velocity_and_caps_quota(tmp_path: Path) -> None:
    now = datetime.now(timezone.utc)
    candidates = [
        {
            "headline": f"Generic gadget release {i}",
            "trend_query": f"gadget release {i}",
            "base_score": 10.0 - i * 0.1,
        }
        for i in range(8)
    ]
    candidates[2] = {
        "headline": "NHAI FASTag barrier-free toll rule starts soon",
        "trend_query": "FASTag toll rule",
        "base_score": 9.5,
    }
    yt = _FakeYouTube()
    ranked, mode, quota = score_youtube_view_velocity(
        candidates,
        yt,
        max_yt_queries=20,  # should hard-cap at 5
        cache_dir=tmp_path / "cache",
        now=now,
    )
    assert mode == "youtube_view_velocity"
    assert yt.search_calls <= 5
    assert quota <= 505
    assert "FASTag" in ranked[0]["headline"]
    assert ranked[0]["yt_max_views"] == 250000
    assert ranked[0]["yt_top_velocity"] > 10000


def test_score_youtube_view_velocity_falls_back_on_error(tmp_path: Path) -> None:
    candidates = [
        {"headline": "RBI launches offline UPI limit update", "trend_query": "RBI UPI limit", "base_score": 11.0},
        {"headline": "Solar power capacity milestone", "trend_query": "solar milestone", "base_score": 7.0},
    ]
    yt = _FakeYouTube(raise_on_search=True)
    ranked, mode, quota = score_youtube_view_velocity(
        candidates,
        yt,
        max_yt_queries=4,
        cache_dir=tmp_path / "cache",
    )
    assert mode == "rss_trends_fallback"
    assert quota == 0
    assert ranked[0]["headline"].startswith("RBI")
    assert ranked[0]["final_score"] == 11.0


def test_loop_channel_keeps_science_and_viral_topics_and_dedupes_sibling(tmp_path: Path, monkeypatch) -> None:
    import json
    from src.pipeline.context import ChannelContext
    from src.pipeline.ingest_trends import ingest_channel_trends

    monkeypatch.chdir(tmp_path)
    daily_dir = tmp_path / "channels" / "trendinshortsdaily" / "state"
    daily_dir.mkdir(parents=True)
    (daily_dir / "published_history.json").write_text(
        json.dumps([{"headline": "Google Gemini Titanium Found 140 Hidden Flaws"}]),
        encoding="utf-8",
    )

    loop_dir = tmp_path / "channels" / "trendinshortsloop"
    (loop_dir / "state").mkdir(parents=True)
    (loop_dir / "feeds.yaml").write_text(
        "trends:\n  india_daily: ''\nfeeds: []\n",
        encoding="utf-8",
    )
    now = datetime.now(timezone.utc)
    monkeypatch.setattr("src.pipeline.ingest_trends.fetch_google_trends_india", lambda *a, **k: [])
    monkeypatch.setattr(
        "src.pipeline.ingest_trends.fetch_rss_stories",
        lambda *a, **k: [
            {
                "headline": "Google Gemini Titanium Found 140 Hidden Flaws",
                "trend_query": "",
                "summary": "",
                "url": "https://example.com/dup",
                "source": "RSS",
                "category": "tech",
                "authority": 9.0,
                "approx_traffic": 0,
                "published_at": now.isoformat(),
            },
            {
                "headline": "Why Ocean Water Is Salty While River Water Is Fresh",
                "trend_query": "why ocean water salty",
                "summary": "Science curiosity explanation",
                "url": "https://example.com/ocean",
                "source": "Google News Science",
                "category": "science",
                "authority": 6.0,
                "approx_traffic": 40000,
                "published_at": now.isoformat(),
            },
        ],
    )

    ctx = ChannelContext.from_id("trendinshortsloop")
    res = ingest_channel_trends(ctx, use_youtube=False)
    assert res["candidate_count"] == 1
    assert "Ocean Water" in res["candidates"][0]["headline"]

