"""Blender 4.0.2 headless smoke test (primitives only, zero downloads).

Run:
    blender -b -P tests/smoke_blender.py
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.assets import AssetManager
from engine.camera import setup_camera
from engine.compositor import setup_compositor
from engine.lighting import setup_lighting
from engine.look import apply_stylized_look
from engine.scene_builder import build_scene_from_spec
from render_chunk import configure_cycles_cpu


def main() -> None:
    import bpy

    presets = json.loads((ROOT_DIR / "config" / "presets.json").read_text(encoding="utf-8"))
    test_preset = presets["render_presets"]["test"]

    scene_spec = {
        "id": "smoke_scene",
        "duration_sec": 2.0,
        "environment": "env_quaternius_courtyard",
        "time_of_day": "golden_hour",
        "mood": "warm_nostalgic",
        "shot_type": "medium",
        "camera_move": "push_in",
        "characters": [
            {
                "asset_id": "char_quaternius_adventurer",
                "position": [0.0, 0.0, 0.0],
                "facing": [0.0, -1.0, 0.0],
                "animation_clip": "idle",
                "emotion": "happy",
            }
        ],
        "props": [
            {
                "asset_id": "prop_polyhaven_lantern",
                "position": [0.9, 0.2, 0.0],
                "rotation_z_deg": 0.0,
                "scale": 1.0,
            }
        ],
        "caption_text": "Smoke test",
        "narration_text": "Smoke test",
        "seed": 1,
    }

    mgr = AssetManager(offline_mode=True)
    built = build_scene_from_spec(
        scene_spec=scene_spec,
        asset_manager=mgr,
        start_frame=1,
        end_frame=24,
        force_placeholder=True,
    )
    apply_stylized_look(outline_mode="inverted_hull", toon_shading=False)
    setup_lighting(
        mood=scene_spec["mood"],
        time_of_day=scene_spec["time_of_day"],
        target_obj=built.main_character,
        asset_manager=mgr,
        volumetric_fog=False,
        force_placeholder=True,
    )
    setup_camera(
        shot_type=scene_spec["shot_type"],
        camera_move=scene_spec["camera_move"],
        start_frame=1,
        end_frame=24,
        target_obj=built.main_character,
        motion_blur=False,
    )
    setup_compositor(mood=scene_spec["mood"])
    configure_cycles_cpu(
        width=int(test_preset["width"]),
        height=int(test_preset["height"]),
        samples=int(test_preset["samples"]),
        adaptive_threshold=float(test_preset["adaptive_threshold"]),
        fps=int(test_preset["fps"]),
        max_bounces=int(test_preset["max_bounces"]),
        diffuse_bounces=int(test_preset["diffuse_bounces"]),
        glossy_bounces=int(test_preset["glossy_bounces"]),
    )

    with tempfile.TemporaryDirectory() as tmp:
        out_png = Path(tmp) / "smoke_frame_00001.png"
        bpy.context.scene.frame_set(1)
        bpy.context.scene.render.filepath = str(out_png)
        bpy.ops.render.render(write_still=True)

        assert out_png.exists(), f"Rendered PNG missing: {out_png}"
        size = out_png.stat().st_size
        assert size > 2048, f"Rendered PNG looks blank or corrupt (size={size} bytes)"

        # Verify pixel variance using Blender's image loader (zero external deps)
        img = bpy.data.images.load(str(out_png))
        pixels = list(img.pixels[:])
        max_val = max(pixels) if pixels else 0.0
        min_val = min(pixels) if pixels else 0.0
        assert (max_val - min_val) > 0.05, "Rendered image has near-zero dynamic range (blank)"
        print(f"SMOKE TEST PASSED: {out_png.name} ({size} bytes, range={min_val:.3f}..{max_val:.3f})")


if __name__ == "__main__":
    main()
