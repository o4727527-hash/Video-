"""Non-Blender tests for schema validation and enum consistency."""

from __future__ import annotations

import copy
import unittest

import jsonschema

from engine.enums import (
    CameraMove,
    Emotion,
    Mood,
    OutlineMode,
    RenderPreset,
    ShotType,
    TimeOfDay,
    export_enums_for_prompt,
)
from engine.schema import PLAN_SCHEMA, validate_plan
from scripts.make_plan_sample import build_sample_plan


class TestSchemaAndEnums(unittest.TestCase):
    def test_prompt_enum_export_completeness(self) -> None:
        exported = export_enums_for_prompt()
        self.assertEqual(exported["time_of_day"], [e.value for e in TimeOfDay])
        self.assertEqual(exported["mood"], [e.value for e in Mood])
        self.assertEqual(exported["shot_type"], [e.value for e in ShotType])
        self.assertEqual(exported["camera_move"], [e.value for e in CameraMove])
        self.assertEqual(exported["emotion"], [e.value for e in Emotion])
        self.assertEqual(exported["render_preset"], [e.value for e in RenderPreset])
        self.assertEqual(exported["outline_mode"], [e.value for e in OutlineMode])

    def test_schema_enums_match_python_enums(self) -> None:
        scene_props = PLAN_SCHEMA["properties"]["scenes"]["items"]["properties"]
        self.assertEqual(scene_props["mood"]["enum"], [e.value for e in Mood])
        self.assertEqual(scene_props["time_of_day"]["enum"], [e.value for e in TimeOfDay])
        self.assertEqual(scene_props["shot_type"]["enum"], [e.value for e in ShotType])
        self.assertEqual(scene_props["camera_move"]["enum"], [e.value for e in CameraMove])

    def test_sample_plan_validates(self) -> None:
        plan = build_sample_plan()
        validated = validate_plan(plan)
        self.assertEqual(len(validated["scenes"]), 2)

    def test_duplicate_scene_id_rejected(self) -> None:
        plan = build_sample_plan()
        dup = copy.deepcopy(plan["scenes"][0])
        plan["scenes"].append(dup)
        with self.assertRaises(ValueError):
            validate_plan(plan)

    def test_invalid_mood_rejected(self) -> None:
        plan = build_sample_plan()
        plan["scenes"][0]["mood"] = "not_a_valid_mood"
        with self.assertRaises(jsonschema.ValidationError):
            validate_plan(plan)


if __name__ == "__main__":
    unittest.main()
