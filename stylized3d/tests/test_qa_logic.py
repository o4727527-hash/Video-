"""Non-Blender tests for QA frame analysis and sampling logic."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from qa.check_frames import analyze_image_array, run_qa, sample_frame_indices
from scripts.make_plan_sample import build_sample_plan


class TestQALogic(unittest.TestCase):
    def test_sample_frame_indices_picks_up_to_12(self) -> None:
        self.assertEqual(len(sample_frame_indices(120, 12)), 12)
        self.assertEqual(sample_frame_indices(5, 12), [0, 1, 2, 3, 4])
        self.assertEqual(sample_frame_indices(0, 12), [])

    def test_blank_frame_detected(self) -> None:
        black = np.zeros((120, 80, 3), dtype=np.uint8)
        res = analyze_image_array(black)
        self.assertFalse(res["passed"])
        self.assertIn("blank_or_black", res["issues"])

    def test_firefly_frame_detected(self) -> None:
        rng = np.random.default_rng(7)
        img = rng.integers(50, 90, size=(100, 100, 3), dtype=np.uint8)
        # Inject >0.2% isolated pure-white firefly pixels
        img[::10, ::10] = 255
        res = analyze_image_array(img)
        self.assertFalse(res["passed"])
        self.assertIn("fireflies", res["issues"])

    def test_clean_subject_frame_passes(self) -> None:
        img = np.full((160, 90, 3), 85, dtype=np.uint8)
        # Draw a soft stylized subject in the center
        img[40:120, 25:65] = [210, 155, 125]
        img[50:70, 35:55] = [90, 120, 180]
        res = analyze_image_array(img)
        self.assertTrue(res["passed"])
        self.assertEqual(res["issues"], [])

    def test_run_qa_reports_failed_scene_indices(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            plan_path = tmp_path / "plan.json"
            plan_path.write_text(json.dumps(build_sample_plan()), encoding="utf-8")
            frames_dir = tmp_path / "frames"
            frames_dir.mkdir()

            # Scene 0 (frames 1..120 at 12fps): blank frame -> should fail
            Image.fromarray(np.zeros((64, 36, 3), dtype=np.uint8)).save(
                frames_dir / "frame_00001.png"
            )
            # Scene 1 (frames 121..264 at 12fps): valid frame -> should pass
            good = np.full((64, 36, 3), 90, dtype=np.uint8)
            good[16:48, 10:26] = [200, 140, 110]
            Image.fromarray(good).save(frames_dir / "frame_00125.png")

            report_path = tmp_path / "qa_report.json"
            report = run_qa(plan_path, frames_dir, report_path, fps=12, sample_count=12)
            self.assertFalse(report["all_passed"])
            self.assertEqual(report["failed_scene_indices"], [0])


if __name__ == "__main__":
    unittest.main()
