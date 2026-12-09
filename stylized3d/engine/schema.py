"""JSON Schema definition and validation for plan.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import jsonschema

from engine.enums import (
    CameraMove,
    Emotion,
    Mood,
    OutlineMode,
    RenderPreset,
    ShotType,
    TimeOfDay,
)

PLAN_SCHEMA: Dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Stylized3DVideoPlan",
    "type": "object",
    "required": ["project_title", "scenes"],
    "additionalProperties": False,
    "properties": {
        "project_title": {"type": "string", "minLength": 1},
        "render_preset": {
            "type": "string",
            "enum": [e.value for e in RenderPreset],
            "default": RenderPreset.HALF_RES.value,
        },
        "outline_mode": {
            "type": "string",
            "enum": [e.value for e in OutlineMode],
            "default": OutlineMode.INVERTED_HULL.value,
        },
        "toon_shading": {"type": "boolean", "default": False},
        "interpolate_on_twos": {"type": "boolean", "default": False},
        "temporal_denoise": {"type": "boolean", "default": True},
        "scenes": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "required": [
                    "id",
                    "duration_sec",
                    "environment",
                    "time_of_day",
                    "mood",
                    "shot_type",
                    "camera_move",
                    "characters",
                    "props",
                    "caption_text",
                    "narration_text",
                    "seed",
                ],
                "additionalProperties": False,
                "properties": {
                    "id": {"type": "string", "minLength": 1},
                    "duration_sec": {"type": "number", "minimum": 1.0, "maximum": 60.0},
                    "environment": {"type": "string", "minLength": 1},
                    "time_of_day": {
                        "type": "string",
                        "enum": [e.value for e in TimeOfDay],
                    },
                    "mood": {"type": "string", "enum": [e.value for e in Mood]},
                    "shot_type": {
                        "type": "string",
                        "enum": [e.value for e in ShotType],
                    },
                    "camera_move": {
                        "type": "string",
                        "enum": [e.value for e in CameraMove],
                    },
                    "characters": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": [
                                "asset_id",
                                "position",
                                "facing",
                                "animation_clip",
                                "emotion",
                            ],
                            "additionalProperties": False,
                            "properties": {
                                "asset_id": {"type": "string", "minLength": 1},
                                "position": {
                                    "type": "array",
                                    "items": {"type": "number"},
                                    "minItems": 3,
                                    "maxItems": 3,
                                },
                                "facing": {
                                    "type": "array",
                                    "items": {"type": "number"},
                                    "minItems": 3,
                                    "maxItems": 3,
                                },
                                "animation_clip": {"type": "string"},
                                "emotion": {
                                    "type": "string",
                                    "enum": [e.value for e in Emotion],
                                },
                            },
                        },
                    },
                    "props": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["asset_id", "position"],
                            "additionalProperties": False,
                            "properties": {
                                "asset_id": {"type": "string", "minLength": 1},
                                "position": {
                                    "type": "array",
                                    "items": {"type": "number"},
                                    "minItems": 3,
                                    "maxItems": 3,
                                },
                                "rotation_z_deg": {"type": "number", "default": 0.0},
                                "scale": {"type": "number", "minimum": 0.05, "default": 1.0},
                            },
                        },
                    },
                    "caption_text": {"type": "string"},
                    "narration_text": {"type": "string"},
                    "seed": {"type": "integer", "minimum": 0},
                },
            },
        },
    },
}


def validate_plan(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Validate a plan dictionary against PLAN_SCHEMA."""
    jsonschema.validate(instance=plan, schema=PLAN_SCHEMA)
    seen_ids = set()
    for scene in plan["scenes"]:
        sid = scene["id"]
        if sid in seen_ids:
            raise ValueError(f"Duplicate scene id: {sid}")
        seen_ids.add(sid)
    return plan


def load_and_validate_plan(path: str | Path) -> Dict[str, Any]:
    """Load a plan.json file from disk and validate it."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_plan(data)
