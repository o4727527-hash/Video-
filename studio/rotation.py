"""Daily content-type rotation. Never the same type two days in a row."""
import json
import datetime
from pathlib import Path

TYPES = ["how_it_works", "what_if", "levels", "design_story"]
LABEL = {
    "how_it_works": "HOW IT WORKS: explain the hidden mechanism of one everyday or extraordinary thing, step by step (a mechanism explainer with a surprising twist)",
    "what_if": "WHAT IF...: a real-physics / real-science 'what if' scenario played out stage by stage, from the first second to the consequence nobody expects",
    "levels": "LEVELS: a ranked list from weakest to deadliest/biggest/most extreme (5-6 levels, each level shown with its own object), ending with the top level as the twist",
    "design_story": "DESIGN STORY: why a familiar object is built the way it is (a hidden design detail, the problem it solves, the real history behind it)",
    "historical_twist": "Historical true story with a twist",
    "true_crime": "True world crime",
    "world_event": "World event",
    "oddity": "Oddity / wonder / strange fact",
}
STATE = Path("studio_state.json")


def load(path=STATE):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {"last_type": None, "history": [], "used_titles": []}


def next_type(state, today=None):
    today = today or datetime.date.today()
    idx = today.toordinal() % len(TYPES)
    t = TYPES[idx]
    if t == state.get("last_type"):
        t = TYPES[(idx + 1) % len(TYPES)]
    return t


def record(state, ctype, title, path=STATE, today=None):
    today = today or datetime.date.today()
    state["last_type"] = ctype
    state.setdefault("history", []).append({"date": today.isoformat(), "type": ctype, "title": title})
    state.setdefault("used_titles", []).append(title)
    state["history"] = state["history"][-120:]
    state["used_titles"] = state["used_titles"][-300:]
    Path(path).write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
