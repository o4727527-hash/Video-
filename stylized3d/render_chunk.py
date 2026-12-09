"""Headless Cycles CPU chunk renderer for Blender 4.0.2.

CLI:
    blender -b -P render_chunk.py -- plan=plan/plan.json mode=chunk chunk=0 out=frames
    blender -b -P render_chunk.py -- plan=plan/plan.json mode=scenes scenes=0,2 out=frames
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Dict, List

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.assets import AssetManager, write_licenses_ledger
from engine.camera import setup_camera
from engine.compositor import setup_compositor
from engine.estimator import pick_render_settings, scene_frame_ranges, split_scenes_into_chunks
from engine.lighting import setup_lighting
from engine.look import apply_stylized_look
from engine.scene_builder import build_scene_from_spec
from engine.schema import load_and_validate_plan


def parse_blender_cli_args(argv: List[str]) -> Dict[str, str]:
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parsed: Dict[str, str] = {}
    for token in argv:
        if "=" in token:
            k, v = token.split("=", 1)
            parsed[k.strip()] = v.strip()
    return parsed


def configure_cycles_cpu(
    width: int,
    height: int,
    samples: int,
    adaptive_threshold: float,
    fps: int,
    max_bounces: int = 6,
    diffuse_bounces: int = 2,
    glossy_bounces: int = 2,
) -> None:
    """Configure Cycles on CPU without OpenImageDenoise (apt Blender 4.0.2 safe)."""
    import bpy

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"

    # Explicitly disable Cycles denoising (apt Blender 4.0.2 has no OIDN)
    scene.cycles.use_denoising = False

    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = adaptive_threshold
    scene.cycles.samples = samples
    scene.cycles.sample_clamp_direct = 8.0
    scene.cycles.sample_clamp_indirect = 3.0

    scene.cycles.max_bounces = max_bounces
    scene.cycles.diffuse_bounces = diffuse_bounces
    scene.cycles.glossy_bounces = glossy_bounces
    scene.cycles.transmission_bounces = 2
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 4

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"


def main() -> None:
    import bpy

    args = parse_blender_cli_args(sys.argv)
    plan_path = Path(args.get("plan", "plan/plan.json"))
    mode = args.get("mode", "chunk")
    chunk_idx = int(args.get("chunk", "0"))
    out_dir = Path(args.get("out", "frames"))
    out_dir.mkdir(parents=True, exist_ok=True)

    plan = load_and_validate_plan(plan_path)
    presets_data = json.loads((ROOT_DIR / "config" / "presets.json").read_text(encoding="utf-8"))
    preset_name = plan.get("render_preset", "half_res")
    preset = presets_data["render_presets"][preset_name]
    budget_cfg = presets_data["budget"]

    scenes = plan["scenes"]
    total_dur = sum(float(s["duration_sec"]) for s in scenes)
    chunks = split_scenes_into_chunks(scenes)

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
    samples = int(preset["samples"]) if preset_name == "test" else min(int(preset["samples"]), budget_plan.samples)
    ranges = scene_frame_ranges(scenes, fps)

    if mode == "chunk":
        if chunk_idx < 0 or chunk_idx >= len(chunks):
            raise ValueError(f"Chunk index {chunk_idx} out of range (0..{len(chunks) - 1})")
        target_scene_indices = chunks[chunk_idx]
    elif mode == "scenes":
        raw_indices = [x.strip() for x in args.get("scenes", "").split(",") if x.strip()]
        target_scene_indices = [int(x) for x in raw_indices]
    else:
        raise ValueError(f"Unsupported mode: {mode}")

    asset_mgr = AssetManager(offline_mode=(preset_name == "test"))
    errors_log: List[str] = []
    timings: List[Dict[str, object]] = []

    for s_idx in target_scene_indices:
        scene_spec = scenes[s_idx]
        f_start, f_end = ranges[s_idx]
        built = build_scene_from_spec(
            scene_spec=scene_spec,
            asset_manager=asset_mgr,
            start_frame=f_start,
            end_frame=f_end - 1,
            force_placeholder=(preset_name == "test"),
        )
        errors_log.extend(built.errors)

        apply_stylized_look(
            outline_mode=plan.get("outline_mode", "inverted_hull"),
            toon_shading=bool(plan.get("toon_shading", False)),
        )
        setup_lighting(
            mood=scene_spec["mood"],
            time_of_day=scene_spec["time_of_day"],
            target_obj=built.main_character,
            asset_manager=asset_mgr,
            volumetric_fog=bool(preset.get("volumetric_fog", False)),
            force_placeholder=(preset_name == "test"),
        )
        setup_camera(
            shot_type=scene_spec["shot_type"],
            camera_move=scene_spec["camera_move"],
            start_frame=f_start,
            end_frame=f_end - 1,
            target_obj=built.main_character,
            motion_blur=bool(preset.get("motion_blur", False)),
        )
        setup_compositor(mood=scene_spec["mood"])
        configure_cycles_cpu(
            width=int(preset["width"]),
            height=int(preset["height"]),
            samples=samples,
            adaptive_threshold=float(preset["adaptive_threshold"]),
            fps=fps,
            max_bounces=int(preset.get("max_bounces", 6)),
            diffuse_bounces=int(preset.get("diffuse_bounces", 2)),
            glossy_bounces=int(preset.get("glossy_bounces", 2)),
        )

        bpy.context.scene.frame_start = f_start
        bpy.context.scene.frame_end = f_end - 1

        for frame in range(f_start, f_end):
            frame_file = out_dir / f"frame_{frame:05d}.png"
            if frame_file.exists() and frame_file.stat().st_size > 1024:
                timings.append({"scene_idx": s_idx, "frame": frame, "sec": 0.0, "skipped": True})
                continue

            t0 = time.perf_counter()
            bpy.context.scene.frame_set(frame)
            bpy.context.scene.render.filepath = str(frame_file)
            bpy.ops.render.render(write_still=True)
            dt = round(time.perf_counter() - t0, 3)
            timings.append({"scene_idx": s_idx, "frame": frame, "sec": dt, "skipped": False})

    err_file = out_dir / f"errors_chunk_{chunk_idx}.txt"
    err_file.write_text("\n".join(errors_log), encoding="utf-8")

    timing_file = out_dir / f"timings_chunk_{chunk_idx}.json"
    timing_file.write_text(json.dumps(timings, indent=2), encoding="utf-8")

    write_licenses_ledger(
        list(asset_mgr.used_records.values()),
        out_dir / f"licenses_chunk_{chunk_idx}.json",
    )


if __name__ == "__main__":
    main()
