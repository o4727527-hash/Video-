"""Stickman Engine v2 core 2D/3D world, rig, validation, and renderer package."""

from engine.world import WorldScene, PropDefinition, PropInstance, load_world, list_worlds, list_props
from engine.rig import (
    CharacterSpec,
    Pose,
    list_animations,
    list_outfits,
    list_emotions,
    list_builds,
    list_hair_styles,
    sample_pose,
    compute_character_primitives,
)
from engine.validation import (
    ValidationError,
    validate_world_name,
    validate_prop_name,
    validate_character,
    validate_action,
    validate_script,
)
from engine.renderer import FrameRenderer, CameraState

__all__ = [
    "WorldScene",
    "PropDefinition",
    "PropInstance",
    "load_world",
    "list_worlds",
    "list_props",
    "CharacterSpec",
    "Pose",
    "list_animations",
    "list_outfits",
    "list_emotions",
    "list_builds",
    "list_hair_styles",
    "sample_pose",
    "compute_character_primitives",
    "ValidationError",
    "validate_world_name",
    "validate_prop_name",
    "validate_character",
    "validate_action",
    "validate_script",
    "FrameRenderer",
    "CameraState",
]
