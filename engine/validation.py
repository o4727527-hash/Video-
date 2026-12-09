"""Schema and domain validation against JSON world/prop/rig/voice configs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from engine.world import list_props, list_worlds

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"

VALID_BUILDS = ("slim", "average", "broad", "stocky")
VALID_OUTFITS = ("coat", "dress", "uniform", "armor", "robe")
VALID_HAIR_STYLES = ("short", "long", "spiky", "bun", "bald", "beard")
VALID_EMOTIONS = ("neutral", "angry", "scared", "happy", "sad")
VALID_CAMERAS = ("wide", "medium", "closeup", "low_angle", "pan_left", "pan_right", "overhead")


class ValidationError(ValueError):
    """Raised when a world, prop, character, action, or script fails validation."""


def _load_valid_animations() -> List[str]:
    with open(CONFIG_DIR / "animations.json", "r", encoding="utf-8") as f:
        data = json.load(f)
    return sorted(data.get("animations", {}).keys())


def _load_valid_voices() -> List[str]:
    with open(CONFIG_DIR / "voices.json", "r", encoding="utf-8") as f:
        data = json.load(f)
    return sorted(data.get("voices", {}).keys())


def validate_world_name(world_name: str) -> str:
    worlds = list_worlds()
    if world_name not in worlds:
        raise ValidationError(f"Invalid world '{world_name}'. Must be one of: {worlds}")
    return world_name


def validate_prop_name(prop_name: str) -> str:
    props = list_props()
    if prop_name not in props:
        raise ValidationError(f"Invalid prop '{prop_name}'. Must be one of: {props}")
    return prop_name


def validate_action(action: str) -> str:
    actions = _load_valid_animations()
    if action not in actions:
        raise ValidationError(f"Invalid action '{action}'. Must be one of: {actions}")
    return action


def validate_voice(voice: str) -> str:
    voices = _load_valid_voices()
    if voice not in voices:
        raise ValidationError(f"Invalid voice '{voice}'. Must be one of: {voices}")
    return voice


def validate_character(char: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(char, dict):
        raise ValidationError("Character definition must be an object.")
    name = str(char.get("name", "")).strip()
    if not name:
        raise ValidationError("Character missing non-empty 'name'.")

    height = float(char.get("height", 1.0))
    if not (0.65 <= height <= 1.45):
        raise ValidationError(f"Character '{name}' height {height} out of bounds [0.65, 1.45].")

    build = str(char.get("build", "average"))
    if build not in VALID_BUILDS:
        raise ValidationError(f"Character '{name}' invalid build '{build}'. Allowed: {VALID_BUILDS}")

    outfit = str(char.get("outfit", "coat"))
    if outfit not in VALID_OUTFITS:
        raise ValidationError(f"Character '{name}' invalid outfit '{outfit}'. Allowed: {VALID_OUTFITS}")

    hair_style = str(char.get("hair_style", "short"))
    if hair_style not in VALID_HAIR_STYLES:
        raise ValidationError(
            f"Character '{name}' invalid hair_style '{hair_style}'. Allowed: {VALID_HAIR_STYLES}"
        )

    emotion = str(char.get("emotion", "neutral"))
    if emotion not in VALID_EMOTIONS:
        raise ValidationError(f"Character '{name}' invalid emotion '{emotion}'. Allowed: {VALID_EMOTIONS}")

    if "action" in char:
        validate_action(str(char["action"]))

    return char


def validate_scene(scene: Dict[str, Any], index: int = 0) -> Dict[str, Any]:
    if not isinstance(scene, dict):
        raise ValidationError(f"Scene {index} must be an object.")
    validate_world_name(str(scene.get("world", "")))

    for p in scene.get("props", []):
        p_name = p["name"] if isinstance(p, dict) else str(p)
        validate_prop_name(p_name)

    camera = str(scene.get("camera", "medium"))
    if camera not in VALID_CAMERAS:
        raise ValidationError(f"Scene {index} invalid camera '{camera}'. Allowed: {VALID_CAMERAS}")

    duration = float(scene.get("duration_sec", 4.0))
    if not (1.0 <= duration <= 25.0):
        raise ValidationError(f"Scene {index} duration_sec {duration} must be between 1.0 and 25.0.")

    narration = str(scene.get("narration", "")).strip()
    if not narration:
        raise ValidationError(f"Scene {index} missing non-empty 'narration'.")

    characters = scene.get("characters", [])
    if not characters:
        raise ValidationError(f"Scene {index} must contain at least 1 character.")
    for c in characters:
        validate_character(c)
    return scene


def validate_script(script: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(script, dict):
        raise ValidationError("Script payload must be a JSON object.")
    if not str(script.get("topic", "")).strip():
        raise ValidationError("Script missing 'topic'.")
    if "voice" in script:
        validate_voice(str(script["voice"]))
    scenes = script.get("scenes", [])
    if not isinstance(scenes, list) or not scenes:
        raise ValidationError("Script must contain a non-empty 'scenes' list.")
    for idx, scene in enumerate(scenes):
        validate_scene(scene, index=idx)
    return script
