"""Tests for validation, Gemini prompt enums, factuality verification, audio, and titles."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from audio.mixer import estimate_integrated_lufs, mix_audio_tracks
from audio.sfx import render_ambient_wav, render_sfx_wav
from audio.tts import synthesize_narration
from engine.validation import (
    ValidationError,
    validate_action,
    validate_character,
    validate_prop_name,
    validate_world_name,
)
from engine.world import list_props, list_worlds
from packaging.titles import generate_title_alternatives
from research.fetcher import ResearchSource, assert_topic_unused, mark_topic_used
from research.sources import verify_script_factuality
from scripts.generate_script import build_gemini_prompt


class TestValidationAndPipeline(unittest.TestCase):
    def test_validation_accepts_new_worlds_props_and_rejects_invalid(self) -> None:
        self.assertEqual(validate_world_name("space_station"), "space_station")
        self.assertEqual(validate_prop_name("satellite_dish"), "satellite_dish")
        self.assertEqual(validate_action("sword_fight"), "sword_fight")
        validate_character({
            "name": "Joan",
            "height": 0.98,
            "build": "slim",
            "outfit": "armor",
            "hair_style": "short",
            "emotion": "angry",
            "action": "march",
        })
        with self.assertRaises(ValidationError):
            validate_world_name("nonexistent_world_xyz")
        with self.assertRaises(ValidationError):
            validate_prop_name("nonexistent_prop_xyz")
        with self.assertRaises(ValidationError):
            validate_character({"name": "Bad", "outfit": "spacesuit_invalid"})

    def test_gemini_prompt_contains_all_world_and_prop_enums(self) -> None:
        src = [ResearchSource(title="Test", url="https://example.org", source_type="wikipedia", extract="In 1565, 500 knights defended Malta.", facts=["In 1565, 500 knights defended Malta."])]
        bundle = build_gemini_prompt("Siege of Malta", src)
        self.assertEqual(set(bundle["enums"]["worlds"]), set(list_worlds()))
        self.assertEqual(set(bundle["enums"]["props"]), set(list_props()))

    def test_factuality_verification_rejects_untraceable_numbers(self) -> None:
        sources = [
            ResearchSource(
                title="Malta 1565",
                url="https://en.wikipedia.org/wiki/Great_Siege_of_Malta",
                source_type="wikipedia",
                extract="In 1565, about 500 knights held out for 116 days.",
                facts=["In 1565, about 500 knights held out for 116 days."],
            )
        ]
        good_script = {"scenes": [{"narration": "In 1565, 500 knights lasted 116 days.", "caption": "SIEGE 1565"}]}
        ok, bad = verify_script_factuality(good_script, sources)
        self.assertTrue(ok)
        self.assertEqual(bad, [])

        bad_script = {"scenes": [{"narration": "In 1999, 777 ships arrived.", "caption": "YEAR 1999"}]}
        ok2, bad2 = verify_script_factuality(bad_script, sources)
        self.assertFalse(ok2)
        self.assertGreaterEqual(len(bad2), 2)

    def test_used_topics_rejects_duplicates(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "used_topics.json"
            mark_topic_used("Battle of Marathon 490 BC", path=p)
            with self.assertRaises(ValueError):
                assert_topic_unused("Battle of Marathon 490 BC", path=p)

    def test_audio_pipeline_and_titles(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            tts = synthesize_narration("In 1565 a tiny fortress stood firm.", d / "tts.wav", voice="am_michael")
            amb = render_ambient_wav("wind", float(tts["duration_sec"]) + 0.2, d / "amb.wav")
            sfx = render_sfx_wav("whoosh", d / "sfx.wav")
            mix = mix_audio_tracks(tts["wav_path"], amb, sfx, d / "mix.wav", target_lufs=-14.0)
            self.assertTrue(Path(mix["wav_path"]).exists())
            self.assertAlmostEqual(float(mix["target_lufs"]), -14.0, places=1)
            self.assertGreater(float(mix["measured_lufs"]), -22.0)

        titles = generate_title_alternatives("Great Siege of Malta 1565", {"scenes": [{"narration": "How did 500 knights survive?"}]})
        self.assertEqual(len(titles), 3)
        for t in titles:
            self.assertLess(len(t), 60)


if __name__ == "__main__":
    unittest.main()
