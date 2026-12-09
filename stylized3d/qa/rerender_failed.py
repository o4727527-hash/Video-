"""Re-render only failed scenes identified in qa_report.json."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.estimator import scene_frame_ranges
from engine.schema import load_and_validate_plan


def rerender_failed_scenes(
    plan_path: str | Path,
    qa_report_path: str | Path,
    frames_dir: str | Path,
    fps: int = 12,
    blender_bin: str = "blender",
) -> int:
    report = json.loads(Path(qa_report_path).read_text(encoding="utf-8"))
    failed = report.get("failed_scene_indices", [])
    if not failed:
        print("QA passed: no failed scenes to re-render.")
        return 0

    plan = load_and_validate_plan(plan_path)
    ranges = scene_frame_ranges(plan["scenes"], fps)
    frames_path = Path(frames_dir)

    # Remove existing PNGs for failed scenes so render_chunk.py regenerates them
    for s_idx in failed:
        start_f, end_f = ranges[s_idx]
        for f in range(start_f, end_f):
            (frames_path / f"frame_{f:05d}.png").unlink(missing_ok=True)

    if shutil.which(blender_bin) is None:
        raise RuntimeError(f"Blender binary '{blender_bin}' not found in PATH")

    scenes_arg = ",".join(str(i) for i in failed)
    cmd = [
        blender_bin,
        "-b",
        "-P",
        str(ROOT_DIR / "render_chunk.py"),
        "--",
        f"plan={plan_path}",
        "mode=scenes",
        f"scenes={scenes_arg}",
        f"out={frames_dir}",
    ]
    subprocess.run(cmd, check=True)
    return len(failed)


if __name__ == "__main__":
    if len(sys.argv) < 4:
        raise SystemExit(
            "Usage: python3 qa/rerender_failed.py <plan.json> <qa_report.json> <frames_dir> [fps]"
        )
    fps_arg = int(sys.argv[4]) if len(sys.argv) > 4 else 12
    rerender_failed_scenes(sys.argv[1], sys.argv[2], sys.argv[3], fps=fps_arg)
