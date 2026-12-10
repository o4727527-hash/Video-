"""Daily content-type rotation. Never the same type two days in a row."""
import json
import datetime
from pathlib import Path

TYPES = ["historical_twist", "true_crime", "world_event", "oddity"]
LABEL = {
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
