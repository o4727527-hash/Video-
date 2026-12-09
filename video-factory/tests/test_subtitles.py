"""Unit tests for SRT subtitle generation and word-cue grouping.

Covers timestamp formatting, reel (3 words/cue) vs long (20 words/cue)
grouping, the empty-boundary safety path, and ``voiceover`` cue merging.
"""

from __future__ import annotations

from pathlib import Path

from subtitles import _format_timestamp, build_srt
from voiceover import group_words_into_cues


def _word(index: int, word: str, start_ms: int, duration_ms: int = 120) -> dict:
    """Build a single word-boundary dictionary in the edge-tts shape."""
    return {"word": word, "offset_ms": start_ms, "duration_ms": duration_ms}


class TestFormatTimestamp:
    """Tests for milliseconds to ``HH:MM:SS,mmm`` conversion."""

    def test_zero_returns_midnight(self):
        assert _format_timestamp(0) == "00:00:00,000"

    def test_one_hour_one_minute_one_second(self):
        assert _format_timestamp(3_661_234) == "01:01:01,234"

    def test_negative_value_clamps_to_zero(self):
        assert _format_timestamp(-500) == "00:00:00,000"


class TestBuildSrt:
    """Tests for standard SRT block output."""

    def test_reels_group_three_words_per_cue(self, tmp_path):
        boundaries = [_word(i, f"w{i}", i * 200) for i in range(10)]
        out_path = tmp_path / "reels.srt"

        result = build_srt(boundaries, out_path, "reels")
        content = Path(result).read_text(encoding="utf-8")
        cues = [block for block in content.strip().split("\n\n") if block.strip()]

        assert Path(result).is_file()
        assert "-->" in content
        assert len(cues) == 4
        assert cues[0].startswith("1\n")
        assert cues[0].splitlines()[2] == "w0 w1 w2"
        assert cues[-1].splitlines()[-1] == "w9"

    def test_long_groups_twenty_words_per_cue(self, tmp_path):
        boundaries = [_word(i, f"w{i}", i * 200) for i in range(25)]
        out_path = tmp_path / "long.srt"

        result = build_srt(boundaries, out_path, "long")
        content = Path(result).read_text(encoding="utf-8")
        cues = [block for block in content.strip().split("\n\n") if block.strip()]

        assert len(cues) == 2
        first_text_line = cues[0].splitlines()[2]
        assert first_text_line.count(" ") == 19
        assert len(cues[1].splitlines()[2].split()) == 5

    def test_sequential_cue_indices_and_timestamps(self, tmp_path):
        boundaries = [_word(i, f"w{i}", i * 200) for i in range(6)]
        out_path = tmp_path / "seq.srt"

        result = build_srt(boundaries, out_path, "reels")
        lines = Path(result).read_text(encoding="utf-8").splitlines()

        assert lines[0] == "1"
        assert "-->" in lines[1]
        assert "00:" in lines[1]

    def test_empty_boundaries_writes_empty_file_without_error(self, tmp_path):
        out_path = tmp_path / "empty.srt"

        result = build_srt([], out_path, "long")

        assert Path(result).is_file()
        assert Path(result).read_text(encoding="utf-8") == ""


class TestGroupWordsIntoCues:
    """Tests for ``voiceover.group_words_into_cues`` timing merge."""

    def test_merges_consecutive_boundaries_into_cues(self):
        boundaries = [
            {"word": "Nine", "offset_ms": 0, "duration_ms": 150},
            {"word": "hikers", "offset_ms": 150, "duration_ms": 200},
            {"word": "vanished", "offset_ms": 350, "duration_ms": 250},
            {"word": "that", "offset_ms": 600, "duration_ms": 100},
        ]

        cues = group_words_into_cues(boundaries, 3)

        assert len(cues) == 2
        assert cues[0]["start_ms"] == 0
        assert cues[0]["end_ms"] == 600
        assert cues[0]["text"] == "Nine hikers vanished"
        assert cues[1]["text"] == "that"
        assert cues[1]["end_ms"] == 700

    def test_default_cue_size_is_three_words(self):
        boundaries = [_word(i, f"w{i}", i * 100) for i in range(5)]

        cues = group_words_into_cues(boundaries)

        assert len(cues) == 2
        assert len(cues[0]["text"].split()) == 3
        assert len(cues[1]["text"].split()) == 2

    def test_empty_boundary_list_returns_empty_cues(self):
        assert group_words_into_cues([]) == []
