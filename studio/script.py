"""Script + storyboard generation (Gemini, with GitHub Models as a fallback), fact-check, validation."""
import json
import os
import re
import time
from .rotation import LABEL
from .art.flat.icons import ICONS

LOCATIONS = ["sea", "harbor", "ship_deck", "city_street", "old_town", "interior", "office", "courtroom", "library", "lab",
             "desert", "mountains", "snow", "forest", "battlefield"]
TODS = ["sunset", "dusk", "night", "day", "dawn", "overcast"]
PROPS = ["document", "clock", "coins", "crate", "briefcase", "book", "lantern", "gavel", "key"]
FX3D = ["sparks", "embers", "steam", "smoke", "dust", "rain", "snow", "glow"]
FX = ["none", "rain", "snow", "embers", "dust", "smoke", "explosion", "impact", "fire", "lightning", "cannon"]
EMOTIONS = ["neutral", "angry", "worried", "surprised", "smug", "happy", "sad", "scared", "thinking"]
POSES = ["idle", "walk", "point", "hands_up", "hold"]
HEADWEAR = ["none", "top_hat", "bowler", "cap", "navy_hat", "bandana", "helmet", "crown", "bonnet", "hood"]
OUTFITS = ["coat", "suit", "uniform", "dress", "apron", "robe", "rags", "hoodie"]
HAIR = ["short", "slicked", "long", "curly", "bun", "bald", "spiky"]

SCHEMA_HELP = f"""Return ONLY JSON:
{{
 "title": "<=70 chars, curiosity title, no clickbait lies",
 "description": "2 sentences + a question that makes people comment",
 "hashtags": ["#history", "..."],   // 5-7, do NOT include #Shorts
 "sources_note": "which real sources/events these facts come from",
 "cast": [{{"id":"a","name":"real person or role","gender":"m|f","age":"young|mid|old","skin":"fair|light|tan|brown|dark",
   "hair":"{'|'.join(HAIR)}","hair_color":"black|brown|auburn|blond|grey|white|red","facial_hair":"none|mustache|beard|goatee|sideburns",
   "headwear":"{'|'.join(HEADWEAR)}","outfit":"{'|'.join(OUTFITS)}","outfit_color":"cobalt|salmon|mustard|teal|orange|navy|brick|olive|plum|cream|black|grey",
   "glasses":false,"freckles":false}}],
 "scenes": [{{"text":"voiceover fragment (3-9 words)", "location":"{'|'.join(LOCATIONS)}", "tod":"{'|'.join(TODS)}",
   "shot":"wide|medium|closeup", "characters":[{{"id":"a","emotion":"{'|'.join(EMOTIONS)}","pose":"{'|'.join(POSES)}"}}],
   "props":[0-2 of {PROPS}], "plate":"optional info card, <=44 chars: 'Title|small green line' like 'Paris, 1944|the night it began'", "fx":"{'|'.join(FX)}",
   "shot_card":"<one of the allowed shot card names>", "special":"none|timeline|counter|physics|blender3d",
   "special_data":{{"points":[["1912","Departure"],...]}} or {{"value":194,"label":"men saved"}},
   "view":"world|hero|terrain", "hero":"<id from heroes, only when view=hero>", "fx3d":["sparks|embers|steam|smoke|dust|rain|snow|glow", "(max 2)"],
   "icons":["0-3 of {'|'.join(ICONS)}"], "level":{{"n":2,"of":5,"label":"short name"}} or null,
   "terrain":{{"slope":0.3,"grass":1,"lines":3,"crop":"none|rows"}} or null }}],
 "heroes":[{{"id":"h1","name":"short object name (can, cannon, ball, barrel, ship, tower, tripod, device or any other)","code":"Sculta-Pipe code, see HERO RULES"}}]
}}"""


def prompt(ctype, style, director, vocab, used, feedback="", mode="2d", sculta_spec=""):
    m3d = f"""
3D MODE: the video is rendered as real 3D (toon-shaded cartoon cast + 3D scenery modelled with the Sculta engine). The engine already builds generic scenery for each location.
For at most 6 scenes where a landmark matters (a ship, tower, bridge, vehicle, building, monument) add an optional "set3d" field with Sculta-Pipe code (max 12 lines, variable names must start with x_, Z up, metres) placing that landmark BEHIND the characters: x in -12..12, y in 6..24, never near the origin (characters stand at the origin and the camera looks toward +y). Always give every object a mat(name,color=(r,g,b)). Language reference:
{sculta_spec}
""" if mode == "3d" else ""
    return f"""You write 55-60 second vertical English YouTube Shorts for an EXPLAINER channel: clean 3D / flat-vector motion graphics that show how things really work (hero 3D objects on a podium, simple white-headed stick-figure people, cutaway terrain, blueprint-style icons and flags).
CONTENT TYPE TODAY: {LABEL[ctype]}.
STRUCTURE: scene 1 = a hook QUESTION or a shocking claim that works in 2 seconds. Then the mechanism/steps/levels in order (one clear idea per scene, each scene shows exactly what its text says), then a twist, and the LAST scene is a question or surprising fact that makes people comment. For "levels" use level objects {{"n","of","label"}} on every level scene (weakest first).
RULES: only TRUE, checkable facts (real physics, real numbers, real history, real products); simple words; present tense; short punchy sentences. Never invent statistics. If a number is approximate say "about".
The voiceover is the concatenation of every scene's "text": it MUST total 125-155 words (target 140) across 22-28 scenes (new scene every 2-3 seconds, 3-9 words each).
VISUAL DIRECTION (this is what makes the video look professional - decide per scene):
- "view":"hero" = the main object big on a podium with a turntable spin (use for: the object being explained, each level, a part being named). Needs "hero" = an id from "heroes". Use at least 8 hero scenes if the story has an object; reuse the same hero id across scenes (max 4 heroes).
- "view":"terrain" = a cutaway slope with soil layers, grass, rain and glowing guide lines (use ONLY for land/farming/water-flow/erosion/geology stories, set "terrain").
- "view":"world" = a 3D place with the stick-figure cast (use for people, reactions, events, places). Cast: 1-2 simple characters, identical in every scene (same ids).
- "icons": pop-in info icons over the scene (flags for countries, hand_stop, thermometer, wrench_x, check, cross, question, clock, bolt, fire, skull, warning ...). Use them on about every third scene, matching the words.
- "fx3d": sparks/embers/steam/smoke/dust/rain/snow/glow around the object when the text implies it (max 8 scenes).
- Add a short info card (plate) every 4-6 scenes for key names, numbers or places.
Do not repeat these already-used topics: {json.dumps(used[-60:])}
VISUAL VARIANT (from the Lemo-Opuscar style library: {style.get('name')}): {style.get('line')} {style.get('essence')[:500]}
DIRECTING NOTES (Lemo-Opuscar DIRECTOR.md): {director[:700]}
ALLOWED shot_card names (Video Shotcraft shot cards): {', '.join(vocab)}. Use crash-zoom-punch / impact-feedback on shocks, tension-camera-moves on build-ups.
Use "special":"physics" (special_data {{"scene":"collapse|explosion|fall"}}) ONLY when something really falls, collapses, explodes or crashes - at most once, 2-3 s scene (2D mode only).
Use "special":"timeline" at most once when dates matter and "counter" at most once for one striking number (the text of that scene must mention it). "blender3d" almost never.
Use fx explosion/impact/fire/lightning/cannon sparingly (max 4 scenes). Mix wide, medium and closeup shots.
HERO RULES (Sculta-Pipe code for each "heroes" entry): max 16 lines, variable names start with x_, Z up, object centred on the origin with its base at z=0 and about 0.5 m tall (it is auto-scaled), every object has mat(name,color=(r,g,b)) with bright readable colours. Keep shapes simple but recognisable (a jerrycan = box + cylinder cap + handle; a cannonball = sphere; a tower = stacked boxes). If unsure use a simple name from: can, cannon, ball, barrel, ship, tower, tripod, device - the engine then uses its own proven model, so a plain "name" with empty "code" is allowed and safe.
Sculta language reference (for hero code): {sculta_spec[:1500]}
{SCHEMA_HELP}{m3d}
{('PREVIOUS ATTEMPT PROBLEMS, FIX THEM: ' + feedback) if feedback else ''}"""


def _json(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        return json.loads(m.group(0))


def _gemini(prompt_text, model):
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    r = client.models.generate_content(model=model, contents=prompt_text,
                                       config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.9))
    return r.text


def _github_models(prompt_text):
    from openai import OpenAI
    c = OpenAI(base_url="https://models.github.ai/inference", api_key=os.environ["GITHUB_TOKEN"])
    r = c.chat.completions.create(model="openai/gpt-4o-mini", messages=[{"role": "user", "content": prompt_text}],
                                  response_format={"type": "json_object"}, temperature=0.9)
    return r.choices[0].message.content


def ask(prompt_text, log=print):
    models = [os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash"), "gemini-3.5-flash-lite", "gemini-2.5-flash"]
    errs = []
    if os.getenv("GEMINI_API_KEY"):
        for m in models:
            for attempt in range(2):
                try:
                    return _json(_gemini(prompt_text, m)), f"gemini:{m}"
                except Exception as e:
                    errs.append(f"{m}: {str(e)[:120]}")
                    time.sleep(3 * (attempt + 1))
    if os.getenv("GITHUB_TOKEN"):
        try:
            return _json(_github_models(prompt_text)), "github-models:gpt-4o-mini"
        except Exception as e:
            errs.append(f"github-models: {str(e)[:120]}")
    raise RuntimeError("no LLM available: " + " | ".join(errs[-4:]))


def problems(s):
    out = []
    sc = s.get("scenes") or []
    words = sum(len(x.get("text", "").split()) for x in sc)
    if not 125 <= words <= 155:
        out.append(f"voiceover has {words} words, need 125-155")
    if not 24 <= len(sc) <= 34:
        out.append(f"{len(sc)} scenes, need 26-32")
    ids = {c.get("id") for c in s.get("cast", [])}
    for i, x in enumerate(sc):
        for ch in x.get("characters", []):
            if ch.get("id") not in ids:
                out.append(f"scene {i} uses unknown character {ch.get('id')}")
                break
    hero_scenes = sum(1 for x in sc if x.get("view") == "hero")
    if s.get("heroes") and hero_scenes < 4:
        out.append("an object is explained but fewer than 4 scenes use view=hero with a valid hero id")
    if not s.get("title"):
        out.append("missing title")
    return out[:6]


def normalize(s):
    hs = []
    for h in (s.get("heroes") or [])[:4]:
        if isinstance(h, dict) and h.get("id") and h.get("name"):
            hs.append({"id": str(h["id"]), "name": str(h["name"])[:40], "code": str(h.get("code") or "")[:1800]})
    s["heroes"] = hs
    hero_ids = {h["id"] for h in hs}
    for x in s["scenes"]:
        x["text"] = re.sub(r"\s+", " ", x.get("text", "")).strip()
        x["location"] = x.get("location") if x.get("location") in LOCATIONS else "city_street"
        x["tod"] = x.get("tod") if x.get("tod") in TODS else "sunset"
        x["shot"] = x.get("shot") if x.get("shot") in ("wide", "medium", "closeup") else "medium"
        x["props"] = [p for p in (x.get("props") or []) if p in PROPS][:2]
        x["fx"] = x.get("fx") if x.get("fx") in FX else "none"
        x["plate"] = (x.get("plate") or "")[:44] or None
        x["set3d"] = x["set3d"][:1800] if isinstance(x.get("set3d"), str) else ""
        x["special"] = x.get("special") if x.get("special") in ("timeline", "counter", "physics", "blender3d") else "none"
        x["characters"] = [c for c in (x.get("characters") or []) if isinstance(c, dict)][:3]
        x["icons"] = [i for i in (x.get("icons") or []) if i in ICONS][:3] if isinstance(x.get("icons"), list) else []
        f3 = x.get("fx3d") if isinstance(x.get("fx3d"), list) else ([x["fx3d"]] if isinstance(x.get("fx3d"), str) else [])
        x["fx3d"] = [f for f in f3 if f in FX3D][:2]
        lv = x.get("level")
        try:
            x["level"] = {"n": int(lv["n"]), "of": max(int(lv["n"]), min(int(lv.get("of") or 5), 7)), "label": str(lv.get("label") or "")[:30]} if isinstance(lv, dict) and lv.get("n") else None
        except Exception:
            x["level"] = None
        tr = x.get("terrain") if isinstance(x.get("terrain"), dict) else None
        if tr:
            def _f(v, d, lo, hi):
                try:
                    return max(lo, min(hi, float(v)))
                except Exception:
                    return d
            tr = {"slope": _f(tr.get("slope"), .3, 0, .6), "grass": _f(tr.get("grass"), 1, 0, 1), "lines": int(_f(tr.get("lines"), 3, 0, 5)), "crop": "rows" if tr.get("crop") == "rows" else "none"}
        x["terrain"] = tr
        v = x.get("view") if x.get("view") in ("world", "hero", "terrain") else "world"
        if v == "hero" and x.get("hero") not in hero_ids:
            v = "world"
        if v == "terrain" and not tr:
            x["terrain"] = {"slope": .3, "grass": 1.0, "lines": 3, "crop": "none"}
        x["view"] = v
        x["hero"] = x.get("hero") if v == "hero" else None
    s["voiceover"] = " ".join(x["text"] for x in s["scenes"])
    tags = [h if h.startswith("#") else "#" + h for h in s.get("hashtags", [])][:7]
    s["hashtags"] = [t.replace(" ", "") for t in tags if t.lower() != "#shorts"]
    return s


def generate(ctype, style, director, vocab, used, log=print, tries=3, mode="2d", sculta_spec=""):
    fb, best = "", None
    for k in range(tries):
        s, who = ask(prompt(ctype, style, director, vocab, used, fb, mode, sculta_spec), log)
        s = normalize(s)
        p = problems(s)
        log(f"[script] try {k + 1} via {who}: {len(s['scenes'])} scenes, {len(s['voiceover'].split())} words, problems={p}")
        s["llm"] = who
        best = s
        if not p:
            return s
        fb = "; ".join(p)
    raise RuntimeError("script failed validation: " + fb)


def repair_hero(name, code, err, log=print):
    q = f"""This Sculta-Pipe code for a 3D model of "{name}" failed to build. Fix it. Keep it under 16 lines, variable names start with x_, Z up, centred, base at z=0, every object has mat(name,color=(r,g,b)).
ERROR: {err[-400:]}
CODE:
{code[:1800]}
Return ONLY JSON {{"code":"<fixed code>"}}"""
    r, _ = ask(q, log)
    return str(r.get("code") or "")


def fact_check(s, log=print):
    q = f"""You are a strict fact-checker. Check EVERY claim in this short-video voiceover (names, dates, places, numbers, outcomes).
Voiceover scenes (index: text): {json.dumps([f'{i}: {x["text"]}' for i, x in enumerate(s['scenes'])], ensure_ascii=False)}
Return ONLY JSON {{"verdict":"VERIFIED|FIXED|REJECTED","issues":["..."],"fixes":{{"<scene index>":"replacement text with the same number of words +/- 2"}}}}.
VERIFIED = all claims true. FIXED = some wrong/unsupported claims, fixes make it true. REJECTED = the story is false or not fixable."""
    try:
        r, who = ask(q, log)
    except Exception as e:
        return {"verdict": "UNCHECKED", "issues": [str(e)[:160]], "by": None}
    v = str(r.get("verdict", "")).upper()
    if v == "FIXED":
        for k, t in (r.get("fixes") or {}).items():
            try:
                s["scenes"][int(k)]["text"] = str(t).strip()
            except Exception:
                pass
        s["voiceover"] = " ".join(x["text"] for x in s["scenes"])
    return {"verdict": v if v in ("VERIFIED", "FIXED", "REJECTED") else "UNCHECKED", "issues": r.get("issues", [])[:6], "by": who}


def stub(ctype):
    """Offline test script (NOT for publishing)."""
    cast = [{"id": "a", "name": "Captain", "gender": "m", "age": "old", "skin": "tan", "hair": "short", "hair_color": "grey", "facial_hair": "beard",
             "headwear": "navy_hat", "outfit": "uniform", "outfit_color": "navy"},
            {"id": "b", "name": "Clerk", "gender": "m", "age": "mid", "skin": "fair", "hair": "slicked", "hair_color": "brown", "facial_hair": "mustache",
             "headwear": "top_hat", "outfit": "coat", "outfit_color": "cobalt", "freckles": True},
            {"id": "c", "name": "Witness", "gender": "f", "age": "young", "skin": "light", "hair": "bun", "hair_color": "auburn", "facial_hair": "none",
             "headwear": "none", "outfit": "dress", "outfit_color": "mustard"}]
    lines = [("The harbor is silent tonight.", "harbor", "night", "wide", ["a"], "smug", "none", "Le Havre, 1912"),
             ("A captain checks his clock.", "ship_deck", "dusk", "medium", ["a"], "worried", "none", None),
             ("Nobody notices the clerk.", "city_street", "night", "medium", ["b", "c"], "neutral", "rain", None),
             ("He carries one forged letter.", "office", "day", "closeup", ["b"], "smug", "none", None),
             ("Inside, a lie worth a fortune.", "office", "day", "medium", ["b"], "surprised", "none", None),
             ("The ship leaves at dawn.", "sea", "dawn", "wide", ["a"], "neutral", "none", None)] * 5
    scenes = []
    for i, (t, loc, tod, shot, ch, em, fx, plate) in enumerate(lines):
        scenes.append({"text": t, "location": loc, "tod": tod, "shot": shot, "characters": [{"id": c, "emotion": em, "pose": "idle"} for c in ch],
                       "props": ["document"] if i % 6 == 3 else [], "plate": plate, "fx": "explosion" if i == 9 else "impact" if i == 16 else "fire" if i == 25 else fx, "shot_card": ["tension-camera-moves", "crash-zoom-punch", "depth-layer-moves", "steep-tilt-glide"][i % 4],
                       "special": "timeline" if i == 12 else "counter" if i == 20 else "physics" if i == 4 else "none",
                       "special_data": {"points": [["1912", "Departure"], ["1913", "Letter"], ["1914", "Truth"]]} if i == 12 else {"value": 194, "label": "men saved"} if i == 20 else {"scene": "collapse"} if i == 4 else {}})
    for i, x in enumerate(scenes):
        if i % 4 == 1:
            x.update({"view": "hero", "hero": "h1", "fx3d": ["sparks"] if i % 8 == 1 else [], "icons": ["thermometer", "flag_uk"] if i % 8 == 1 else [], "level": {"n": i // 4 + 1, "of": 7, "label": "Heavy"} if i % 8 == 5 else None})
        elif i % 9 == 7:
            x.update({"view": "terrain", "terrain": {"slope": .3, "grass": 1, "lines": 3, "crop": "rows"}, "fx3d": ["rain"], "icons": ["drop"]})
    s = {"heroes": [{"id": "h1", "name": "can", "code": ""}], "title": "Stub story for local pipeline test", "description": "Offline test.", "hashtags": ["#test"], "sources_note": "stub", "cast": cast, "scenes": scenes}
    return normalize(s)
