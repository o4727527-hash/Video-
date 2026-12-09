"""Stage 4 of the pipeline: visual scene planning.

Converts the script's narration beats into a list of visual scenes, choosing a
rendering technique (pillow, matplotlib, manim) and a transition for each.
The LLM uses temperature 0.6 and up to 5000 tokens; pure duration-validation
helpers are importable without any heavy rendering dependency and are covered
by unit tests. On LLM failure a simple one-scene-per-beat Pillow plan keeps
rendering moving.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from utils.llm_client import LLMClient, parse_json_response

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROMPT_DIR = PROJECT_ROOT / "config" / "prompts"

TARGET_DURATIONS = {"long": 600.0, "reels": 80.0}
VALID_TECHNIQUES = {"pillow", "matplotlib", "manim"}
VALID_TRANSITIONS = {"cut", "fade", "ken_burns", "glitch"}


def scene_duration_sum(scenes: list[dict]) -> float:
    """Sum the ``duration_s`` field of all scenes.

    Args:
        scenes: Scene dictionaries; non-numeric/missing durations count as zero.

    Returns:
        Total planned duration in seconds.
    """
    total = 0.0
    for scene in scenes:
        value = scene.get("duration_s", 0)
        if isinstance(value, (int, float)):
            total += float(value)
    return total


def validate_scene_duration(
    scenes: list[dict],
    target: float,
    tolerance: float = 0.1,
) -> list[str]:
    """Validate scene list structure and total duration against a target.

    Args:
        scenes: Scene dictionaries to validate.
        target: Required total duration in seconds.
        tolerance: Maximum allowed absolute fraction deviation (0.1 = 10%).

    Returns:
        List of human-readable error strings; empty when the plan is usable.
    """
    errors: list[str] = []
    if not isinstance(scenes, list) or not scenes:
        errors.append("scenes must be a non-empty list")
        return errors

    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            errors.append(f"scenes[{index}] is not an object")
            continue
        duration = scene.get("duration_s")
        if not isinstance(duration, (int, float)) or duration <= 0:
            errors.append(f"scenes[{index}] missing positive duration_s")
        technique = scene.get("technique")
        if technique not in VALID_TECHNIQUES:
            errors.append(
                f"scenes[{index}] technique {technique!r} not in "
                f"{sorted(VALID_TECHNIQUES)}"
            )
        for side in ("transition_in", "transition_out"):
            if scene.get(side) not in VALID_TRANSITIONS:
                errors.append(f"scenes[{index}] invalid {side}")

    total = scene_duration_sum(scenes)
    deviation = abs(total - target) / target if target > 0 else 0.0
    if deviation > tolerance:
        errors.append(
            f"total duration {total:.1f}s deviates {deviation:.1%} "
            f"from target {target:.0f}s (tolerance {tolerance:.0%})"
        )
    return errors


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


def _normalize_scene(scene: dict, index: int, target: float) -> dict:
    """Coerce one scene dictionary into the canonical internal shape.

    Args:
        scene: Raw scene object from the LLM.
        index: Scene index used for default labels.
        target: Total target duration (reserved for future clamping).

    Returns:
        Normalized scene dictionary.
    """
    technique = scene.get("technique")
    if technique not in VALID_TECHNIQUES:
        technique = "pillow"
    transition_in = scene.get("transition_in")
    if transition_in not in VALID_TRANSITIONS:
        transition_in = "cut"
    transition_out = scene.get("transition_out")
    if transition_out not in VALID_TRANSITIONS:
        transition_out = "cut"

    duration = scene.get("duration_s")
    if not isinstance(duration, (int, float)) or duration <= 0:
        duration = max(1.0, target / 8.0)

    content = scene.get("content")
    if not isinstance(content, dict):
        content = {}

    return {
        "beat_index": int(scene.get("beat_index", index)),
        "duration_s": round(float(duration), 2),
        "technique": technique,
        "content": {
            "text": str(content.get("text", "")),
            "bg_prompt": str(content.get("bg_prompt", "")),
            "chart_data": content.get("chart_data"),
            "manim_type": content.get("manim_type"),
        },
        "transition_in": transition_in,
        "transition_out": transition_out,
        "music_mood": str(scene.get("music_mood", "mysterious")),
    }


def _fallback_plan(script: dict, video_type: str) -> dict:
    """Build a simple Pillow scene plan, one scene per narration beat.

    Args:
        script: Script dictionary with ``beats``.
        video_type: ``long`` (600 s) or ``reels`` (80 s).

    Returns:
        Scene plan dictionary ``{"scenes": [...]}`` whose durations sum to target.
    """
    target = TARGET_DURATIONS[video_type]
    beats = script.get("beats", []) or [{"name": "Narrative"}]

    raw_durations: list[float] = []
    for beat in beats:
        value = beat.get("estimated_duration_s", 0)
        if isinstance(value, (int, float)) and value > 0:
            raw_durations.append(float(value))
        else:
            raw_durations.append(1.0)

    raw_total = sum(raw_durations) or 1.0
    scale = target / raw_total
    scenes: list[dict] = []
    for index, (beat, raw) in enumerate(zip(beats, raw_durations)):
        scenes.append(
            {
                "beat_index": index,
                "duration_s": round(max(1.0, raw * scale), 2),
                "technique": "pillow",
                "content": {
                    "text": str(beat.get("name", f"Scene {index + 1}")),
                    "bg_prompt": "dark cinematic background, black and gold tones",
                    "chart_data": None,
                    "manim_type": None,
                },
                "transition_in": "cut",
                "transition_out": "cut",
                "music_mood": str(beat.get("music_mood", "mysterious")),
            }
        )

    # Reallocate rounding remainder on the final scene so the sum matches target.
    remainder = round(target - scene_duration_sum(scenes), 2)
    if scenes:
        scenes[-1]["duration_s"] = round(scenes[-1]["duration_s"] + remainder, 2)
    return {"scenes": scenes, "fallback": True}


def plan_scenes(script: dict, video_type: str) -> dict:
    """Plan visual scenes for a script, with a simple fallback plan.

    Args:
        script: Script dictionary from stage 3.
        video_type: ``long`` (target 600 s) or ``reels`` (target 80 s).

    Returns:
        Dictionary with a normalized ``scenes`` list.
    """
    target = TARGET_DURATIONS.get(video_type, 600.0)
    logger.info("Planning %s scenes (target %.0fs)", video_type, target)

    system = _read_prompt(
        "system_scene_planner.txt",
        "You plan cinematic video scenes in a dark Netflix style. Strict JSON only.\n",
    )
    template = _read_prompt(
        "stage4_scenes.txt",
        (
            "SCRIPT: {script}\nVIDEO_TYPE: {video_type}\nDURATION: {seconds} "
            "seconds\n\nDesign scenes per beat. Techniques: pillow, matplotlib, "
            "manim. Return strict JSON with scenes (beat_index, duration_s, "
            "technique, content, transition_in, transition_out, music_mood).\n"
        ),
    )
    user_prompt = _safe_format(
        template,
        {
            "script": json.dumps(script, ensure_ascii=False)[:12000],
            "video_type": video_type,
            "seconds": str(int(target)),
        },
    )

    plan: dict | None = None
    try:
        client = LLMClient()
        response = client.call(
            system=system,
            user=user_prompt,
            temperature=0.6,
            max_tokens=5000,
            json_mode=True,
        )
        parsed = parse_json_response(response)
        raw_scenes = parsed.get("scenes")
        if isinstance(raw_scenes, list) and raw_scenes:
            normalized = [
                _normalize_scene(scene, i, target)
                for i, scene in enumerate(raw_scenes)
            ]
            errors = validate_scene_duration(normalized, target)
            if errors:
                logger.warning("LLM scene plan invalid: %s", "; ".join(errors))
            else:
                plan = {"scenes": normalized, "fallback": False}
    except Exception:
        logger.exception("LLM scene planning failed; using fallback plan")

    if plan is None:
        plan = _fallback_plan(script, video_type)

    logger.info(
        "Scene plan ready: %d scenes, %.1fs total, fallback=%s",
        len(plan["scenes"]),
        scene_duration_sum(plan["scenes"]),
        plan.get("fallback", False),
    )
    return plan


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    demo_script = {"beats": [{"name": "Hook", "estimated_duration_s": 10}]}
    print(json.dumps(plan_scenes(demo_script, "reels"), indent=2, ensure_ascii=False))
