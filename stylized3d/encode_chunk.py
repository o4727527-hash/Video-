"""Encode rendered PNG frames for a chunk into an H.264 MP4 using ffmpeg.

CLI:
    python3 encode_chunk.py <plan.json> <chunk> <frames_dir> <out.mp4>
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.estimator import pick_render_settings, scene_frame_ranges, split_scenes_into_chunks
from engine.schema import load_and_validate_plan


def build_ffmpeg_filter_chain(
    temporal_denoise: bool,
    upscale_to_1080: bool,
    interpolate_to_24fps: bool,
) -> str:
    filters: List[str] = []
    if temporal_denoise:
        filters.append("hqdn3d=1.5:1.5:6:6")
        filters.append("atadenoise=0a=0.02:0b=0.04:1a=0.02:1b=0.04")
    if upscale_to_1080:
        filters.append("scale=1080:1920:flags=lanczos")
    if interpolate_to_24fps:
        filters.append("minterpolate=fps=24:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1")
    filters.append("format=yuv420p")
    return ",".join(filters)


def main() -> None:
    if len(sys.argv) != 5:
        raise SystemExit(
            "Usage: python3 encode_chunk.py <plan.json> <chunk> <frames_dir> <out.mp4>"
        )

    plan_path = Path(sys.argv[1])
    chunk_idx = int(sys.argv[2])
    frames_dir = Path(sys.argv[3])
    out_mp4 = Path(sys.argv[4])

    plan = load_and_validate_plan(plan_path)
    presets_data = json.loads((ROOT_DIR / "config" / "presets.json").read_text(encoding="utf-8"))
    preset_name = plan.get("render_preset", "half_res")
    preset = presets_data["render_presets"][preset_name]
    budget_cfg = presets_data["budget"]

    scenes = plan["scenes"]
    total_dur = sum(float(s["duration_sec"]) for s in scenes)
    chunks = split_scenes_into_chunks(scenes)
    if chunk_idx < 0 or chunk_idx >= len(chunks):
        raise ValueError(f"Chunk index {chunk_idx} out of range (0..{len(chunks) - 1})")

    budget_plan = pick_render_settings(
        total_duration_sec=total_dur,
        target_width=int(preset["width"]),
        target_height=int(preset["height"]),
        max_job_sec=float(budget_cfg["ci_job_limit_sec"]),
        safety_margin=float(budget_cfg["safety_margin"]),
        target_sec_per_frame=float(budget_cfg["target_sec_per_frame"]),
        num_chunks=max(1, len(chunks)),
    )

    fps = int(preset["fps"]) if preset_name == "test" else budget_plan.fps
    ranges = scene_frame_ranges(scenes, fps)
    chunk_scenes = chunks[chunk_idx]
    start_frame = ranges[chunk_scenes[0]][0]
    end_frame = ranges[chunk_scenes[-1]][1]
    frame_count = end_frame - start_frame

    vf = build_ffmpeg_filter_chain(
        temporal_denoise=bool(plan.get("temporal_denoise", True)),
        upscale_to_1080=bool(preset.get("upscale_to_1080x1920", False)),
        interpolate_to_24fps=(fps == 12 and bool(plan.get("interpolate_on_twos", False))),
    )

    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg binary not found in PATH")

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-framerate",
        str(fps),
        "-start_number",
        str(start_frame),
        "-i",
        str(frames_dir / "frame_%05d.png"),
        "-frames:v",
        str(frame_count),
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
