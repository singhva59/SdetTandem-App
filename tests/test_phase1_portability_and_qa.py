from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

from src.pipeline.context import ChannelContext
from src.pipeline.qa_validator import validate_project_qa
from src.pipeline.run_project import import_media_dir, main as run_project_main


def _write_valid_project(root: Path, *, duration: float = 30.0, title: str = "Valid Hinglish Tech Short") -> ChannelContext:
    ch_dir = root / "channels" / "trendinshortsdaily"
    proj_dir = ch_dir / "projects" / "20261215_test-short"
    (proj_dir / "audio").mkdir(parents=True, exist_ok=True)
    (proj_dir / "media").mkdir(parents=True, exist_ok=True)
    (proj_dir / "qa_frames").mkdir(parents=True, exist_ok=True)
    (proj_dir / "renders").mkdir(parents=True, exist_ok=True)

    (ch_dir / "channel.yaml").write_text(
        "\n".join(
            [
                "channel:",
                "  id: trendinshortsdaily",
                "  category_id: '27'",
                "  rubric:",
                "    target_duration_min: 22",
                "    target_duration_max: 35",
                "    max_title_chars: 95",
            ]
        ),
        encoding="utf-8",
    )

    scene_img = proj_dir / "media" / "s_01.jpg"
    Image.new("RGB", (1080, 1920), (10, 40, 80)).save(scene_img, "JPEG")
    Image.new("RGB", (1080, 1920), (15, 50, 90)).save(proj_dir / "thumbnail.jpg", "JPEG")

    (proj_dir / "script.json").write_text(
        json.dumps(
            {
                "youtube_title": title,
                "category_id": "27",
                "scenes": [{"speaker": "curious", "narration": "Test?", "caption_en": "Test?"}],
            }
        ),
        encoding="utf-8",
    )
    (proj_dir / "audio_meta.json").write_text(
        json.dumps({"total_duration_sec": duration}),
        encoding="utf-8",
    )
    (proj_dir / "captions.json").write_text(
        json.dumps([{"text": "Test?", "startMs": 0.0, "endMs": duration * 1000.0}]),
        encoding="utf-8",
    )
    (proj_dir / "manifest.json").write_text(
        json.dumps(
            {
                "scenes": [
                    {
                        "scene_index": 0,
                        "asset_kind": "image",
                        "asset_path": str(scene_img),
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    return ChannelContext(
        channel_id="trendinshortsdaily",
        channel_dir=ch_dir,
        work_dir=proj_dir,
        project_id="20261215_test-short",
    )


def test_import_media_dir_converts_png_and_webp_with_pillow(tmp_path: Path) -> None:
    imp_dir = tmp_path / "imports"
    media_dir = tmp_path / "media"
    imp_dir.mkdir()

    Image.new("RGBA", (120, 160), (20, 120, 200, 128)).save(imp_dir / "scene_a.png", "PNG")
    Image.new("RGB", (120, 160), (10, 80, 140)).save(imp_dir / "scene_b.webp", "WEBP")
    Image.new("RGB", (120, 160), (40, 60, 80)).save(imp_dir / "scene_c.jpg", "JPEG")
    (imp_dir / "clip.mp4").write_bytes(b"fake-mp4")

    count = import_media_dir(imp_dir, media_dir)
    assert count == 4
    for stem in ("scene_a", "scene_b", "scene_c"):
        out = media_dir / f"{stem}.jpg"
        assert out.exists()
        with Image.open(out) as im:
            assert im.format == "JPEG"
            assert im.mode == "RGB"
            assert im.size == (120, 160)
    assert (media_dir / "clip.mp4").read_bytes() == b"fake-mp4"


def test_validate_project_qa_positive_and_soft_duration_warning(tmp_path: Path) -> None:
    ctx = _write_valid_project(tmp_path, duration=35.286)
    report = validate_project_qa(ctx)
    assert report["passed"] is True
    assert report["errors"] == []
    assert len(report["warnings"]) == 1


def test_validate_project_qa_rejects_bad_title_datacard_thumb_and_duration(tmp_path: Path) -> None:
    ctx = _write_valid_project(tmp_path, duration=42.0, title="Too long #shorts " + ("x" * 90))
    manifest = json.loads(ctx.manifest_path.read_text(encoding="utf-8"))
    manifest["scenes"][0]["asset_kind"] = "data_card"
    ctx.manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    Image.new("RGB", (720, 1280), (0, 0, 0)).save(ctx.work_dir / "thumbnail.jpg", "JPEG")

    report = validate_project_qa(ctx, require_render=True)
    assert report["passed"] is False
    joined = "\n".join(report["errors"])
    assert "exceeds 95 chars" in joined
    assert "#shorts" in joined
    assert "data_card" in joined
    assert "1080x1920" in joined
    assert "maximum envelope" in joined
    assert "short_remotion_*.mp4" in joined
    assert "QA frames" in joined


def test_validate_project_qa_rejects_misaligned_captions_and_nonvertical_scene_art(tmp_path: Path) -> None:
    ctx = _write_valid_project(tmp_path)
    (ctx.captions_path).write_text(
        json.dumps(
            [
                {"text": "First", "startMs": 0, "endMs": 500},
                {"text": "Second", "startMs": 100, "endMs": 31000},
            ]
        ),
        encoding="utf-8",
    )
    Image.new("RGB", (720, 1280), (10, 40, 80)).save(ctx.media_dir / "s_01.jpg", "JPEG")

    report = validate_project_qa(ctx)

    assert report["passed"] is False
    joined = "\n".join(report["errors"])
    assert "overlaps the previous caption" in joined
    assert "more than 250ms after audio duration" in joined
    assert "Scene 0 image must be 1080x1920" in joined


def test_gate_all_pauses_before_upload_without_allow_upload(tmp_path: Path, monkeypatch) -> None:
    ctx = _write_valid_project(tmp_path)
    (ctx.work_dir / "renders" / "short_remotion_test.mp4").write_bytes(b"mp4")
    Image.new("RGB", (1080, 1920), (1, 2, 3)).save(ctx.qa_frames_dir / "f1.jpg", "JPEG")
    Image.new("RGB", (1080, 1920), (4, 5, 6)).save(ctx.qa_frames_dir / "f2.jpg", "JPEG")

    called = {"upload": False}
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("src.pipeline.run_project.run_gate1", lambda c: {})
    monkeypatch.setattr("src.pipeline.run_project.run_gate2", lambda c, import_dir=None, skip_stills=False: None)
    monkeypatch.setattr("src.pipeline.run_project.run_gate4", lambda c: (c.work_dir / "renders" / "short_remotion_test.mp4", c.work_dir / "thumbnail.jpg"))

    def fake_gate5(*args, **kwargs):
        called["upload"] = True
        return {}

    monkeypatch.setattr("src.pipeline.run_project.run_gate5", fake_gate5)
    monkeypatch.setattr(
        sys,
        "argv",
        ["run_project", "--channel", "trendinshortsdaily", "--project", "20261215_test-short", "--gate", "all", "--privacy", "unlisted"],
    )
    run_project_main()
    assert called["upload"] is False


def test_gate5_auto_scheduled_refuses_when_qa_fails(tmp_path: Path, monkeypatch) -> None:
    ctx = _write_valid_project(tmp_path, duration=12.0)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_project",
            "--channel",
            "trendinshortsdaily",
            "--project",
            "20261215_test-short",
            "--gate",
            "gate5",
            "--privacy",
            "scheduled",
            "--auto-scheduled",
        ],
    )
    try:
        run_project_main()
        raise AssertionError("Expected SystemExit when QA fails under --auto-scheduled")
    except SystemExit as exc:
        assert "Refusing auto-scheduled upload" in str(exc)


def test_gate5_refuses_when_script_qa_missing_failed_or_stale(tmp_path: Path) -> None:
    import pytest

    from src.pipeline.run_project import run_gate5
    from src.pipeline.script_quality import script_fingerprint

    ctx = _write_valid_project(tmp_path)
    (ctx.work_dir / "renders" / "short_remotion_test.mp4").write_bytes(b"mp4")
    Image.new("RGB", (1080, 1920), (1, 2, 3)).save(ctx.qa_frames_dir / "f1.jpg", "JPEG")
    Image.new("RGB", (1080, 1920), (4, 5, 6)).save(ctx.qa_frames_dir / "f2.jpg", "JPEG")

    with pytest.raises(RuntimeError, match="missing source-grounded script_qa.json"):
        run_gate5(ctx, privacy="scheduled")

    script = json.loads(ctx.script_path.read_text(encoding="utf-8"))
    ctx.script_qa_path.write_text(
        json.dumps(
            {
                "passed": False,
                "score": 20,
                "accepted_fallback": True,
                "errors": ["Below 80"],
                "script_sha256": script_fingerprint(script),
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="script content QA did not pass"):
        run_gate5(ctx, privacy="scheduled")

    ctx.script_qa_path.write_text(
        json.dumps(
            {
                "passed": True,
                "score": 90,
                "script_sha256": "stale-hash",
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError, match="script changed after source-grounded content QA"):
        run_gate5(ctx, privacy="scheduled")
