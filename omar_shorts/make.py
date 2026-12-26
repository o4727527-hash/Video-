"""Omar's YouTube shorts: plan (story + voice + sound), render (one frame chunk), finish (join + QA + metadata)."""
import base64, datetime, glob, io, json, os, re, subprocess, sys, time, urllib.request, zipfile
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BUILD = ROOT / "_omar"
FPS, SR = 30, 48000
SKILL_ID = "1rDePY--RS8wKfg7uHtXH4aNpKm6FRxg4"
PLACES = ["town", "harbor", "field", "park", "mountain", "room", "bridge", "ship", "desert", "snow", "island"]
if os.getenv("OMAR_NEWPLACES") == "1":  # new set types, switched on from the workflow input while they are being checked
    PLACES += ["coast", "bay", "factory", "launchpad", "castle", "battlefield"]
CAMERAS = ["wide", "medium", "medium_close", "close", "extreme_close", "low", "high", "orbit", "push", "pull", "whip", "pov", "side", "over_shoulder", "three_quarter", "crane_down", "tilt_up"]
ACTIONS = ["stand", "walk", "march", "jump", "fall", "run", "flee", "wave", "sit", "hammer", "cheer", "panic", "point", "shrug", "clasp"]
FXS = ["none", "burst", "stars", "puff", "splash", "ring", "boom", "smoke"]
EXPRS = ["neutral", "stern", "grin", "laugh", "whistle", "nervous", "shock", "relief", "dazed", "pained", "smile"]
SLOTS = ["far_left", "left", "center", "right", "far_right", "back_left", "back_right", "back"]
HATS = ["none", "tricorn", "bandana", "cap", "tophat", "hardhat", "peaked", "helmet", "bowler", "cowboy", "sailor", "chef", "crown", "beret", "beanie", "shako", "hair", "bonnet"]
PROPS = ["barrel", "crate", "chest", "cannon", "cannonballs", "bomb", "tree", "palm", "house", "hut", "tower", "rock", "sea_stack", "mast", "ship", "flag", "lighthouse", "fence", "bench", "table",
         "lamp", "sign", "tent", "hay", "campfire", "cart", "tank", "smokestack", "skyscraper", "balloon", "rocket", "airplane", "whale", "ladder", "airship", "dock", "computer", "shelf", "whiteboard"]
ZONES = ["left", "right", "left_back", "right_back", "back", "mid_left", "mid_right", "far", "far_left", "far_right", "scatter"]
SFX_KINDS = ["whoosh", "boom", "explosion", "cannon", "splash", "thud", "crash", "clang", "creak", "pop", "zap", "fire", "bell", "ding", "wind", "bubble", "rumble"]
BUILDS = ["adult", "stout", "kid"]
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def run(*a, env=None):
    subprocess.run([str(x) for x in a], check=True, env=env)


def get_skill():
    """The cartoon-3d-short skill templates (toon, paint, build, ink, lens blur, grade...) are vendored in omar_shorts/tpl."""
    return HERE / "tpl"


# ---------------- story ----------------
def gemini_models(client):
    """Preferred models first, then every other text 'flash' model this key can use (names change over time)."""
    order = ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3-flash", "gemini-2.5-flash-lite"]
    try:
        found = sorted({m.name.split("/")[-1] for m in client.models.list()
                        if "generateContent" in (getattr(m, "supported_actions", None) or ["generateContent"])
                        and "flash" in m.name and not any(x in m.name for x in ("image", "tts", "live", "audio", "embed", "robotics", "computer"))}, reverse=True)
    except Exception:
        found = []
    return list(dict.fromkeys(order + found))[:8]


def ask(prompt):
    import time
    errors = []
    key = os.getenv("GEMINI_API_KEY")
    if key:
        from google import genai
        client = genai.Client(api_key=key)  # keep a reference: a temporary client gets closed before the request is sent
        models = gemini_models(client)
        for wait in (0, 60):  # second round only after a pause, for per-minute limits
            time.sleep(wait)
            for model in models:
                for attempt in range(2):
                    try:
                        r = client.models.generate_content(model=model, contents=prompt, config={"response_mime_type": "application/json"})
                        return json.loads(re.sub(r"^```(?:json)?|```$", "", r.text.strip()).strip()), model
                    except Exception as e:
                        msg = str(e)
                        errors.append(f"{model}: {msg[:120]}")
                        if "503" in msg or "UNAVAILABLE" in msg:
                            time.sleep(10); continue
                        if isinstance(e, ValueError):  # bad JSON: ask again
                            continue
                        break  # quota or unknown model: go straight to the next one
    if os.getenv("GITHUB_TOKEN"):
        try:
            body = {"model": "openai/gpt-4o", "messages": [{"role": "user", "content": prompt}], "response_format": {"type": "json_object"}}
            req = urllib.request.Request("https://models.github.ai/inference/chat/completions", json.dumps(body).encode(),
                                         {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Content-Type": "application/json"})
            r = json.load(urllib.request.urlopen(req, timeout=180))
            return json.loads(r["choices"][0]["message"]["content"]), "github-models"
        except Exception as e:
            errors.append(f"github-models: {str(e)[:150]}")
    sys.exit("No text model answered:\n" + "\n".join(errors))


SERIES_TOPICS = {  # three idea types that work (Visual + Shocking Number + Crazy Ending); every topic is well documented, so the writer's facts are solid
    "Deadly Disasters": ["Great Molasses Flood, Boston 1919", "London Beer Flood, 1814", "The exploding whale, Oregon 1970", "Sinking of the warship Vasa, Stockholm 1628",
                         "Mars Climate Orbiter unit mix-up, 1999", "Lake Peigneur drilling disaster, 1980", "Lituya Bay giant wave, Alaska 1958", "Carrington solar storm, 1859",
                         "Year Without a Summer, 1816", "Krakatoa eruption heard thousands of kilometres away, 1883", "de Havilland Comet window cracks, 1954",
                         "Challenger O-rings and cold weather, 1986", "Liberty ships cracking in cold water, 1940s", "Ariane 5 first flight software overflow, 1996",
                         "Great Smog of London, 1952", "Great Stink of London, 1858", "Halifax Explosion, 1917", "Tunguska explosion, 1908", "Cuyahoga River fire, 1969",
                         "Citicorp Center hidden flaw, New York 1978", "Hindenburg fire, 1937", "Tacoma Narrows bridge twisting apart, 1940"],
    "Impossible Survivors": ["Tsutomu Yamaguchi survived both atomic bombs, 1945", "Vesna Vulovic survived a fall from 10 kilometres, 1972", "Gimli Glider fuel mix-up, 1983",
                             "Juliane Koepcke survived a plane breaking apart over the Amazon, 1971", "Violet Jessop survived the Olympic, the Titanic and the Britannic",
                             "Shackleton's Endurance expedition, 1914", "Montgolfier balloon with a sheep, a duck and a rooster, 1783"],
    "Weird Experiments": ["Magdeburg hemispheres experiment, 1654", "Cavendish weighed the Earth, 1798", "Eratosthenes measured the Earth with a stick, 240 BC", "Foucault pendulum proved the Earth rotates, 1851",
                          "The pitch drop experiment, since 1927", "Galvani's twitching frog legs, 1780", "Torricelli invented the barometer, 1643"],
    "Stupid Wars and Scams": ["Great Emu War, Australia 1932", "Rabbits released in Australia, 1859", "Cane toads brought to Australia, 1935",
                              "Victor Lustig sold the Eiffel Tower twice, 1925", "Pastry War between France and Mexico, 1838", "War of Jenkins' Ear, 1739", "Great Moon Hoax, 1835",
                              "Cardiff Giant hoax, 1869"],
}
TOPICS = [t for ts in SERIES_TOPICS.values() for t in ts]
CAT_CYCLE = ["Deadly Disasters", "Weird Experiments", "Deadly Disasters", "Impossible Survivors", "Weird Experiments", "Stupid Wars and Scams"]  # the viewers stay for strange disasters and experiments: they get two slots out of three
SERIES_OF = {t: s for s, ts in SERIES_TOPICS.items() for t in ts}
HOOKS = [  # five hook formulas, used in turn: short, a death / disaster / shocking number, and a question in the viewer's head
    ("death", "21 people died because of syrup."), ("impossible", "This man survived BOTH atomic bombs."), ("city", "An entire city was flooded with beer."),
    ("time", "For 50 years, Boston smelled like molasses."), ("question", "How did a whale explode and destroy a town?"),
]
LOOP = "But the worst part was yet to come."


def used_metas():
    files = sorted(glob.glob(str(ROOT / "omar_shorts" / "published" / "*" / "meta.json")))[-60:]
    return [json.load(open(f)) for f in files]


def as_dict(x):
    """The model sometimes wraps its JSON object in a list; take the first object, or None."""
    if isinstance(x, dict):
        return x
    if isinstance(x, list):
        return next((i for i in x if isinstance(i, dict)), None)
    return None


def prompt(topic, used, feedback, hook):
    return f"""Write an original English narration for a 55-second vertical cartoon Short about this real event: {topic}.
Use only facts you are sure of. Leave out any number, name or quote you are not certain about. Never invent people or dialogue.
Viewers decide in the first two seconds, so the video starts directly with the strangest fact: no intro, no warm-up. Follow this exact structure, sentence by sentence:
1. HOOK (sentence 1, spoken in the first 3 seconds, UNDER 12 WORDS): the strangest fact, a death, a disaster or a shocking number, or a compelling question that makes the viewer ask "how did that happen?". Formula to use now ({hook[0]}): "{hook[1]}" (that is only the pattern; write the hook for THIS event). Never start with "Did you know" or "Imagine".
2. SETUP (sentences 2-4, up to second 12): answer where, when and who, fast.
3. CATASTROPHE (up to second 38): the shock. Numbers, deaths, destruction, the thing nobody expects. A NEW fact every ~4 seconds, never stay on the same point. Around the middle of this part write exactly this sentence on its own: "{LOOP}"
4. ENDING (up to second 50): the snap, a deadpan "Luckily... Unluckily..." pair, one everyday analogy, and a crazy last fact the viewer will want to share. A closing question for the comments will be added by us: do NOT write any "follow", "subscribe", "like" or "comment" sentence and do not end with a question.
Include at least two precise numbers (deaths, gallons, metres, years of effect...). Plain words a narrator can say, no on-screen text, no channel names, no stage directions.
Total: 14 to 18 short spoken sentences (5 to 12 words each), 135 to 155 words IN TOTAL (spoken fast; the closing question is added by us, so do not count it).
Do not reuse these titles: {used}. Never write about the 1831 Broughton bridge, marching soldiers or resonance (that is the style demo).
{feedback}
Return JSON: {{"title": "<=80 chars", "description": "2 sentences", "hashtags": ["#history", ...max 5], "sources": ["book / encyclopedia / official source", ...], "sentences": ["...", "..."]}}"""


NUM_WORDS = r"(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion)"
SHOCK_WORDS = (r"died|dead|killed|death|deaths|destroyed|exploded|exploding|explosion|flooded|flood|burned|burnt|fire|crashed|crash|drowned|sank|sinking|survived|vanished|collapsed|crushed|wiped|lost|"
               r"never|only|first|worst|deadliest|strangest|impossible|ever|without|against|war|bomb|tsunami|wave|disaster|mistake|fell|fall|trapped|poison|toxic")


def hook_problems(hook):
    bad = []
    if len(hook.split()) > 12:
        bad.append(f"the hook has {len(hook.split())} words; it must be 12 words or fewer")
    if not re.search(rf"\d|\b{NUM_WORDS}\b|\b({SHOCK_WORDS})\b", hook, re.I) and "?" not in hook:
        bad.append("the hook needs a death, a disaster, a shocking number or a shocking question")
    if re.match(r"\s*(did you know|imagine)", hook, re.I):
        bad.append('never start with "Did you know" or "Imagine"')
    return bad


def structure_problems(sents):
    """The strategy rules, checked in code: short shocking hook, open loop, numbers, no begging for subscribers."""
    bad = hook_problems(sents[0])
    if not any(LOOP.lower().rstrip(".") in x.lower() for x in sents):
        bad.append(f'the open-loop sentence "{LOOP}" is missing')
    text = " ".join(sents)
    if len(re.findall(r"\d[\d,.]*", text)) + len(re.findall(rf"\b{NUM_WORDS}\b", text, re.I)) < 2:
        bad.append("use at least two precise numbers (digits or number words)")
    if re.search(r"\b(subscribe|follow|like and|comment)\b", text, re.I):
        bad.append("remove any follow / subscribe / like / comment sentence (the call to action is added separately)")
    return bad


def repair_hook(topic, sents):
    """A weak hook is rewritten on its own (one small call) instead of throwing the whole draft away."""
    for _ in range(2):
        bad = hook_problems(sents[0])
        if not bad:
            return sents
        try:
            r, _m = ask(f'Rewrite ONLY the first sentence (the hook) of a short video about "{topic}". Problems: {"; ".join(bad)}. '
                        f'Rules: 12 words or fewer, a death, disaster, shocking number or a shocking question, true facts only, never start with "Did you know" or "Imagine". '
                        f'Current hook: "{sents[0]}"  Second sentence for context: "{sents[1] if len(sents) > 1 else ""}"\nReturn JSON {{"hook": "..."}}')
            r = as_dict(r) or {}
            if isinstance(r.get("hook"), str) and r["hook"].strip():
                sents = [r["hook"].strip()] + sents[1:]
        except Exception as e:
            print("hook repair failed:", e)
    return sents


def fact_check(s):
    """Checks the factual claims only, and corrects a wrong sentence instead of throwing the whole story away."""
    for round_ in range(3):
        lines = s["sentences"]
        check, _ = ask("You are a fair fact-checker for a short educational video. Judge only factual claims: events, names, places, years, numbers, cause and effect. "
                       "Jokes, deadpan remarks, analogies, rounded numbers (a difference under 5 %) and simplified wording are fine; do not flag nitpicks. "
                       'Return JSON {"verdict": "VERIFIED" if no claim is false, otherwise "FIX", "issues": [..], '
                       f'"fixed_narration": [exactly {len(lines)} strings, the same narration with only the false claims corrected or removed]}}\n'
                       + json.dumps({"title": s["title"], "narration": lines}))
        check = as_dict(check)
        if not check:
            print("fact-check answer was not an object, asking again")
            continue
        if check.get("verdict") == "VERIFIED":
            return {"verdict": "VERIFIED", "issues": check.get("issues", [])}
        print("fact-check:", check.get("issues"))
        fixed = check.get("fixed_narration") or []
        if len(fixed) != len(lines) or not all(isinstance(x, str) and x.strip() for x in fixed):
            return None
        s["sentences"] = [x.strip() for x in fixed]
        if round_ == 2:  # the checker's own corrected text is accepted on the last round (it only changes the claims it called false)
            return {"verdict": "VERIFIED", "issues": check.get("issues", []), "corrected": True}


CTAS = {  # the last second asks a simple question: comments keep people on the video and push it to more viewers
    "weird": "What's the weirdest fact you've heard today? Tell me in the comments.",
    "know": "Did you know about this story? Comment YES or NO.",
    "survive": "Would you have survived this? Comment YES or NO.",
    "guess": "Would you have guessed this? Comment YES or NO.",
}


def make_cta(series, part, kind):
    return CTAS[kind]


def story(feedback=""):
    metas = used_metas()
    used = [m["title"] for m in metas]
    done = {m.get("topic") for m in metas}
    cats = CAT_CYCLE
    day = datetime.date.today().toordinal() + (int(os.getenv("GITHUB_RUN_NUMBER", "0")) if os.getenv("OMAR_TEST_SECONDS") else 0)  # one video a day: another idea type, hook formula and closing question each day
    for n in range(6):
        series = cats[(day + n) % len(cats)]
        pool = [t for t in SERIES_TOPICS[series] if t not in done] or SERIES_TOPICS[series]
        topic = pool[(day // len(cats) + n) % len(pool)]
        hook = HOOKS[(day + n) % len(HOOKS)]
        note = feedback
        for _ in range(3):
            s, model = ask(prompt(topic, used, note, hook))
            s = as_dict(s)
            if not s:
                note = "Return ONE JSON object (not a list) in the exact format."
                continue
            sents = [x.strip() for x in s.get("sentences", []) if isinstance(x, str) and x.strip()]
            words = sum(len(x.split()) for x in sents)
            if sents and hook_problems(sents[0]):
                sents = repair_hook(topic, sents)
            problems = structure_problems(sents) if sents else ["no sentences"]
            if 11 <= len(sents) <= 20 and 120 <= words <= 172 and not problems:
                s["sentences"] = sents
                break
            note = f"Your last draft was rejected: {words} words in {len(sents)} sentences; " + "; ".join(problems) + ". Fix all of it and keep the exact structure."
            print(topic, "-", note)
        else:
            continue
        check = fact_check(s)
        if check:
            part = 1 + sum(1 for m in metas if m.get("series") == series)
            kind = ("guess" if series == "Weird Experiments" else ["weird", "know", "survive"][(day + n) % 3])
            s["sentences"] = s["sentences"] + [make_cta(series, part, kind)]
            s["description"] = f'{s.get("description", "").strip()}\n\n{series} - Part {part}\n{CTAS[kind]}'
            s.update(llm=model, factcheck=check, topic=topic, series=series, part=part, cta=kind, hook_formula=hook[0])
            return s
        print("rejected topic:", topic)
    sys.exit("No story passed the fact-check today; nothing will be published.")


# ---------------- voice, word timing and sound ----------------
def _tokens_to_words(tokens, offset):
    words, cur = [], None
    for tk in tokens or []:
        txt, ws = getattr(tk, "text", "") or "", getattr(tk, "whitespace", "") or ""
        st, en = getattr(tk, "start_ts", None), getattr(tk, "end_ts", None)
        cur = cur or {"w": "", "t0": None, "t1": None}
        cur["w"] += txt
        if st is not None and cur["t0"] is None:
            cur["t0"] = st + offset
        if en is not None:
            cur["t1"] = en + offset
        if ws:
            words.append(cur); cur = None
    if cur and cur["w"]:
        words.append(cur)
    return words


def _spread_words(text, audio, sr):
    """Fallback timing: the real voiced span of the audio, shared by word length (pauses after commas weigh more)."""
    a = np.abs(np.asarray(audio, dtype=float))
    idx = np.where(a > 0.012)[0]
    lo, hi = (idx[0] / sr, idx[-1] / sr) if len(idx) else (0.0, len(a) / sr)
    ws = text.split()
    wt = [len(w) + 2 + (3 if w[-1:] in ",;:" else 0) + (5 if w[-1:] in ".!?" else 0) for w in ws]
    tot, at, out = float(sum(wt)), lo, []
    for w, k in zip(ws, wt):
        d = (hi - lo) * k / tot
        out.append({"w": w, "t0": at, "t1": at + d}); at += d
    return out


def speak(texts):
    """One steady voice (Kokoro). Returns [(audio_48k, words[{w,t0,t1}] relative to that sentence's audio)].
    Word times come from the voice model itself; if it does not report them the voiced span is shared by word length.
    OMAR_FAKE_VOICE=1 is only for offline tests."""
    import soundfile as sf
    res = []
    if os.getenv("OMAR_FAKE_VOICE"):
        for t in texts:
            a = np.random.default_rng(len(t)).standard_normal(int(SR * len(t.split()) / float(os.getenv("OMAR_FAKE_WPS", "2.9")))) * 0.1
            res.append((a, _spread_words(t, a, SR)))
        return res
    from kokoro import KPipeline
    pipe = KPipeline(lang_code="a")
    for t in texts:
        parts, words, off = [], [], 0.0
        for x in pipe(t, voice="am_adam", speed=1.1):  # 10 % faster than natural: Shorts viewers leave slow narrators
            audio = np.asarray(x[2], dtype=float)
            parts.append(audio)
            try:
                words += _tokens_to_words(getattr(x, "tokens", None), off)
            except Exception as e:
                print("token timing unavailable:", e)
            off += len(audio) / 24000
        a = np.concatenate(parts)
        sf.write(BUILD / "s.wav", a, 24000)
        run("ffmpeg", "-y", "-loglevel", "error", "-i", BUILD / "s.wav", "-ar", SR, "-ac", "1", BUILD / "r.wav")
        v = sf.read(BUILD / "r.wav")[0]
        real = t.split()
        ok = len(words) == len(real) and all(w["t0"] is not None and w["t1"] is not None for w in words) \
            and all(words[i]["t0"] <= words[i + 1]["t0"] for i in range(len(words) - 1)) and words and words[-1]["t1"] <= len(a) / 24000 + 0.3
        words = [{"w": r, "t0": w["t0"], "t1": w["t1"]} for r, w in zip(real, words)] if ok else _spread_words(t, v, SR)
        res.append((v, words))
    return res


def tone(freq, dur, decay=8.0):
    t = np.arange(int(SR * dur)) / SR
    return (np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(4 * np.pi * freq * t)) * np.exp(-decay * t)


def add(track, sound, at, gain):
    i = int(at * SR)
    n = min(len(sound), len(track) - i)
    if n > 0 and i >= 0:
        track[i:i + n] += sound[:n] * gain


def _lp(x, k):
    return np.convolve(x, np.ones(k) / k, "same")


def sfx_sound(kind, rand):
    """Small synthesised effects library (peak about 1.0; the mixer sets the level against the voice)."""
    t = lambda d: np.arange(int(SR * d)) / SR
    noise = lambda d: rand.standard_normal(int(SR * d))
    if kind == "boom":
        x = t(1.4); return (np.sin(2 * np.pi * (28 + 90 * np.exp(-6 * x)) * x) * np.exp(-3 * x) + _lp(noise(1.4), 60) * 2.5 * np.exp(-5 * x)) * 0.9
    if kind == "explosion":
        x = t(2.0); return np.tanh((np.sin(2 * np.pi * (24 + 80 * np.exp(-5 * x)) * x) * np.exp(-2 * x) * 1.3 + _lp(noise(2.0), 30) * 3 * np.exp(-3 * x) + noise(2.0) * 0.5 * np.exp(-8 * x)))
    if kind == "cannon":
        x = t(1.1); return np.tanh(noise(1.1) * np.exp(-30 * x) * 1.5 + np.sin(2 * np.pi * (35 + 140 * np.exp(-14 * x)) * x) * np.exp(-4 * x) * 1.4 + _lp(noise(1.1), 40) * 2 * np.exp(-5 * x))
    if kind == "thud":
        x = t(0.5); return np.sin(2 * np.pi * (45 + 90 * np.exp(-25 * x)) * x) * np.exp(-9 * x)
    if kind == "crash":
        x = t(1.0); y = np.zeros_like(x)
        for at in (0, 0.07, 0.15, 0.24, 0.4):
            i = int(at * SR); n = min(int(0.2 * SR), len(y) - i); y[i:i + n] += _lp(noise(0.2)[:n], 3) * np.exp(-np.arange(n) / SR * 20)
        return y * 1.6
    if kind == "clang":
        x = t(1.2); return (np.sin(2 * np.pi * 520 * x) + 0.7 * np.sin(2 * np.pi * 1380 * x) + 0.5 * np.sin(2 * np.pi * 2330 * x)) * np.exp(-6 * x) * 0.5
    if kind == "splash":
        x = t(1.1); return (noise(1.1) - _lp(noise(1.1), 40)) * np.sin(np.pi * np.clip(x / 1.1, 0, 1)) ** 0.6 * np.exp(-2.5 * x) * 0.7
    if kind == "whoosh":
        x = t(0.55); n = noise(0.55); sw = np.sin(np.pi * x / 0.55) ** 2
        return (_lp(n, 8) * 1.4 + (n - _lp(n, 40)) * 0.3) * sw * 0.9
    if kind == "creak":
        x = t(1.0); f = 180 + 60 * np.sin(2 * np.pi * 7 * x) + 120 * x; return np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.4 * np.sin(np.pi * x) ** 0.5 * 0.7
    if kind == "pop":
        x = t(0.18); return np.sin(2 * np.pi * (300 + 1100 * x / 0.18) * x) * np.exp(-30 * x)
    if kind == "zap":
        x = t(0.5); return np.sign(np.sin(2 * np.pi * (1800 * np.exp(-6 * x)) * x)) * np.exp(-6 * x) * 0.5
    if kind == "fire":
        x = t(1.4); y = np.zeros_like(x)
        for i in rand.integers(0, len(y) - 400, 90): y[i:i + 300] += rand.standard_normal(300) * np.linspace(1, 0, 300) ** 2
        return _lp(y, 3) * np.sin(np.pi * x / 1.4) * 0.8
    if kind == "bell":
        x = t(1.8); return (np.sin(2 * np.pi * 880 * x) + 0.5 * np.sin(2 * np.pi * 1760 * x) + 0.3 * np.sin(2 * np.pi * 2640 * x)) * np.exp(-2.4 * x) * 0.5
    if kind == "ding":
        x = t(0.7); return np.sin(2 * np.pi * 1320 * x) * np.exp(-6 * x) * 0.8
    if kind == "wind":
        x = t(2.0); return _lp(noise(2.0), 60) * 2.2 * np.sin(np.pi * x / 2.0)
    if kind == "bubble":
        x = t(0.9); y = np.zeros_like(x)
        for at, f in ((0.0, 420), (0.18, 560), (0.34, 380), (0.55, 640)):
            i = int(at * SR); d = np.arange(int(0.12 * SR)) / SR; y[i:i + len(d)] += np.sin(2 * np.pi * (f + 900 * d) * d) * np.exp(-25 * d)
        return y * 0.7
    if kind == "rumble":
        x = t(1.8); return _lp(noise(1.8), 50) * 3 * np.sin(np.pi * x / 1.8) ** 0.7
    return np.zeros(10)


SFX_REL = {"whoosh": 0.45, "creak": 0.5, "wind": 0.4, "bubble": 0.5, "zap": 0.5, "pop": 0.6, "ding": 0.6, "bell": 0.6, "fire": 0.5, "rumble": 0.7, "splash": 0.7, "thud": 0.8, "clang": 0.8}


def soundtrack(voice_track, scenes, total):
    """Voice at full level; effects from the story, whose loudest event sits 20 % below the voice peak; a quiet march bed ducked under the voice."""
    rand = np.random.default_rng(7)
    music, sfx = np.zeros(int(total * SR)), np.zeros(int(total * SR))
    melody = [392, 440, 494, 523, 587, 523, 494, 440]
    for k, at in enumerate(np.arange(0, total, 0.25)):
        if k % 4 == 0:
            add(music, tone(98 if k % 8 == 0 else 73.4, 0.4, 7), at, 0.5)
        if k % 4 == 2 or k % 16 == 15:
            add(music, rand.standard_normal(int(0.09 * SR)) * np.linspace(1, 0, int(0.09 * SR)) ** 3, at, 0.18)
        if k % 2 == 0:
            add(music, tone(melody[(k // 2) % 8], 0.3, 9), at, 0.14)
    for i, sc in enumerate(scenes):
        dur = sc["end"] - sc["start"]
        for e in sc.get("sfx", []):
            snd = sfx_sound(e["kind"], rand)
            snd = snd / (np.max(np.abs(snd)) or 1.0)
            add(sfx, snd, sc["start"] + dur * e["at"], SFX_REL.get(e["kind"], 1.0))
    vp = float(np.max(np.abs(voice_track))) or 1.0
    peak = float(np.max(np.abs(sfx)))
    if peak > 0:
        sfx *= 0.8 * vp / peak  # effects sit 20 % quieter than the voice; the voice itself is never lowered
    env = np.convolve((np.abs(voice_track) > 0.01).astype(float), np.ones(2400) / 2400, "same")
    mix = voice_track + sfx + music * (0.16 - 0.1 * np.clip(env * 3, 0, 1)) * vp
    return mix


def loudness_fix(src, dst):
    """Two-pass linear loudnorm: the whole mix moves together, so the voice-to-effects ratio stays exactly as mixed."""
    try:
        p = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-af", "loudnorm=I=-14:TP=-2.0:LRA=11:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
        m = json.loads(p[p.rindex("{"):p.rindex("}") + 1])
        af = (f"loudnorm=I=-14:TP=-2.0:LRA=11:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
        run("ffmpeg", "-y", "-loglevel", "error", "-i", src, "-af", af, "-ar", SR, "-ac", "1", dst)
    except Exception as e:
        print("loudness two-pass failed, single pass:", e)
        run("ffmpeg", "-y", "-loglevel", "error", "-i", src, "-af", "loudnorm=I=-14:TP=-2.0", "-ar", SR, "-ac", "1", dst)


# ---------------- shots (2-3 s) and captions, both from the real voice timing ----------------
def cut_shots(words, total):
    shots, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        dur, nxt = cur[-1]["t1"] - cur[0]["t0"], words[i + 1] if i + 1 < len(words) else None
        last = w["w"][-1:]
        if nxt is None or (dur >= 2.0 and last in ".!?") or (dur >= 2.3 and last in ",;:") or (nxt["t1"] - cur[0]["t0"] > 2.8 and dur >= 1.0) or nxt["t1"] - cur[0]["t0"] > 3.2:
            shots.append(cur); cur = []
    if len(shots) > 1 and shots[-1][-1]["t1"] - shots[-1][0]["t0"] < 1.3 and shots[-1][-1]["t1"] - shots[-2][0]["t0"] <= 3.8:
        shots[-2] += shots.pop()
    out = []
    for k, ws in enumerate(shots):
        start = 0.0 if k == 0 else (shots[k - 1][-1]["t1"] + ws[0]["t0"]) / 2
        end = total if k == len(shots) - 1 else (ws[-1]["t1"] + shots[k + 1][0]["t0"]) / 2
        out.append({"start": round(start, 3), "end": round(end, 3), "text": " ".join(x["w"] for x in ws),
                    "mid": round((ws[len(ws) // 2]["t0"] + ws[len(ws) // 2]["t1"]) / 2, 3)})
    return out


def captions(words, total):
    caps, i = [], 0
    while i < len(words):
        w = words[i]
        group = [w]
        if i + 1 < len(words) and w["w"][-1:] not in ".,;:!?" and len(w["w"]) + len(words[i + 1]["w"]) <= 14:
            group.append(words[i + 1])
        caps.append({"t0": max(0.0, group[0]["t0"] - 0.03), "t1": group[-1]["t1"] + 0.25, "text": " ".join(x["w"] for x in group)})
        i += len(group)
    for a, b in zip(caps, caps[1:]):
        a["t1"] = min(a["t1"], b["t0"])
    caps[-1]["t1"] = min(caps[-1]["t1"], total)
    return [{"t0": round(c["t0"], 3), "t1": round(c["t1"], 3), "text": c["text"]} for c in caps]


# ---------------- director: worlds, cast, camera and effects follow the story ----------------
def director_prompt(s, shots, feedback):
    lines = "\n".join(f'{i}: ({x["end"] - x["start"]:.1f}s) {x["text"]}' for i, x in enumerate(shots))
    return f"""You are the director of a vertical cartoon Short in the style of a premium 3D stickman history channel: a rich low-poly world, expressive big-headed stick characters with distinctive hats and clothes,
a restless camera and a hit effect on every big moment. Story: "{s['title']}" ({s['topic']}). The narration is already recorded and cut into {len(shots)} shots; design the visuals so that EVERY shot shows what its words say.
SHOTS:
{lines}
{feedback}
Return ONE JSON object: {{
"worlds": [3 to 5 worlds that fit the story's real places, each {{"place": one of {PLACES}, "time": "day" or "golden" (bright saturated daylight like a premium cartoon; never night or dusk),
   "sky": optional {{"top": "#hex", "mid": "#hex", "hor": "#hex"}} (a stormy, warm or cold mood),
   "props": [8 to 12 of {{"kind": one of {PROPS}, "zone": one of {ZONES}, "count": 1 to 6, "scale": 0.6 to 2.0, "color": optional "#hex", "color2": optional "#hex", "label": optional text up to 12 letters for crate, barrel, sign, hut, tank}}]}}],
"cast": [4 to 6 characters of the story with strong different silhouettes, each {{"name": "...", "jacket": "#hex", "pants": "#hex", "boots": "#hex", "skin": 0 to 3, "build": one of {BUILDS},
   "hat": one of {HATS}, "hat_color": optional "#hex", "stripe": optional "#hex" (striped shirt), "beard": optional "#hex", "moustache": optional "#hex", "glasses": optional true, "patch": optional true, "scarf": optional "#hex", "apron": optional "#hex"}}],
"shots": [exactly {len(shots)} items in order, each {{"world": index into worlds, "camera": one of {CAMERAS}, "foreground": optional prop kind seen big at the lens edge (pov shots: "cannon", "barrel", "crate"...),
   "focus": optional index into this shot's characters, "fx": one of {FXS} (a hit or reaction effect on the key moment, "none" for calm shots), "fx_at": 0.1 to 0.8, "shake": optional 0 to 1 for impacts,
   "characters": [1 to 4 of {{"cast": index into cast, "expr": one of {EXPRS}, "expr2": optional reaction expression, "action": one of {ACTIONS}, "slot": one of {SLOTS}, "scale": optional 0.6 to 1.6}}],
   "sfx": [0 to 3 of {{"kind": one of {SFX_KINDS}, "at": 0 to 0.9}}]}}]
}}
HOOK RULE: the hook is spoken AND shown in the first 3 seconds (shots 0 and 1): a shocked face in close, extreme_close or push together with the shocking image of the event (the blast, the flood, the wreck) and a hit effect and sound in shot 0; a hook that is only heard loses half the viewers.
ENDING RULE: the very last shot is the hero (cast index 0) in close, grinning and waving at the lens, as he says the closing call to action; the same hero ends every video.
Rules: worlds, characters and props must come from the story (a ship story gets a deck, cannons, barrels with labels like GUNPOWDER, sea stacks and a far ship; a lab story gets tanks and signs). Prefer outdoor or place-specific worlds (if offered, use launchpad for rockets, bay or coast for waves and shipwrecks, factory for industrial accidents, castle and battlefield for wars; a harbour = harbor with dock and ships); use "room" only for real indoor scenes and then fill it with computer, shelf, whiteboard (with a short label), table, lamp. Never leave a background empty: always put far scenery (far, far_left, far_right) in every world.
Change the camera AND the shot size on every consecutive shot, with at least 8 different cameras across the video, mixing sizes (wide, medium, medium_close, close, extreme_close) and moves; use over_shoulder when two characters talk, tilt_up for a heroic or threatening low angle, crane_down for a reveal of the scene, three_quarter for a slow arc around the action; use close or extreme_close for reactions, at least one pov in every seven shots with a foreground prop for the moment something is fired or thrown, whip for sudden action, push for rising tension, pull for reveals.
Make every world DENSE like a game set: at least 12 props in the near zones (left, right, left_back, right_back, back) around the action, with counts of 2 to 4 for barrels, crates, trees, rocks, lamps, plus 3 to 5 far props. Use 2 to 4 characters in almost every shot (a crowd, a rival, a bystander reacting); one character only for a close-up.
Keep one hero character (same cast index) recurring through the story. Put the sound effect exactly on the visual hit (fx_at and sfx.at close together). Match expressions and actions to the words: the characters are rigged, so use cheer, panic, point, shrug, clasp, jump, run and flee for real physical acting, and vary actions between consecutive shots."""


KEYWORD_PROPS = [  # words in the narration -> props that must stand in the scene (the LLM often forgets them)
    (r"whale", ["whale"], None), (r"\bships?\b|\bboats?\b|navy|vessel|pirate|sail", ["ship", "mast"], None), (r"cannon", ["cannon", "cannonballs"], None), (r"balloon|montgolfier", ["balloon"], None),
    (r"rocket|shuttle|nasa|launch|orbit|apollo|challenger", ["rocket"], None), (r"airship|zeppelin|hindenburg", ["airship"], None), (r"airplane|aircraft|\bplane\b|\bjet\b|glider|pilot|flight", ["airplane"], None),
    (r"lighthouse", ["lighthouse"], None), (r"castle|\bfort\b|fortress|tower", ["tower"], None), (r"\bfires?\b|flame|burn|blaze", ["campfire"], None), (r"molasses|\boil\b|tank|gas|chemical|reactor|sulfur", ["tank"], "STORAGE"),
    (r"bomb|explosi|dynamite|gunpowder|\btnt\b", ["bomb", "barrel"], "TNT"), (r"treasure|gold|chest", ["chest"], None), (r"cargo|crate|supplies|shipment", ["crate"], "CARGO"), (r"tent|camp|army|soldier", ["tent"], None),
    (r"farm|harvest|\bhay\b|crops", ["hay"], None), (r"flood|tsunami|\bwave\b|tidal", ["wave"], None), (r"skyscraper|office|citicorp|city", ["skyscraper"], None), (r"dock|harbou?r|\bport\b|pier", ["dock"], None),
    (r"bridge", ["rock"], None), (r"stadium|crowd|festival|parade", ["flag"], None), (r"workshop|factory|forge|furnace|foundry", ["hut"], "WORKSHOP"),
]
ZONES_NEAR = ["back", "right_back", "left_back", "right", "left"]


def add_story_props(worlds, shots):
    text = " ".join(x["text"] for x in shots).lower()
    found = []
    for pat, kinds, label in KEYWORD_PROPS:
        if re.search(pat, text):
            found += [(k, label) for k in kinds]
    for wi, w in enumerate(worlds):
        have = {p["kind"] for p in w["props"]}
        for j, (k, label) in enumerate(found[: 4 + wi]):
            if k not in have:
                w["props"].append({"kind": k, "zone": ZONES_NEAR[(j + wi) % len(ZONES_NEAR)], "count": 1 if k in ("whale", "ship", "airship", "tower", "balloon", "rocket", "airplane", "tank", "hut", "lighthouse", "wave") else 2,
                                   "scale": 1.5 if k in ("whale", "airship", "rocket", "tank", "airplane", "hut") else 1.1, "color": None, "color2": None, "label": label})


def clean_direction(d, shots):
    """Validates and repairs the director's answer; raises ValueError if it cannot be used."""
    pick = lambda v, ok, dflt=None: v if v in ok else (ok[0] if dflt is None else dflt)
    hexv = lambda v, dflt=None: v if isinstance(v, str) and HEX.match(v) else dflt
    num = lambda v, lo, hi, dflt: min(hi, max(lo, float(v))) if isinstance(v, (int, float)) else dflt
    worlds = []
    for w in (d.get("worlds") or [])[:6]:
        props = []
        for p in (w.get("props") or [])[:14]:
            if p.get("kind") in PROPS:
                props.append({"kind": p["kind"], "zone": pick(p.get("zone"), ZONES, "scatter"), "count": int(num(p.get("count"), 1, 6, 1)), "scale": num(p.get("scale"), 0.5, 2.2, 1.0),
                              "color": hexv(p.get("color")), "color2": hexv(p.get("color2")), "label": re.sub(r"[^A-Za-z0-9 !?\-]", "", str(p.get("label") or ""))[:12] or None})
        sky = w.get("sky") if isinstance(w.get("sky"), dict) else None
        sky = {k: hexv(sky.get(k)) for k in ("top", "mid", "hor")} if sky and all(hexv(sky.get(k)) for k in ("top", "mid", "hor")) else None
        near = sum(p["count"] for p in props if not p["zone"].startswith("far") and p["zone"] != "scatter")
        if near < 12:
            fill = {"ship": ["barrel", "crate", "cannon", "chest"], "island": ["palm", "rock", "crate", "barrel"], "town": ["lamp", "bench", "crate", "barrel"], "harbor": ["crate", "barrel", "dock", "lamp"],
                    "room": ["computer", "shelf", "whiteboard", "table", "lamp"], "desert": ["rock", "tent", "crate", "cart"], "snow": ["tree", "rock", "campfire", "crate"]}.get(w.get("place"), ["tree", "rock", "fence", "hay"])
            for j, zn in enumerate(["left", "right", "left_back", "right_back", "back"]):
                props.append({"kind": fill[j % len(fill)], "zone": zn, "count": 2, "scale": 1.0, "color": None, "color2": None, "label": None})
            props.append({"kind": fill[0], "zone": "scatter", "count": 3, "scale": 0.9, "color": None, "color2": None, "label": None})
        if not any(p["zone"].startswith("far") for p in props):
            props.append({"kind": "sea_stack" if w.get("place") in ("island", "ship", "harbor") else "tree", "zone": "far", "count": 5, "scale": 1.0, "color": None, "color2": None, "label": None})
        lum = lambda h: (int(h[1:3], 16) * 0.3 + int(h[3:5], 16) * 0.59 + int(h[5:7], 16) * 0.11)
        if sky and sum(lum(sky[k]) for k in ("top", "mid", "hor")) / 3 < 120:  # the reference is bright and saturated: dark or night skies are replaced by the daylight default
            sky = None
        worlds.append({"place": pick(w.get("place"), PLACES), "time": "day" if len(worlds) % 3 else pick(w.get("time"), ["day", "golden"]), "sky": sky, "props": props})
    cast = []
    for c in (d.get("cast") or [])[:7]:
        o = {"name": str(c.get("name", ""))[:30], "skin": int(num(c.get("skin"), 0, 3, 0)), "build": pick(c.get("build"), BUILDS, "adult"), "hat": pick(c.get("hat"), HATS, "none"),
             "glasses": bool(c.get("glasses")), "patch": bool(c.get("patch"))}
        for k, dflt in (("jacket", "#3f6fb5"), ("pants", "#3b3f52"), ("boots", "#4a3426")):
            o[k] = hexv(c.get(k), dflt)
        for k in ("hat_color", "stripe", "beard", "moustache", "scarf", "apron"):
            o[k] = hexv(c.get(k))
        cast.append(o)
    if not worlds or len(cast) < 2:
        raise ValueError("director gave no usable worlds or cast")
    raw = d.get("shots") or []
    if len(raw) != len(shots):
        raise ValueError(f"director returned {len(raw)} shots, {len(shots)} needed")
    out, prev = [], None
    for sh, r in zip(shots, raw):
        cam = pick(r.get("camera"), CAMERAS, "medium")
        if cam == prev:
            cam = CAMERAS[(CAMERAS.index(cam) + 3) % len(CAMERAS)]
        prev = cam
        chars = []
        for c in (r.get("characters") or [])[:4]:
            ci = int(c["cast"]) if isinstance(c.get("cast"), (int, float)) and 0 <= int(c["cast"]) < len(cast) else 0
            chars.append({"cast": ci, "expr": pick(c.get("expr"), EXPRS), "expr2": c.get("expr2") if c.get("expr2") in EXPRS else None, "action": pick(c.get("action"), ACTIONS),
                          "slot": c.get("slot") if c.get("slot") in SLOTS else None, "scale": num(c.get("scale"), 0.6, 1.6, 1.0)})
        if not chars:
            chars = [{"cast": 0, "expr": "neutral", "expr2": None, "action": "stand", "slot": None, "scale": 1.0}]
        if len(chars) == 1 and cam not in ("close", "extreme_close") and len(cast) > 1:  # a bystander makes the shot feel alive
            other = (chars[0]["cast"] + 1 + len(out)) % len(cast) or (1 % len(cast))
            if other == chars[0]["cast"]:
                other = (other + 1) % len(cast)
            chars.append({"cast": other, "expr": "shock" if len(out) % 2 else "nervous", "expr2": None, "action": "stand", "slot": "right" if chars[0].get("slot") != "right" else "left", "scale": 0.95})
        fx = pick(r.get("fx"), FXS)
        sfx = [{"kind": e["kind"], "at": num(e.get("at"), 0.0, 0.92, 0.0)} for e in (r.get("sfx") or [])[:3] if isinstance(e, dict) and e.get("kind") in SFX_KINDS]
        auto = {"burst": "pop", "stars": "ding", "puff": "thud", "splash": "splash", "ring": "zap", "boom": "explosion", "smoke": "rumble"}
        fx_at = num(r.get("fx_at"), 0.1, 0.8, 0.4)
        if fx != "none" and not any(e["kind"] == auto[fx] or e["kind"] in ("boom", "explosion", "cannon") for e in sfx):
            sfx.append({"kind": auto[fx], "at": fx_at})
        if len(chars) < (4 if cam in ("wide", "high", "orbit", "crane_down", "pull") else 3) and cam in ("wide", "medium", "side", "high", "orbit", "pull", "push", "crane_down", "three_quarter", "medium_close") and len(cast) > 2:  # background extras like the crowd in the reference
            used_ci = {c["cast"] for c in chars}
            for ci in [i for i in range(len(cast)) if i not in used_ci][: (4 if cam in ("wide", "high", "orbit", "crane_down", "pull") else 3) - len(chars)]:
                chars.append({"cast": ci, "expr": EXPRS[(len(out) + ci) % len(EXPRS)], "expr2": None, "action": ["wave", "cheer", "stand", "shrug"][(len(out) + ci) % 4], "slot": ["back_left", "back_right", "back"][len(chars) % 3], "scale": 0.8})
        if not any(e["at"] < 0.12 and e["kind"] == "whoosh" for e in sfx) and cam in ("whip", "push", "pull", "orbit"):
            sfx.append({"kind": "whoosh", "at": 0.0})
        fg = r.get("foreground") if r.get("foreground") in ("cannon", "barrel", "crate", "chest", "cannonballs", "bomb", "rock", "bench", "sign", "lamp", "ladder") else None
        focus = int(r["focus"]) if isinstance(r.get("focus"), (int, float)) and 0 <= int(r["focus"]) < len(chars) else None
        out.append({"start": sh["start"], "end": sh["end"], "world": int(num(r.get("world"), 0, len(worlds) - 1, 0)), "camera": cam, "foreground": fg, "focus": focus, "fx": fx, "fx_at": fx_at,
                    "shake": num(r.get("shake"), 0, 1, None), "characters": chars, "sfx": sfx, "text": sh["text"]})
    # crowd: wide-ish shots get a third character at the back so the set never feels empty
    for x in out:
        if x["camera"] in ("wide", "medium", "orbit", "high", "pull", "side", "push") and len(x["characters"]) < 3 and len(cast) > 2:
            used = {c["cast"] for c in x["characters"]}
            extra = next((i for i in range(len(cast)) if i not in used), None)
            if extra is not None:
                x["characters"].append({"cast": extra, "expr": "nervous", "expr2": None, "action": "stand", "slot": "back_left" if x["characters"][0].get("slot") != "back_left" else "back_right", "scale": 0.9})
    # point-of-view shots with a big prop at the lens edge, like the reference (cannon / barrel POV)
    pov_props = {i: [p["kind"] for p in worlds[x["world"]]["props"] if p["kind"] in ("cannon", "barrel", "crate", "rock", "table", "chest", "bomb", "tree")] for i, x in enumerate(out)}
    povs = [i for i, x in enumerate(out) if x["camera"] == "pov"]
    for i in povs:
        if not out[i]["foreground"] and pov_props[i]:
            out[i]["foreground"] = pov_props[i][0]
    for i, x in enumerate(out):
        if len(povs) >= 3:
            break
        if x["camera"] in ("low", "side") and pov_props[i] and i not in povs:
            x["camera"] = "pov"; x["foreground"] = pov_props[i][0]; povs.append(i)
    need = max(1, len(out) // 7) - sum(1 for x in out if x["camera"] == "pov" and x["foreground"])  # point-of-view shots with a prop at the lens, like the cannon shots of the reference
    for x in out:
        if need <= 0:
            break
        if x["camera"] in ("medium", "side", "wide", "low") and not x["foreground"]:
            place = worlds[x["world"]]["place"]
            x["camera"], x["foreground"] = "pov", {"ship": "cannon", "island": "barrel", "harbor": "crate", "town": "barrel", "room": "crate"}.get(place, "barrel")
            need -= 1
    if out:  # the hook is heard and seen at the same time, and the same hero closes every video
        f0 = out[0]
        f0["characters"][0].update(expr="shock", expr2=None)
        if f0["camera"] not in ("close", "extreme_close", "push"):
            f0["camera"] = "push"
        if f0["fx"] == "none":
            f0["fx"], f0["fx_at"] = "burst", 0.3
            f0["sfx"].append({"kind": "pop", "at": 0.3})
        last = out[-1]
        if not any(c["cast"] == 0 for c in last["characters"]):
            last["characters"][0]["cast"] = 0
        hero = next(c for c in last["characters"] if c["cast"] == 0)
        hero.update(expr="grin", expr2=None, action="wave", slot="center", scale=1.1)
        last["camera"], last["focus"] = "close", last["characters"].index(hero)
    if len({x["camera"] for x in out}) < min(5, (len(out) + 1) // 2):
        raise ValueError("camera variety too low")
    add_story_props(worlds, shots)
    cycle = ["walk", "wave", "jump", "run", "march", "flee", "hammer"]  # nobody stands still for three shots in a row
    for i, x in enumerate(out):
        if x["camera"] not in ("close", "extreme_close") and all(c["action"] == "stand" for c in x["characters"]) and (i % 3 != 2):
            x["characters"][0]["action"] = cycle[i % len(cycle)] if x["characters"][0]["expr"] not in ("sleepy",) else "stand"
    return {"worlds": worlds, "cast": cast, "scenes": out}


def default_direction(s, shots):
    """Safety net so a day is never lost: a generic but complete direction (still story-timed, with captions and sound)."""
    worlds = [{"place": "field", "time": "day", "sky": None, "props": [{"kind": "tree", "zone": z, "count": 3, "scale": 1.0, "color": None, "color2": None, "label": None} for z in ("left_back", "right_back", "far")] +
               [{"kind": "rock", "zone": "scatter", "count": 3, "scale": 1.0, "color": None, "color2": None, "label": None}]},
              {"place": "town", "time": "day", "sky": None, "props": [{"kind": "lamp", "zone": "left", "count": 1, "scale": 1.0, "color": None, "color2": None, "label": None}, {"kind": "house", "zone": "far", "count": 3, "scale": 1.5, "color": None, "color2": None, "label": None}]},
              {"place": "island", "time": "golden", "sky": None, "props": [{"kind": "palm", "zone": "left_back", "count": 3, "scale": 1.0, "color": None, "color2": None, "label": None}, {"kind": "sea_stack", "zone": "far", "count": 5, "scale": 1.0, "color": None, "color2": None, "label": None}]}]
    cast = [{"name": "Hero", "skin": 0, "build": "adult", "hat": "cap", "hat_color": "#e2453c", "jacket": "#3f6fb5", "pants": "#3b3f52", "boots": "#4a3426", "glasses": False, "patch": False, "stripe": None, "beard": None, "moustache": None, "scarf": None, "apron": None},
            {"name": "Friend", "skin": 1, "build": "stout", "hat": "tophat", "jacket": "#8c3b4a", "pants": "#3b3f52", "boots": "#4a3426", "glasses": True, "patch": False, "stripe": None, "beard": None, "moustache": "#4a3020", "scarf": None, "apron": None}]
    cams = ["wide", "medium", "close", "push", "low", "orbit", "pull", "side", "high", "whip", "extreme_close"]
    exprs = ["neutral", "shock", "grin", "nervous", "laugh", "dazed"]
    out = []
    for i, sh in enumerate(shots):
        out.append({"start": sh["start"], "end": sh["end"], "world": (i // 4) % 3, "camera": cams[i % len(cams)], "foreground": None, "focus": None, "fx": "burst" if i % 6 == 5 else "none", "fx_at": 0.4, "shake": None,
                    "characters": [{"cast": 0, "expr": exprs[i % 6], "expr2": None, "action": "stand", "slot": "left", "scale": 1.0}, {"cast": 1, "expr": exprs[(i + 2) % 6], "expr2": None, "action": "stand", "slot": "right", "scale": 1.0}],
                    "sfx": [{"kind": "whoosh", "at": 0.0}] + ([{"kind": "pop", "at": 0.4}] if i % 6 == 5 else []), "text": sh["text"]})
    return {"worlds": worlds, "cast": cast, "scenes": out}


def direct(s, shots):
    feedback = ""
    for attempt in range(3):
        try:
            d, _ = ask(director_prompt(s, shots, feedback))
            return clean_direction(as_dict(d) or {}, shots)
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            print(f"director attempt {attempt + 1} unusable: {e}")
            feedback = f"Your last answer was rejected: {e}. Follow the format exactly: exactly {len(shots)} shots, 3-5 worlds, 3-6 cast members, at least 6 different cameras."
    print("director failed three times: using the generic direction")
    d = default_direction(s, shots)
    d["fallback"] = True
    return d


def plan():
    import soundfile as sf
    T0 = time.time()
    TEST = float(os.getenv("OMAR_TEST_SECONDS") or 0)
    BUILD.mkdir(exist_ok=True)
    get_skill()
    feedback, speed = "", 0
    for attempt in range(4):
        s = json.load(open(os.environ["OMAR_STORY"])) if os.getenv("OMAR_STORY") else story(feedback)
        takes = speak(s["sentences"][:7] if TEST else s["sentences"])
        gap, target = 0.22, 55.5
        if TEST:  # quick test: natural pace, no length rules (only the first 12 s are built)
            speed = 1.0
            break
        base = sum(len(a) for a, _ in takes) / SR
        speed = base / (target - gap * len(takes) - 0.8)
        if 0.8 <= speed < 0.95:  # a little short: keep a natural pace and spread the missing seconds as breaths between sentences (no rewrite, no new voice)
            speed = 0.95
            gap = max(0.22, min(0.8, (target - 0.8 - base / speed) / len(takes)))
        if speed > 1.2 and not os.getenv("OMAR_STORY"):  # too long: drop the least important middle sentences (never the hook, the open loop, the Luckily/Unluckily pair or the ending)
            sents, tk = list(s["sentences"]), list(takes)
            spd = lambda: (sum(len(a) for a, _ in tk) / SR) / (target - gap * len(tk) - 0.8)
            while spd() > 1.2 and len(tk) > 11:
                cand = [i for i in range(2, len(tk) - 3) if LOOP.lower().rstrip(".") not in sents[i].lower() and not re.search(r"luckily|unluckily", sents[i], re.I)]
                if not cand:
                    break
                i = max(cand, key=lambda j: len(tk[j][0]))
                print("too long, dropping:", sents[i])
                del sents[i], tk[i]
            if spd() <= 1.2:
                s["sentences"], takes, speed = sents, tk, spd()
        if 0.95 <= speed <= 1.2:
            break
        if time.time() - T0 > 20 * 60:
            sys.exit("Plan is taking too long; stopping so the next attempt starts fresh.")
        words = sum(len(x.split()) for x in s["sentences"])
        feedback = (f"Your last narration was too {'long' if speed > 1 else 'short'}: spoken at a natural pace it needs about {round(words / speed)} words in total "
                    f"to fill 52-58 seconds, and you wrote {words}. Write a NEW story (or rewrite it) with about {round(words / speed)} words.")
        print(f"attempt {attempt + 1}: speed {speed:.2f}, retrying")
    else:
        sys.exit(f"Narration length is off (speed {speed:.2f} needed) after 4 tries; nothing will be published.")
    voice_parts, words, at = [], [], 0.25
    for k, (v, ws) in enumerate(takes):  # same tempo factor everywhere = one steady voice, 55-60 s exactly
        sf.write(BUILD / "s.wav", v, SR)
        run("ffmpeg", "-y", "-loglevel", "error", "-i", BUILD / "s.wav", "-af", f"atempo={speed:.4f}", BUILD / "r.wav")
        v2 = sf.read(BUILD / "r.wav")[0]
        for w in ws:
            words.append({"w": w["w"], "t0": at + w["t0"] / speed, "t1": at + w["t1"] / speed, "sent": k})
        voice_parts.append((at, v2))
        at += len(v2) / SR + gap
    total = round((at + 0.55) * FPS) / FPS
    voice = np.zeros(int(total * SR))
    for t0, v in voice_parts:
        add(voice, v, t0, 1.0)
    shots = cut_shots(words, total)
    if TEST:  # keep only the first shots up to ~TEST seconds, cut at a shot boundary
        keep = []
        for sh in shots:
            keep.append(sh)
            if sh["end"] >= TEST:
                break
        shots = keep
        total = round(shots[-1]["end"] * FPS) / FPS
        shots[-1]["end"] = total
        words = [w for w in words if w["t0"] < total]
        voice = voice[:int(total * SR)].copy()
        fade = min(len(voice), int(0.15 * SR))
        voice[-fade:] *= np.linspace(1, 0, fade)
    d = direct(s, shots)
    first = [w for w in words if w["sent"] == 0]
    s["hook"] = {"text": s["sentences"][0].rstrip(" ."), "t1": round(max(3.0, min((first[-1]["t1"] if first else 3.0) + 0.5, 4.2)), 2)}  # large text on screen while the hook is spoken
    s["test"] = bool(TEST)
    s["char3d"] = os.getenv("OMAR_CHAR3D") == "1"
    s["director_fallback"] = bool(d.get("fallback"))
    s.update(worlds=d["worlds"], cast=d["cast"], scenes=d["scenes"], caps=captions(words, total), words=[{"w": w["w"], "t0": round(w["t0"], 3), "t1": round(w["t1"], 3)} for w in words], duration=total)
    sf.write(BUILD / "raw_mix.wav", soundtrack(voice, s["scenes"], total), SR)
    loudness_fix(BUILD / "raw_mix.wav", BUILD / "mix.wav")
    json.dump(s, open(BUILD / "story.json", "w"), indent=2)
    print(s["title"], total, "seconds,", len(s["scenes"]), "shots,", len(s["caps"]), "captions")


# ---------------- picture ----------------
def render(chunk, chunks):
    from playwright.sync_api import sync_playwright
    s = json.load(open(BUILD / "story.json"))
    tpl = get_skill()
    run(HERE / "node_modules" / ".bin" / "esbuild", HERE / "engine.ts", "--bundle", f"--alias:tpl={tpl}", f"--outfile={BUILD / 'engine.js'}", "--log-level=warning",
        env={**os.environ, "NODE_PATH": str(HERE / "node_modules")})
    total = int(round(s["duration"] * FPS))
    a, b = total * chunk // chunks, total * (chunk + 1) // chunks
    w, h = int(os.getenv("OMAR_W", "1080")), int(os.getenv("OMAR_H", "1920"))
    out = BUILD / f"chunk_{chunk:02d}.mp4"
    enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-", "-vf", "scale=1080:1920:flags=lanczos",
                            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", str(out)], stdin=subprocess.PIPE)
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        pg = br.new_page(viewport={"width": w, "height": h})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.set_content("<body style='margin:0'></body>")
        pg.add_script_tag(path=str(BUILD / "engine.js"))
        pg.set_default_timeout(600000)
        pg.evaluate("(s) => init(s)", {"worlds": s["worlds"], "cast": s["cast"], "scenes": s["scenes"], "caps": s["caps"], "hook": s.get("hook"), "char3d": s.get("char3d")})
        for f in range(a, b, int(os.getenv("OMAR_STEP", "1"))):
            try:
                url = pg.evaluate("(f) => draw(f)", f)
            except Exception:
                sys.exit("Render failed: " + "\n".join(errors[-5:]))
            enc.stdin.write(base64.b64decode(url.split(",")[1]))
        br.close()
    enc.stdin.close()
    if enc.wait():
        sys.exit("ffmpeg failed")


def finish():
    s = json.load(open(BUILD / "story.json"))
    parts = sorted(glob.glob(str(BUILD / "chunk_*.mp4")))
    (BUILD / "list.txt").write_text("".join(f"file '{p}'\n" for p in parts))
    video = BUILD / "video.mp4"
    run("ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", BUILD / "list.txt", "-i", BUILD / "mix.wav", "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-af", "alimiter=limit=0.72:attack=2:release=40:level=disabled,volume=-1dB", "-c:a", "aac", "-b:a", "192k", "-ar", SR, "-movflags", "+faststart", video)
    import qa
    issues, info = qa.check(video, s, quick=bool(s.get("test")), size=(1080, 1920), expect=(8.0, 16.5) if s.get("test") else (50.0, 60.0))
    ok = not issues
    dur = info["duration"]
    slug = re.sub(r"[^a-z0-9]+", "-", s["title"].lower()).strip("-")[:50]
    meta = {"pipeline": "omar-shorts", "title": s["title"], "description": s.get("description", "") + "\n\nSources: " + "; ".join(s.get("sources", [])),
            "hashtags": s.get("hashtags", [])[:5], "duration_s": round(dur, 2), "publish_ok": ok, "qa": info, "qa_issues": issues, "factcheck": s.get("factcheck", {}), "llm": s.get("llm"), "topic": s.get("topic"), "series": s.get("series"), "part": s.get("part"), "cta": s.get("cta"),
            "folder": f"omar_shorts/published/{datetime.date.today()}_{slug}", "video_url": None}
    json.dump(meta, open(BUILD / "meta.json", "w"), indent=2)
    print(json.dumps(meta, indent=2))
    if not ok:
        sys.exit("Quality gate failed: " + "; ".join(issues))


if __name__ == "__main__":
    cmd = sys.argv[1]
    plan() if cmd == "plan" else finish() if cmd == "finish" else render(int(sys.argv[2]), int(sys.argv[3]))
