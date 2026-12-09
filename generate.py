"""
Daily history Short generator, v2 (animated stickman style, fact-checked, quality-gated).

Idea -> script -> FACT-CHECK (Google Search grounding) -> Kokoro voice -> word timings
-> storyboard (characters, locations, camera, effects) -> backgrounds -> animated render (engine.py)
-> captions (one word at a time) + music + SFX -> quality gate (storyboard rules + vision review)
-> if the quality gate fails the visuals are rebuilt (up to 3 attempts)

Output: videos/<date>_<slug>/{video.mp4, thumbnail.jpg, meta.json, script.txt}   (status.txt = OK / REJECTED)
Rejected videos go to rejected/<date>_<slug>/ and are never published.
"""
import os, re, json, time, subprocess, datetime, pathlib, shutil, random, base64
import urllib.request, urllib.error, base64
import urllib.request, urllib.error
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).parent
TEST_MODE = os.getenv("TEST_MODE") == "1"          # offline test: stub model + fake voice
TODAY = datetime.date.today().isoformat()
MODELS = [os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash"), "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash-lite"]
MAX_VISUAL_ATTEMPTS = 3
MIN_QA_SCORE = 7
FONT = ROOT / "fonts" / "LilitaOne-Regular.ttf"
FONT_PATH = str(FONT) if FONT.exists() else "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_NAME = "Lilita One" if FONT.exists() else "DejaVu Sans"

import engine_legacy as E

RUNLOG = {"errors": [], "ideas": []}


def log(msg):
    print(msg)
    RUNLOG["errors"].append(str(msg)[:300])
    RUNLOG["errors"] = RUNLOG["errors"][-40:]


def write_run_log(status, topic=None):
    d = ROOT / "logs"
    d.mkdir(exist_ok=True)
    p = d / "last_run.json"
    try:
        old = json.loads(p.read_text()) if p.exists() else {}
    except Exception:
        old = {}
    if old.get("date") == TODAY:                        # merge with what an earlier job of the same run wrote
        RUNLOG["errors"] = (old.get("errors", []) + RUNLOG["errors"])[-60:]
        if not RUNLOG["ideas"]:
            RUNLOG["ideas"] = old.get("ideas", [])
    RUNLOG.update({"date": TODAY, "status": status, "topic": topic,
                   "time_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")})
    p.write_text(json.dumps(RUNLOG, ensure_ascii=False, indent=2))

W, H, FPS = E.W, E.H, E.FPS

if not TEST_MODE:
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"].strip())


# ====================================================================== model helpers
def _parse_json(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except Exception:
        a, b = text.find("{"), text.rfind("}")
        if a >= 0 and b > a:
            return json.loads(text[a:b + 1])
        raise


EXHAUSTED = set()          # models whose daily quota is used up (skipped for the rest of the run)
_last_call = [0.0]
MIN_GAP = 4.0              # seconds between calls, keeps us under per-minute limits


def _retry_delay(msg):
    m = re.search(r"retry in ([\d.]+)\s*s", msg, re.I) or re.search(r"retryDelay['\"]?:\s*['\"]?(\d+)s", msg)
    return min(float(m.group(1)) + 2, 70) if m else None


def _generate(contents, cfg):
    """Calls Gemini with pacing, retry-after handling, and fallback to other models. Returns the response."""
    last = None
    for model in MODELS:
        if model in EXHAUSTED:
            continue
        for attempt in range(5):
            wait = MIN_GAP - (time.time() - _last_call[0])
            if wait > 0:
                time.sleep(wait)
            try:
                _last_call[0] = time.time()
                return client.models.generate_content(model=model, contents=contents, config=cfg)
            except Exception as e:
                last = e
                msg = str(e)
                log(f"[{model}] {msg[:200]}")
                if "NOT_FOUND" in msg or "404" in msg:
                    EXHAUSTED.add(model)
                    break
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
                    if re.search(r"per ?day|daily|PerDay", msg, re.I):
                        EXHAUSTED.add(model)          # daily quota gone: switch model
                        break
                    time.sleep(_retry_delay(msg) or 30 * (attempt + 1))
                    continue
                time.sleep(8 * (attempt + 1))         # 503 / transient
        # this model failed 5 times: try the next one
    raise last or RuntimeError("no model available")


GH_MODELS = [os.getenv("GH_MODEL", "openai/gpt-4.1"), "openai/gpt-4.1-mini"]


def _gh_chat(prompt, as_json=False, images=None):
    """Free fallback: GitHub Models (OpenAI-compatible API), authenticated by the workflow's GITHUB_TOKEN."""
    tok = os.getenv("GITHUB_TOKEN")
    if not tok:
        raise RuntimeError("GITHUB_TOKEN not available for GitHub Models")
    content = [{"type": "text", "text": prompt}]
    for im in images or []:
        b64 = base64.b64encode(im.inline_data.data).decode()
        content.append({"type": "image_url", "image_url": {"url": f"data:{im.inline_data.mime_type};base64,{b64}"}})
    last = None
    for model in GH_MODELS:
        for attempt in range(3):
            body = {"model": model, "messages": [{"role": "user", "content": content}], "max_tokens": 4000}
            if as_json:
                body["response_format"] = {"type": "json_object"}
            req = urllib.request.Request(
                "https://models.github.ai/inference/chat/completions", data=json.dumps(body).encode(),
                headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json",
                         "Accept": "application/json", "X-GitHub-Api-Version": "2022-11-28"})
            try:
                with urllib.request.urlopen(req, timeout=240) as r:
                    return json.loads(r.read())["choices"][0]["message"]["content"].strip()
            except urllib.error.HTTPError as e:
                last = e
                msg = e.read().decode(errors="ignore")[:200]
                log(f"[github {model}] {e.code} {msg[:150]}")
                if e.code == 429:
                    try:
                        time.sleep(min(float(e.headers.get("Retry-After", 30)), 90))
                    except Exception:
                        time.sleep(30)
                    continue
                if e.code in (400, 404, 413):
                    break                                   # next model
                time.sleep(10 * (attempt + 1))
            except Exception as e:
                last = e
                log(f"[github {model}] {repr(e)[:150]}")
                time.sleep(10)
    raise last or RuntimeError("GitHub Models unavailable")


def ask(prompt, as_json=False, images=None, grounded=False):
    if TEST_MODE:
        return STUB(prompt, as_json)
    kw = {}
    if as_json and not grounded:
        kw["response_mime_type"] = "application/json"
    cfg = types.GenerateContentConfig(**kw) if kw else None
    try:
        text = _generate([prompt] + (images or []), cfg).text.strip()
    except Exception as e:
        log(f"Gemini unavailable ({str(e)[:80]}): switching to GitHub Models")
        text = _gh_chat(prompt, as_json, images)
    return _parse_json(text) if as_json else text


def ask_grounded(prompt):
    """Gemini call with Google Search grounding. Returns (text, source_urls)."""
    if TEST_MODE:
        return json.dumps(STUB(prompt, True)), ["https://example.org"]
    cfg = types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())])
    r = _generate([prompt], cfg)
    srcs = []
    try:
        for c in (r.candidates[0].grounding_metadata.grounding_chunks or []):
            if c.web and c.web.uri:
                srcs.append(c.web.uri)
    except Exception:
        pass
    return r.text.strip(), srcs


def png_part(path):
    return types.Part.from_bytes(data=pathlib.Path(path).read_bytes(), mime_type="image/png")


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:50] or "short"


# ====================================================================== 1) idea + script + fact-check
def pick_and_write(used):
    """Returns (topic, title, script, factcheck_info). Tries up to 3 ideas until one is verified."""
    rejected = []
    for attempt in range(3):
        idea = ask(
            "Give me 5 ideas for a viral animated YouTube Short that tells a TRUE story from history: one surprising "
            "real person, one dramatic moment, and a twist at the end. IMPORTANT: choose only well-documented events "
            "that appear in encyclopedias, museum sites or major history publications. Never choose an obscure anecdote "
            "or anything you are not sure really happened. One line each, with a short punchy title. Then choose the "
            "single most viral one. Do NOT reuse these topics: "
            f"{json.dumps(used + rejected)}. Return JSON: "
            '{"chosen":{"title":"","line":""}}', as_json=True)["chosen"]
        topic = f'{idea["title"]} - {idea["line"]}'
        script = ask(
            f"Write the voiceover script for an 85 to 95 second animated history Short about: {topic}. Present tense, a "
            "dramatic hook in the first line, short punchy sentences, about 230 words in a clear 3-part arc (hook, escalation, twist), ONLY facts you are certain "
            "are true and documented (real names, dates, numbers), end on the twist. Give me only the words to read "
            "out loud.")
        script = re.sub(r"\s+", " ", script).strip()
        fc = factcheck(topic, script)
        print("FACTCHECK:", fc.get("verdict"), fc.get("issues"))
        RUNLOG["ideas"].append({"title": idea["title"], "verdict": fc.get("verdict"), "method": fc.get("method"),
                                "issues": [str(i)[:200] for i in (fc.get("issues") or [])][:5]})
        if fc.get("verdict") in ("VERIFIED", "FIXED"):
            if fc["verdict"] == "FIXED" and 120 <= len(fc.get("corrected_script", "").split()) <= 300:
                script = re.sub(r"\s+", " ", fc["corrected_script"]).strip()
            return topic, idea["title"], script, fc
        rejected.append(idea["title"])
    return None, None, None, {"verdict": "UNVERIFIED", "issues": ["no verifiable idea after 3 attempts"], "sources": []}


FC_RULES = ("Rules: if the whole story is real and every detail is supported, verdict VERIFIED. If some details are "
            "wrong or unsupported but the core story is real, verdict FIXED and write corrected_script: same dramatic "
            "style and length (about 230 words), keeping ONLY details you verified. If the core story cannot be verified "
            "or seems invented, verdict UNVERIFIED. Return ONLY JSON: "
            '{"verdict":"VERIFIED|FIXED|UNVERIFIED","issues":["..."],"corrected_script":"","sources":["urls"]}')


def factcheck(topic, script):
    head = ("You are a strict history fact-checker. Verify EVERY name, date, place, number and event in this voiceover "
            "script about: " + topic + "\n\nSCRIPT:\n" + script + "\n\n")
    # 1) with Google Search grounding (preferred)
    try:
        text, srcs = ask_grounded(head + "Use Google Search to check each claim. " + FC_RULES)
        res = _parse_json(text)
        res["sources"] = sorted(set(srcs + [u for u in res.get("sources", []) if isinstance(u, str)]))
        res["method"] = "google-search"
        if not res["sources"] and res.get("verdict") == "VERIFIED":
            res["verdict"] = "UNVERIFIED"
            res.setdefault("issues", []).append("search found no sources")
        return res
    except Exception as e:
        log(f"grounded fact-check failed: {str(e)[:200]}")
    # 2) fallback when search is unavailable: strict model-only check (clearly marked in meta.json)
    try:
        res = ask(head + "You cannot search the web now: keep ONLY facts you are highly confident are real and widely "
                  "documented; delete or soften anything you are not sure about. " + FC_RULES, as_json=True)
        res["method"] = "model-only"
        res.setdefault("sources", [])
        if res.get("verdict") == "VERIFIED":
            res["verdict"] = "FIXED"
            res["corrected_script"] = res.get("corrected_script") or script
        return res
    except Exception as e:
        return {"verdict": "UNVERIFIED", "issues": [f"fact-check failed: {str(e)[:200]}"], "sources": [], "method": "error"}


# ====================================================================== 2) voice
def make_voice(script, tmp):
    voice = tmp / "voice.wav"
    if TEST_MODE:
        t = np.arange(int(14 * 24000)) / 24000
        sf.write(voice, 0.2 * np.sin(2 * np.pi * 180 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t)), 24000)
        words = [(w, i * 0.38, i * 0.38 + 0.34) for i, w in enumerate(script.split())]
        return voice, [w for w in words if w[2] < 14], 14.0
    from kokoro import KPipeline
    pipe = KPipeline(lang_code="a")
    chunks = []
    for _, _, a in pipe(script, voice="am_adam"):
        chunks.append(a.numpy() if hasattr(a, "numpy") else np.asarray(a))
    audio = np.concatenate(chunks)
    sf.write(voice, audio, 24000)
    dur = len(audio) / 24000
    from faster_whisper import WhisperModel
    segs, _ = WhisperModel("base", device="cpu", compute_type="int8").transcribe(str(voice), word_timestamps=True)
    words = [(w.word.strip(), w.start, w.end) for s in segs for w in s.words]
    return voice, words, dur


def align_to_script(script, words):
    """Whisper gives good timings but bad spellings of names; keep its timings, use the script's words."""
    import difflib
    sw = script.split()
    norm = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
    a = [norm(w[0]) for w in words]
    b = [norm(w) for w in sw]
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            out += [(sw[j1 + k], words[i1 + k][1], words[i1 + k][2]) for k in range(i2 - i1)]
        elif tag == "replace" and i2 > i1 and j2 > j1:
            t0, t1 = words[i1][1], words[i2 - 1][2]
            n = j2 - j1
            out += [(sw[j1 + k], t0 + (t1 - t0) * k / n, t0 + (t1 - t0) * (k + 1) / n) for k in range(n)]
        elif tag == "insert" and out:
            t = out[-1][2]
            out += [(sw[j], t, t + 0.01) for j in range(j1, j2)]
        # "delete" (extra whisper words) is dropped
    return out or words


# ====================================================================== 3) storyboard
ACTIONS = {"idle", "walk", "run", "panic", "point", "gesture", "carry", "cheer", "shock", "laugh", "flung", "talk"}
EXPRS = set(E.EXPR)
CAMS = {"push_in", "pull_out", "pan_left", "pan_right", "tilt_up", "tilt_down", "orbit", "shake", "drift"}
SHOTS = {"wide": 1.0, "medium": 1.5, "closeup": 2.2}
EFFECTS = {"explosion", "smoke", "sparks", "splinters", "fire", "splash", "dust", "confetti"}
PROPS = {"none", "cannonball", "torch", "sword", "flag", "scroll"}


def scene_cuts(words, dur, target=2.0):
    cuts = [0.0]
    for _, s, _e in words:
        if s - cuts[-1] >= target:
            cuts.append(s)
    if len(cuts) > 1 and dur - cuts[-1] < 1.0:
        cuts.pop()
    cuts.append(dur)
    return list(zip(cuts[:-1], cuts[1:]))


SB_SCENE_SCHEMA = (
    '"scenes":[{"location":"deck","shot":"wide|medium|closeup","focus":[0.5,0.7],'
    '"camera":"push_in|pull_out|pan_left|pan_right|tilt_up|tilt_down|orbit|shake|drift",'
    '"characters":[{"id":"cap","x":0.4,"y":0.8,"scale":1.0,"action":"idle|walk|run|panic|point|gesture|carry|cheer|shock|laugh|flung|talk",'
    '"expression":"neutral|happy|grin|laugh|angry|scared|shock|smug|sad|worried","prop":"none|cannonball|torch|sword|flag|scroll",'
    '"facing":1,"move_to":[0.6,0.8]}],'
    '"effects":[{"type":"explosion|smoke|sparks|splinters|fire|splash|dust|confetti","x":0.6,"y":0.6,"at":0.3}]}]')
SB_RULES = ("Characters stand on the ground: y between 0.65 and 0.9; x between 0.15 and 0.85. Mix wide, medium and "
            "closeup shots; vary camera moves; every scene has at least one character (at most 2 scenes in the whole "
            "film may be only an object/effect); use effects in about a third of the scenes; facing is 1 (right) or -1 "
            "(left); move_to is optional.")
SB_INTRO = ("You are the director of a viral animated history Short in the style of 3D stick-figure story channels: "
            "characters have big round white heads, tiny expressive faces, thin black limbs and simple coloured bodies "
            "with hats; the camera is always moving; scenes cut every ~2 seconds; every narrated event is ACTED OUT "
            "literally by the characters with effects (explosions, smoke, fire, splinters, splashes).\n\n")
CHUNK = 12                  # scenes per model call (keeps every answer short enough for any provider)


def get_storyboard(script, texts, feedback=""):
    fb = f"\n\nFix these problems from the previous attempt: {feedback}" if feedback else ""
    first_n = min(CHUNK, len(texts))
    first = ask(
        SB_INTRO + "SCRIPT:\n" + script + "\n\nNARRATION FOR THE FIRST " + str(first_n) + " SCENES (in order):\n" +
        json.dumps(texts[:first_n]) + "\n\nReturn ONLY JSON:\n"
        '{"characters":[{"id":"cap","hat":"bandana|tricorn|cap|helmet|top_hat|crown|none","hat_color":"#hex",'
        '"body_color":"#hex","stripe_color":"#hex or null","skin":"#ffffff"}],'
        '"locations":[{"id":"deck","kind":"sea|sunset|night|town","description":"empty place, no people"}],'
        + SB_SCENE_SCHEMA + "}\n\n"
        f"Rules: exactly {first_n} scenes (one per narration chunk). 2 to 4 recurring characters with distinct colours, "
        "historically fitting hats. 4 to 6 locations only (reused across scenes, shown from different shots/focus "
        "points) that cover the whole story. The first scene must be the most dramatic. " + SB_RULES + fb,
        as_json=True)
    chars, locs = first.get("characters", []), first.get("locations", [])
    scenes = list(first.get("scenes", []))
    for start in range(first_n, len(texts), CHUNK):
        part_texts = texts[start:start + CHUNK]
        try:
            part = ask(
                SB_INTRO + "SCRIPT:\n" + script + "\n\nCHARACTERS (reuse these ids): " + json.dumps(chars) +
                "\nLOCATIONS (reuse these ids): " + json.dumps(locs) +
                f"\n\nNARRATION FOR SCENES {start + 1} TO {start + len(part_texts)} (in order):\n" + json.dumps(part_texts) +
                "\n\nReturn ONLY JSON: {" + SB_SCENE_SCHEMA + "}\n\n"
                f"Rules: exactly {len(part_texts)} scenes (one per narration chunk). Use only the character and location "
                "ids above. " + SB_RULES + fb, as_json=True)
            scenes += list(part.get("scenes", []))
        except Exception as e:
            log(f"storyboard chunk {start} failed: {str(e)[:150]}")
            scenes += [{}] * len(part_texts)          # sanitize() fills gaps with safe defaults
    return {"characters": chars, "locations": locs, "scenes": scenes}


def sanitize(sb, scenes):
    """Make the model's storyboard safe for the engine and fill any gaps."""
    chars = {}
    for c in sb.get("characters", [])[:5]:
        cid = str(c.get("id", f"c{len(chars)}"))
        hat = c.get("hat", "none")
        chars[cid] = dict(hat=hat if hat in E.HATS else "none", hat_color=c.get("hat_color") or "#cc2222",
                          body_color=c.get("body_color") or "#ffffff", stripe_color=c.get("stripe_color") or None,
                          skin=c.get("skin") or "#ffffff")
    if not chars:
        chars["a"] = dict(hat="bandana", hat_color="#d32f2f", body_color="#ffffff", stripe_color="#d32f2f", skin="#ffffff")
    locs = {}
    for l in sb.get("locations", [])[:6]:
        locs[str(l.get("id", f"l{len(locs)}"))] = dict(kind=l.get("kind", "sea"), description=l.get("description", ""))
    if not locs:
        locs["main"] = dict(kind="sea", description="open place")
    raw = sb.get("scenes", [])
    out = []
    first_char = list(chars)[0]
    first_loc = list(locs)[0]
    for i, (a, b) in enumerate(scenes):
        r = raw[i] if i < len(raw) else (raw[-1] if raw else {})
        loc = r.get("location") if r.get("location") in locs else first_loc
        shot = r.get("shot") if r.get("shot") in SHOTS else ["wide", "medium", "closeup"][i % 3]
        fx = r.get("focus") or [0.5, 0.7]
        try:
            focus = [E.clamp(float(fx[0]), 0.15, 0.85), E.clamp(float(fx[1]), 0.4, 0.85)]
        except Exception:
            focus = [0.5, 0.7]
        cam = r.get("camera") if r.get("camera") in CAMS else ["push_in", "pan_left", "orbit", "pull_out", "pan_right"][i % 5]
        cl = []
        for k, c in enumerate((r.get("characters") or [])[:4]):
            cid = c.get("id") if c.get("id") in chars else first_char
            try:
                mt = c.get("move_to")
                mt = [E.clamp(float(mt[0]), 0.1, 0.9), E.clamp(float(mt[1]), 0.62, 0.92)] if mt else None
                cl.append(dict(id=cid, look=chars[cid], x=E.clamp(float(c.get("x", 0.5)), 0.12, 0.88),
                               y=E.clamp(float(c.get("y", 0.8)), 0.62, 0.92), scale=E.clamp(float(c.get("scale", 1.0)), 0.6, 1.8),
                               action=c.get("action") if c.get("action") in ACTIONS else "idle",
                               expression=c.get("expression") if c.get("expression") in EXPRS else "neutral",
                               prop=c.get("prop") if c.get("prop") in PROPS else "none",
                               facing=-1 if c.get("facing") == -1 else 1,
                               phase=random.Random(hash(cid) % 1000 + k).uniform(0, 6.3), move_to=mt))
            except Exception:
                continue
        ef = []
        for k, e in enumerate((r.get("effects") or [])[:3]):
            try:
                if e.get("type") in EFFECTS:
                    ef.append(dict(type=e["type"], x=E.clamp(float(e.get("x", 0.5)), 0.05, 0.95), y=E.clamp(float(e.get("y", 0.6)), 0.3, 0.9),
                                   at=E.clamp(float(e.get("at", 0.2)), 0.0, max(0.0, b - a - 0.3)), seed=i * 10 + k))
            except Exception:
                continue
        out.append(dict(location=loc, shot=shot, focus=focus, zoom=SHOTS[shot], camera=cam, dur=b - a, chars=cl,
                        effects=ef, roll_dir=1 if i % 2 == 0 else -1))
    return chars, locs, out


def storyboard_problems(scenes):
    """Fast rules that mirror the reference style; returns a list of problems (empty = ok)."""
    p = []
    n = len(scenes)
    with_chars = sum(1 for s in scenes if s["chars"])
    if with_chars < 0.85 * n:
        p.append("too many scenes without characters; every scene needs characters acting")
    if sum(1 for s in scenes if s["effects"]) < max(3, n // 6):
        p.append("too few effects; add explosions/smoke/fire/splinters/splashes to action scenes")
    if len({s["camera"] for s in scenes}) < 4:
        p.append("camera moves are too repetitive; use at least 4 different camera moves")
    if len({c["action"] for s in scenes for c in s["chars"]}) < 4:
        p.append("character actions are too repetitive; use at least 4 different actions")
    if len({s["location"] for s in scenes}) < 2:
        p.append("use at least 2 different locations")
    if len({s["shot"] for s in scenes}) < 3:
        p.append("mix wide, medium and closeup shots")
    return p


# ====================================================================== 4) backgrounds
BG_STYLE = ("Bold, clean, stylised 3D-cartoon game environment like a polished indie mobile game: strong perspective, "
            "vibrant saturated colours (cobalt blue, teal, warm orange, salmon pink, mustard), soft gradients, glowing "
            "light, atmospheric haze and depth. Sky and far scenery in the top 45%; a large OPEN flat ground/deck/floor "
            "area in the lower 40% where characters will stand (draw wood planks, stones or sand with perspective lines); "
            "a few props only near the far left/right edges. NO people, NO characters, NO text.")


def png_to_surface(path):
    return E.surface_from_image(Image.open(path))


def make_backgrounds(locs, tmp, feedback=""):
    import cairosvg
    surfaces = {}
    for i, (lid, loc) in enumerate(locs.items()):
        png = tmp / f"bg_{lid}.png"
        ok = False
        if not TEST_MODE:
            prompt = (f"{BG_STYLE}\n\nLocation: {loc['description']}\nReturn ONLY one complete SVG with "
                      f'viewBox="0 0 {E.BGW} {E.BGH}" width="{E.BGW}" height="{E.BGH}", filling the whole canvas, '
                      "no markdown, no explanations." + (f"\nPrevious problems to avoid: {feedback}" if feedback else ""))
            for attempt in range(2):
                try:
                    raw = ask(prompt)
                    svg = re.search(r"<svg.*</svg>", raw, re.S).group(0)
                    cairosvg.svg2png(bytestring=svg.encode(), write_to=str(png), output_width=E.BGW, output_height=E.BGH)
                except Exception as e:
                    print(f"bg {lid} attempt {attempt} failed: {e}")
                    continue
                try:
                    v = ask("Review this background for an animated Short. It must be colourful with real depth (not flat or "
                            "empty), contain NO people or characters, and have an open ground area in the lower 40%. "
                            'Return JSON {"ok":true|false,"issue":"what to fix"}.', as_json=True, images=[png_part(png)])
                except Exception:
                    ok = True
                    break
                if v.get("ok"):
                    ok = True
                    break
                prompt += f"\nRejected: {v.get('issue')}. Redraw better."
        if ok:
            surfaces[lid] = png_to_surface(png)
        else:
            print(f"bg {lid}: using procedural fallback")
            surf = E.fallback_background(loc.get("kind", "sea"), seed=i + 1)
            surfaces[lid] = surf
    return surfaces


# ====================================================================== 5) captions + sound
def ts(t):
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def make_ass(words, path):
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "",
        "[V4+ Styles]",
        "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,"
        "StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
        f"Style: Cap,{FONT_NAME},74,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,6,2,5,40,40,40,1",
        "", "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text",
    ]
    for i, (w, s, e) in enumerate(words):
        end = words[i + 1][1] if i + 1 < len(words) else e
        end = min(max(end, e), s + 0.7)
        lines.append(f"Dialogue: 0,{ts(s)},{ts(end)},Cap,,0,0,0,,{{\\an5\\pos({W // 2},{int(H * 0.72)})}}{w}")
    path.write_text("\n".join(lines))


def make_bed(dur, scenes, tmp):
    sr = 44100
    t = np.arange(int(dur * sr)) / sr
    chords = [(110.0, 130.8, 164.8), (98.0, 116.5, 146.8), (103.8, 123.5, 155.6), (92.5, 110.0, 138.6)]
    bed = np.zeros_like(t)
    seg = 6.0
    for k, ch in enumerate(chords * int(dur // (seg * 4) + 2)):
        s0, s1 = k * seg, (k + 1) * seg
        if s0 >= dur:
            break
        m = (t >= s0) & (t < s1)
        env = np.minimum(1, (t[m] - s0) / 1.5) * np.minimum(1, (s1 - t[m]) / 1.5)
        tone = sum(np.sin(2 * np.pi * f * t[m]) + 0.4 * np.sin(2 * np.pi * 2 * f * t[m]) for f in ch)
        bed[m] += tone * env * (0.7 + 0.3 * np.sin(2 * np.pi * 5.5 * t[m]))
    bed = bed / (np.abs(bed).max() + 1e-9) * 0.09
    rng = np.random.default_rng(7)
    pos = 0.0
    for sc in scenes:
        if pos > 0:                                            # whoosh on each cut
            L = int(0.3 * sr)
            i0 = int(pos * sr) - L // 3
            if 0 <= i0 and i0 + L <= len(bed):
                n = np.convolve(rng.standard_normal(L), np.ones(40) / 40, mode="same")
                bed[i0:i0 + L] += n * np.sin(np.linspace(0, np.pi, L)) ** 2 * 0.3
        for ef in sc["effects"]:                               # boom / crackle on effects
            i0 = int((pos + ef["at"]) * sr)
            if ef["type"] == "explosion":
                L = int(0.9 * sr)
                if i0 + L <= len(bed):
                    tt = np.arange(L) / sr
                    boom = np.sin(2 * np.pi * (70 - 40 * tt) * tt) * np.exp(-tt * 4) + 0.5 * rng.standard_normal(L) * np.exp(-tt * 7)
                    bed[i0:i0 + L] += boom * 0.55
            elif ef["type"] in ("splinters", "sparks", "splash"):
                L = int(0.4 * sr)
                if i0 + L <= len(bed):
                    bed[i0:i0 + L] += rng.standard_normal(L) * np.exp(-np.arange(L) / sr * 9) * 0.18
        pos += sc["dur"]
    sf.write(tmp / "bed.wav", bed, sr)


# ====================================================================== 6) quality gate
def contact_sheets(video, tmp, n=8):
    out = []
    for k in range(2):
        p = tmp / f"qa_{k}.png"
        ts_ = [0.4 + (k * 4 + j) * (DUR_FOR_QA[0] - 0.8) / n for j in range(4)]
        tiles = []
        for j, t in enumerate(ts_):
            f = tmp / f"qa_{k}_{j}.png"
            run(["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1", "-vf", "scale=360:-1", str(f)])
            tiles.append(Image.open(f))
        sheet = Image.new("RGB", (360 * 4, tiles[0].height))
        for j, im in enumerate(tiles):
            sheet.paste(im, (360 * j, 0))
        sheet.save(p)
        out.append(p)
    return out


DUR_FOR_QA = [10.0]


def vision_qa(video, tmp, dur):
    if TEST_MODE:
        return 8, [], True
    DUR_FOR_QA[0] = dur
    sheets = contact_sheets(video, tmp)
    try:
        r = ask(
            "These are 8 frames (in order) from a vertical animated history Short. The target style is a polished 3D-like "
            "stick-figure story animation: characters with big round heads and thin limbs acting out the story, colourful "
            "detailed backgrounds with depth, dynamic camera angles, visible effects (smoke, fire, explosions) and a "
            "single white caption word. Score 1-10 how well these frames match that style and quality. Penalise: "
            "empty/flat backgrounds, missing or tiny characters, characters cut off or overlapping messily, blank or "
            "broken frames, unreadable captions, childish or ugly drawing. "
            'Return JSON {"score":1-10,"problems":["specific fixes"]}.',
            as_json=True, images=[png_part(p) for p in sheets])
        return float(r.get("score", 0)), r.get("problems", []), True
    except Exception as e:
        print("vision QA failed:", e)
        return 0, ["vision QA could not run"], False


# ====================================================================== 7) build one visual attempt
def build_visuals(script, texts, scenes_t, words, voice, dur, tmp, feedback):
    sb = get_storyboard(script, texts, feedback)
    chars, locs, scenes = sanitize(sb, scenes_t)
    probs = storyboard_problems(scenes)
    if probs and not feedback:                                  # one fast re-plan before the expensive steps
        print("storyboard problems:", probs)
        sb = get_storyboard(script, texts, "; ".join(probs))
        chars, locs, scenes = sanitize(sb, scenes_t)
        probs = storyboard_problems(scenes)
    print("storyboard problems after re-plan:", probs)
    surfaces = make_backgrounds(locs, tmp, feedback)
    for sc in scenes:
        sc["bg"] = surfaces[sc["location"]]
    silent = tmp / "silent.mp4"
    E.render_video(scenes, silent, crf=20)
    make_bed(dur, scenes, tmp)
    make_ass(words, tmp / "captions.ass")
    final = tmp / "final.mp4"
    vf = f"subtitles={tmp / 'captions.ass'}:fontsdir={ROOT / 'fonts'}"
    for crf in (24, 28, 32, 36):
        run(["ffmpeg", "-y", "-i", str(silent), "-i", str(voice), "-i", str(tmp / "bed.wav"),
             "-filter_complex", "[1:a]volume=1.0[v];[2:a]volume=1.0[m];[v][m]amix=inputs=2:duration=first:normalize=0[a]",
             "-vf", vf, "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
             "-maxrate", "6M", "-bufsize", "12M", "-pix_fmt", "yuv420p", "-r", str(FPS),
             "-c:a", "aac", "-b:a", "160k", "-t", f"{dur:.2f}", str(final)])
        if final.stat().st_size < 90 * 1024 * 1024:
            break
    return final, scenes, probs


# ====================================================================== main
def STUB(prompt, as_json):
    if "idea" in prompt.lower() and as_json and "chosen" in prompt:
        return {"chosen": {"title": "Test Story", "line": "a test"}}
    if "fact-checker" in prompt:
        return {"verdict": "VERIFIED", "issues": [], "corrected_script": "", "sources": ["https://example.org"]}
    if "director" in prompt:
        n = int(re.search(r"exactly (\d+) scenes", prompt).group(1))
        cams = ["push_in", "orbit", "pan_left", "pull_out", "pan_right", "shake"]
        acts = ["walk", "panic", "gesture", "shock", "carry", "run", "cheer", "point"]
        sc = []
        for i in range(n):
            sc.append({"location": ["deck", "dusk"][i % 2], "shot": ["wide", "medium", "closeup"][i % 3], "focus": [0.5, 0.72],
                       "camera": cams[i % 6], "characters": [
                           {"id": "red", "x": 0.35, "y": 0.8, "scale": 1.0, "action": acts[i % 8], "expression": ["scared", "happy", "angry", "smug"][i % 4], "prop": "none", "facing": 1, "move_to": [0.5, 0.8]},
                           {"id": "cap", "x": 0.65, "y": 0.82, "scale": 1.2, "action": acts[(i + 3) % 8], "expression": "shock", "prop": "cannonball" if i % 4 == 0 else "none", "facing": -1}],
                       "effects": [{"type": ["explosion", "smoke", "splinters", "fire"][i % 4], "x": 0.6, "y": 0.6, "at": 0.3}] if i % 2 == 0 else []})
        return {"characters": [{"id": "red", "hat": "bandana", "hat_color": "#d32f2f", "body_color": "#ffffff", "stripe_color": "#d32f2f", "skin": "#ffffff"},
                               {"id": "cap", "hat": "tricorn", "hat_color": "#3b2a22", "body_color": "#a01818", "stripe_color": None, "skin": "#f4e4e0"}],
                "locations": [{"id": "deck", "kind": "sea", "description": "x"}, {"id": "dusk", "kind": "sunset", "description": "y"}], "scenes": sc}
    return "Test narration. " * 30 if not as_json else {}


def main():
    try:
        _main()
    except Exception as e:
        log(f"CRASH: {repr(e)[:250]}")
        (ROOT / "status.txt").write_text("REJECTED")
        write_run_log("crashed")
        raise


def _main():
    used_file = ROOT / "used_topics.json"
    used = json.loads(used_file.read_text()) if used_file.exists() else []
    topic, title, script, fc = pick_and_write(used)
    status_file = ROOT / "status.txt"
    if not script:
        print("No verifiable story found today. Nothing produced.")
        status_file.write_text("REJECTED")
        write_run_log("no-verifiable-story")
        return
    out_dir = ROOT / "videos" / f"{TODAY}_{slugify(title)}"
    tmp = ROOT / "_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "script.txt").write_text(script)
    print("TOPIC:", topic)

    voice, words, dur = make_voice(script, tmp)
    words = align_to_script(script, words) if not TEST_MODE else words
    scenes_t = scene_cuts(words, dur)
    texts = [" ".join(w for w, s, _e in words if a <= s < b) for a, b in scenes_t]

    best = None
    qa_ran = False
    feedback = ""
    for attempt in range(1, MAX_VISUAL_ATTEMPTS + 1):
        print(f"=== visual attempt {attempt} ===")
        try:
            final, scenes, probs = build_visuals(script, texts, scenes_t, words, voice, dur, tmp, feedback)
        except Exception as e:
            print("attempt crashed:", repr(e)[:300])
            feedback = f"previous attempt crashed: {str(e)[:150]}"
            continue
        score, problems, ran = vision_qa(final, tmp, dur)
        qa_ran = ran
        if not ran:                                   # API unavailable: rely on the storyboard rules instead
            score = 7 if not probs else 0
            problems = problems + probs
        print("QA score:", score, "vision-ran:", ran, problems)
        keep = tmp / f"final_attempt{attempt}.mp4"
        shutil.copy(final, keep)
        if best is None or score > best[0]:
            best = (score, keep, scenes, problems)
        if score >= MIN_QA_SCORE:
            break
        feedback = "; ".join(problems + probs)

    passed = best is not None and best[0] >= MIN_QA_SCORE
    meta = ask(
        f"For a YouTube Short about: {topic}\nScript: {script}\nReturn JSON: "
        '{"title":"viral title under 70 characters","thumb_text":"3-4 word punchy thumbnail text",'
        '"description":"2-3 sentence description based only on facts in the script","hashtags":["#HistoryShorts",'
        '"#TrueHistory","#AnimatedHistory","plus 2-3 topic hashtags"]}', as_json=True) if best else {"title": title, "thumb_text": title, "description": "", "hashtags": []}

    if best:
        final_path = out_dir / "video.mp4"
        shutil.copy(best[1], final_path)
        # thumbnail from a frame near the start of the video
        frame = tmp / "thumb_frame.png"
        run(["ffmpeg", "-y", "-ss", "1.0", "-i", str(final_path), "-frames:v", "1", str(frame)])
        img = Image.open(frame).convert("RGB").crop((0, 520, W, 520 + 608)).resize((1280, 720))
        d = ImageDraw.Draw(img)
        f = ImageFont.truetype(FONT_PATH, 120)
        lines, line = [], ""
        for wd in str(meta.get("thumb_text", title)).split():
            if d.textlength((line + " " + wd).strip(), font=f) > 1150:
                lines.append(line)
                line = wd
            else:
                line = (line + " " + wd).strip()
        lines.append(line)
        y = 720 - 40 - len(lines) * 135
        for ln in lines:
            x = (1280 - d.textlength(ln, font=f)) / 2
            d.text((x, y), ln, font=f, fill=(255, 255, 255), stroke_width=9, stroke_fill=(0, 0, 0))
            y += 135
        img.save(out_dir / "thumbnail.jpg", quality=92)

    meta.update({"topic": topic, "date": TODAY, "video": "video.mp4", "thumbnail": "thumbnail.jpg", "duration_sec": round(dur, 1),
                 "factcheck": {"verdict": fc.get("verdict"), "method": fc.get("method"), "sources": fc.get("sources", []), "issues": fc.get("issues", [])},
                 "qa_score": best[0] if best else 0, "qa_method": ("vision+rules" if qa_ran else "rules-only"), "qa_problems": best[3] if best else [], "publish_ok": bool(passed)})
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))

    if not passed:                                              # never published: moved to rejected/
        rej = ROOT / "rejected" / out_dir.name
        rej.parent.mkdir(exist_ok=True)
        shutil.rmtree(rej, ignore_errors=True)
        shutil.move(str(out_dir), str(rej))
        status_file.write_text("REJECTED")
        print("REJECTED by the quality gate:", best[3] if best else "no video")
    else:
        status_file.write_text("OK")
        print("DONE:", out_dir)
    write_run_log("ok" if passed else "rejected-by-quality-gate", topic)
    used.append(title)
    used_file.write_text(json.dumps(used, ensure_ascii=False, indent=2))
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
