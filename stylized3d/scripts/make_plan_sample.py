"""Generate a valid sample plan.json for testing or CI runs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.schema import validate_plan


def build_sample_plan(preset: str = "half_res") -> dict:
    plan = {
        "project_title": "The Lantern Courtyard",
        "render_preset": preset,
        "outline_mode": "inverted_hull",
        "toon_shading": False,
        "interpolate_on_twos": False,
        "temporal_denoise": True,
        "scenes": [
            {
                "id": "scene_01_arrival",
                "duration_sec": 10.0,
                "environment": "env_quaternius_courtyard",
                "time_of_day": "golden_hour",
                "mood": "warm_nostalgic",
                "shot_type": "wide",
                "camera_move": "dolly_in",
                "characters": [
                    {
                        "asset_id": "char_quaternius_adventurer",
                        "position": [0.0, 0.0, 0.0],
                        "facing": [0.0, -1.0, 0.0],
                        "animation_clip": "idle",
                        "emotion": "curious",
                    }
                ],
                "props": [
                    {
                        "asset_id": "prop_polyhaven_lantern",
                        "position": [1.1, 0.4, 0.0],
                        "rotation_z_deg": 15.0,
                        "scale": 1.0,
                    }
                ],
                "caption_text": "At sunset, the courtyard held a quiet secret.",
                "narration_text": "At sunset, the courtyard held a quiet secret.",
                "seed": 101,
            },
            {
                "id": "scene_02_discovery",
                "duration_sec": 12.0,
                "environment": "env_quaternius_courtyard",
                "time_of_day": "dusk",
                "mood": "cozy_wonder",
                "shot_type": "medium_close",
                "camera_move": "orbit_right",
                "characters": [
                    {
                        "asset_id": "char_quaternius_adventurer",
                        "position": [0.0, 0.0, 0.0],
                        "facing": [0.3, -1.0, 0.0],
                        "animation_clip": "walk",
                        "emotion": "surprised",
                    }
                ],
                "props": [
                    {
                        "asset_id": "prop_kenney_crate",
                        "position": [-1.3, 0.5, 0.0],
                        "rotation_z_deg": -20.0,
                        "scale": 1.0,
                    }
                ],
                "caption_text": "One glowing lantern changed everything.",
                "narration_text": "One glowing lantern changed everything.",
                "seed": 202,
            },
        ],
    }
    return validate_plan(plan)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="plan/plan.json")
    parser.add_argument("--preset", default="half_res")
    args = parser.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    plan = build_sample_plan(preset=args.preset)
    out_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote validated plan to {out_path}")


if __name__ == "__main__":
    main()
