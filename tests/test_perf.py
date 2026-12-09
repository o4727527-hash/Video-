"""Strict CPU performance benchmark: must render 720x1280 < 0.3s/frame across 10 random worlds."""

from __future__ import annotations

import random
import time
import unittest

from engine.renderer import FrameRenderer
from engine.rig import CharacterSpec
from engine.world import list_worlds, load_world

MAX_SEC_PER_FRAME = 0.30


class TestRenderPerformance(unittest.TestCase):
    def test_10_random_worlds_under_0_3s_per_frame(self) -> None:
        rng = random.Random(2026)
        chosen_worlds = rng.sample(list_worlds(), 10)
        renderer = FrameRenderer(width=720, height=1280)
        chars = [
            CharacterSpec(
                name="Hero",
                height=1.05,
                build="broad",
                outfit="armor",
                hair_style="short",
                emotion="angry",
                pos=(-0.6, 0.0, 5.2),
                action="sword_fight",
            ),
            CharacterSpec(
                name="Companion",
                height=0.95,
                build="slim",
                outfit="coat",
                hair_style="long",
                emotion="happy",
                pos=(0.7, 0.0, 5.5),
                action="march",
            ),
        ]

        timings = []
        for idx, wname in enumerate(chosen_worlds):
            world = load_world(wname, seed=100 + idx)
            t0 = time.perf_counter()
            rgb = renderer.render_frame_rgb(
                world=world,
                characters=chars,
                camera_preset="medium",
                t=0.25,
                caption=f"WORLD {wname.upper()}",
                seed=100 + idx,
            )
            elapsed = time.perf_counter() - t0
            self.assertEqual(len(rgb), 720 * 1280 * 3)
            timings.append((wname, elapsed))
            self.assertLess(
                elapsed,
                MAX_SEC_PER_FRAME,
                f"World '{wname}' rendered in {elapsed:.4f}s (> {MAX_SEC_PER_FRAME}s limit)",
            )

        avg = sum(t for _, t in timings) / len(timings)
        self.assertLess(avg, MAX_SEC_PER_FRAME)


if __name__ == "__main__":
    unittest.main()
