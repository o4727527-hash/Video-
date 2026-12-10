"""Script engine: topic selection, outline, narration script, scene list.

Every stage calls Gemini with retry/cache handled by scripts.gemini.GeminiClient.
If a stage fails completely, a conservative local fallback JSON keeps the
pipeline alive. No stage raises to the caller; callers read structured results.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from scripts.utils import config_loader as cfg

log = logging.getLogger("vynix.engine")


# ---------------------------------------------------------------------------
# Prompt helpers
# ---------------------------------------------------------------------------
def load_prompt(name: str) -> str:
    path = cfg.path(cfg.get("paths", "prompts_dir", "config/prompts")) / f"{name}.txt"
    try:
        return path.read_text(encoding="utf-8")
    except Exception as exc:
        log.warning("Prompt file missing %s: %s", path, exc)
        return ""


def fill(template: str, mapping: dict) -> str:
    out = template
    for key, value in (mapping or {}).items():
        out = out.replace("{" + key + "}", str(value))
    return out


def _coerce_json(text):
    """Accept JSON possibly wrapped in markdown fences; return dict or None."""
    if isinstance(text, dict):
        return text
    if not isinstance(text, str):
        return None
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```(?:json|JSON)?", "", t).strip()
        t = re.sub(r"```$", "", t, flags=re.MULTILINE).strip()
    start, end = t.find("{"), t.rfind("}")
    if start >= 0 and end > start:
        t = t[start : end + 1]
    try:
        data = json.loads(t)
        return data if isinstance(data, dict) else None
    except Exception as exc:
        log.warning("JSON parse failed: %s", exc)
        return None


def _as_dict(item, defaults: dict) -> dict:
    base = dict(defaults)
    if isinstance(item, dict):
        base.update({k: v for k, v in item.items() if v is not None})
    return base


# ---------------------------------------------------------------------------
# Used-topics persistence
# ---------------------------------------------------------------------------
class UsedTopics:
    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else cfg.path(cfg.get("paths", "used_topics_file", "used_topics.json"))
        self.items: list[str] = cfg.read_json(self.path, [])
        if not isinstance(self.items, list):
            self.items = []

    def used(self, topic: str) -> bool:
        return any(t.lower().strip() == topic.lower().strip() for t in self.items)

    def add(self, topic: str) -> None:
        topic = (topic or "").strip()
        if topic and not self.used(topic):
            self.items.append(topic)
            cfg.write_json(self.path, self.items)


# ---------------------------------------------------------------------------
# Topic candidates from topics.md
# ---------------------------------------------------------------------------
def read_topic_bank() -> list[dict]:
    bank_path = cfg.path(cfg.get("paths", "topics_file", "topics.md"))
    topics: list[dict] = []
    try:
        for line in bank_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line.startswith("-"):
                continue
            m = re.match(r"-\s*\[(.*?)\]\s*(.*)", line)
            if m:
                topics.append({"category": m.group(1).strip(), "topic": m.group(2).strip()})
    except Exception as exc:
        log.warning("topics.md unreadable: %s", exc)
    return topics


# ---------------------------------------------------------------------------
# Fallback content (offline / total-Gemini-failure path)
# ---------------------------------------------------------------------------
def fallback_topic(used: UsedTopics) -> dict:
    for candidate in read_topic_bank():
        if not used.used(candidate["topic"]):
            return {
                "topic": candidate["topic"],
                "category": candidate["category"],
                "hook": f"Here is the story behind {candidate['topic']}.",
                "why_interesting": "Selected from the local topic bank as a safe fallback.",
            }
    return {
        "topic": "Unsolved mysteries that still puzzle investigators",
        "category": "mysteries",
        "hook": "Some questions refuse to stay buried.",
        "why_interesting": "Generic evergreen fallback topic.",
    }


def fallback_outline(topic: str, category: str) -> dict:
    beats = [
        (1, "The opening question", "Set the hook and why this subject matters.", 80, "tense"),
        (2, "The background", "Origins and context the audience needs.", 120, "epic"),
        (3, "The key events", "Main facts in chronological order.", 120, "tense"),
        (4, "The turning point", "What changed the direction of the story.", 110, "tense"),
        (5, "The theories and debate", "Competing explanations and evidence.", 100, "sad"),
        (6, "The closing takeaway", "Resolution, legacy, and final thought.", 70, "epic"),
    ]
    return {
        "title": f"{topic}: The Full Story",
        "description": f"A concise documentary look at {topic}, examining the facts, the context, and what remains debated.",
        "tags": [category, "documentary", "explained", "history", "facts"],
        "hook": f"Here is the story behind {topic}.",
        "outline": [
            {"beat": b, "title": title, "summary": summary, "duration_s": dur, "mood": mood}
            for b, title, summary, dur, mood in beats
        ],
    }


def fallback_script(outline: dict) -> dict:
    topic = outline.get("title", "This subject")
    hook_text = (
        f"Here is the story behind {topic}. What you are about to hear connects "
        f"facts, context, and the questions that still surround this case. "
        f"Stay with us until the final chapter."
    )
    body_parts = []
    for beat in outline.get("outline", [])[1:-1]:
        body_parts.append(f"{beat.get('title', 'Chapter')}: {beat.get('summary', '')}")
    body_text = " ".join(body_parts) or (
        "We examine the background, the key events, and the turning points that "
        "shaped this story, weighing what the evidence supports and what remains uncertain."
    )
    climax_text = (
        "In the end, the legacy of this story lies in the questions it leaves behind. "
        "If the facts matter more than the drama, the picture becomes clear: context, "
        "evidence, and patience. Thank you for watching."
    )
    segments = [
        {"label": "hook", "rate": "+15%", "text": hook_text},
        {"label": "body", "rate": "+0%", "text": body_text},
        {"label": "climax", "rate": "-10%", "text": climax_text},
    ]
    return {
        "title": outline.get("title", topic),
        "segments": segments,
        "total_words": sum(len(s["text"].split()) for s in segments),
    }


def fallback_scenes(script: dict, video_kind: str, target_s: int) -> dict:
    segments = script.get("segments", [])
    narration = " ".join(s.get("text", "") for s in segments)
    words = narration.split()
    n_scenes = 20 if video_kind == "long" else 8
    chunk = max(1, len(words) // n_scenes)
    scenes = []
    for i in range(n_scenes):
        block = " ".join(words[i * chunk : (i + 1) * chunk])
        scenes.append(
            {
                "index": i,
                "heading": f"Chapter {i + 1}",
                "body_text": block[:90],
                "mood": ["tense", "epic", "sad"][i % 3],
                "duration_s": max(4, target_s // n_scenes),
                "narration": block,
            }
        )
    return {"scenes": scenes}


# ---------------------------------------------------------------------------
# Main engine
# ---------------------------------------------------------------------------
class ScriptEngine:
    def __init__(self, client):
        self.client = client
        self.used = UsedTopics()

    # Stage 1 ----------------------------------------------------------------
    def pick_topic(self) -> dict:
        try:
            categories = ", ".join(cfg.get("topics", "categories", []))
            used_list = "\n".join(f"- {t}" for t in self.used.items) or "- (none yet)"
            fallback = fallback_topic(self.used)
            result = self.client.generate(
                load_prompt("system"),
                fill(load_prompt("stage1_topic"), {"categories": categories, "used_topics": used_list}),
                fallback=fallback,
            )
            topic = {
                "topic": str(result.get("topic") or fallback["topic"]),
                "category": str(result.get("category") or fallback["category"]),
                "hook": str(result.get("hook") or fallback["hook"]),
                "why_interesting": str(result.get("why_interesting") or fallback["why_interesting"]),
            }
            self.used.add(topic["topic"])
            return topic
        except Exception as exc:
            log.warning("pick_topic failed: %s", exc)
            return fallback_topic(self.used)

    # Stage 2 ----------------------------------------------------------------
    def build_outline(self, topic: dict) -> dict:
        try:
            fallback = fallback_outline(topic["topic"], topic["category"])
            result = self.client.generate(
                load_prompt("system"),
                fill(
                    load_prompt("stage2_outline"),
                    {"topic": topic["topic"], "category": topic["category"], "hook": topic["hook"]},
                ),
                fallback=fallback,
            )
            raw_beats = result.get("outline") or fallback["outline"]
            outline_beats = []
            for i, beat in enumerate(raw_beats, start=1):
                norm = _as_dict(
                    beat,
                    {"beat": i, "title": f"Part {i}", "summary": "", "duration_s": 80, "mood": "tense"},
                )
                outline_beats.append(
                    {
                        "beat": int(norm.get("beat", i)),
                        "title": str(norm.get("title") or f"Part {i}"),
                        "summary": str(norm.get("summary") or ""),
                        "duration_s": int(norm.get("duration_s", 80) or 80),
                        "mood": str(norm.get("mood") or "tense"),
                    }
                )
            tags = result.get("tags") or fallback["tags"]
            outline = {
                "title": str(result.get("title") or fallback["title"]),
                "description": str(result.get("description") or fallback["description"]),
                "tags": tags if isinstance(tags, list) else fallback["tags"],
                "hook": str(result.get("hook") or topic["hook"]),
                "outline": outline_beats,
            }
            return outline
        except Exception as exc:
            log.warning("build_outline failed: %s", exc)
            return fallback_outline(topic["topic"], topic["category"])

    # Stage 3 ----------------------------------------------------------------
    def build_script(self, outline: dict) -> dict:
        try:
            fallback = fallback_script(outline)
            result = self.client.generate(
                load_prompt("system"),
                fill(
                    load_prompt("stage3_script"),
                    {"topic": outline.get("title", ""), "outline_json": json.dumps(outline.get("outline", []))},
                ),
                fallback=fallback,
            )
            raw_segments = result.get("segments") or fallback["segments"]
            default_rates = cfg.get("voices", "rates", {}) or {}
            segments = []
            for seg in raw_segments:
                norm = _as_dict(seg, {"label": "body", "rate": "+0%", "text": ""})
                label = str(norm.get("label", "body"))
                segments.append(
                    {
                        "label": label,
                        "rate": str(norm.get("rate") or default_rates.get(label, "+0%")),
                        "text": str(norm.get("text", "")),
                    }
                )
            total_words = sum(len(s["text"].split()) for s in segments)
            return {
                "title": str(result.get("title") or outline.get("title", "")),
                "segments": segments,
                "total_words": int(result.get("total_words") or total_words),
            }
        except Exception as exc:
            log.warning("build_script failed: %s", exc)
            return fallback_script(outline)

    # Stage 4 ----------------------------------------------------------------
    def build_scenes(self, script: dict, video_kind: str, target_s: int) -> dict:
        try:
            fallback = fallback_scenes(script, video_kind, target_s)
            result = self.client.generate(
                load_prompt("system"),
                fill(
                    load_prompt("stage4_scenes"),
                    {
                        "video_kind": video_kind,
                        "target_duration_s": target_s,
                        "script_json": json.dumps(script),
                    },
                ),
                fallback=fallback,
            )
            raw_scenes = result.get("scenes") or fallback["scenes"]
            per_scene = max(2, int(target_s / max(1, len(raw_scenes))))
            scenes = []
            for i, sc in enumerate(raw_scenes):
                norm = _as_dict(
                    sc,
                    {
                        "heading": f"Scene {i + 1}",
                        "body_text": "",
                        "mood": "tense",
                        "duration_s": per_scene,
                        "narration": "",
                    },
                )
                scenes.append(
                    {
                        "index": i,
                        "heading": str(norm.get("heading") or f"Scene {i + 1}"),
                        "body_text": str(norm.get("body_text") or ""),
                        "mood": str(norm.get("mood") or "tense"),
                        "duration_s": max(2.0, float(norm.get("duration_s", per_scene) or per_scene)),
                        "narration": str(norm.get("narration") or ""),
                    }
                )
            return {"scenes": scenes}
        except Exception as exc:
            log.warning("build_scenes failed: %s", exc)
            return fallback_scenes(script, video_kind, target_s)
