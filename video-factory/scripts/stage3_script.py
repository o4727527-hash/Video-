"""Stage 3 of the pipeline: full voiceover script generation.

Expands an outline into per-beat narration beats with word counts and spoken
durations. The LLM uses temperature 0.8 and up to 6000 tokens; if providers
fail or the response is unusable, a deterministic narration template built
from the outline's ``key_points`` keeps the pipeline producing audio-ready
beats. Normalized beats are persisted to the SQLite database via
:func:`utils.db.insert_beats`.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from utils.llm_client import LLMClient, parse_json_response

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROMPT_DIR = PROJECT_ROOT / "config" / "prompts"

WORDS_PER_SECOND = 2.5
VALID_PACES = {"slow", "normal", "fast"}
VALID_MOODS = {"tense", "sad", "epic", "mysterious", "hopeful", "dramatic"}


def _read_prompt(filename: str, fallback: str) -> str:
    """Read a prompt template from disk with an inline fallback.

    Args:
        filename: File name under ``config/prompts/``.
        fallback: Inline text used when the file is unavailable.

    Returns:
        Prompt template string.
    """
    path = PROMPT_DIR / filename
    if path.exists():
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            logger.exception("Failed to read %s; using inline fallback", filename)
    return fallback


def _safe_format(template: str, mapping: dict[str, str]) -> str:
    """Format a prompt template while tolerating literal braces.

    Args:
        template: Prompt template.
        mapping: Named substitution values.

    Returns:
        Formatted text; on ``str.format`` errors the raw template plus values.
    """
    try:
        return template.format(**mapping)
    except (KeyError, IndexError, ValueError):
        suffix = "\n".join(f"{key.upper()}: {value}" for key, value in mapping.items())
        return f"{template}\n\n{suffix}"


def _count_words(text: str) -> int:
    """Count whitespace-separated words in narration text.

    Args:
        text: Raw narration string.

    Returns:
        Non-negative word count.
    """
    return len((text or "").split())


def _normalize_beat(beat: dict, fallback_name: str = "") -> dict:
    """Ensure a beat carries word count, duration, pace and mood.

    Args:
        beat: Raw beat dictionary from the LLM or fallback builder.
        fallback_name: Name used when the beat lacks one.

    Returns:
        Normalized beat with ``name``, ``voiceover``, ``word_count``,
        ``estimated_duration_s``, ``pace`` and ``music_mood`` keys.
    """
    voiceover = str(beat.get("voiceover", "")).strip()
    word_count = beat.get("word_count")
    if not isinstance(word_count, int) or word_count <= 0:
        word_count = _count_words(voiceover)

    duration = beat.get("estimated_duration_s")
    if not isinstance(duration, (int, float)) or duration <= 0:
        duration = word_count / WORDS_PER_SECOND

    pace = beat.get("pace") if beat.get("pace") in VALID_PACES else "normal"
    mood = (
        beat.get("music_mood")
        if beat.get("music_mood") in VALID_MOODS
        else "mysterious"
    )

    return {
        "name": beat.get("name") or fallback_name,
        "voiceover": voiceover,
        "word_count": int(word_count),
        "estimated_duration_s": round(float(duration), 2),
        "pace": pace,
        "music_mood": mood,
    }


def _fallback_script(topic: dict, outline: dict) -> dict:
    """Build a narration script from outline key_points without the LLM.

    Args:
        topic: Topic dictionary from stage 1.
        outline: Outline dictionary from stage 2.

    Returns:
        Normalized script dictionary with ``full_narration`` and ``beats``.
    """
    title = topic.get("title", "this story")
    beats: list[dict] = []
    for order, raw in enumerate(outline.get("beats", [])):
        name = raw.get("name", f"Beat {order + 1}")
        points = raw.get("key_points") or [raw.get("purpose", "details")]
        sentences = [f"Now, {name.lower()}."]
        for point in points:
            clean = str(point).strip().rstrip(".")
            if clean:
                sentences.append(f"{clean.capitalize()}.")
        sentences.append(
            f"This matters to the story of {title} because every detail "
            "builds toward what comes next."
        )
        voiceover = " ".join(sentences)
        beats.append(
            _normalize_beat(
                {
                    "name": name,
                    "voiceover": voiceover,
                    "music_mood": "mysterious" if order % 2 == 0 else "tense",
                },
                fallback_name=name,
            )
        )

    full_narration = " ".join(b["voiceover"] for b in beats)
    return {
        "full_narration": full_narration,
        "beats": beats,
        "fallback": True,
    }


def write_script(
    topic: dict,
    outline: dict,
    video_id: int = 0,
    video_type: str = "long",
) -> dict:
    """Generate the full voiceover script for an outline.

    Args:
        topic: Validated topic dictionary from stage 1.
        outline: Outline dictionary from stage 2.
        video_id: Database video row id used for persistence and logging.
        video_type: ``long`` or ``reels`` (affects prompt context only).

    Returns:
        Script dictionary with ``full_narration`` and normalized ``beats``.
    """
    logger.info("Writing script for: %s", topic.get("title", "?"))

    system = _read_prompt(
        "system_scriptwriter.txt",
        "You are a documentary scriptwriter. Return strict JSON only.\n",
    )
    template = _read_prompt(
        "stage3_script.txt",
        (
            "TOPIC: {topic}\nOUTLINE: {outline}\nVIDEO_TYPE: {video_type}\n\n"
            "Write the full voiceover for every beat. Return strict JSON with "
            "full_narration and beats (name, voiceover, word_count, "
            "estimated_duration_s, pace, music_mood).\n"
        ),
    )
    user_prompt = _safe_format(
        template,
        {
            "topic": json.dumps(topic, ensure_ascii=False),
            "outline": json.dumps(outline, ensure_ascii=False),
            "video_type": video_type,
        },
    )

    script: dict | None = None
    try:
        client = LLMClient()
        response = client.call(
            system=system,
            user=user_prompt,
            temperature=0.8,
            max_tokens=6000,
            json_mode=True,
        )
        parsed = parse_json_response(response)
        raw_beats = parsed.get("beats")
        if isinstance(raw_beats, list) and raw_beats:
            script = {
                "full_narration": str(parsed.get("full_narration", "")).strip(),
                "beats": [
                    _normalize_beat(b, f"Beat {i + 1}")
                    for i, b in enumerate(raw_beats)
                ],
                "fallback": False,
            }
            if not script["full_narration"]:
                script["full_narration"] = " ".join(
                    b["voiceover"] for b in script["beats"]
                )
        else:
            logger.warning("LLM script has no beats; falling back to template")
    except Exception:
        logger.exception("LLM script generation failed; using fallback template")

    if script is None:
        script = _fallback_script(topic, outline)

    total_duration = sum(b["estimated_duration_s"] for b in script["beats"])
    script["total_duration_s"] = round(total_duration, 2)

    try:
        from utils.db import insert_beats, log_run

        if video_id:
            insert_beats(video_id, script["beats"])
        log_run(
            video_id,
            "stage3_script",
            "success",
            tokens_used=6000,
        )
    except (RuntimeError, ImportError):
        logger.debug("Database not available; skipping stage3 persistence")

    logger.info(
        "Script ready: %d beats, %d words, %.0fs narration, fallback=%s",
        len(script["beats"]),
        sum(b["word_count"] for b in script["beats"]),
        total_duration,
        script.get("fallback", False),
    )
    return script


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    demo_topic = {"title": "The Dyatlov Pass Incident", "category": "crime"}
    demo_outline = {
        "narrative_style": "investigative",
        "total_duration_s": 600,
        "beats": [
            {
                "name": "Hook",
                "purpose": "Open",
                "duration_s": 10,
                "key_points": ["nine hikers"],
            }
        ],
    }
    result = write_script(demo_topic, demo_outline)
    print(json.dumps(result, indent=2, ensure_ascii=False))
