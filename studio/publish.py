"""Writes videos/<date>_<slug>/ (meta.json, script.txt, thumbnail.jpg) in the layout the Zapier zap reads."""
import json
import re
import datetime
from pathlib import Path
import cv2


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60] or "short"


def write(root, script, ctype, style, qa, factcheck, voice_engine, duration, first_frame, mp4_path, publish_ok, notes, libs_used, today=None):
    today = today or datetime.date.today()
    folder = Path(root) / "videos" / f"{today.isoformat()}_{slug(script['title'])}"
    folder.mkdir(parents=True, exist_ok=True)
    tags = script.get("hashtags", [])[:6] + ["#Shorts"]
    meta = {
        "title": script["title"][:95], "description": script.get("description", ""), "hashtags": script.get("hashtags", [])[:6],
        "all_hashtags": tags, "type": ctype, "style_variant": style.get("slug"), "duration_s": round(duration, 2),
        "publish_ok": bool(publish_ok), "qa_score": qa.get("score"), "factcheck": factcheck, "voice": voice_engine,
        "llm": script.get("llm"), "sources_note": script.get("sources_note"), "video_url": None, "libs": libs_used, "notes": notes,
        "pipeline": "motion-studio",
    }
    (folder / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    (folder / "script.txt").write_text(script["voiceover"], encoding="utf-8")
    if first_frame is not None:
        cv2.imwrite(str(folder / "thumbnail.jpg"), cv2.cvtColor(first_frame, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 88])
    return folder, meta
