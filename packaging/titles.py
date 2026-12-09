"""Generate 3 click-worthy title alternatives (<60 chars each) using style_notes.json."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def load_style_notes(path: Path | None = None) -> Dict[str, Any]:
    p = path or (DATA_DIR / "style_notes.json")
    if not p.exists():
        return {}
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)


def _clamp_title(t: str, max_len: int = 59) -> str:
    clean = " ".join(t.strip().split())
    if len(clean) <= max_len:
        return clean
    cut = clean[: max_len - 1].rsplit(" ", 1)[0]
    return (cut if cut else clean[:max_len]).strip()


def generate_title_alternatives(topic: str, script: Dict[str, Any], model: str = "gemini-4-hydrogen") -> List[str]:
    """Return exactly 3 hook-driven titles, each strictly under 60 characters."""
    style = load_style_notes()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key:
        try:
            from google import genai  # type: ignore
            from google.genai import types  # type: ignore

            client = genai.Client(api_key=api_key)
            prompt = (
                f"Topic: {topic}\n"
                f"Style notes: {json.dumps(style)}\n"
                f"Hook narration: {script.get('scenes', [{}])[0].get('narration', '')}\n\n"
                "Write exactly 3 YouTube Shorts click-worthy, hook-driven historical titles. "
                "Each title MUST be strictly under 60 characters and grounded in the topic. "
                'Return JSON: {"titles": [str, str, str]}'
            )
            resp = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            data = json.loads((resp.text or "{}").strip())
            candidates = [_clamp_title(str(t), 59) for t in data.get("titles", []) if str(t).strip()]
            if len(candidates) >= 3:
                return candidates[:3]
        except Exception:
            pass

    short_topic = topic.split(":")[0].strip()
    if len(short_topic) > 32:
        short_topic = short_topic[:32].rsplit(" ", 1)[0]
    fallbacks = [
        _clamp_title(f"How {short_topic} Beat Impossible Odds", 59),
        _clamp_title(f"Why {short_topic} Changed Everything", 59),
        _clamp_title(f"The Untold Gamble of {short_topic}", 59),
    ]
    return fallbacks
