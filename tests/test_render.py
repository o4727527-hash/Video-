"""Unit tests for ``stage5_render`` pure helpers and Pillow scene rendering.

MoviePy and other render-time libraries stay lazily imported inside the
production functions; these tests cover duration math, plan validation, and
the Pillow scene image renderer only.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from stage5_render import (
    render_pillow_scene,
    scene_duration_sum,
    validate_scenes,
)


def _scene(
    duration: float = 60.0,
    technique: str = "pillow",
    transition_in: str = "cut",
    transition_out: str = "cut",
    index: int = 0,
    text: str = "Evidence under the microscope",
) -> dict:
    """Build a minimal valid scene dictionary for validation tests."""
    return {
        "beat_index": index,
        "duration_s": duration,
        "technique": technique,
        "transition_in": transition_in,
        "transition_out": transition_out,
        "content": {"text": text},
    }


class TestSceneDurationSum:
    """Tests for the total-duration accumulator."""

    def test_sums_numeric_durations(self):
        scenes = [
            {"duration_s": 10},
            {"duration_s": 20.5},
            {"duration_s": 9.0},
        ]

        assert scene_duration_sum(scenes) == pytest.approx(39.5)

    def test_missing_or_non_numeric_count_as_zero(self):
        scenes = [{"duration_s": "oops"}, {}, {"duration_s": 5}]

        assert scene_duration_sum(scenes) == 5.0

    def test_empty_list_is_zero(self):
        assert scene_duration_sum([]) == 0.0


class TestValidateScenes:
    """Tests for scene-plan schema and duration validation."""

    def test_missing_scenes_reports_error(self):
        errors = validate_scenes({"scenes": []}, "long")

        assert errors
        assert any("no scenes" in message.lower() for message in errors)

    def test_valid_long_plan_has_no_errors(self):
        scenes = [_scene(600.0, index=0)]

        assert validate_scenes({"scenes": scenes}, "long") == []

    def test_valid_reels_plan_has_no_errors(self):
        scenes = [_scene(80.0, index=0)]

        assert validate_scenes({"scenes": scenes}, "reels") == []

    def test_over_target_duration_flagged(self):
        scenes = [_scene(900.0)]

        errors = validate_scenes({"scenes": scenes}, "long")

        assert any("outside" in message for message in errors)

    def test_under_target_duration_flagged(self):
        scenes = [_scene(200.0)]

        errors = validate_scenes({"scenes": scenes}, "long")

        assert any("outside" in message for message in errors)

    def test_unknown_technique_flagged(self):
        scenes = [_scene(600.0, technique="magic")]

        errors = validate_scenes({"scenes": scenes}, "long")

        assert any("technique" in message for message in errors)

    def test_unknown_transition_in_flagged(self):
        scenes = [_scene(600.0, transition_in="slow_zoom")]

        errors = validate_scenes({"scenes": scenes}, "long")

        assert any("transition_in" in message for message in errors)

    def test_unknown_transition_out_flagged(self):
        scenes = [_scene(600.0, transition_out="dissolve")]

        errors = validate_scenes({"scenes": scenes}, "long")

        assert any("transition_out" in message for message in errors)

    def test_non_positive_duration_flagged(self):
        scenes = [_scene(-3.0)]

        errors = validate_scenes({"scenes": scenes}, "long")

        assert any("invalid duration_s" in message for message in errors)

    def test_reels_over_duration_flagged(self):
        scenes = [_scene(200.0)]

        errors = validate_scenes({"scenes": scenes}, "reels")

        assert errors


class TestRenderPillowScene:
    """Tests for the Pillow fallback scene renderer."""

    def test_creates_png_with_requested_size(self, tmp_path):
        from PIL import Image

        scene = _scene(10.0, index=2, text="The Vanishing of Flight 370")
        out_path = render_pillow_scene(scene, tmp_path, (320, 180))

        assert Path(out_path).is_file()
        with Image.open(out_path) as image:
            assert image.size == (320, 180)
            assert image.format == "PNG"

    def test_missing_text_falls_back_to_beat_label(self, tmp_path):
        scene = {"beat_index": 4, "duration_s": 5.0}

        out_path = render_pillow_scene(scene, tmp_path, (160, 90))

        assert Path(out_path).is_file()
        assert Path(out_path).stat().st_size > 0

    def test_output_path_uses_beat_index(self, tmp_path):
        scene = _scene(5.0, index=7)

        out_path = render_pillow_scene(scene, tmp_path, (160, 90))

        assert out_path.name == "scene_7.png"
