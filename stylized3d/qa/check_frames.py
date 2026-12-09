"""QA frame inspector: samples 12 frames and checks blank, fireflies, missing subject, and framing."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.estimator import scene_frame_ranges
from engine.schema import load_and_validate_plan


def sample_frame_indices(total_frames: int, sample_count: int = 12) -> List[int]:
    """Select up to `sample_count` evenly spaced 0-based indices."""
    if total_frames <= 0:
        return []
    if total_frames <= sample_count:
        return list(range(total_frames))
    step = (total_frames - 1) / float(sample_count - 1)
    return sorted({int(round(i * step)) for i in range(sample_count)})


def analyze_image_array(rgb: np.ndarray) -> Dict[str, Any]:
    """Run pixel-level QA heuristics on an HxWx3 uint8 array."""
    arr = rgb.astype(np.float32) / 255.0
    luma = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]

    mean_luma = float(np.mean(luma))
    std_luma = float(np.std(luma))
    is_blank = (mean_luma < 0.015) or (std_luma < 0.008)

    # Firefly heuristic: isolated extreme bright pixels far above local 3x3 median
    padded = np.pad(luma, 1, mode="edge")
    neighbors = [
        padded[dy : dy + luma.shape[0], dx : dx + luma.shape[1]]
        for dy in range(3)
        for dx in range(3)
        if not (dy == 1 and dx == 1)
    ]
    neighbor_median = np.median(np.stack(neighbors, axis=0), axis=0)
    firefly_mask = (luma > 0.92) & ((luma - neighbor_median) > 0.55)
    firefly_ratio = float(np.mean(firefly_mask))
    has_fireflies = firefly_ratio > 0.002

    # Subject presence & framing heuristic:
    # Check center 60% crop vs edge variance/energy
    h, w = luma.shape
    cy0, cy1 = int(h * 0.2), int(h * 0.8)
    cx0, cx1 = int(w * 0.2), int(w * 0.8)
    center = luma[cy0:cy1, cx0:cx1]
    center_std = float(np.std(center))

    border_top = float(np.std(luma[: int(h * 0.1), :]))
    border_bot = float(np.std(luma[int(h * 0.9) :, :]))
    border_left = float(np.std(luma[:, : int(w * 0.08)]))
    border_right = float(np.std(luma[:, int(w * 0.92) :]))
    edge_activity = max(border_top, border_bot, border_left, border_right)

    missing_subject = center_std < 0.012
    out_of_frame = (center_std < 0.025) and (edge_activity > center_std * 2.5)

    issues: List[str] = []
    if is_blank:
        issues.append("blank_or_black")
    if has_fireflies:
        issues.append("fireflies")
    if missing_subject:
        issues.append("missing_character_or_subject")
    if out_of_frame:
        issues.append("subject_out_of_frame")

    return {
        "mean_luma": round(mean_luma, 4),
        "std_luma": round(std_luma, 4),
        "firefly_ratio": round(firefly_ratio, 6),
        "issues": issues,
        "passed": len(issues) == 0,
    }


def frame_to_scene_index(frame_num: int, ranges: List[Tuple[int, int]]) -> int:
    for idx, (start_f, end_f) in enumerate(ranges):
        if start_f <= frame_num < end_f:
            return idx
    return -1


def run_qa(
    plan_path: str | Path,
    frames_dir: str | Path,
    report_out: str | Path,
    fps: int = 12,
    sample_count: int = 12,
) -> Dict[str, Any]:
    plan = load_and_validate_plan(plan_path)
    ranges = scene_frame_ranges(plan["scenes"], fps)
    frames_path = Path(frames_dir)
    pngs = sorted(frames_path.glob("frame_*.png"))

    sampled_indices = sample_frame_indices(len(pngs), sample_count=sample_count)
    frame_results: List[Dict[str, Any]] = []
    failed_scenes = set()

    for idx in sampled_indices:
        p = pngs[idx]
        frame_num = int(p.stem.split("_")[1])
        scene_idx = frame_to_scene_index(frame_num, ranges)
        img = Image.open(p).convert("RGB")
        metrics = analyze_image_array(np.asarray(img))
        metrics["file"] = p.name
        metrics["frame"] = frame_num
        metrics["scene_idx"] = scene_idx
        frame_results.append(metrics)
        if not metrics["passed"] and scene_idx >= 0:
            failed_scenes.add(scene_idx)

    report = {
        "sampled_count": len(frame_results),
        "failed_scene_indices": sorted(failed_scenes),
        "all_passed": len(failed_scenes) == 0 and len(frame_results) > 0,
        "frames": frame_results,
    }
    Path(report_out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    if len(sys.argv) < 4:
        raise SystemExit(
            "Usage: python3 qa/check_frames.py <plan.json> <frames_dir> <qa_report.json> [fps]"
        )
    fps_arg = int(sys.argv[4]) if len(sys.argv) > 4 else 12
    res = run_qa(sys.argv[1], sys.argv[2], sys.argv[3], fps=fps_arg)
    print(json.dumps(res, indent=2))
