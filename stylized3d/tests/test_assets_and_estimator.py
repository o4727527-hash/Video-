"""Non-Blender tests for asset manifest parsing, offline fallback, and render estimator."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from engine.assets import AssetManager, parse_asset_manifest, write_licenses_ledger
from engine.estimator import (
    estimate_sec_per_frame,
    pick_render_settings,
    scene_frame_ranges,
    split_scenes_into_chunks,
)
from scripts.make_plan_sample import build_sample_plan


class TestAssetsAndEstimator(unittest.TestCase):
    def test_manifest_parses_all_cc0(self) -> None:
        cache_dir, records = parse_asset_manifest()
        self.assertGreaterEqual(len(records), 8)
        for rec in records.values():
            self.assertEqual(rec.license, "CC0-1.0")
            self.assertTrue(rec.url_unverified)
            self.assertEqual(rec.sha256, "")
        self.assertTrue(str(cache_dir).endswith("engine_assets"))

    def test_offline_asset_fallback_never_crashes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = AssetManager(cache_dir=tmp, offline_mode=True)
            res = mgr.resolve("char_quaternius_adventurer")
            self.assertTrue(res.is_placeholder)
            self.assertIsNone(res.local_path)
            self.assertIsNotNone(res.error)

            ledger = write_licenses_ledger(
                list(mgr.used_records.values()),
                Path(tmp) / "licenses.json",
            )
            data = json.loads(ledger.read_text(encoding="utf-8"))
            self.assertEqual(len(data["assets"]), 1)

    def test_estimator_respects_budget(self) -> None:
        spf_half = estimate_sec_per_frame(540, 960, 48)
        self.assertLess(spf_half, 90.0)

        plan = pick_render_settings(
            total_duration_sec=30.0,
            target_width=1080,
            target_height=1920,
            max_job_sec=21600.0,
            safety_margin=0.80,
            target_sec_per_frame=90.0,
            num_chunks=3,
        )
        self.assertIn(plan.fps, (12, 18, 24))
        self.assertGreater(plan.total_frames, 0)

    def test_chunk_splitting_and_frame_ranges(self) -> None:
        plan = build_sample_plan()
        chunks = split_scenes_into_chunks(plan["scenes"], max_chunk_sec=15.0)
        self.assertEqual(chunks, [[0], [1]])
        ranges = scene_frame_ranges(plan["scenes"], fps=12)
        self.assertEqual(ranges, [(1, 121), (121, 265)])


if __name__ == "__main__":
    unittest.main()
