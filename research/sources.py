"""Factual number/date traceability verification and meta.json persistence."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from research.fetcher import ResearchSource

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"

_NUMBER_RE = re.compile(r"\b\d[\d,]*(?:\.\d+)?\b")


def _normalize_num(token: str) -> str:
    return token.replace(",", "").strip()


def extract_fact_numbers(sources: List[ResearchSource]) -> Set[str]:
    """Extract every numeric literal / year / date component present in fetched research."""
    allowed: Set[str] = set()
    for src in sources:
        blob = f"{src.title} {src.extract} " + " ".join(src.facts)
        for m in _NUMBER_RE.finditer(blob):
            allowed.add(_normalize_num(m.group(0)))
    return allowed


def verify_script_factuality(
    script: Dict[str, Any],
    sources: List[ResearchSource],
) -> Tuple[bool, List[str]]:
    """Verify every number/date in narration & captions is traceable to fetched sources."""
    allowed = extract_fact_numbers(sources)
    untraceable: List[str] = []

    for idx, scene in enumerate(script.get("scenes", [])):
        text_blob = f"{scene.get('narration', '')} {scene.get('caption', '')}"
        for m in _NUMBER_RE.finditer(text_blob):
            num = _normalize_num(m.group(0))
            if num not in allowed:
                untraceable.append(f"scene[{idx}]:{num}")

    return (len(untraceable) == 0, untraceable)


def save_video_metadata(
    topic: str,
    sources: List[ResearchSource],
    titles: List[str],
    thumbnail_path: str,
    thumbnail_text: str,
    video_path: str,
    verified_numbers: Optional[List[str]] = None,
    meta_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Persist sources, titles, thumbnail, and output details into data/meta.json."""
    p = meta_path or (DATA_DIR / "meta.json")
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {"videos": []}

    entry = {
        "topic": topic,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "video_path": video_path,
        "titles": titles,
        "thumbnail": {
            "path": thumbnail_path,
            "hook_text": thumbnail_text,
        },
        "sources": [
            {
                "title": s.title,
                "url": s.url,
                "source_type": s.source_type,
                "qid": s.qid,
            }
            for s in sources
        ],
        "verified_numbers": sorted(verified_numbers or []),
    }
    videos = data.get("videos", [])
    videos.append(entry)
    data["videos"] = videos

    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return entry
