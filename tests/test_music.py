"""Unit tests for ``utils.music_generator``: scale/chord builders and fallback.

``midiutil`` and ``fluidsynth`` are never required: the tested helpers are
pure arithmetic, and the render fallback writes a silent WAV when the
SoundFont or synthesizer is unavailable.
"""

from __future__ import annotations

from pathlib import Path

from utils.music_generator import (
    CHORDS,
    SCALES,
    _build_chord_progression,
    _get_scale_notes,
    generate_music,
)


class TestGetScaleNotes:
    """Tests for scale lookup with a C-major fallback."""

    def test_known_scale_returns_exact_notes(self):
        assert _get_scale_notes("D_minor") == SCALES["D_minor"]
        assert _get_scale_notes("E_minor") == SCALES["E_minor"]
        assert _get_scale_notes("C_major") == SCALES["C_major"]

    def test_unknown_scale_falls_back_to_c_major(self):
        assert _get_scale_notes("Z_phrygian_unknown") == SCALES["C_major"]

    def test_returns_independent_copy(self):
        notes = _get_scale_notes("D_minor")
        notes.append(999)

        assert _get_scale_notes("D_minor") == SCALES["D_minor"]


class TestBuildChordProgression:
    """Tests for roman-numeral resolution into concrete MIDI chords."""

    def test_tense_progression_matches_expected_intervals(self):
        scale = _get_scale_notes("D_minor")
        chords = _build_chord_progression("i-VI-III-VII", scale)
        root = scale[0]
        expected = [
            [root + offset for offset in CHORDS["i"]],
            [root + offset for offset in CHORDS["VI"]],
            [root + offset for offset in CHORDS["III"]],
            [root + offset for offset in CHORDS["VII"]],
        ]

        assert chords == expected

    def test_epic_progression_has_four_major_chords(self):
        scale = _get_scale_notes("G_minor")
        chords = _build_chord_progression("I-V-vi-IV", scale)

        assert len(chords) == 4
        assert chords[0] == [scale[0] + offset for offset in CHORDS["I"]]
        assert chords[2] == [scale[0] + offset for offset in CHORDS["vi"]]

    def test_unknown_numeral_falls_back_to_major_triad(self):
        scale_notes = [60, 62, 64, 65, 67, 69, 71, 72]
        chords = _build_chord_progression("i-XXQ", scale_notes)

        assert chords[1] == [60 + offset for offset in (0, 4, 7)]


class TestGenerateMusicFallback:
    """Tests that rendering never crashes without synth assets."""

    def test_silent_wav_created_when_soundfont_missing(self, tmp_path):
        output = tmp_path / "tense.wav"

        result = generate_music(
            "tense",
            1.0,
            output,
            soundfont_path="/nonexistent/missing.sf2",
        )

        result_path = Path(result)
        assert result_path.is_file()
        assert result_path.stat().st_size > 0
        assert result_path.suffix == ".wav"

    def test_suffix_normalized_to_wav(self, tmp_path):
        output = tmp_path / "sad.mp3"

        result = generate_music(
            "sad",
            1.0,
            output,
            soundfont_path="/nonexistent/missing.sf2",
        )

        assert Path(result).suffix == ".wav"
        assert Path(result).is_file()

    def test_unknown_mood_still_renders_fallback(self, tmp_path):
        output = tmp_path / "mystery.wav"

        result = generate_music(
            "unknown_mood",
            1.0,
            output,
            soundfont_path="/nonexistent/missing.sf2",
        )

        assert Path(result).is_file()
