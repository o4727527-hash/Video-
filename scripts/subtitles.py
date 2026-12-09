"""Build standard SRT subtitle files from word-level boundaries.

Reels use short cues (three words each, burned-in), while long-form videos use
sentence-style cues (up to 20 words each). An SRT file is always emitted even
when burn-in subtitles are disabled; an empty boundary list produces an empty
SRT with a warning instead of crashing the render.
"""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def _format_timestamp(ms: int) -> str:
    """Convert milliseconds to the SRT ``HH:MM:SS,mmm`` format.

    Args:
        ms: Time offset in milliseconds; negative values clamp to zero.

    Returns:
        Formatted timestamp string, e.g. ``00:01:23,456``.
    """
    ms = max(0, int(ms))
    hours = ms // 3_600_000
    minutes = (ms % 3_600_000) // 60_000
    seconds = (ms % 60_000) // 1000
    millis = ms % 1000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def _group_cues(boundaries: list[dict], words_per_cue: int) -> list[dict]:
    """Group consecutive word boundaries into subtitle cues.

    Args:
        boundaries: Word dicts with ``offset_ms``, ``duration_ms`` and ``word``.
        words_per_cue: Maximum words per cue.

    Returns:
        Cue dicts with ``start_ms``, ``end_ms`` and ``text``.
    """
    cues: list[dict] = []
    for index in range(0, len(boundaries), words_per_cue):
        group = boundaries[index : index + words_per_cue]
        if not group:
            continue
        start_ms = int(group[0].get("offset_ms", 0))
        last = group[-1]
        end_ms = int(last.get("offset_ms", 0)) + int(last.get("duration_ms", 0))
        if end_ms <= start_ms:
            end_ms = start_ms + 400
        text = " ".join(str(item.get("word", "")) for item in group).strip()
        if text:
            cues.append({"start_ms": start_ms, "end_ms": end_ms, "text": text})
    return cues


def build_srt(
    word_boundaries: list[dict],
    output_path: Path,
    video_type: str = "long",
) -> Path:
    """Write a standard SRT file from word boundaries.

    Args:
        word_boundaries: Word-level timing dicts from the voiceover renderer.
        output_path: Destination ``.srt`` file.
        video_type: ``reels`` (3 words/cue) or ``long`` (20 words/cue).

    Returns:
        Path to the written SRT file.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not word_boundaries:
        try:
            output_path.write_text("", encoding="utf-8")
        except OSError as exc:
            logger.exception("Failed to write empty SRT: %s", exc)
            raise
        logger.warning("No word boundaries provided; wrote empty SRT: %s", output_path)
        return output_path

    words_per_cue = 3 if video_type == "reels" else 20
    cues = _group_cues(word_boundaries, words_per_cue)

    blocks: list[str] = []
    for cue_number, cue in enumerate(cues, start=1):
        start = _format_timestamp(cue["start_ms"])
        end = _format_timestamp(cue["end_ms"])
        blocks.append(f"{cue_number}\n{start} --> {end}\n{cue['text']}")

    content = "\n\n".join(blocks) + "\n\n"
    try:
        output_path.write_text(content, encoding="utf-8")
    except OSError as exc:
        logger.exception("Failed to write SRT file: %s", exc)
        raise
    logger.info("SRT written: %s (%d cues, %d words/cue)",
                output_path, len(cues), words_per_cue)
    return output_path
