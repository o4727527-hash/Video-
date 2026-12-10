"""Subtitles: SRT export + word-level caption grouping for Reels.

- Long video: writes an .srt file; light burned-in text already lives in scene
  body_text rendered by renderer.py.
- Reels: word-level cues are grouped (default 4 words/cue) and burned into
  frames via renderer caption strips.
"""
from __future__ import annotations

import logging
from pathlib import Path

from scripts.utils import config_loader as cfg

log = logging.getLogger("vynix.subtitles")


def format_timestamp(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    ms = int(round((seconds - int(seconds)) * 1000))
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    if ms == 1000:
        ms = 999
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def boundaries_to_srt(words: list[dict], output_path: str | Path,
                       max_chars: int | None = None) -> Path:
    """Group word boundaries into SRT cues (comma-based punctuation aware)."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    max_chars = max_chars or cfg.get("subtitles", "max_chars_per_cue", 42) or 42

    cues: list[dict] = []
    current: list[dict] = []
    current_len = 0
    for word in words:
        text = str(word.get("word", "")).strip()
        if not text:
            continue
        addition = len(text) + 1
        if current and current_len + addition > max_chars:
            cues.append({"start": current[0]["start"], "end": current[-1]["end"],
                         "text": " ".join(w["word"] for w in current)})
            current, current_len = [], 0
        current.append(word)
        current_len += addition
    if current:
        cues.append({"start": current[0]["start"], "end": current[-1]["end"],
                     "text": " ".join(w["word"] for w in current)})

    lines = []
    for index, cue in enumerate(cues, start=1):
        lines.append(str(index))
        lines.append(f"{format_timestamp(cue['start'])} --> {format_timestamp(cue['end'])}")
        lines.append(cue["text"])
        lines.append("")
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def group_words_for_reels(words: list[dict], words_per_cue: int | None = None) -> list[dict]:
    words_per_cue = words_per_cue or cfg.get("subtitles", "words_per_reels_cue", 4) or 4
    cues: list[dict] = []
    bucket: list[dict] = []
    for word in words:
        text = str(word.get("word", "")).strip()
        if not text:
            continue
        bucket.append(word)
        if len(bucket) >= words_per_cue:
            cues.append({"start": bucket[0]["start"], "end": bucket[-1]["end"],
                         "words": [w["word"] for w in bucket]})
            bucket = []
    if bucket:
        cues.append({"start": bucket[0]["start"], "end": bucket[-1]["end"],
                     "words": [w["word"] for w in bucket]})
    return cues


def assign_captions_to_scenes(cues: list[dict], scenes: list[dict], audio_duration: float) -> list[list[str]]:
    """Map each caption cue to the scene active at its start time."""
    scene_count = max(1, len(scenes))
    captions: list[list[str]] = [[] for _ in range(scene_count)]
    if not cues:
        return captions
    for cue in cues:
        ratio = cue["start"] / max(1.0, audio_duration)
        idx = min(scene_count - 1, int(ratio * scene_count))
        captions[idx].extend(cue["words"])
    return captions
