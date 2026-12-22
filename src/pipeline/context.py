from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from src.pipeline.env_loader import load_project_env


@dataclass(frozen=True)
class ChannelContext:
    channel_id: str
    channel_dir: Path
    work_dir: Path
    project_id: str | None = None

    @classmethod
    def from_id(cls, channel_id: str | None = None, project: str | None = None) -> ChannelContext:
        load_project_env()
        cid = channel_id or os.getenv("CHANNEL_ID") or "trendinshortsdaily"
        proj = project or os.getenv("PROJECT_ID") or None
        cdir = Path("channels") / cid
        wdir = (cdir / "projects" / proj) if proj else (Path("work") / cid)
        return cls(
            channel_id=cid,
            channel_dir=cdir,
            work_dir=wdir,
            project_id=proj,
        )

    def ensure_project_dirs(self) -> None:
        """Create standard project subdirectories (audio, media, qa_frames, renders)."""
        for sub in (self.audio_dir, self.media_dir, self.qa_frames_dir, self.work_dir / "renders"):
            sub.mkdir(parents=True, exist_ok=True)

    @property
    def qa_frames_dir(self) -> Path:
        return self.work_dir / "qa_frames"

    @property
    def qa_report_path(self) -> Path:
        return self.work_dir / "qa_report.json"

    @property
    def review_state_path(self) -> Path:
        return self.work_dir / "review_state.json"

    @property
    def script_qa_path(self) -> Path:
        return self.work_dir / "script_qa.json"

    @property
    def remotion_props_path(self) -> Path:
        return self.work_dir / "remotion_props.json"

    @property
    def channel_cfg_path(self) -> Path:
        return self.channel_dir / "channel.yaml"

    @property
    def feeds_cfg_path(self) -> Path:
        return self.channel_dir / "feeds.yaml"

    @property
    def history_path(self) -> Path:
        return self.channel_dir / "state" / "published_history.json"

    @property
    def root_secrets_dir(self) -> Path:
        return Path("secrets")

    @property
    def youtube_client_creds_path(self) -> Path:
        return self.root_secrets_dir / "youtube_oauth_client.json"

    @property
    def youtube_creds_path(self) -> Path:
        return self.channel_dir / "secrets" / "youtube_oauth.json"

    @property
    def script_path(self) -> Path:
        return self.work_dir / "script.json"

    @property
    def audio_dir(self) -> Path:
        return self.work_dir / "audio"

    @property
    def audio_meta_path(self) -> Path:
        return self.work_dir / "audio_meta.json"

    @property
    def captions_path(self) -> Path:
        return self.work_dir / "captions.json"

    @property
    def media_dir(self) -> Path:
        return self.work_dir / "media"

    @property
    def manifest_path(self) -> Path:
        return self.work_dir / "manifest.json"

    @property
    def final_video_path(self) -> Path:
        remotion = self.work_dir / "final_short_remotion.mp4"
        return remotion if remotion.exists() else (self.work_dir / "final_short.mp4")

    @property
    def thumbnail_path(self) -> Path:
        remotion = self.work_dir / "thumbnail_remotion.jpg"
        return remotion if remotion.exists() else (self.work_dir / "thumbnail.jpg")

    @property
    def publish_result_path(self) -> Path:
        return self.work_dir / "publish_result.json"

    def timestamped_render_path(self, engine: str = "remotion") -> Path:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        renders_dir = self.work_dir / "renders"
        renders_dir.mkdir(parents=True, exist_ok=True)
        return renders_dir / f"short_{engine}_{ts}.mp4"
