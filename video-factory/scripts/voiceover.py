"""Text-to-speech voiceover generation using Microsoft edge-tts.

The module picks a neural voice per video category, maps narrative pace to an
edge-tts speaking rate, renders the narration audio asynchronously, and collects
``WordBoundary`` events so the renderer can build word-level subtitle cues.

``edge_tts`` is imported lazily inside the async function so the module itself
can be imported (and its pure helpers tested) without the package installed.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

#: Category -> edge-tts neural voice name.
VOICE_MAP: dict[str, str] = {
    "crime": "en-US-GuyNeural",
    "history": "en-US-ChristopherNeural",
    "world_events": "en-US-ChristopherNeural",
    "mysteries": "en-US-AriaNeural",
}

#: Narrative pace -> edge-tts relative rate string.
RATE_MAP: dict[str, str] = {
    "slow": "-10%",
    "normal": "0%",
    "fast": "+15%",
}

_DEFAULT_VOICE = "en-US-ChristopherNeural"
_TICKS_PER_MS = 10000


def select_voice_for_category(category: str) -> str:
    """Return the default neural voice for a video category.

    Args:
        category: One of ``history``, ``crime``, ``world_events`` or
            ``mysteries``; unknown categories fall back to the default voice.

    Returns:
        edge-tts voice name, e.g. ``"en-US-GuyNeural"``.
    """
    return VOICE_MAP.get(category, _DEFAULT_VOICE)


def rate_for_pace(pace: str) -> str:
    """Convert a narrative pace label into an edge-tts rate string.

    Args:
        pace: ``slow``, ``normal`` or ``fast``.

    Returns:
        Relative rate accepted by edge-tts (e.g. ``"+15%"``).
    """
    return RATE_MAP.get(pace, "0%")


async def generate_voiceover(
    text: str, voice: str, rate: str, output_path: Path
) -> list[dict]:
    """Render narration audio and collect word-level timing boundaries.

    Args:
        text: Full narration text to synthesize.
        voice: edge-tts voice name from :func:`select_voice_for_category`.
        rate: edge-tts rate string from :func:`rate_for_pace`.
        output_path: Destination audio file (``.mp3``).

    Returns:
        List of boundary dicts with keys ``word``, ``offset_ms`` and
        ``duration_ms``; empty list when the text is blank.

    Raises:
        RuntimeError: If ``edge_tts`` is missing or synthesis fails.
    """
    if not text or not text.strip():
        logger.warning("Empty narration text; no voiceover rendered")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        return []

    try:
        import edge_tts
    except ImportError as exc:
        logger.exception("edge-tts package is not installed")
        raise RuntimeError("edge-tts is required for voiceover") from exc

    output_path.parent.mkdir(parents=True, exist_ok=True)
    boundaries: list[dict] = []

    try:
        communicate = edge_tts.Communicate(text, voice, rate=rate)
        with open(output_path, "wb") as audio_file:
            async for chunk in communicate.stream():
                if chunk.get("type") == "audio":
                    audio_file.write(chunk["data"])
                elif chunk.get("type") == "WordBoundary":
                    offsets = chunk.get("offset", 0)
                    durations = chunk.get("duration", 0)
                    boundaries.append(
                        {
                            "word": str(chunk.get("text", "")).strip(),
                            "offset_ms": int(offsets) // _TICKS_PER_MS,
                            "duration_ms": int(durations) // _TICKS_PER_MS,
                        }
                    )
    except Exception as exc:
        logger.exception("edge-tts synthesis failed for voice=%s", voice)
        raise RuntimeError(f"Voiceover synthesis failed: {exc}") from exc

    logger.info(
        "Voiceover saved: %s (%d words, voice=%s, rate=%s)",
        output_path,
        len(boundaries),
        voice,
        rate,
    )
    return boundaries


def generate_voiceover_sync(
    text: str, voice: str, rate: str, output_path: Path
) -> list[dict]:
    """Synchronous wrapper around :func:`generate_voiceover`.

    Args:
        text: Full narration text to synthesize.
        voice: edge-tts voice name.
        rate: edge-tts rate string.
        output_path: Destination audio file.

    Returns:
        Word boundary dicts as produced by the async renderer.
    """
    return asyncio.run(generate_voiceover(text, voice, rate, output_path))


def group_words_into_cues(
    boundaries: list[dict], words_per_cue: int = 3
) -> list[dict]:
    """Group word-level boundaries into short subtitle cues.

    Args:
        boundaries: Dicts with ``word``, ``offset_ms`` and ``duration_ms``.
        words_per_cue: Maximum words shown per cue (3 for reels, 20 long).

    Returns:
        Cue dicts with ``start_ms``, ``end_ms`` and ``text``.
    """
    cues: list[dict] = []
    if words_per_cue < 1:
        words_per_cue = 1
    for index in range(0, len(boundaries), words_per_cue):
        group = boundaries[index : index + words_per_cue]
        if not group:
            continue
        start_ms = int(group[0].get("offset_ms", 0))
        last = group[-1]
        end_ms = int(last.get("offset_ms", 0)) + int(last.get("duration_ms", 0))
        text = " ".join(str(item.get("word", "")) for item in group).strip()
        cues.append({"start_ms": start_ms, "end_ms": end_ms, "text": text})
    return cues
