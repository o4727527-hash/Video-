import os, subprocess
import numpy as np


def _extract_frames(path, times, W, H):
    frames = []
    for t in times:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.3f}",
               "-i", path, "-frames:v", "1", "-f", "rawvideo",
               "-pix_fmt", "rgb24", "-"]
        raw = subprocess.check_output(cmd)
        if len(raw) == W * H * 3:
            frames.append(np.frombuffer(raw, np.uint8).reshape(H, W, 3))
    return frames


def _frame_score(f):
    gray = f.mean(axis=2)
    std = gray.std()
    gy, gx = np.gradient(gray)
    edge = np.sqrt(gx * gx + gy * gy).mean()
    return std, edge


def check_video(path, scenes, fps, voice_path=None):
    W, H = 720, 1280
    score = 100.0
    failed = []
    for i, sc in enumerate(scenes):
        dur = max(sc["end"] - sc["start"], 0.05)
        times = np.linspace(0, max(dur - 1.0 / fps, 0), 5) + sc["start"]
        frames = _extract_frames(path, times, W, H)
        if not frames:
            failed.append(i); score -= 20; continue
        bad = 0
        for f in frames:
            std, edge = _frame_score(f)
            if std < 6.0 or edge < 0.6:
                bad += 1
        if bad:
            failed.append(i)
            score -= 25 * bad / len(frames)
        cap = np.array([fr[int(H * 0.74):int(H * 0.82), int(W * 0.1):int(W * 0.9)] for fr in frames])
        if cap.size and cap.mean() < 20:
            score -= 5
    if voice_path:
        vdur = float(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", voice_path,
        ]).decode().strip())
        vlen = float(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", path,
        ]).decode().strip())
        if abs(vdur - vlen) > 0.5:
            score -= 10
    return {"score": max(0.0, score), "failed_scenes": sorted(set(failed))}
