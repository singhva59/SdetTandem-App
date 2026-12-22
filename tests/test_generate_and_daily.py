from __future__ import annotations

import base64
import io
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from PIL import Image

from src.pipeline.context import ChannelContext
from src.pipeline.env_loader import load_project_env, load_secret_value
from src.pipeline.generate_script import (
    GeneratedScript,
    audit_acronyms_for_tts,
    generate_script_for_topic,
    validate_script_for_channel,
)
from src.pipeline.generate_visuals import generate_scene_images
from src.pipeline.run_daily import (
    find_pending_comment_project,
    post_comment_for_today,
    resolve_publish_at_ist,
    run_daily_pipeline,
    run_daily_stage,
)


def test_generated_script_normalizes_slug_and_strips_shorts_tag() -> None:
    scenes = [
        {
            "speaker": "curious" if i % 2 == 0 else "explainer",
            "narration": f"Wait! क्या नया FASTag rule आपकी गाड़ी को toll पर बिना रुके निकाल देगा {i}?",
            "caption_en": f"Line {i} testing English",
            "visual_query": "Metro Tech 2D editorial illustration cool blue teal",
            "motion_effect": "zoom_in",
        }
        for i in range(8)
    ]
    model = GeneratedScript(
        slug="FASTag ANPR Toll!!",
        thumbnail_headline="**TOLL GAYA!**",
        youtube_title="FASTag Band Hone Wala Hai? #shorts #shortsfeed",
        youtube_description="Naya ANPR toll system kaise kaam karta hai aur aapke FASTag par kya asar hoga.\n\n#FASTag #IndiaTech",
        tags=["FASTag", "ANPR toll", "NHAI", "India highway", "tech news"],
        pinned_comment="Kya barrier-free tolling se jam kam hoga?",
        story_headline="NHAI rolls out barrier-free ANPR tolling",
        scenes=scenes,
    )
    assert model.slug == "fastag-anpr-toll"
    assert model.thumbnail_headline == "TOLL GAYA!"
    assert "#shorts" not in model.youtube_title.lower()
    assert len(model.youtube_title) <= 95


def test_audit_acronyms_for_tts_normalizes_unmapped_and_rupee_without_touching_captions() -> None:
    scenes = [
        {
            "speaker": "curious",
            "narration": "क्या UPI और RCE से ₹500 कटेंगे?",
            "caption_en": "Will UPI and RCE cost ₹500?",
        }
    ]
    audited = audit_acronyms_for_tts(scenes, pronunciation_map={"UPI": "यू पी आई"})
    assert audited[0]["caption_en"] == "Will UPI and RCE cost ₹500?"
    assert "500 रुपये" in audited[0]["tts_narration"]
    assert "आर सी ई" in audited[0]["tts_narration"]
    assert "UPI" in audited[0]["tts_narration"]  # handled by synthesize_tts pronunciation_map


def test_generate_scene_images_saves_1080x1920_and_fails_closed(tmp_path: Path, monkeypatch) -> None:
    ch_dir = tmp_path / "channels" / "trendinshortsdaily"
    proj_dir = ch_dir / "projects" / "20261215_test"
    proj_dir.mkdir(parents=True)
    (ch_dir / "channel.yaml").write_text("channel:\n  rubric:\n    lead_character_style: Metro Tech\n", encoding="utf-8")
    (proj_dir / "script.json").write_text(
        json.dumps(
            {
                "scenes": [
                    {"visual_query": "Metro Tech server rack"},
                    {"visual_query": "Metro Tech airport board"},
                ]
            }
        ),
        encoding="utf-8",
    )
    ctx = ChannelContext("trendinshortsdaily", ch_dir, proj_dir, "20261215_test")

    buf = io.BytesIO()
    Image.new("RGB", (768, 1344), (20, 60, 120)).save(buf, format="PNG")
    png_bytes = buf.getvalue()

    class _Inline:
        def __init__(self, data):
            self.data = data

    class _Part:
        def __init__(self, data):
            self.inline_data = _Inline(data)

    class _Resp:
        def __init__(self, data):
            self.candidates = [type("C", (), {"content": type("Ct", (), {"parts": [_Part(data)]})()})()]

    class _ModelsOk:
        def generate_content(self, **kwargs):
            return _Resp(png_bytes)

    client_ok = type("ClientOk", (), {"models": _ModelsOk()})()
    paths = generate_scene_images(ctx, client=client_ok)
    assert len(paths) == 2
    for p in paths:
        with Image.open(p) as im:
            assert im.size == (1080, 1920)
            assert im.format == "JPEG"

    # Fail closed on empty image payload (isolated from live env fallback)
    monkeypatch.setattr("src.pipeline.generate_visuals.time.sleep", lambda s: None)
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)

    class _ModelsBad:
        def generate_content(self, **kwargs):
            return type("RespBad", (), {"candidates": []})()

    client_bad = type("ClientBad", (), {"models": _ModelsBad()})()
    with pytest.raises(RuntimeError, match="Failed generating scene"):
        generate_scene_images(ctx, client=client_bad, overwrite=True, provider="gemini")


def test_visual_prompt_is_topic_first_with_optional_character_continuity() -> None:
    from src.pipeline.generate_visuals import build_visual_prompt

    with_chars = build_visual_prompt(
        "Kabir watches Meera switch off a ceiling fan",
        "topic-adaptive 2D editorial illustration",
        0,
        character_specs={
            "Kabir": "playful guesser in a mustard hoodie",
            "Meera": "observant proof-taker in a sage overshirt",
        },
    )
    assert "mustard hoodie" in with_chars
    assert "sage overshirt" in with_chars
    assert "tailored to the topic" in with_chars
    assert "do not force a fixed desk" in with_chars
    assert "opening hero frame" in with_chars

    topic_only = build_visual_prompt(
        "Macro cross-section of a ceiling fan motor turning smoothly",
        "topic-adaptive 2D editorial illustration",
        2,
        character_specs={
            "Kabir": "playful guesser in a mustard hoodie",
            "Meera": "observant proof-taker in a sage overshirt",
        },
    )
    assert "Character continuity:" not in topic_only
    assert "mustard hoodie" not in topic_only
    assert "NO text, NO numbers" in topic_only


def test_resolve_publish_at_ist_same_day_and_past_slot_guard() -> None:
    # 10:00 UTC == 15:30 IST -> same day 20:00 IST == 14:30:00Z
    morning_utc = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
    assert resolve_publish_at_ist(20, 0, now_utc=morning_utc) == "2026-12-16T14:30:00Z"

    # 14:31 UTC == 20:01 IST -> fails unless allow_next_day=True
    late_utc = datetime(2026, 12, 16, 14, 31, tzinfo=timezone.utc)
    with pytest.raises(ValueError, match="already past"):
        resolve_publish_at_ist(20, 0, allow_next_day=False, now_utc=late_utc)
    assert resolve_publish_at_ist(20, 0, allow_next_day=True, now_utc=late_utc) == "2026-12-17T14:30:00Z"


def test_run_daily_pipeline_requires_auto_scheduled_and_runs_dry_run(tmp_path: Path, monkeypatch) -> None:
    with pytest.raises(ValueError, match="--auto-scheduled"):
        run_daily_pipeline("trendinshortsdaily", privacy="scheduled", auto_scheduled=False)

    monkeypatch.chdir(tmp_path)
    ch_dir = tmp_path / "channels" / "trendinshortsdaily"
    ch_dir.mkdir(parents=True)
    (ch_dir / "channel.yaml").write_text(
        "channel:\n  id: trendinshortsdaily\n  handle: '@trendinshortsdaily'\n  rubric:\n    target_duration_max: 35\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(
        "src.pipeline.run_daily.ingest_channel_trends",
        lambda *a, **k: {"candidates": [{"headline": "Test AI Topic", "sources": ["RSS"]}]},
    )
    monkeypatch.setattr(
        "src.pipeline.run_daily._generate_reviewed_script",
        lambda *a, **k: ({
            "story": {"slug": "test-ai-topic", "cluster_id": ""},
            "scenes": [{"speaker": "curious", "narration": "Wait! AI test?", "caption_en": "Wait! AI test?"}],
        }, {"status": "skipped", "skipped": True, "passed": False}),
    )
    monkeypatch.setattr("src.pipeline.run_daily.run_gate1", lambda c, **k: {"total_duration_sec": 28.0})
    monkeypatch.setattr("src.pipeline.run_daily.generate_scene_images", lambda *a, **k: [])
    monkeypatch.setattr("src.pipeline.run_daily.run_gate2", lambda c: None)
    monkeypatch.setattr("src.pipeline.run_daily.run_gate4", lambda c: (c.work_dir / "renders" / "x.mp4", c.work_dir / "thumbnail.jpg"))
    monkeypatch.setattr("src.pipeline.run_daily.validate_project_qa", lambda *a, **k: {"passed": True, "errors": []})
    monkeypatch.setattr("src.pipeline.run_daily.run_gate5", lambda c, **k: {"status": "dry_run", "privacy": "dry_run", "url": ""})
    monkeypatch.setattr("src.pipeline.run_daily._dispatch_preview", lambda c, p: None)

    res = run_daily_pipeline("trendinshortsdaily", privacy="dry_run", skip_vision_qa=True)
    assert res["status"] == "dry_run"
    assert res["project"].endswith("_test-ai-topic")


def test_run_daily_pipeline_fails_closed_on_qa_and_notifies(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    ch_dir = tmp_path / "channels" / "trendinshortsdaily"
    ch_dir.mkdir(parents=True)
    (ch_dir / "channel.yaml").write_text(
        "channel:\n  id: trendinshortsdaily\n  handle: '@trendinshortsdaily'\n  rubric:\n    target_duration_max: 35\n",
        encoding="utf-8",
    )

    events = {"upload_called": False, "failure_notified": False}
    monkeypatch.setattr(
        "src.pipeline.run_daily.ingest_channel_trends",
        lambda *a, **k: {"candidates": [{"headline": "Test AI Topic", "sources": ["RSS"]}]},
    )
    monkeypatch.setattr(
        "src.pipeline.run_daily._generate_reviewed_script",
        lambda *a, **k: ({
            "story": {"slug": "fail-qa-topic", "cluster_id": ""},
            "scenes": [{"speaker": "curious", "narration": "Wait?", "caption_en": "Wait?"}],
        }, {"status": "skipped", "skipped": True, "passed": False}),
    )
    monkeypatch.setattr("src.pipeline.run_daily.run_gate1", lambda c, **k: {"total_duration_sec": 28.0})
    monkeypatch.setattr("src.pipeline.run_daily.generate_scene_images", lambda *a, **k: [])
    monkeypatch.setattr("src.pipeline.run_daily.run_gate2", lambda c: None)
    monkeypatch.setattr("src.pipeline.run_daily.run_gate4", lambda c: (c.work_dir / "renders" / "x.mp4", c.work_dir / "thumbnail.jpg"))
    monkeypatch.setattr("src.pipeline.run_daily.validate_project_qa", lambda *a, **k: {"passed": False, "errors": ["data_card found"]})
    monkeypatch.setattr("src.pipeline.run_daily.run_gate5", lambda *a, **k: events.__setitem__("upload_called", True) or {})
    monkeypatch.setattr("src.pipeline.run_daily.notify_failure", lambda *a, **k: events.__setitem__("failure_notified", True))

    with pytest.raises(RuntimeError, match="Daily pipeline failed"):
        run_daily_pipeline("trendinshortsdaily", privacy="dry_run", skip_vision_qa=True)

    assert events["upload_called"] is False
    assert events["failure_notified"] is True


def test_env_loader_reads_dotenv_without_overriding_existing_env(tmp_path: Path, monkeypatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text('SARVAM_API_KEY="from_dotenv"\nCLOUDFLARE_ACCOUNT_ID=acct_123\n', encoding="utf-8")
    monkeypatch.setenv("SARVAM_API_KEY", "from_shell")
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    monkeypatch.chdir(tmp_path)

    load_project_env(env_file, force=True)
    assert load_secret_value(None, "SARVAM_API_KEY") == "from_shell"
    assert load_secret_value(None, "CLOUDFLARE_ACCOUNT_ID") == "acct_123"


def test_cloudflare_script_and_visual_auto_fallback(tmp_path: Path, monkeypatch) -> None:
    ch_dir = tmp_path / "channels" / "trendinshortsdaily"
    proj_dir = ch_dir / "projects" / "20261215_cf-test"
    proj_dir.mkdir(parents=True)
    (ch_dir / "channel.yaml").write_text(
        "channel:\n  id: trendinshortsdaily\n  handle: '@trendinshortsdaily'\n  rubric:\n    lead_character_style: Metro Tech\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "cf_tok")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "cf_acct")

    sample_payload = {
        "slug": "cf-workers-test",
        "thumbnail_headline": "AI TEST",
        "youtube_title": "Cloudflare Workers AI Test Title",
        "youtube_description": "Test description line one.\nTest line two.\n#TechNews",
        "tags": ["AI", "Cloudflare", "India Tech", "Shorts", "TechNews"],
        "pinned_comment": "Kya ye system fast kaam karega?",
        "archetype_id": "signal_vs_noise",
        "category_id": "27",
        "story_category": "tech",
        "story_headline": "Cloudflare test story",
        "scenes": [
            {
                "speaker": "curious" if i % 2 == 0 else "explainer",
                "narration": line,
                "tts_narration": "",
                "caption_en": f"Beat {i} in English",
                "visual_query": "Metro Tech 2D illustration blue teal",
                "motion_effect": "zoom_in",
            }
            for i, line in enumerate(
                [
                    "क्या Cloudflare AI अब सच में सेकंडों में script बनाएगा?",
                    "बिल्कुल, Workers AI तेज़ी से साफ़ JSON output देता है।",
                    "क्या यह system Gemini key के बिना भी चलेगा?",
                    "हाँ, auto mode में CF fallback तुरंत सक्रिय हो जाता है।",
                    "और scene images भी उसी एक account से बन जाएँगी?",
                    "जी, Flux model हर scene के visuals generate करता है।",
                    "तो आज का यह पूरा test सच में सफल रहेगा?",
                    "जरूर, structured script अच्छे से validate होकर आगे बढ़ेगी।",
                ]
            )
        ],
    }

    buf = io.BytesIO()
    Image.new("RGB", (512, 512), (10, 90, 140)).save(buf, format="JPEG")
    img_b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    class _FakeHttpResp:
        def __init__(self, data: dict):
            self._data = data

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return self._data

    def fake_post(url, headers=None, json=None, timeout=None):
        if "llama" in url:
            return _FakeHttpResp({"success": True, "result": {"response": sample_payload}})
        return _FakeHttpResp({"success": True, "result": {"image": img_b64}})

    monkeypatch.setattr("src.pipeline.generate_script.httpx.post", fake_post)
    monkeypatch.setattr("src.pipeline.generate_visuals.httpx.post", fake_post)

    ctx = ChannelContext("trendinshortsdaily", ch_dir, proj_dir, "20261215_cf-test")
    script = generate_script_for_topic(ctx, {"headline": "Test CF"}, provider="auto")
    assert script["youtube_title"] == "Cloudflare Workers AI Test Title"
    proj_dir.joinpath("script.json").write_text(json.dumps(script), encoding="utf-8")

    paths = generate_scene_images(ctx, provider="auto")
    assert len(paths) == 8
    with Image.open(paths[0]) as im:
        assert im.size == (1080, 1920)
        assert im.format == "JPEG"


def test_find_pending_comment_project_and_post_comment_today(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    proj_dir = tmp_path / "channels" / "trendinshortsdaily" / "projects" / "20261215_demo"
    proj_dir.mkdir(parents=True)
    (proj_dir / "publish_result.json").write_text(
        json.dumps({"status": "uploaded", "video_id": "vid123", "comment_id": "", "publish_at": "2026-12-15T14:30:00Z"}),
        encoding="utf-8",
    )

    found = find_pending_comment_project("trendinshortsdaily", date_prefix="20261215")
    assert found is not None and found.resolve() == proj_dir.resolve()

    class _FakeExec:
        def __init__(self, data):
            self._data = data

        def execute(self):
            return self._data

    class _FakeVideos:
        def list(self, **kwargs):
            return _FakeExec({"items": [{"status": {"privacyStatus": "public"}}]})

    class _FakeYT:
        def videos(self):
            return _FakeVideos()

    monkeypatch.setattr("src.pipeline.run_daily.build_youtube_client", lambda c: _FakeYT())
    monkeypatch.setattr("src.pipeline.run_daily.post_project_comment_only", lambda c, p: "cmt_999")
    monkeypatch.setattr("src.pipeline.run_daily.send_telegram_preview", lambda *a, **k: None)
    monkeypatch.setattr("src.pipeline.run_daily.send_discord_preview", lambda *a, **k: None)

    monkeypatch.setattr("src.pipeline.run_daily.find_pending_comment_project", lambda ch: proj_dir)
    cid = post_comment_for_today("trendinshortsdaily", wait_sec=0)
    assert cid == "cmt_999"


def test_github_actions_workflow_yaml_valid() -> None:
    import yaml

    wf_path = Path(".github/workflows/daily-trendinshortsdaily.yml")
    data = yaml.safe_load(wf_path.read_text(encoding="utf-8"))
    on_block = data.get("on") or data.get(True)
    crons = [item["cron"] for item in on_block["schedule"]]
    assert crons == ["30 10 * * *"]
    assert "action" not in on_block["workflow_dispatch"]["inputs"]
    assert on_block["workflow_dispatch"]["inputs"]["publish_mode"]["default"] == "dry_run"
    assert on_block["workflow_dispatch"]["inputs"]["mock_ai"]["type"] == "boolean"
    assert on_block["workflow_dispatch"]["inputs"]["mock_ai"]["default"] is False
    assert list(data["jobs"].keys()) == ["build-and-schedule"]
    assert not Path(".github/workflows/comment-trendinshortsdaily.yml").exists()
    resolve_step = next(s for s in data["jobs"]["build-and-schedule"]["steps"] if s.get("id") == "cfg")
    assert "privacy=scheduled" in resolve_step["run"]
    assert data["jobs"]["build-and-schedule"]["runs-on"] == "ubuntu-24.04"
    step_names = [s.get("name", "") for s in data["jobs"]["build-and-schedule"]["steps"]]
    for expected in ("Stage 1", "Stage 2", "Stage 3", "Stage 4", "Stage 5", "Stage 6", "Stage 7"):
        assert any(expected in name for name in step_names)
    assert "Notify" in step_names
    assert "Notify failure" not in step_names

    loop_wf = Path(".github/workflows/daily-trendinshortsloop.yml")
    assert loop_wf.exists()
    loop_data = yaml.safe_load(loop_wf.read_text(encoding="utf-8"))
    loop_on = loop_data.get("on") or loop_data.get(True)
    assert [item["cron"] for item in loop_on["schedule"]] == ["50 10 * * *"]
    assert loop_on["workflow_dispatch"]["inputs"]["publish_mode"]["default"] == "dry_run"
    assert "topic" in loop_on["workflow_dispatch"]["inputs"]
    assert "YT_REFRESH_TOKEN_LOOP" in loop_data["jobs"]["build-and-publish"]["env"]["YT_REFRESH_TOKEN"]
    loop_cfg_step = next(s for s in loop_data["jobs"]["build-and-publish"]["steps"] if s.get("id") == "cfg")
    assert "privacy=scheduled" in loop_cfg_step["run"]
    assert "trendinshortsloop-run-" in next(
        s["with"]["name"] for s in loop_data["jobs"]["build-and-publish"]["steps"]
        if s.get("uses") == "actions/upload-artifact@v4"
    )

    assert not Path(".github/workflows/publish-reviewed-short.yml").exists()

    action_path = Path(".github/actions/setup-runner/action.yml")
    action_text = action_path.read_text(encoding="utf-8")
    assert "apt-get" not in action_text
    action_data = yaml.safe_load(action_text)
    assert action_data["runs"]["using"] == "composite"
    cache_paths = [
        step.get("with", {}).get("path", "")
        for step in action_data["runs"]["steps"]
        if step.get("uses") == "actions/cache@v4"
    ]
    assert ".venv" in cache_paths
    assert "remotion/node_modules" in cache_paths
    assert "~/.local/share/fonts" in cache_paths
    assert "~/.local/bin" in cache_paths


def test_run_daily_stage_sequential_execution(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    ch_dir = tmp_path / "channels" / "trendinshortsdaily"
    (ch_dir / "state").mkdir(parents=True)
    (ch_dir / "channel.yaml").write_text(
        "channel:\n  id: trendinshortsdaily\n  handle: '@trendinshortsdaily'\n  rubric:\n    target_duration_max: 35\n",
        encoding="utf-8",
    )

    def fake_ingest(ctx, *, out_path=None, **kwargs):
        payload = {"candidates": [{"headline": "Modular Stage Topic", "sources": ["RSS"]}]}
        if out_path:
            out_path.write_text(json.dumps(payload), encoding="utf-8")
        return payload

    monkeypatch.setattr("src.pipeline.run_daily.ingest_channel_trends", fake_ingest)
    monkeypatch.setattr(
        "src.pipeline.run_daily._generate_reviewed_script",
        lambda *a, **k: ({
            "story": {"slug": "modular-stage-topic", "cluster_id": ""},
            "scenes": [{"speaker": "curious", "narration": "क्या यह टेस्ट पास होगा?", "caption_en": "Will test pass?"}],
        }, {"status": "skipped", "skipped": True, "passed": False}),
    )
    monkeypatch.setattr("src.pipeline.run_daily.run_gate1", lambda c, **k: {"total_duration_sec": 26.0})
    monkeypatch.setattr("src.pipeline.run_daily.generate_scene_images", lambda c, **k: [c.media_dir / "s1.jpg"])
    monkeypatch.setattr("src.pipeline.run_daily.run_gate2", lambda c: None)
    monkeypatch.setattr("src.pipeline.run_daily.run_gate4", lambda c: (c.work_dir / "renders" / "x.mp4", c.work_dir / "thumbnail.jpg"))
    monkeypatch.setattr("src.pipeline.run_daily.validate_project_qa", lambda *a, **k: {"passed": True, "errors": []})
    monkeypatch.setattr("src.pipeline.run_daily.run_gate5", lambda c, **k: {"status": "dry_run", "privacy": "dry_run", "url": ""})
    monkeypatch.setattr("src.pipeline.run_daily._dispatch_preview", lambda c, p: None)

    assert run_daily_stage("trendinshortsdaily", stage="discover", privacy="dry_run")["candidate_count"] == 1
    s_res = run_daily_stage("trendinshortsdaily", stage="script")
    assert s_res["project"].endswith("_modular-stage-topic")
    assert run_daily_stage("trendinshortsdaily", stage="tts")["duration_sec"] == 26.0
    assert run_daily_stage("trendinshortsdaily", stage="visuals")["image_count"] == 1
    assert run_daily_stage("trendinshortsdaily", stage="render")["status"] == "ok"
    assert run_daily_stage("trendinshortsdaily", stage="qa", skip_vision_qa=True)["status"] == "ok"
    pub = run_daily_stage("trendinshortsdaily", stage="publish", privacy="dry_run")
    assert pub["status"] == "dry_run"


def test_stage_tts_rejects_short_duration(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    ch_dir = tmp_path / "channels" / "trendinshortsdaily"
    proj_dir = ch_dir / "projects" / "20261215_short-tts"
    proj_dir.mkdir(parents=True)
    (ch_dir / "channel.yaml").write_text(
        "channel:\n  id: trendinshortsdaily\n  rubric:\n    target_duration_min: 22\n    target_duration_max: 35\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("src.pipeline.run_daily.run_gate1", lambda c, **k: {"total_duration_sec": 20.0})
    with pytest.raises(RuntimeError, match="outside envelope"):
        run_daily_stage("trendinshortsdaily", stage="tts", project="20261215_short-tts")


def test_mock_ai_stages_zero_external_calls_and_blocks_upload(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    ch_dir = tmp_path / "channels" / "trendinshortsdaily"
    (ch_dir / "state").mkdir(parents=True)
    (ch_dir / "channel.yaml").write_text(
        """channel:
  id: trendinshortsdaily
  handle: '@trendinshortsdaily'
  rubric:
    target_duration_min: 22
    target_duration_max: 35
    lead_character_style: 'Metro Tech 2D'
tts:
  provider: sarvam
  sarvam_sample_rate: 48000
speakers:
  curious:
    name: Rohan
    accent_hex: '#38BDF8'
  explainer:
    name: Aanya
    accent_hex: '#12B5CB'
voices:
  tech:
    voice: hi-IN-MadhurNeural
  india:
    voice: hi-IN-MadhurNeural
bgm_by_category:
  tech: ''
archetypes:
  - id: signal_vs_noise
    accent_hex: '#12B5CB'
""",
        encoding="utf-8",
    )

    def _boom(*a, **k):
        raise AssertionError("External API call must not run under --mock-ai")

    monkeypatch.setattr("httpx.post", _boom)
    monkeypatch.setattr("httpx.get", _boom)
    monkeypatch.setattr("src.pipeline.generate_script.genai.Client", _boom)
    monkeypatch.setattr("src.pipeline.generate_visuals.genai.Client", _boom)
    monkeypatch.setattr("src.pipeline.synthesize_tts.synthesize_sarvam_turn", _boom)
    monkeypatch.setattr("src.pipeline.ingest_trends.build_youtube_client", _boom)
    monkeypatch.setattr("src.pipeline.run_daily.send_telegram_preview", lambda *a, **k: None)
    monkeypatch.setattr("src.pipeline.run_daily.send_discord_preview", lambda *a, **k: None)

    d_res = run_daily_stage("trendinshortsdaily", stage="discover", privacy="dry_run", mock_ai=True)
    assert d_res["candidate_count"] == 1

    s_res = run_daily_stage("trendinshortsdaily", stage="script", privacy="dry_run", mock_ai=True)
    assert s_res["words"] >= 64
    proj_id = s_res["project"]
    script_qa = json.loads((ch_dir / "projects" / proj_id / "script_qa.json").read_text(encoding="utf-8"))
    assert script_qa["status"] == "skipped"
    assert script_qa["passed"] is False

    tts_res = run_daily_stage("trendinshortsdaily", stage="tts", project=proj_id, privacy="dry_run", mock_ai=True)
    assert 22.0 <= tts_res["duration_sec"] <= 35.0
    assert (ch_dir / "projects" / proj_id / "audio" / "master_audio.m4a").exists()
    assert (ch_dir / "projects" / proj_id / "captions.json").exists()

    vis_res = run_daily_stage("trendinshortsdaily", stage="visuals", project=proj_id, privacy="dry_run", mock_ai=True)
    assert vis_res["image_count"] == 8
    first_img = ch_dir / "projects" / proj_id / "media" / "scene_01.jpg"
    with Image.open(first_img) as im:
        assert im.size == (1080, 1920)

    pdir = ch_dir / "projects" / proj_id
    from src.pipeline.fetch_visuals import build_manifest

    build_manifest(
        script_path=pdir / "script.json",
        audio_meta_path=pdir / "audio_meta.json",
        media_dir=pdir / "media",
        manifest_path=pdir / "manifest.json",
    )
    (pdir / "renders").mkdir(parents=True, exist_ok=True)
    (pdir / "renders" / "short_remotion_mock.mp4").write_bytes(b"\x00" * 1024)
    (pdir / "thumbnail.jpg").write_bytes(first_img.read_bytes())
    (pdir / "qa_frames").mkdir(parents=True, exist_ok=True)
    (pdir / "qa_frames" / "gate2_thumb.jpg").write_bytes(first_img.read_bytes())
    (pdir / "qa_frames" / "final_01.jpg").write_bytes(first_img.read_bytes())
    qa_res = run_daily_stage("trendinshortsdaily", stage="qa", project=proj_id, privacy="dry_run", mock_ai=True)
    assert qa_res["vision_qa"]["skipped"] is True

    pub_res = run_daily_stage("trendinshortsdaily", stage="publish", project=proj_id, privacy="dry_run", mock_ai=True)
    assert pub_res["status"] == "dry_run"

    with pytest.raises(ValueError, match="mock-ai"):
        run_daily_stage(
            "trendinshortsdaily",
            stage="publish",
            project=proj_id,
            privacy="public",
            auto_scheduled=True,
            mock_ai=False,
        )

    with pytest.raises(ValueError, match="dry_run"):
        run_daily_stage(
            "trendinshortsdaily",
            stage="discover",
            privacy="scheduled",
            auto_scheduled=True,
            mock_ai=True,
        )


def test_cloudflare_error_logging_and_3036_fail_fast(monkeypatch) -> None:
    from src.pipeline.cloudflare_ai import CloudflareQuotaError, cloudflare_ai_post

    monkeypatch.setattr("src.pipeline.cloudflare_ai.time.sleep", lambda s: None)

    # 1. Error 3036 daily quota fails fast on attempt #1 and sanitizes account ID
    calls_quota = {"n": 0}

    class _Resp:
        def __init__(self, status_code: int, text: str, json_data: dict | None = None):
            self.status_code = status_code
            self.text = text
            self._json = json_data or {}
            self.headers = {}

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return self._json

    def fake_quota(*a, **k):
        calls_quota["n"] += 1
        return _Resp(429, '{"errors":[{"code":3036,"message":"acc_secret_123 used up your daily free allocation"}]}')

    with pytest.raises(CloudflareQuotaError, match="3036") as exc_info:
        cloudflare_ai_post("https://example.com", "tok", {}, account_id="acc_secret_123", post_fn=fake_quota)
    assert calls_quota["n"] == 1
    assert "acc_secret_123" not in str(exc_info.value)

    # 2. Transient 429 retries with backoff and succeeds
    calls_retry = {"n": 0}

    def fake_retry(*a, **k):
        calls_retry["n"] += 1
        if calls_retry["n"] == 1:
            return _Resp(429, '{"errors":[{"code":1000,"message":"rate limit"}]}')
        return _Resp(200, "ok", {"success": True, "result": {"response": {"ok": True}}})

    out = cloudflare_ai_post("https://example.com", "tok", {}, max_attempts=3, post_fn=fake_retry)
    assert out["success"] is True
    assert calls_retry["n"] == 2


def test_script_prompt_channel_portability_and_title_guard(monkeypatch) -> None:
    import yaml

    from src.pipeline.generate_script import build_script_prompt, fetch_article_context

    with pytest.raises(Exception, match="Devanagari"):
        GeneratedScript(
            slug="bad-title",
            thumbnail_headline="BAD TITLE",
            youtube_title="Google Gemini: 140 Chrome खामियाँ",
            youtube_description="Answer first description here #Tech #Shorts",
            tags=["Tag1", "Tag2", "Tag3", "Tag4", "Tag5"],
            pinned_comment="What do you think?",
            story_headline="Bad Devanagari Title Test",
            scenes=[
                {
                    "speaker": "curious" if i % 2 == 0 else "explainer",
                    "narration": "क्या यह टेस्ट पास होगा क्योंकि हिंदी देवनागरी में है?",
                    "caption_en": "Will this pass?",
                    "visual_query": "clean 2d editorial scene",
                }
                for i in range(8)
            ],
        )

    with pytest.raises(Exception, match="Devanagari"):
        GeneratedScript(
            slug="bad-comment",
            thumbnail_headline="BAD COMMENT",
            youtube_title="Google Gemini Chrome Security Update",
            youtube_description="Answer first description here #Tech #Shorts",
            tags=["Tag1", "Tag2", "Tag3", "Tag4", "Tag5"],
            pinned_comment="क्या आपका डेटा सुरक्षित है?",
            story_headline="Bad Devanagari Comment Test",
            scenes=[
                {
                    "speaker": "curious" if i % 2 == 0 else "explainer",
                    "narration": "क्या यह टेस्ट पास होगा क्योंकि हिंदी देवनागरी में है?",
                    "caption_en": "Will this pass?",
                    "visual_query": "clean 2d editorial scene",
                }
                for i in range(8)
            ],
        )

    class _HtmlResp:
        status_code = 200
        headers = {"content-type": "text/html; charset=utf-8"}
        text = "<html><head><script>evil()</script></head><body><p>51,000 passengers affected at midnight.</p></body></html>"

    monkeypatch.setattr("src.pipeline.generate_script.httpx.get", lambda *a, **k: _HtmlResp())
    ctx_txt = fetch_article_context("https://example.com/article")
    assert "51,000 passengers affected" in ctx_txt
    assert "evil()" not in ctx_txt
    assert fetch_article_context("https://news.google.com/rss/articles/xyz") == ""

    loop_cfg = yaml.safe_load(Path("channels/trendinshortsloop/channel.yaml").read_text(encoding="utf-8"))
    prompt = build_script_prompt(
        {"headline": "Why LPG Cylinders Have Holes?", "summary": "Ventilation", "sources": ["Manual"]},
        loop_cfg,
        "",
        article_context=ctx_txt,
    )
    assert "Meera" in prompt and "SOLO single narrator" in prompt
    assert "topic-adaptive" in prompt
    dialogue_prompt = build_script_prompt(
        {"headline": "Why LPG Cylinders Have Holes?", "summary": "Ventilation", "sources": ["Manual"]},
        loop_cfg,
        "",
        article_context=ctx_txt,
        narration_mode="dialogue",
    )
    assert "Kabir" in dialogue_prompt and "Meera" in dialogue_prompt
    assert "Rohan in olive jacket" not in prompt
    assert "51,000 passengers affected" in prompt
    assert "25-42 second duration envelope" in prompt
    assert "surprising question" in prompt
    assert "Azure Outage Explained" not in prompt

    daily_cfg = yaml.safe_load(Path("channels/trendinshortsdaily/channel.yaml").read_text(encoding="utf-8"))
    daily_prompt = build_script_prompt({"headline": "A phone network outage"}, daily_cfg, "")
    assert "22-35 second duration envelope" in daily_prompt
    assert "why it matters to an Indian viewer" in daily_prompt
    assert "Kabir" not in daily_prompt
    # Per-scene budget + mid-range aim + reviewer-mirroring checklist (Cloudflare compliance)
    assert "aim ~72" in daily_prompt and "62–82 words" in daily_prompt
    assert "7-11 narration words" in daily_prompt or "7-11 words per scene" in daily_prompt
    assert "aim ~73" in prompt and "8-11 narration words" in prompt or "8-11 words per scene" in prompt
    assert "silently verify" in daily_prompt
    assert "NEVER invent numbers" in daily_prompt
    assert "verbatim" not in daily_prompt  # checklist must not demand reviewer-only mechanics from the writer


def test_cloudflare_retry_feeds_actual_error_and_channel_range(monkeypatch) -> None:
    from src.pipeline.generate_script import _generate_mock_script, generate_script_with_cloudflare

    good = _generate_mock_script({"headline": "Test topic for retry"}).model_dump()
    bad = json.loads(json.dumps(good))
    for i, scene in enumerate(bad["scenes"]):
        scene["narration"] = f"scene {i} short line here"
        scene["caption_en"] = f"Scene {i} short line"

    seen: list[dict] = []

    def fake_cf_post(url, token, body, **kwargs):
        seen.append(body)
        payload = bad if len(seen) == 1 else good
        return {"result": {"response": payload}}

    monkeypatch.setattr("src.pipeline.generate_script.cloudflare_ai_post", fake_cf_post)
    parsed = generate_script_with_cloudflare(
        "base prompt", "tok", "acc", words_min=62, words_max=78, target_scenes=8
    )
    assert parsed.slug == good["slug"]
    assert len(seen) == 2
    first_system = seen[0]["messages"][0]["content"]
    assert "62-78" in first_system and "exactly 8 scenes" in first_system
    retry_user = seen[1]["messages"][1]["content"]
    assert "PREVIOUS ATTEMPTS FAILED VALIDATION" in retry_user
    assert "Script too short" in retry_user
    assert "62-78 total narration words" in retry_user
    assert "68-80" not in retry_user


def _bad_script_payload(word_counts: list[int]) -> dict:
    from src.pipeline.generate_script import _generate_mock_script

    payload = _generate_mock_script({"headline": "Bad length topic"}).model_dump()
    for i, scene in enumerate(payload["scenes"]):
        words = [f"s{i}w{j}" for j in range(word_counts[i])]
        scene["narration"] = " ".join(words)
        scene["caption_en"] = f"Scene {i} caption"
    return payload


def test_validate_script_for_channel_overlap_junk_duration() -> None:
    from src.pipeline.generate_script import _generate_mock_script, validate_script_for_channel

    cfg = {
        "channel": {
            "target_scenes": 8,
            "target_words_min": 62,
            "target_words_max": 78,
            "rubric": {"target_duration_max": 35},
        }
    }
    parsed = _generate_mock_script({"headline": "Overlap topic"})
    parsed.scenes[1].narration = parsed.scenes[0].narration.replace("क्या", "कौन", 1)
    issues = validate_script_for_channel(parsed, cfg)
    assert any("near-duplicates" in issue for issue in issues)

    parsed_junk = _generate_mock_script({"headline": "Junk topic"})
    parsed_junk.scenes[0].caption_en = "See https://example.com now"
    assert any("junk" in issue for issue in validate_script_for_channel(parsed_junk, cfg))

    parsed_long = _generate_mock_script({"headline": "Long topic"})
    for i, scene in enumerate(parsed_long.scenes):
        scene.narration = " ".join([f"scene{i}"] + [f"w{j}" for j in range(29)])
    assert any(
        "Estimated spoken duration" in issue for issue in validate_script_for_channel(parsed_long, cfg)
    )


def test_cloudflare_three_attempts_cumulative_hints(monkeypatch) -> None:
    from src.pipeline.generate_script import _generate_mock_script, generate_script_with_cloudflare

    good = _generate_mock_script({"headline": "Cumulative hint topic"}).model_dump()
    bad38 = _bad_script_payload([5, 5, 5, 5, 5, 5, 4, 4])
    bad46 = _bad_script_payload([6, 6, 6, 6, 6, 6, 5, 5])
    payloads = [bad38, bad46, good]
    seen: list[str] = []

    def fake_cf_post(url, token, body, **kwargs):
        seen.append(body["messages"][1]["content"])
        return {"result": {"response": payloads[len(seen) - 1]}}

    monkeypatch.setattr("src.pipeline.generate_script.cloudflare_ai_post", fake_cf_post)
    parsed = generate_script_with_cloudflare("base prompt", "tok", "acc")
    assert parsed.slug == good["slug"]
    assert len(seen) == 3
    assert "38 words" in seen[2] and "46 words" in seen[2]


def test_groq_generation_success_and_retry(monkeypatch) -> None:
    from src.pipeline.generate_script import _generate_mock_script, generate_script_with_groq

    good = _generate_mock_script({"headline": "Groq topic"})
    calls: list[dict] = []

    class _Resp:
        def __init__(self, content: str):
            self.status_code = 200
            self.text = content
            self._content = content

        def json(self):
            return {"choices": [{"message": {"content": self._content}}]}

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append({"url": url, "headers": headers, "json": json})
        content = "not json at all" if len(calls) == 1 else good.model_dump_json()
        return _Resp(content)

    monkeypatch.setattr("src.pipeline.generate_script.httpx.post", fake_post)
    parsed = generate_script_with_groq("base prompt", "gsk_test")
    assert parsed.slug == good.slug
    assert len(calls) == 2
    assert calls[0]["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert calls[0]["headers"]["Authorization"] == "Bearer gsk_test"
    assert calls[0]["json"]["model"] == "openai/gpt-oss-120b"
    assert "PREVIOUS ATTEMPTS FAILED" in calls[1]["json"]["messages"][1]["content"]


def test_fetch_tavily_context_parsing(monkeypatch) -> None:
    from src.pipeline.generate_script import fetch_tavily_context

    class _Resp:
        status_code = 200
        text = "{}"

        def json(self):
            return {"results": [{"content": "Alpha evidence text."}, {"content": "Beta evidence text."}, {}]}

    seen: dict = {}

    def fake_post(url, json=None, timeout=None):
        seen.update(url=url, json=json)
        return _Resp()

    monkeypatch.setattr("src.pipeline.generate_script.httpx.post", fake_post)
    out = fetch_tavily_context("Some headline", api_key="tvly_test")
    assert out == "Alpha evidence text. Beta evidence text."
    assert seen["json"]["api_key"] == "tvly_test"
    assert fetch_tavily_context("Some headline", api_key="") == ""


def test_reviewed_script_tavily_fallback_wiring(monkeypatch, tmp_path: Path) -> None:
    import types

    from src.pipeline.run_daily import _generate_reviewed_script

    captured: dict = {}

    def fake_generate(ctx, topic, provider=None, article_context=None, content_feedback=""):
        captured["article_context"] = article_context
        return {"story": {}, "scenes": []}

    ctx = types.SimpleNamespace(channel_cfg_path=tmp_path / "channel.yaml")
    monkeypatch.setattr("src.pipeline.run_daily.fetch_article_context", lambda url: "")
    monkeypatch.setattr(
        "src.pipeline.run_daily.load_secret_value",
        lambda path, name, *a, **k: "tvly_test" if name == "TAVILY_API_KEY" else None,
    )
    monkeypatch.setattr(
        "src.pipeline.run_daily.fetch_tavily_context",
        lambda headline, api_key="": "TAVILY-EVIDENCE " + ("supported fact sentence. " * 12),
    )
    monkeypatch.setattr("src.pipeline.run_daily.generate_script_for_topic", fake_generate)
    monkeypatch.setattr(
        "src.pipeline.run_daily.review_script_content",
        lambda *a, **k: {"passed": True, "score": 90, "errors": [], "feedback": "ok", "claim_checks": [], "rubric": {}},
    )
    script, review = _generate_reviewed_script(
        ctx, {"headline": "Short headline", "summary": "", "url": ""}, provider="auto"
    )
    assert review["passed"] is True
    assert "TAVILY-EVIDENCE" in captured["article_context"]


def test_daily_workflows_auto_publish_scheduled_2000() -> None:
    for channel in ("trendinshortsdaily", "trendinshortsloop"):
        text = Path(f".github/workflows/daily-{channel}.yml").read_text(encoding="utf-8")
        assert "publish_mode:" in text
        assert 'echo "privacy=scheduled"' in text
        assert "--auto-scheduled --allow-next-day" in text
        assert "--publish-at-ist 20:00" in text
        assert "Prepare review bundle" not in text
    assert not Path(".github/workflows/publish-reviewed-short.yml").exists()
    cf_text = Path("infra/cf-scheduler/src/index.js").read_text(encoding="utf-8")
    assert 'publish_mode: "scheduled"' in cf_text


def test_generated_script_rejects_repeated_or_misaligned_dialogue() -> None:
    repeated_scenes = [
        {
            "speaker": "curious" if i % 2 == 0 else "explainer",
            "narration": f"क्या यह सवाल scene {i} में समझ आता है?",
            "caption_en": f"Does this scene {i} make sense?",
            "visual_query": "A character testing an everyday object in a kitchen",
        }
        for i in range(8)
    ]
    repeated_scenes[3]["narration"] = repeated_scenes[2]["narration"]
    with pytest.raises(Exception, match="Repeated narration"):
        GeneratedScript(
            slug="repeated-dialogue",
            thumbnail_headline="WHAT HAPPENS?",
            youtube_title="Why This Everyday Object Works",
            youtube_description="A clear explanation of an everyday object. #Science",
            tags=["everyday object", "science", "India", "mechanism", "design"],
            pinned_comment="What would you have guessed?",
            story_headline="An everyday object explained",
            scenes=repeated_scenes,
        )

    repeated_scenes[3]["narration"] = "अब इसका असली कारण सुनो, यही बात इसका जवाब देती है।"
    repeated_scenes[0]["caption_en"] = "यह जवाब क्या है?"
    with pytest.raises(Exception, match="caption_en must use English"):
        GeneratedScript(
            slug="bad-caption-language",
            thumbnail_headline="WHAT HAPPENS?",
            youtube_title="Why This Everyday Object Works",
            youtube_description="A clear explanation of an everyday object. #Science",
            tags=["everyday object", "science", "India", "mechanism", "design"],
            pinned_comment="What would you have guessed?",
            story_headline="An everyday object explained",
            scenes=repeated_scenes,
        )


def test_channel_script_validation_enforces_configured_scene_and_word_targets() -> None:
    model = GeneratedScript(
        slug="channel-rubric",
        thumbnail_headline="WHY THIS WORKS",
        youtube_title="Why This Everyday Object Works",
        youtube_description="A clear explanation of an everyday object. #Science",
        tags=["everyday object", "science", "India", "mechanism", "design"],
        pinned_comment="What would you have guessed?",
        story_headline="An everyday object explained",
        scenes=[
            {
                "speaker": "curious" if i % 2 == 0 else "explainer",
                "narration": f"क्या यह छोटा object ऐसे ही काम करता है {i}?",
                "caption_en": f"Does this object work this way {i}?",
                "visual_query": "A character testing an everyday object in a kitchen",
            }
            for i in range(8)
        ],
    )
    issues = validate_script_for_channel(
        model,
        {"channel": {"target_scenes": 9, "target_words_min": 81, "target_words_max": 90}},
    )
    assert any("Expected 9 scenes, got 8" in issue for issue in issues)
    assert any("Expected 81-90 spoken words" in issue for issue in issues)


def test_trendinshortsloop_manual_topic_mock_pipeline(tmp_path: Path, monkeypatch) -> None:
    import yaml

    src_loop = Path("channels/trendinshortsloop/channel.yaml").read_text(encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    ch_dir = tmp_path / "channels" / "trendinshortsloop"
    (ch_dir / "state").mkdir(parents=True)
    cfg = yaml.safe_load(src_loop)
    cfg["bgm_by_category"] = {k: "" for k in cfg.get("voices", {})}
    (ch_dir / "channel.yaml").write_text(yaml.safe_dump(cfg), encoding="utf-8")

    monkeypatch.setattr("src.pipeline.run_daily.send_telegram_preview", lambda *a, **k: None)
    monkeypatch.setattr("src.pipeline.run_daily.send_discord_preview", lambda *a, **k: None)

    d_res = run_daily_stage(
        "trendinshortsloop",
        stage="discover",
        privacy="dry_run",
        mock_ai=True,
        topic_override="Why do LPG cylinders have holes at the bottom?",
    )
    assert d_res["top_headline"] == "Why do LPG cylinders have holes at the bottom?"

    s_res = run_daily_stage("trendinshortsloop", stage="script", privacy="dry_run", mock_ai=True)
    proj_id = s_res["project"]
    script_data = json.loads((ch_dir / "projects" / proj_id / "script.json").read_text(encoding="utf-8"))
    assert script_data["archetype"]["id"] in ("everyday_paradox_banter", "curiosity_loop", "myth_vs_mechanism")

    tts_res = run_daily_stage("trendinshortsloop", stage="tts", project=proj_id, privacy="dry_run", mock_ai=True)
    assert 24.0 <= tts_res["duration_sec"] <= 43.5


def test_fetch_article_context_strips_nav_header_footer_and_unescapes(monkeypatch) -> None:
    from src.pipeline.generate_script import fetch_article_context

    class _Resp:
        status_code = 200
        headers = {"content-type": "text/html; charset=utf-8"}
        text = (
            "<html><body>"
            "<!-- comment noise -->"
            "<header><a href='/login'>LOG IN Subscribe now</a></header>"
            "<nav>Home Sports Business Tech</nav>"
            "<article><p>IndiGo &amp; Air India hold over 90&#37; market share.</p></article>"
            "<footer>Copyright 2026</footer>"
            "</body></html>"
        )

    monkeypatch.setattr("src.pipeline.generate_script.httpx.get", lambda *a, **k: _Resp())
    cleaned = fetch_article_context("https://example.com/story")
    assert "IndiGo & Air India hold over 90% market share." in cleaned
    assert "LOG IN" not in cleaned
    assert "Home Sports" not in cleaned
    assert "Copyright" not in cleaned
    assert "comment noise" not in cleaned


def test_solo_narration_mode_validation_and_prompt() -> None:
    from src.pipeline.generate_script import build_script_prompt, validate_script_for_channel

    solo_lines = [
        "कभी सोचा है India में ticket अचानक महंगे क्यों होते हैं?",
        "IndiGo और Air India मिलकर 90 percent market संभालते हैं।",
        "December में हज़ारों flights cancel हुईं और fares बढ़ गए।",
        "अब government एक तीसरा बड़ा airline player लाना चाहती है।",
        "इसीलिए Adani और Rakesh Gangwal शुरुआती बातचीत में लगे हैं।",
        "एक catch है: Adani पहले से airports चलाते हैं।",
        "इसी को experts बड़ा conflict of interest बता रहे हैं।",
        "Airport और airline एक हाथ हों तो किराया भी तय होगा।",
    ]
    solo_script = GeneratedScript(
        slug="adani-solo-test",
        thumbnail_headline="ADANI AIRLINE",
        youtube_title="Adani Planning New Airline? Market Duopoly Explained",
        youtube_description="IndiGo and Air India hold 90% market share. Should airport owners run airlines? #Aviation #India",
        tags=["Adani", "IndiGo", "Air India", "Aviation", "India"],
        pinned_comment="Should airport operators also own airlines in India?",
        story_headline="Adani talks for airline venture",
        scenes=[
            {
                "speaker": "explainer",
                "narration": line,
                "caption_en": f"Scene {idx + 1} summary here.",
                "visual_query": "dramatic commercial jet climbing at dusk editorial illustration",
            }
            for idx, line in enumerate(solo_lines)
        ],
    )
    ch_cfg = {
        "channel": {
            "handle": "@trendinshortsdaily",
            "language_mode": "hinglish",
            "narration_mode": "solo",
            "target_scenes": 8,
            "target_words_min": 62,
            "target_words_max": 90,
            "rubric": {"target_duration_max": 40},
        },
        "speakers": {"explainer": {"name": "Aanya", "style": "sharp explainer"}},
    }
    assert validate_script_for_channel(solo_script, ch_cfg, narration_mode="solo") == []
    dialogue_issues = validate_script_for_channel(solo_script, ch_cfg, narration_mode="dialogue")
    assert any("alternating dialogue" in issue for issue in dialogue_issues)

    prompt = build_script_prompt(
        {"headline": "Test Headline", "summary": "Test summary", "sources": ["Reuters"]},
        ch_cfg,
        "",
        language_mode="hinglish",
        narration_mode="solo",
    )
    assert "SOLO single narrator" in prompt
    assert "verdict pending" in prompt
    assert "CONTINUOUS SPOKEN STORY" in prompt


def test_audit_acronyms_rupee_unit_word_order() -> None:
    from src.pipeline.generate_script import audit_acronyms_for_tts

    scenes = [
        {"narration": "₹92 crore siphon हुए!"},
        {"narration": "₹86.14 crore restore हुए और ₹1,200 fee कटा।"},
    ]
    audited = audit_acronyms_for_tts(scenes)
    assert audited[0]["tts_narration"] == "92 crore रुपये siphon हुए!"
    assert audited[1]["tts_narration"] == "86.14 crore रुपये restore हुए और 1200 रुपये fee कटा।"


def test_fetch_article_context_rejects_bot_challenge_and_strips_login_boilerplate(monkeypatch) -> None:
    from src.pipeline.generate_script import fetch_article_context

    class _BotResp:
        status_code = 200
        headers = {"content-type": "text/html; charset=utf-8"}
        text = "<html><body>Just a moment… Checking your browser This is a one-time security check.</body></html>"

    monkeypatch.setattr("src.pipeline.generate_script.httpx.get", lambda *a, **k: _BotResp())
    assert fetch_article_context("https://example.com/blocked") == ""

    class _HinduResp:
        status_code = 200
        headers = {"content-type": "text/html; charset=utf-8"}
        text = (
            "<html><body><div>You are logged in Loading... Subscribe now</div>"
            "<p>Police detained six suspects in the Rs 92 crore cyber fraud investigation.</p></body></html>"
        )

    monkeypatch.setattr("src.pipeline.generate_script.httpx.get", lambda *a, **k: _HinduResp())
    cleaned = fetch_article_context("https://example.com/hindu")
    assert "Subscribe now" not in cleaned
    assert "You are logged in" not in cleaned
    assert "Police detained six suspects" in cleaned


def test_google_trends_zero_niche_penalized_below_niche_rss() -> None:
    from datetime import datetime, timezone
    from src.pipeline.ingest_trends import cluster_and_dedupe_topics

    now = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
    raw = [
        {
            "headline": "Random celebrity wins minor basketball trade award",
            "summary": "",
            "url": "https://example.com/nba",
            "source": "Google Trends IN",
            "category": "india",
            "authority": 4.0,
            "approx_traffic": 2000,
            "published_at": now.isoformat(),
        },
        {
            "headline": "Falling gold prices trigger 50000 bank notices to RBI borrowers",
            "summary": "bank loan rule impact",
            "url": "https://example.com/gold",
            "source": "Google News India Business",
            "category": "economy",
            "authority": 5.0,
            "approx_traffic": 0,
            "published_at": now.isoformat(),
        },
    ]
    clusters = cluster_and_dedupe_topics(raw, [], now=now, channel_id="trendinshortsdaily")
    assert clusters[0]["url"] == "https://example.com/gold"




