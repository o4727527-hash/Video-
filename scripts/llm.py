"""Local LLM layer (Ollama through its OpenAI-compatible API). No cloud key, no quota.

Env (all optional, these are the defaults):
  OPENAI_BASE_URL=http://127.0.0.1:11434/v1   OPENAI_API_KEY=ollama   LLM_MODEL=qwen2.5:1.5b
  LLM_TIMEOUT=900 (seconds per request)  LLM_ATTEMPTS=4  DIRECTION_BATCH=6
Small models are unreliable on long JSON, so the script is written in 2 small steps
(story, then scene directions in batches), every answer is validated and retried with
feedback, and invalid directions fall back to safe defaults instead of failing the run.
"""
import os
import re
import json
import time
import random

from openai import OpenAI

from engine.validation import (VALID_WORLDS, VALID_ACTIONS, VALID_CAMERAS,
                               VALID_TRANSITIONS, VALID_GRAPHICS)

BASE_URL = os.environ.get("OPENAI_BASE_URL", "http://127.0.0.1:11434/v1")
API_KEY = os.environ.get("OPENAI_API_KEY", "ollama")
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen2.5:1.5b")
LLM_TIMEOUT = float(os.environ.get("LLM_TIMEOUT", "900"))
LLM_ATTEMPTS = int(os.environ.get("LLM_ATTEMPTS", "4"))
BATCH = max(2, int(os.environ.get("DIRECTION_BATCH", "6")))

HATS = ["cap", "beanie", "helmet", "tophat"]
HAND_PROPS = ["box", "wheel", "flag", "baton"]
COLORS = ["#FA8072", "#2E4A9E", "#E0AD01", "#1F7A7A", "#CC5500", "#8E44AD"]
CATEGORIES = ["war and espionage", "science and medicine", "exploration and survival",
              "engineering disasters", "sports and endurance", "crime and justice",
              "ancient civilizations", "politics and revolutions", "inventions",
              "sea and air adventures", "nature and animals in history", "space race"]
ERAS = ["ancient world", "middle ages", "1500s-1700s", "1800s", "1900-1945", "1945-2000"]
CAMERA_CYCLE = ["push_in", "orbit", "pull_out", "tracking", "pan", "handheld"]

_client = None


def client():
    global _client
    if _client is None:
        _client = OpenAI(base_url=BASE_URL, api_key=API_KEY, timeout=LLM_TIMEOUT, max_retries=0)
    return _client


def extract_json(text):
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.S).strip()
    a, b = t.find("{"), t.rfind("}")
    if a == -1 or b == -1 or b <= a:
        raise ValueError("no JSON object found")
    t = t[a:b + 1]
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        return json.loads(re.sub(r",\s*([}\]])", r"\1", t))


def chat_json(system, user, validate, max_tokens=3000, label="llm", salvage=None):
    """Ask the model for JSON. validate(data) -> error string or None. Retries with feedback."""
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    last = "no answer"
    best = None  # last parseable answer that only failed the strict rules
    for attempt in range(1, LLM_ATTEMPTS + 1):
        try:
            resp = client().chat.completions.create(
                model=LLM_MODEL, messages=messages,
                temperature=0.8 if attempt == 1 else 0.4,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
        except Exception as e:  # server not ready, timeout, connection reset...
            last = f"request failed: {str(e)[:160]}"
            print(f"[LLM:{label}] attempt {attempt}: {last}")
            time.sleep(min(30, 5 * attempt))
            continue
        choice = resp.choices[0]
        raw = choice.message.content or ""
        err = None
        data = None
        if choice.finish_reason == "length":
            err = "your answer was cut off because it was too long; make it shorter"
        else:
            try:
                data = extract_json(raw)
                err = validate(data)
            except Exception as e:
                err = f"invalid JSON ({str(e)[:100]})"
        if err is None:
            print(f"[LLM:{label}] OK ({LLM_MODEL}, attempt {attempt})")
            return data
        last = err
        print(f"[LLM:{label}] attempt {attempt} rejected: {err} | raw head: {raw[:160]!r}")
        if data is not None and salvage and salvage(data):
            best = data
        messages = messages[:2] + [
            {"role": "assistant", "content": raw[:1500]},
            {"role": "user", "content": f"That answer was rejected: {err}. "
                                        f"Return the complete corrected JSON only."},
        ]
    if best is not None:
        print(f"[LLM:{label}] strict rules never met ({last}); using the best usable answer")
        return best
    raise RuntimeError(f"LLM step '{label}' failed after {LLM_ATTEMPTS} attempts: {last}")


# ----------------------------------------------------------------- story
# Small models can not write 25 sentences in one go (they stop at 5-6 or ramble until cut off),
# so: 1) a short outline of N beats, 2) one small request per beat (about 6 sentences each).
BEATS = max(3, int(os.environ.get("STORY_BEATS", "4")))
PER_BEAT = max(3, int(os.environ.get("SENTENCES_PER_BEAT", "5")))

OUTLINE_SYSTEM = f"""You plan a YouTube Short about a TRUE, verifiable historical story.
Reply with JSON only, exactly this shape:
{{"title": "max 60 chars",
  "description": "1-2 sentences",
  "hashtags": ["#history", "#facts", "#storytime"],
  "cast": [{{"id": "hero", "color": "#FA8072", "hat": "cap", "prop": null}}],
  "beats": ["one sentence", "one sentence", "one sentence", "one sentence"]}}
Rules:
- Only facts you are certain about. Never invent people, quotes, numbers or dates; if unsure, leave the detail out.
- beats: exactly {BEATS} one-sentence summaries in order: 1 = the hook, then the build-up, the turning point, the ending.
- cast: 1 to 3 main people. color from {COLORS} (different for each person), hat one of {HATS} or null, prop one of {HAND_PROPS} or null.
"""

BEAT_SYSTEM = f"""You write the spoken narration of ONE part of a YouTube Short about a true story.
Reply with JSON only: {{"sentences": ["...", "..."]}}
Rules: exactly {PER_BEAT} sentences, 8 to 16 words each, plain spoken English, no emojis, no lists.
Only facts you are certain about; never invent quotes, numbers or dates. Do not repeat earlier parts."""


def _outline_check(d):
    if not isinstance(d, dict):
        return "top level must be an object"
    if not isinstance(d.get("title"), str) or not d["title"].strip():
        return "missing title"
    bt = d.get("beats")
    if not isinstance(bt, list) or not all(isinstance(x, str) and x.strip() for x in bt):
        return "beats must be a list of non-empty strings"
    if not 3 <= len(bt) <= 8:
        return f"beats has {len(bt)} items, need {BEATS}"
    return None


def _beat_check(d):
    sn = d.get("sentences") if isinstance(d, dict) else None
    if not isinstance(sn, list) or not all(isinstance(x, str) and x.strip() for x in sn):
        return 'need {"sentences": [list of strings]}'
    if len(sn) < PER_BEAT - 1:
        return f"you wrote {len(sn)} sentences, need {PER_BEAT}"
    if len(sn) > PER_BEAT + 3:
        return f"you wrote {len(sn)} sentences, need {PER_BEAT}"
    if any(len(x.split()) > 32 for x in sn):
        return "a sentence is too long (max 18 words)"
    return None


def _beat_usable(d):
    sn = d.get("sentences") if isinstance(d, dict) else None
    return isinstance(sn, list) and len(sn) >= 2 and all(isinstance(x, str) and x.strip() for x in sn)


def write_story(seed, category, era):
    outline = chat_json(
        OUTLINE_SYSTEM,
        f"Seed {seed}. Topic area: {category}. Era: {era}. "
        f"Pick one lesser-known TRUE story in that area.",
        _outline_check, max_tokens=700, label="outline")
    beats = [b.strip() for b in outline["beats"]][:BEATS]
    outline_txt = " | ".join(f"{i + 1}) {b}" for i, b in enumerate(beats))
    lines = []
    for i, beat in enumerate(beats):
        try:
            res = chat_json(
                BEAT_SYSTEM,
                f"Story title: {outline['title']}\nFull outline: {outline_txt}\n"
                f"Already narrated: {' '.join(lines[-3:]) or 'nothing yet'}\n"
                f"Now write part {i + 1} of {len(beats)}: {beat}",
                _beat_check, max_tokens=500, label=f"beat{i + 1}", salvage=_beat_usable)
            part = [x.strip() for x in res["sentences"]]
        except Exception as e:
            print(f"[LLM] beat {i + 1} failed ({e}); using the outline sentence")
            part = [beat]
        lines.extend(part)
    outline["narration"] = lines
    return outline


# ------------------------------------------------------------ directions
DIRECT_SYSTEM = f"""You are the director of a 3D stickman video. For each narration line choose how to show it.
Reply with JSON only: {{"scenes": [ ... ]}} with EXACTLY one scene object per line, in order.
Scene object:
{{"world": "...", "characters": [{{"id": "hero", "action": "...", "from": [x,0,z], "to": [x,0,z], "emotion": "neutral"}}],
  "camera": {{"move": "..."}}, "graphics": [], "transition": "fade"}}
Allowed values (anything else is rejected):
- world: {sorted(VALID_WORLDS)}  (pick the place and era that match the line)
- action: {sorted(VALID_ACTIONS)}  (walk/run/sneak need from != to; all other actions use from == to)
- camera.move: {sorted(VALID_CAMERAS)}
- transition: {sorted(VALID_TRANSITIONS)}
- graphics (0-2): {{"type": one of {sorted(VALID_GRAPHICS)}, "text": "..."}} or {{"type": "counter", "value": 42}}. Use date_stamp for a year/place, lower_third for a person's name, counter only for real numbers.
- characters: use only ids from the cast; x in [-3,3], z in [-3,2], y is always 0.
"""


def _direction_problems(sc):
    out = []
    if not isinstance(sc, dict):
        return ["not an object"]
    if sc.get("world") not in VALID_WORLDS:
        out.append(f"world '{sc.get('world')}'")
    cam = sc.get("camera")
    if not isinstance(cam, dict) or cam.get("move") not in VALID_CAMERAS:
        out.append("camera.move")
    chars = sc.get("characters")
    if not isinstance(chars, list) or not chars:
        out.append("characters empty")
    else:
        for c in chars:
            if not isinstance(c, dict) or c.get("action") not in VALID_ACTIONS:
                out.append(f"action '{c.get('action') if isinstance(c, dict) else c}'")
    return out


def _direction_check(n):
    def check(d):
        sc = d.get("scenes") if isinstance(d, dict) else None
        if not isinstance(sc, list):
            return 'missing "scenes" list'
        if len(sc) < n:
            return f"you returned {len(sc)} scenes but there are {n} lines; return exactly {n}"
        probs = [p for s in sc[:n] for p in _direction_problems(s)]
        if len(probs) > n:  # more than ~1 invalid field per scene: ask again
            return "too many invalid values, for example: " + "; ".join(probs[:4])
        return None
    return check


def _fallback_direction(i, cast_id, prev_world):
    return {"world": prev_world or "default",
            "characters": [{"id": cast_id, "action": "talk", "from": [0, 0, 0.5], "to": [0, 0, 0.5]}],
            "camera": {"move": CAMERA_CYCLE[i % len(CAMERA_CYCLE)]},
            "graphics": [], "transition": "fade"}


def generate_script(seed):
    rng = random.Random(seed)
    category, era = rng.choice(CATEGORIES), rng.choice(ERAS)
    story = write_story(seed, category, era)
    if sum(len(x.split()) for x in story["narration"]) < 60:
        raise RuntimeError("story too short even after writing every part")

    lines = [x.strip() for x in story["narration"]]
    cast = [c for c in (story.get("cast") or []) if isinstance(c, dict) and c.get("id")]
    if not cast:
        cast = [{"id": "hero", "color": COLORS[0], "hat": None, "prop": None}]
    cast_ids = [str(c["id"]) for c in cast]
    cast_json = json.dumps(cast)

    scenes, prev_world = [], None
    for start in range(0, len(lines), BATCH):
        chunk = lines[start:start + BATCH]
        numbered = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(chunk))
        try:
            res = chat_json(
                DIRECT_SYSTEM,
                f"Cast: {cast_json}\nPrevious world: {prev_world or 'none'}\n"
                f"narration lines ({len(chunk)}):\n{numbered}",
                _direction_check(len(chunk)), max_tokens=1800, label=f"direct{start // BATCH}")
            dirs = res["scenes"][:len(chunk)]
        except Exception as e:
            print(f"[LLM] directions failed for lines {start + 1}-{start + len(chunk)}: {e}; using defaults")
            dirs = [None] * len(chunk)
        for i, (text, d) in enumerate(zip(chunk, dirs)):
            if not isinstance(d, dict):
                d = _fallback_direction(start + i, cast_ids[0], prev_world)
            for ch in d.get("characters") or []:
                if isinstance(ch, dict) and str(ch.get("id")) not in cast_ids:
                    ch["id"] = cast_ids[0]
            if d.get("world") in VALID_WORLDS:
                prev_world = d["world"]
            scenes.append({"text": text, **d})

    return {"title": story["title"], "description": story.get("description", ""),
            "hashtags": story.get("hashtags", []), "cast": cast, "scenes": scenes}


# ------------------------------------------------------------ fact check
FACTCHECK_SYSTEM = """You are a strict history fact-checker. Check every claim (people, dates, places, numbers, events) in this Short narration.
Reply JSON only: {"verdict": "VERIFIED" | "FIXED" | "REJECTED", "issues": ["short note per problem"], "texts": ["only when FIXED: corrected narration line for each input line, same order and same count"]}
- VERIFIED: everything is correct, texts = the original lines.
- FIXED: some details were wrong and you corrected them.
- REJECTED: the story is invented, unverifiable or cannot be fixed.
Be conservative: if unsure about a key claim, answer REJECTED."""


def fact_check(script):
    """Returns (verdict, issues). Applies corrections in place when FIXED.
    NOTE: this is the model's own memory, so a small model is a weak judge."""
    payload = json.dumps({"title": script["title"],
                          "texts": [s["text"] for s in script["scenes"]]}, ensure_ascii=False)
    try:
        res = chat_json(FACTCHECK_SYSTEM, payload,
                        lambda d: None if isinstance(d, dict) and d.get("verdict") in
                        ("VERIFIED", "FIXED", "REJECTED") else "verdict must be VERIFIED, FIXED or REJECTED",
                        max_tokens=2500, label="factcheck")
    except Exception as e:
        print(f"[FactCheck] error: {e}")
        return "REJECTED", ["fact-check failed to run"]
    verdict = res["verdict"]
    issues = [str(i) for i in res.get("issues", [])]
    if verdict == "FIXED":
        texts = res.get("texts", [])
        if isinstance(texts, list) and len(texts) == len(script["scenes"]):
            for sc, t in zip(script["scenes"], texts):
                sc["text"] = str(t)
        else:
            verdict = "REJECTED"
            issues.append("fixed texts did not match scene count")
    return verdict, issues
