"""Gemini script generator with dynamic world/prop/rig enums and strict factual verification."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from audio.tts import list_voices
from engine.rig import list_animations, list_builds, list_emotions, list_hair_styles, list_outfits
from engine.validation import VALID_CAMERAS, validate_script
from engine.world import list_props, list_worlds
from packaging.titles import load_style_notes
from research.fetcher import ResearchSource
from research.sources import extract_fact_numbers, verify_script_factuality

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def build_gemini_prompt(
    topic: str,
    sources: List[ResearchSource],
    style_notes: Optional[Dict[str, Any]] = None,
    rejected_numbers: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Build Gemini prompt & JSON schema containing all world, prop, rig, and action enums."""
    worlds_enum = list_worlds()
    props_enum = list_props()
    actions_enum = list_animations()
    outfits_enum = list(list_outfits())
    emotions_enum = list(list_emotions())
    builds_enum = list(list_builds())
    hair_enum = list(list_hair_styles())
    voices_enum = list_voices()
    allowed_numbers = sorted(extract_fact_numbers(sources))

    facts_block = "\n".join(
        f"- [{s.title}] ({s.url}): {' '.join(s.facts[:6])}"
        for s in sources
    )
    style_block = json.dumps(style_notes or load_style_notes(), indent=2)
    rejection_note = ""
    if rejected_numbers:
        rejection_note = (
            f"\nCRITICAL RETRY WARNING: Previous output used untraceable numbers/dates {rejected_numbers}. "
            f"You MUST ONLY use numbers/dates from this exact verified set: {allowed_numbers}.\n"
        )

    system_instruction = (
        "You are an expert animated historical YouTube Shorts scriptwriter and director.\n"
        "Strict Rules:\n"
        "1. Every single number, quantity, year, or date in narration and captions MUST exist in the fetched facts.\n"
        "2. Select worlds, props, outfits, emotions, hair_style, builds, cameras, and actions ONLY from the schema enums.\n"
        "3. Keep captions short (2-5 words) and punchy.\n"
        "4. Apply the performance insights from style_notes.json.\n"
    )

    prompt = (
        f"Topic: {topic}\n\n"
        f"Style Notes (from weekly YouTube Analytics):\n{style_block}\n\n"
        f"Verified Research Facts:\n{facts_block}\n\n"
        f"Allowed Numeric Tokens / Years: {allowed_numbers}\n"
        f"{rejection_note}\n"
        f"Available Worlds ({len(worlds_enum)}): {worlds_enum}\n"
        f"Available Props ({len(props_enum)}): {props_enum}\n"
        f"Available Actions ({len(actions_enum)}): {actions_enum}\n"
        f"Available Outfits: {outfits_enum}\n"
        f"Available Emotions: {emotions_enum}\n"
        f"Available Builds: {builds_enum}\n"
        f"Available Hair Styles: {hair_enum}\n"
        f"Available Voices: {voices_enum}\n\n"
        "Generate a 4-to-6 scene vertical 720x1280 stickman video script in strict JSON."
    )

    schema = {
        "type": "OBJECT",
        "properties": {
            "topic": {"type": "STRING"},
            "voice": {"type": "STRING", "enum": voices_enum},
            "thumbnail_hook": {"type": "STRING"},
            "scenes": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "world": {"type": "STRING", "enum": worlds_enum},
                        "props": {
                            "type": "ARRAY",
                            "items": {"type": "STRING", "enum": props_enum},
                        },
                        "camera": {"type": "STRING", "enum": list(VALID_CAMERAS)},
                        "duration_sec": {"type": "NUMBER"},
                        "narration": {"type": "STRING"},
                        "caption": {"type": "STRING"},
                        "sfx": {
                            "type": "STRING",
                            "enum": ["whoosh", "impact", "pop", "step", "sword_clash", "page_turn", "coin", "ui_tick"],
                        },
                        "characters": {
                            "type": "ARRAY",
                            "items": {
                                "type": "OBJECT",
                                "properties": {
                                    "name": {"type": "STRING"},
                                    "height": {"type": "NUMBER"},
                                    "build": {"type": "STRING", "enum": builds_enum},
                                    "outfit": {"type": "STRING", "enum": outfits_enum},
                                    "hair_style": {"type": "STRING", "enum": hair_enum},
                                    "emotion": {"type": "STRING", "enum": emotions_enum},
                                    "action": {"type": "STRING", "enum": actions_enum},
                                },
                                "required": ["name", "height", "build", "outfit", "hair_style", "emotion", "action"],
                            },
                        },
                    },
                    "required": ["world", "props", "camera", "duration_sec", "narration", "caption", "characters"],
                },
            },
        },
        "required": ["topic", "voice", "thumbnail_hook", "scenes"],
    }

    return {
        "system_instruction": system_instruction,
        "prompt": prompt,
        "response_schema": schema,
        "enums": {
            "worlds": worlds_enum,
            "props": props_enum,
            "actions": actions_enum,
            "outfits": outfits_enum,
            "emotions": emotions_enum,
            "builds": builds_enum,
            "hair_styles": hair_enum,
            "voices": voices_enum,
            "cameras": list(VALID_CAMERAS),
        },
    }


def build_demo_script(topic: str, sources: List[ResearchSource]) -> Dict[str, Any]:
    """Deterministic fact-grounded multi-scene script for --demo and offline verification."""
    allowed = sorted(extract_fact_numbers(sources))
    # Pick traceable year & counts from fetched research if present
    year = next((n for n in allowed if len(n) == 4 and n.isdigit()), "")
    days = next((n for n in allowed if n == "116"), "")
    army = next((n for n in allowed if n == "40000"), "")
    knights = next((n for n in allowed if n == "500"), "")

    year_phrase = f"In {year}" if year else "Long ago"
    odds_phrase = (
        f"Around {knights} knights faced {army} invading soldiers."
        if (knights and army)
        else "A small garrison faced an overwhelming invasion fleet."
    )
    end_phrase = (
        f"After {days} days of siege, the fortress still stood."
        if days
        else "After months of relentless siege, the fortress held firm."
    )

    script = {
        "topic": topic,
        "voice": "am_michael",
        "thumbnail_hook": "IMPOSSIBLE LAST STAND",
        "scenes": [
            {
                "world": "castle",
                "props": ["gate", "cannon", "flag"],
                "camera": "wide",
                "duration_sec": 3.0,
                "narration": f"{year_phrase}, how did a tiny island fortress survive an empire?",
                "caption": f"SIEGE OF {year}" if year else "IMPOSSIBLE SIEGE",
                "sfx": "impact",
                "characters": [
                    {
                        "name": "Valette",
                        "height": 1.05,
                        "build": "broad",
                        "outfit": "armor",
                        "hair_style": "beard",
                        "emotion": "angry",
                        "action": "argue",
                        "pos": [-0.8, 0.0, 5.2],
                        "yaw_deg": 18.0,
                        "primary_color": "#c0392b",
                        "accent_color": "#d4af37",
                    },
                    {
                        "name": "Scout",
                        "height": 0.95,
                        "build": "slim",
                        "outfit": "uniform",
                        "hair_style": "short",
                        "emotion": "scared",
                        "action": "march",
                        "pos": [0.9, 0.0, 5.6],
                        "yaw_deg": -22.0,
                        "primary_color": "#1f4e5a",
                        "accent_color": "#f5ecd7",
                    },
                ],
            },
            {
                "world": "ocean_ship_deck",
                "props": ["cannon", "map_table", "boat"],
                "camera": "medium",
                "duration_sec": 3.0,
                "narration": odds_phrase,
                "caption": f"{knights} VS {army}" if (knights and army) else "OUTNUMBERED BADLY",
                "sfx": "whoosh",
                "characters": [
                    {
                        "name": "Admiral",
                        "height": 1.08,
                        "build": "stocky",
                        "outfit": "robe",
                        "hair_style": "beard",
                        "emotion": "angry",
                        "action": "read",
                        "pos": [0.0, 0.0, 5.2],
                        "yaw_deg": 10.0,
                        "primary_color": "#9b2226",
                        "accent_color": "#d4af37",
                    }
                ],
            },
            {
                "world": "battlefield",
                "props": ["cannon", "flag", "tent"],
                "camera": "pan_right",
                "duration_sec": 3.0,
                "narration": "Defenders repaired broken stone walls every single night.",
                "caption": "HOLD THE WALL",
                "sfx": "sword_clash",
                "characters": [
                    {
                        "name": "Valette",
                        "height": 1.05,
                        "build": "broad",
                        "outfit": "armor",
                        "hair_style": "beard",
                        "emotion": "angry",
                        "action": "sword_fight",
                        "pos": [-0.5, 0.0, 5.0],
                        "yaw_deg": 25.0,
                        "primary_color": "#c0392b",
                        "accent_color": "#d4af37",
                    },
                    {
                        "name": "Defender",
                        "height": 1.0,
                        "build": "average",
                        "outfit": "coat",
                        "hair_style": "spiky",
                        "emotion": "neutral",
                        "action": "push",
                        "pos": [0.8, 0.0, 5.3],
                        "yaw_deg": -20.0,
                        "primary_color": "#334155",
                        "accent_color": "#f5ecd7",
                    },
                ],
            },
            {
                "world": "harbor",
                "props": ["boat", "crate", "flag"],
                "camera": "low_angle",
                "duration_sec": 3.0,
                "narration": end_phrase,
                "caption": f"{days} DAYS HELD" if days else "FORTRESS STANDS",
                "sfx": "pop",
                "characters": [
                    {
                        "name": "Valette",
                        "height": 1.05,
                        "build": "broad",
                        "outfit": "armor",
                        "hair_style": "beard",
                        "emotion": "happy",
                        "action": "bow",
                        "pos": [0.0, 0.0, 5.0],
                        "yaw_deg": 0.0,
                        "primary_color": "#c0392b",
                        "accent_color": "#d4af37",
                    }
                ],
            },
        ],
    }
    validate_script(script)
    ok, bad = verify_script_factuality(script, sources)
    if not ok:
        raise RuntimeError(f"Demo script factuality check failed unexpectedly: {bad}")
    return script


def generate_verified_script(
    topic: str,
    sources: List[ResearchSource],
    max_attempts: int = 3,
    model: str = "gemini-4-hydrogen",
    force_demo: bool = False,
) -> Dict[str, Any]:
    """Generate script with Gemini and regenerate if any number/date is untraceable."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if force_demo or not api_key:
        return build_demo_script(topic, sources)

    from google import genai  # type: ignore
    from google.genai import types  # type: ignore

    client = genai.Client(api_key=api_key)
    style_notes = load_style_notes()
    rejected: List[str] = []

    for attempt in range(1, max_attempts + 1):
        bundle = build_gemini_prompt(topic, sources, style_notes=style_notes, rejected_numbers=rejected or None)
        resp = client.models.generate_content(
            model=model,
            contents=bundle["prompt"],
            config=types.GenerateContentConfig(
                system_instruction=bundle["system_instruction"],
                response_mime_type="application/json",
                response_schema=bundle["response_schema"],
            ),
        )
        candidate = json.loads((resp.text or "{}").strip())
        validate_script(candidate)
        ok, bad_nums = verify_script_factuality(candidate, sources)
        if ok:
            return candidate
        rejected = bad_nums
        if attempt == max_attempts:
            raise ValueError(
                f"Script rejected after {max_attempts} attempts due to untraceable numbers/dates: {bad_nums}"
            )
    raise RuntimeError("Unreachable script generation state")
