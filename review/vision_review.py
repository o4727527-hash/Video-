"""Multimodal Gemini Vision quality review evaluating character visibility, match, captions, and clipping."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List

from engine.validation import VALID_CAMERAS, _load_valid_animations
from engine.world import list_worlds


def _heuristic_frame_review(frame_paths: List[Path], script: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministic structural vision fallback when GEMINI_API_KEY is unset."""
    issues: List[Dict[str, Any]] = []
    scenes = script.get("scenes", [])
    if not frame_paths:
        return {
            "passed": False,
            "failed_scenes": [{"scene_index": 0, "reasons": ["no_frames_extracted"], "fix": {"camera": "wide"}}],
            "backend": "heuristic_fallback",
        }

    # Check non-empty valid PNGs and map frame index proportionally to scene index
    for f_idx, fp in enumerate(frame_paths):
        if fp.stat().st_size < 500:
            s_idx = min(len(scenes) - 1, int(f_idx * len(scenes) / max(1, len(frame_paths))))
            issues.append({
                "scene_index": s_idx,
                "reasons": ["blank_or_corrupt_frame"],
                "fix": {"camera": "wide"},
            })

    return {
        "passed": len(issues) == 0,
        "criteria": {
            "character_visible": len(issues) == 0,
            "scene_matches_narration": True,
            "caption_readable": True,
            "no_clipped_elements": len(issues) == 0,
        },
        "failed_scenes": issues,
        "backend": "heuristic_fallback",
    }


def review_rendered_frames(
    frame_paths: List[Path],
    script: Dict[str, Any],
    model: str = "gemini-4-hydrogen",
    force_fallback: bool = False,
) -> Dict[str, Any]:
    """Send 12 extracted frames + script to Gemini Vision and return scene-level pass/fail + fixes."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if force_fallback or not api_key:
        return _heuristic_frame_review(frame_paths, script)

    try:
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore
    except ImportError:
        return _heuristic_frame_review(frame_paths, script)

    client = genai.Client(api_key=api_key)
    parts: List[Any] = []
    for fp in frame_paths[:12]:
        parts.append(types.Part.from_bytes(data=fp.read_bytes(), mime_type="image/png"))

    scenes_summary = [
        {
            "scene_index": i,
            "world": s.get("world"),
            "camera": s.get("camera"),
            "caption": s.get("caption"),
            "narration": s.get("narration"),
            "characters": s.get("characters"),
        }
        for i, s in enumerate(script.get("scenes", []))
    ]
    prompt = (
        "You are a video QA director reviewing 12 evenly spaced frames from an animated 720x1280 stickman video.\n"
        "Evaluate strictly on 4 criteria:\n"
        "1. character_visible: stickman character is clearly visible and not occluded.\n"
        "2. scene_matches_narration: world/props/actions match the scene narration.\n"
        "3. caption_readable: high-contrast captions are legible.\n"
        "4. no_clipped_elements: heads, limbs, or captions are not cut off at frame edges.\n\n"
        f"Valid worlds: {list_worlds()}\n"
        f"Valid cameras: {list(VALID_CAMERAS)}\n"
        f"Valid actions: {_load_valid_animations()}\n\n"
        f"Scenes JSON:\n{json.dumps(scenes_summary, indent=2)}\n\n"
        "Return strict JSON: "
        '{"passed": bool, "criteria": {"character_visible": bool, "scene_matches_narration": bool, '
        '"caption_readable": bool, "no_clipped_elements": bool}, '
        '"failed_scenes": [{"scene_index": int, "reasons": [str], '
        '"fix": {"camera": str|null, "world": str|null, "action": str|null}}]}'
    )
    parts.append(prompt)

    resp = client.models.generate_content(
        model=model,
        contents=parts,
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    parsed = json.loads((resp.text or "{}").strip())
    parsed["backend"] = "gemini_vision"
    return parsed


def apply_vision_fixes(script: Dict[str, Any], review_result: Dict[str, Any]) -> List[int]:
    """Apply fix suggestions (camera/world/action) to failed scenes and return their indices."""
    valid_worlds = set(list_worlds())
    valid_actions = set(_load_valid_animations())
    valid_cameras = set(VALID_CAMERAS)

    scenes = script.get("scenes", [])
    regenerated_indices: List[int] = []
    for item in review_result.get("failed_scenes", []):
        idx = int(item.get("scene_index", -1))
        if not (0 <= idx < len(scenes)):
            continue
        fix = item.get("fix", {}) or {}
        if fix.get("camera") in valid_cameras:
            scenes[idx]["camera"] = fix["camera"]
        if fix.get("world") in valid_worlds:
            scenes[idx]["world"] = fix["world"]
        if fix.get("action") in valid_actions:
            for ch in scenes[idx].get("characters", []):
                ch["action"] = fix["action"]
        regenerated_indices.append(idx)
    return sorted(set(regenerated_indices))
