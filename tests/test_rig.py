"""Tests for character rigs, outfits, emotions, 15 actions, 0.2s blending, and seed determinism."""

from __future__ import annotations

import unittest

from engine.renderer import FrameRenderer
from engine.rig import (
    CharacterSpec,
    compute_character_primitives,
    get_blend_duration,
    list_animations,
    list_emotions,
    list_outfits,
    sample_pose,
)
from engine.world import load_world

REQUIRED_ACTIONS = [
    "sword_fight", "ride_horse", "write", "read", "shake_hands",
    "hug", "cry", "climb", "row", "drive", "push", "pull", "bow",
    "argue", "march",
]


class TestCharacterRig(unittest.TestCase):
    def test_required_actions_outfits_emotions_present(self) -> None:
        anims = list_animations()
        for act in REQUIRED_ACTIONS:
            self.assertIn(act, anims)
        self.assertEqual(set(list_outfits()), {"coat", "dress", "uniform", "armor", "robe"})
        self.assertEqual(set(list_emotions()), {"neutral", "angry", "scared", "happy", "sad"})
        self.assertAlmostEqual(get_blend_duration(), 0.2, places=3)

    def test_02s_pose_blending(self) -> None:
        p_prev = sample_pose("idle", t=0.1, seed=7)
        p_next = sample_pose("sword_fight", t=0.1, seed=7)
        p_mid = sample_pose("sword_fight", t=0.1, prev_action="idle", blend_elapsed=0.1, seed=7)
        # Blended right shoulder X rotation must lie strictly between idle and sword_fight
        lo = min(p_prev.joints["r_shoulder"][0], p_next.joints["r_shoulder"][0])
        hi = max(p_prev.joints["r_shoulder"][0], p_next.joints["r_shoulder"][0])
        self.assertTrue(lo <= p_mid.joints["r_shoulder"][0] <= hi)

    def test_all_outfits_and_emotions_solve(self) -> None:
        for outfit in list_outfits():
            for emotion in list_emotions():
                spec = CharacterSpec(
                    name="Hero",
                    height=1.1,
                    build="broad",
                    outfit=outfit,
                    hair_style="spiky",
                    emotion=emotion,
                    action="march",
                )
                prims = compute_character_primitives(spec, t=0.35, seed=99)
                self.assertGreater(len(prims.segments), 5)
                self.assertGreater(len(prims.boxes), 0)

    def test_seed_determinism_byte_exact(self) -> None:
        world_a = load_world("castle", seed=12345)
        world_b = load_world("castle", seed=12345)
        chars = [
            CharacterSpec(name="A", outfit="armor", emotion="angry", action="sword_fight", pos=(-0.6, 0, 5.2)),
            CharacterSpec(name="B", outfit="robe", emotion="scared", action="argue", pos=(0.7, 0, 5.4)),
        ]
        renderer = FrameRenderer(720, 1280)
        frame_1 = renderer.render_frame_rgb(world_a, chars, camera_preset="medium", t=0.45, caption="DETERMINISM TEST", seed=12345)
        frame_2 = renderer.render_frame_rgb(world_b, chars, camera_preset="medium", t=0.45, caption="DETERMINISM TEST", seed=12345)
        self.assertEqual(len(frame_1), 720 * 1280 * 3)
        self.assertEqual(frame_1, frame_2)


if __name__ == "__main__":
    unittest.main()
