"""Extract 12 evenly spaced frames from rendered MP4 for vision quality review."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import List


def get_video_duration_sec(video_path: str | Path) -> float:
    if not shutil.which("ffprobe"):
        return 12.0
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(video_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode == 0:
        try:
            return max(0.5, float(res.stdout.strip()))
        except ValueError:
            pass
    return 12.0


def extract_review_frames(
    video_path: str | Path,
    out_dir: str | Path,
    count: int = 12,
) -> List[Path]:
    """Extract `count` (default 12) evenly spaced PNG frames using FFmpeg."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("review_frame_*.png"):
        old.unlink(missing_ok=True)

    duration = get_video_duration_sec(video_path)
    fps_filter = max(0.05, count / max(0.5, duration))
    pattern = str(out / "review_frame_%02d.png")
    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-vf", f"fps={fps_filter:.6f}",
        "-frames:v", str(count),
        pattern,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Frame extraction failed: {res.stderr[-400:]}")

    frames = sorted(out.glob("review_frame_*.png"))
    return frames[:count]
