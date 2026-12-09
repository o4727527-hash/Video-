"""Stage 2 of the pipeline: documentary outline generation.

Turns a validated topic dictionary into a structured outline with a narrative
style and 5-7 beats. The LLM call uses temperature 0.7 and 2000 max tokens;
on failure (provider exhaustion, invalid JSON, or schema validation errors)
a deterministic seven-beat template is used so the pipeline never stalls on a
single provider outage.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from utils.llm_client import LLMClient, parse_json_response

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROMPT_DIR = PROJECT_ROOT / "config" / "prompts"

ALLOWED_STYLES = {"netflix", "investigative", "explainer", "storytelling"}
TARGET_DURATIONS = {"long": 600.0, "reels": 80.0}

_LONG_BEATS = [
    (
        "Hook",
        "Grab attention immediately",
        10.0,
        ["strong opening detail", "unanswered question"],
    ),
    (
        "Context",
        "Establish setting, characters, and stakes",
        90.0,
        ["who was involved", "where and when", "what was at stake"],
    ),
    (
        "Inciting Incident",
        "The event that started everything",
        120.0,
        ["what happened first", "why it mattered", "initial reactions"],
    ),
    (
        "Development",
        "Complications, discoveries, escalation",
        150.0,
        ["key evidence", "turning points", "rising tension"],
    ),
    (
        "Twist / Revelation",
        "The surprising turn nobody expected",
        120.0,
        ["new fact or contradiction", "who was affected", "why it changes"],
    ),
    (
        "Climax",
        "Peak tension and the most important moment",
        90.0,
        ["central confrontation or finding", "highest-stakes detail", "aftermath"],
    ),
    (
        "Conclusion",
        "Resolution and call to action",
        20.0,
        ["what we can take away", "open question remaining", "subscribe"],
    ),
]

_REELS_BEATS = [
    (
        "Hook",
        "Grab attention immediately",
        6.0,
        ["strong opening detail", "unanswered question"],
    ),
    (
        "Context",
        "Establish setting and stakes",
        12.0,
        ["who was involved", "where and when"],
    ),
    (
        "Inciting Incident",
        "The event that started everything",
        14.0,
        ["what happened first", "why it mattered"],
    ),
    (
        "Development",
        "Complications and discoveries",
        16.0,
        ["key evidence", "rising tension"],
    ),
    (
        "Twist / Revelation",
        "The surprising turn",
        12.0,
        ["new fact", "why it changes the story"],
    ),
    (
        "Climax",
        "Peak tension",
        12.0,
        ["central finding", "highest-stakes detail"],
    ),
    (
        "Conclusion",
        "Wrap up and call to action",
        8.0,
        ["takeaway", "subscribe prompt"],
    ),
]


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


def _fallback_outline(video_type: str) -> dict:
    """Build the deterministic seven-beat outline used when the LLM fails.

    Args:
        video_type: ``long`` (600 s target) or ``reels`` (80 s target).

    Returns:
        Outline dictionary compatible with stage 3.
    """
    target = TARGET_DURATIONS[video_type]
    raw = _LONG_BEATS if video_type == "long" else _REELS_BEATS
    beats = [
        {
            "name": name,
            "purpose": purpose,
            "duration_s": duration,
            "key_points": points,
        }
        for name, purpose, duration, points in raw
    ]
    return {
        "narrative_style": "investigative" if video_type == "long" else "explainer",
        "total_duration_s": target,
        "beats": beats,
        "fallback": True,
    }


def _validate_outline(outline: dict, target: float) -> list[str]:
    """Return a list of validation error strings (empty when valid).

    Args:
        outline: Parsed LLM outline object.
        target: Expected total duration in seconds.

    Returns:
        Human-readable problems; empty list means the outline is usable.
    """
    errors: list[str] = []
    style = outline.get("narrative_style")
    if style not in ALLOWED_STYLES:
        errors.append(f"narrative_style {style!r} not in {sorted(ALLOWED_STYLES)}")

    beats = outline.get("beats")
    if not isinstance(beats, list) or not beats:
        errors.append("beats must be a non-empty list")
        return errors

    for index, beat in enumerate(beats):
        if not beat.get("name"):
            errors.append(f"beats[{index}] missing name")
        duration = beat.get("duration_s")
        if not isinstance(duration, (int, float)) or duration <= 0:
            errors.append(f"beats[{index}] missing positive duration_s")

    total = sum(float(b.get("duration_s", 0)) for b in beats)
    if abs(total - target) > target * 0.25:
        errors.append(
            f"beat duration sum {total:.0f}s far from target {target:.0f}s"
        )
    return errors


def pick_outline(
    topic: dict,
    video_id: int = 0,
    video_type: str = "long",
) -> dict:
    """Generate an outline for a topic, with a template fallback.

    Args:
        topic: Validated topic dictionary from stage 1.
        video_id: Database video row id used for ``log_run`` (0 when absent).
        video_type: ``long`` (600 s) or ``reels`` (80 s).

    Returns:
        Outline dictionary with ``narrative_style``, ``total_duration_s`` and
        ``beats``.

    Raises:
        ValueError: Never raised; LLM failures fall back to the template.
    """
    target = TARGET_DURATIONS.get(video_type, 600.0)
    logger.info("Generating %s outline for: %s", video_type, topic.get("title", "?"))

    system = _read_prompt(
        "system_scriptwriter.txt",
        "You are a documentary scriptwriter. Return strict JSON only.\n",
    )
    template = _read_prompt(
        "stage2_outline.txt",
        (
            "TOPIC: {topic}\n\nCreate a documentary outline with 5-7 beats. "
            "Target duration: {target} seconds. Return strict JSON with "
            "narrative_style and beats (name, purpose, duration_s, key_points).\n"
        ),
    )
    user_prompt = _safe_format(
        template,
        {
            "topic": json.dumps(topic, ensure_ascii=False),
            "target": str(int(target)),
            "video_type": video_type,
        },
    )

    outline: dict | None = None
    try:
        client = LLMClient()
        response = client.call(
            system=system,
            user=user_prompt,
            temperature=0.7,
            max_tokens=2000,
            json_mode=True,
        )
        outline = parse_json_response(response)
        errors = _validate_outline(outline, target)
        if errors:
            logger.warning(
                "LLM outline invalid (%s); using fallback",
                "; ".join(errors),
            )
            outline = None
    except Exception:
        logger.exception("LLM outline generation failed; using fallback template")
        outline = None

    if outline is None:
        outline = _fallback_outline(video_type)
    else:
        outline["total_duration_s"] = target
        outline["fallback"] = False

    try:
        from utils.db import log_run

        log_run(video_id, "stage2_outline", "success", tokens_used=2000)
    except (RuntimeError, ImportError):
        logger.debug("Database not available; skipping stage2 log_run")

    logger.info(
        "Outline ready: style=%s, %d beats, fallback=%s",
        outline["narrative_style"],
        len(outline["beats"]),
        outline.get("fallback", False),
    )
    return outline


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    demo_topic = {
        "title": "The Dyatlov Pass Incident",
        "category": "crime",
        "angle": "Nine hikers, an unexplained night, decades of theories.",
        "why_now": "A perennial mystery with renewed documentary coverage.",
        "key_facts": ["1959", "Ural Mountains", "nine hikers"],
        "hook_idea": "Nine experienced hikers vanished on a frozen mountain.",
    }
    print(json.dumps(pick_outline(demo_topic), indent=2, ensure_ascii=False))
