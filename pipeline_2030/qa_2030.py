#!/usr/bin/env python3
"""Automated QA for 2030 9:16 3D engineering Shorts."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


def main() -> int:
    if len(sys.argv) < 3:
        print("Usage: qa_2030.py <video.mp4> <qa_dir>")
        return 1

    video = Path(sys.argv[1])
    qa_dir = Path(sys.argv[2])
    qa_dir.mkdir(parents=True, exist_ok=True)

    probe = json.loads(
        run([
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration:stream=codec_type,width,height,r_frame_rate",
            "-of", "json", str(video),
        ]).stdout
    )
    dur = float(probe["format"]["duration"])
    v_streams = [s for s in probe.get("streams", []) if s.get("codec_type") == "video"]
    a_streams = [s for s in probe.get("streams", []) if s.get("codec_type") == "audio"]
    width = int(v_streams[0]["width"]) if v_streams else 0
    height = int(v_streams[0]["height"]) if v_streams else 0

    blk = run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
        "-vf", "blackdetect=d=0.15:pix_th=0.10", "-f", "null", "-",
    ]).stderr
    black_spans = re.findall(r"black_start:([\d.]+)\s+black_end:([\d.]+)", blk)

    frz = run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
        "-vf", "freezedetect=n=0.002:d=0.6", "-f", "null", "-",
    ]).stderr
    freeze_spans = re.findall(r"freeze_start:\s*([\d.]+)", frz)

    eb = run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
        "-af", "ebur128=peak=true", "-f", "null", "-",
    ]).stderr
    lufs_matches = re.findall(r"I:\s*(-?[\d.]+)\s*LUFS", eb)
    lufs = float(lufs_matches[-1]) if lufs_matches else -99.0
    

    # Generate 4x6 contact sheet (24 evenly spaced frames)
    fps_step = max(0.25, 26.0 / max(0.5, dur))
    sheet = qa_dir / "sheet.jpg"
    run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(video),
        "-vf", f"fps={fps_step:.4f},scale=270:-1,tile=6x4",
        "-frames:v", "1", "-q:v", "3", str(sheet),
    ])

    ok = (
        width == 1080
        and height == 1920
        and len(a_streams) >= 1
        and len(black_spans) == 0
        and len(freeze_spans) == 0
        and lufs > -28.0
    )

    report = {
        "ok": ok,
        "duration": round(dur, 2),
        "resolution": f"{width}x{height}",
        "audio_streams": len(a_streams),
        "black_spans": black_spans,
        "freeze_spans": freeze_spans,
        "integrated_lufs": lufs,
    }
    (qa_dir / "qa.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (qa_dir / "report.md").write_text(
        f"# 2030 QA Report\n\n"
        f"- ok: {ok}\n"
        f"- duration: {dur:.2f}s\n"
        f"- resolution: {width}x{height}\n"
        f"- audio_streams: {len(a_streams)}\n"
        f"- black: {black_spans}\n"
        f"- frozen: {freeze_spans}\n"
        f"- integrated_lufs: {lufs:.1f} LUFS\n",
        encoding="utf-8",
    )
    print(json.dumps(report))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
