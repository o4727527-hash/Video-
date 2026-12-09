"""Canonical enums for plan.json and LLM prompt embedding."""

from __future__ import annotations

from enum import Enum
from typing import Dict, List


class TimeOfDay(str, Enum):
    DAWN = "dawn"
    MORNING = "morning"
    NOON = "noon"
    GOLDEN_HOUR = "golden_hour"
    DUSK = "dusk"
    NIGHT = "night"


class Mood(str, Enum):
    WARM_NOSTALGIC = "warm_nostalgic"
    COZY_WONDER = "cozy_wonder"
    EPIC_ADVENTURE = "epic_adventure"
    MYSTERIOUS_TENSE = "mysterious_tense"
    MELANCHOLIC_RAIN = "melancholic_rain"
    BRIGHT_COMEDIC = "bright_comedic"


class ShotType(str, Enum):
    EXTREME_WIDE = "extreme_wide"
    WIDE = "wide"
    MEDIUM = "medium"
    MEDIUM_CLOSE = "medium_close"
    CLOSE_UP = "close_up"
    LOW_ANGLE_HERO = "low_angle_hero"


class CameraMove(str, Enum):
    STATIC = "static"
    DOLLY_IN = "dolly_in"
    DOLLY_OUT = "dolly_out"
    ORBIT_LEFT = "orbit_left"
    ORBIT_RIGHT = "orbit_right"
    PUSH_IN = "push_in"
    CRANE_UP = "crane_up"
    HANDHELD = "handheld"


class Emotion(str, Enum):
    NEUTRAL = "neutral"
    HAPPY = "happy"
    CURIOUS = "curious"
    SURPRISED = "surprised"
    DETERMINED = "determined"
    WORRIED = "worried"


class RenderPreset(str, Enum):
    TEST = "test"
    HALF_RES = "half_res"
    FINAL = "final"


class OutlineMode(str, Enum):
    NONE = "none"
    INVERTED_HULL = "inverted_hull"
    FREESTYLE = "freestyle"


def export_enums_for_prompt() -> Dict[str, List[str]]:
    """Return all enum values as plain lists for embedding into LLM prompts."""
    return {
        "time_of_day": [e.value for e in TimeOfDay],
        "mood": [e.value for e in Mood],
        "shot_type": [e.value for e in ShotType],
        "camera_move": [e.value for e in CameraMove],
        "emotion": [e.value for e in Emotion],
        "render_preset": [e.value for e in RenderPreset],
        "outline_mode": [e.value for e in OutlineMode],
    }
