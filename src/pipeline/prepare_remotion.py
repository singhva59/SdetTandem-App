from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from src.pipeline.context import ChannelContext


def prepare_remotion_bundle(
    manifest_path: Path = Path("work/trendinshortsdaily/manifest.json"),
    public_run_dir: Path = Path("remotion/public/run"),
    props_out: Path = Path("work/trendinshortsdaily/remotion_props.json"),
) -> None:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    captions = json.loads(Path(manifest["captions_path"]).read_text(encoding="utf-8"))
    if public_run_dir.exists():
        shutil.rmtree(public_run_dir)
    public_run_dir.mkdir(parents=True, exist_ok=True)

    audio_src = Path(manifest["audio_path"])
    audio_dst = public_run_dir / audio_src.name
    shutil.copy2(audio_src, audio_dst)

    remotion_scenes = []
    for scene in manifest["scenes"]:
        rel_asset = ""
        if scene["asset_path"]:
            src = Path(scene["asset_path"])
            dst = public_run_dir / src.name
            shutil.copy2(src, dst)
            rel_asset = f"run/{src.name}"
        remotion_scenes.append({**scene, "asset_rel": rel_asset})

    script_path = manifest_path.parent / "script.json"
    script = json.loads(script_path.read_text(encoding="utf-8")) if script_path.exists() else {}

    props = {
        "total_duration_sec": manifest["total_duration_sec"],
        "audio_rel": f"run/{audio_dst.name}",
        "captions": captions,
        "hook_kicker": manifest["hook_kicker"],
        "hook_line_1": manifest.get("hook_line_1") or script.get("hook_line_1", ""),
        "hook_line_2": manifest.get("hook_line_2") or script.get("hook_line_2", ""),
        "bottom_pill": manifest.get("bottom_pill") or script.get("bottom_pill", ""),
        "headline": manifest["headline"],
        "source_label": manifest["source_label"],
        "accent_hex": manifest["accent_hex"],
        "thumbnail_headline": manifest["thumbnail_headline"],
        "channel_handle": manifest["channel_handle"],
        "scenes": remotion_scenes,
    }
    props_out.write_text(json.dumps(props, indent=2), encoding="utf-8")
    print(f"[REMOTION-PREP] Staged assets in {public_run_dir} and wrote {props_out}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage channel assets for Remotion.")
    parser.add_argument("--channel", default=None, help="Channel ID under channels/<id>/")
    parser.add_argument("--project", default=None, help="Project folder under channels/<id>/projects/<project>/")
    args = parser.parse_args()
    ctx = ChannelContext.from_id(args.channel, project=args.project)
    prepare_remotion_bundle(
        manifest_path=ctx.manifest_path,
        public_run_dir=Path("remotion/public/run"),
        props_out=ctx.remotion_props_path,
    )


if __name__ == "__main__":
    main()
