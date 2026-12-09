"""Render-time estimator and auto-tuning for CPU Cycles within CI job limits."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple


# Baseline measured anchor from environment specs:
# 540x960 at 96 samples, no-denoise took ~137s on a modest 4-core CPU.
BASE_WIDTH = 540
BASE_HEIGHT = 960
BASE_SAMPLES = 96
BASE_SEC_PER_FRAME = 137.0


@dataclass(frozen=True)
class RenderBudgetPlan:
    fps: int
    samples: int
    width: int
    height: int
    total_frames: int
    estimated_sec_per_frame: float
    estimated_total_sec: float
    fits_budget: bool
    on_twos: bool


def estimate_sec_per_frame(
    width: int,
    height: int,
    samples: int,
    baseline_sec: float = BASE_SEC_PER_FRAME,
) -> float:
    """Estimate Cycles CPU render time per frame scaling linearly with pixels and samples."""
    pixel_ratio = (width * height) / float(BASE_WIDTH * BASE_HEIGHT)
    sample_ratio = samples / float(BASE_SAMPLES)
    # Adaptive sampling + reduced bounces typically save ~25% over raw linear scaling.
    return round(baseline_sec * pixel_ratio * sample_ratio * 0.75, 2)


def pick_render_settings(
    total_duration_sec: float,
    target_width: int,
    target_height: int,
    max_job_sec: float = 21600.0,
    safety_margin: float = 0.80,
    target_sec_per_frame: float = 90.0,
    num_chunks: int = 1,
) -> RenderBudgetPlan:
    """Auto-select fps (24/18/12) and samples so each chunk finishes within budget."""
    effective_budget_sec = max_job_sec * safety_margin * max(1, num_chunks)
    fps_candidates: List[int] = [24, 18, 12]
    sample_candidates: List[int] = [64, 48, 32, 24, 16]

    best_plan: RenderBudgetPlan | None = None

    for fps in fps_candidates:
        total_frames = max(1, int(round(total_duration_sec * fps)))
        for samples in sample_candidates:
            spf = estimate_sec_per_frame(target_width, target_height, samples)
            total_sec = spf * total_frames
            fits = (total_sec <= effective_budget_sec) and (spf <= target_sec_per_frame)
            candidate = RenderBudgetPlan(
                fps=fps,
                samples=samples,
                width=target_width,
                height=target_height,
                total_frames=total_frames,
                estimated_sec_per_frame=spf,
                estimated_total_sec=round(total_sec, 1),
                fits_budget=fits,
                on_twos=(fps == 12),
            )
            if fits:
                return candidate
            best_plan = candidate

    assert best_plan is not None
    return best_plan


def split_scenes_into_chunks(
    scenes: List[Dict],
    max_chunk_sec: float = 15.0,
) -> List[List[int]]:
    """Group scene indices into balanced chunks for GitHub Actions matrix rendering."""
    if not scenes:
        return []
    chunks: List[List[int]] = []
    current_chunk: List[int] = []
    current_dur = 0.0

    for idx, scene in enumerate(scenes):
        dur = float(scene["duration_sec"])
        if current_chunk and (current_dur + dur > max_chunk_sec):
            chunks.append(current_chunk)
            current_chunk = [idx]
            current_dur = dur
        else:
            current_chunk.append(idx)
            current_dur += dur

    if current_chunk:
        chunks.append(current_chunk)
    return chunks


def scene_frame_ranges(scenes: List[Dict], fps: int) -> List[Tuple[int, int]]:
    """Return inclusive-exclusive (start_frame, end_frame) 1-based ranges for each scene."""
    ranges: List[Tuple[int, int]] = []
    cursor = 1
    for scene in scenes:
        count = max(1, int(round(float(scene["duration_sec"]) * fps)))
        ranges.append((cursor, cursor + count))
        cursor += count
    return ranges
