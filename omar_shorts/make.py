"""Omar's YouTube shorts: plan (story + voice + sound), render (one frame chunk), finish (join + QA + metadata)."""
import base64, datetime, glob, io, json, os, re, subprocess, sys, urllib.request, zipfile
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BUILD = ROOT / "_omar"
FPS, SR = 30, 48000
SKILL_ID = "1rDePY--RS8wKfg7uHtXH4aNpKm6FRxg4"
PLACES = ["town", "harbor", "field", "park", "mountain", "room", "bridge", "ship", "desert", "snow"]
CAMERAS = ["wide", "medium", "close", "low", "high", "orbit", "push"]
LOOKS = ["man", "woman", "kid", "parent", "soldier", "officer"]
ACTIONS = ["stand", "walk", "march", "jump", "fall", "run"]
FXS = ["none", "burst", "stars", "puff", "splash", "ring"]
EXPRS = ["neutral", "stern", "grin", "laugh", "whistle", "nervous", "shock", "relief", "dazed", "pained", "smile"]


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
        for model in gemini_models(client):
            for attempt in range(3):
                try:
                    r = client.models.generate_content(model=model, contents=prompt, config={"response_mime_type": "application/json"})
                    return json.loads(re.sub(r"^```(?:json)?|```$", "", r.text.strip()).strip()), model
                except Exception as e:
                    msg = str(e)
                    errors.append(f"{model}: {msg[:120]}")
                    if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "503" in msg or "UNAVAILABLE" in msg:
                        time.sleep(25 * (attempt + 1)); continue
                    if isinstance(e, ValueError):  # bad JSON: ask again
                        continue
                    break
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


def used_titles():
    out = []
    for f in sorted(glob.glob(str(ROOT / "omar_shorts" / "published" / "*" / "meta.json")))[-60:]:
        out.append(json.load(open(f))["title"])
    return out


def prompt(used, feedback):
    return f"""Write an original English story for a 58-second vertical cartoon Short: one surprising, TRUE, well documented history or science event with a visible physical cause and effect.
Structure: hook (the absurd fact in one line), setting (year, place), three or four escalating beats, the snap, a deadpan "Luckily... Unluckily..." pair, one physics or logic explanation through an everyday analogy, the rule it created, a callback twist.
Narration: 10 to 12 scenes, 140 to 150 words IN TOTAL, short spoken sentences, no on-screen text, no channel names.
Do not reuse these titles: {used}. Never write about the 1831 Broughton bridge, marching soldiers or resonance (that is the style demo).
{feedback}
Return JSON: {{"title": "<=80 chars", "description": "2 sentences", "hashtags": ["#history", ...max 5], "sources": ["book / encyclopedia / official source", ...],
"scenes": [{{"narration": "...", "place": one of {PLACES}, "time": "day" or "golden", "camera": one of {CAMERAS},
"fx": one of {FXS} (an impact or reaction effect for the key moment of the scene; "none" for calm scenes), "fx_at": 0.1 to 0.8 (when in the scene it pops),
"characters": [2 to 4 of {{"look": one of {LOOKS}, "expr": one of {EXPRS}, "expr2": optional second expression (the reaction, shown in the second half), "action": one of {ACTIONS}}}]}}]}}
Use 2 to 4 characters in most scenes (a crowd, a rival, a bystander); one character only for a close-up. Use at least 4 different places across the story and 4 different camera moves. Use fx on the snap, the splash, the shock and the twist. Vary camera between consecutive scenes. Keep the same place for consecutive beats that happen together. Match expressions and actions to the narration."""


def clean(s):
    pick = lambda v, ok: v if v in ok else ok[0]
    for sc in s["scenes"]:
        sc["place"], sc["camera"] = pick(sc.get("place"), PLACES), pick(sc.get("camera"), CAMERAS)
        sc["time"] = pick(sc.get("time"), ["day", "golden"])
        sc["fx"], sc["fx_at"] = pick(sc.get("fx"), FXS), min(0.8, max(0.1, float(sc.get("fx_at") or 0.4)))
        sc["characters"] = [{"look": pick(c.get("look"), LOOKS), "expr": pick(c.get("expr"), EXPRS), "expr2": c.get("expr2") if c.get("expr2") in EXPRS else None, "action": pick(c.get("action"), ACTIONS)}
                            for c in sc.get("characters", [])[:5]] or [{"look": "man", "expr": "neutral", "action": "stand"}]
    return s


def story(feedback=""):
    used = used_titles()
    for _ in range(4):
        s, model = ask(prompt(used, feedback))
        words = sum(len(x["narration"].split()) for x in s.get("scenes", []))
        if not (8 <= len(s.get("scenes", [])) <= 14 and 125 <= words <= 160):
            feedback = f"Your last draft had {words} words; obey the scene and word limits."
            continue
        check, _ = ask("Fact-check this narration strictly. Reject invented or unverifiable events, names, years or numbers. "
                       'Return JSON {"verdict": "VERIFIED" or "REJECTED", "issues": [..]}\n' + json.dumps({"title": s["title"], "narration": [x["narration"] for x in s["scenes"]]}))
        if check.get("verdict") == "VERIFIED":
            s = clean(s)
            s.update(llm=model, factcheck=check)
            return s
        feedback = f"The fact-checker rejected the last draft: {check.get('issues')}. Pick a better documented event or fix it."
    sys.exit("No story passed the fact-check today; nothing will be published.")


# ---------------- voice and sound ----------------
def speak(texts):
    """One steady voice (Kokoro). OMAR_FAKE_VOICE=1 is only for offline tests."""
    import soundfile as sf
    if os.getenv("OMAR_FAKE_VOICE"):
        return [np.zeros(int(SR * len(t.split()) / 2.9)) for t in texts]
    from kokoro import KPipeline
    pipe, out = KPipeline(lang_code="a"), []
    for t in texts:
        a = np.concatenate([np.asarray(x[2]) for x in pipe(t, voice="am_adam", speed=1.0)])
        sf.write(BUILD / "s.wav", a, 24000)
        run("ffmpeg", "-y", "-loglevel", "error", "-i", BUILD / "s.wav", "-ar", SR, "-ac", "1", BUILD / "r.wav")
        out.append(sf.read(BUILD / "r.wav")[0])
    return out


def tone(freq, dur, decay=8.0):
    t = np.arange(int(SR * dur)) / SR
    return (np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(4 * np.pi * freq * t)) * np.exp(-decay * t)


def add(track, sound, at, gain):
    i = int(at * SR)
    n = min(len(sound), len(track) - i)
    if n > 0:
        track[i:i + n] += sound[:n] * gain


def soundtrack(voices, starts, total):
    """Original march (bass + snare + melody) ducked under the voice, plus a whoosh on every cut."""
    rand = np.random.default_rng(7)
    music, sfx, voice = (np.zeros(int(total * SR)) for _ in range(3))
    melody = [392, 440, 494, 523, 587, 523, 494, 440]
    for k, at in enumerate(np.arange(0, total, 0.25)):
        if k % 4 == 0:
            add(music, tone(98 if k % 8 == 0 else 73.4, 0.4, 7), at, 0.5)
        if k % 4 == 2 or k % 16 == 15:
            add(music, rand.standard_normal(int(0.09 * SR)) * np.linspace(1, 0, int(0.09 * SR)) ** 3, at, 0.18)
        if k % 2 == 0:
            add(music, tone(melody[(k // 2) % 8], 0.3, 9), at, 0.14)
    for i, (v, at) in enumerate(zip(voices, starts)):
        add(voice, v, at, 1.0)
        if i:
            n = int(0.28 * SR)
            noise = np.convolve(rand.standard_normal(n), np.ones(24) / 24, "same")
            add(sfx, noise * np.sin(np.linspace(0, np.pi, n)) ** 2, at - 0.2, 0.5)
    env = np.convolve((np.abs(voice) > 0.01).astype(float), np.ones(2400) / 2400, "same")
    return voice + music * (0.22 - 0.13 * np.clip(env * 3, 0, 1)) + sfx * 0.35


def plan():
    import soundfile as sf
    BUILD.mkdir(exist_ok=True)
    get_skill()
    feedback, speed = "", 0
    for attempt in range(4):
        s = json.load(open(os.environ["OMAR_STORY"])) if os.getenv("OMAR_STORY") else story(feedback)
        voices = speak([x["narration"] for x in s["scenes"]])
        gap, target = 0.22, 57.5
        speed = sum(map(len, voices)) / SR / (target - gap * len(voices) - 0.8)
        if 0.88 <= speed <= 1.2:
            break
        words = sum(len(x["narration"].split()) for x in s["scenes"])
        feedback = (f"Your last narration was too {'long' if speed > 1 else 'short'}: spoken at a natural pace it needs about {round(words / speed)} words in total "
                    f"to fill 55-58 seconds, and you wrote {words}. Write a NEW story (or rewrite it) with about {round(words / speed)} words.")
        print(f"attempt {attempt + 1}: speed {speed:.2f}, retrying")
    else:
        sys.exit(f"Narration length is off (speed {speed:.2f} needed) after 4 tries; nothing will be published.")
    for i, v in enumerate(voices):  # same tempo factor everywhere = one steady voice, 55-60 s exactly
        sf.write(BUILD / "s.wav", v, SR)
        run("ffmpeg", "-y", "-loglevel", "error", "-i", BUILD / "s.wav", "-af", f"atempo={speed:.4f}", BUILD / "r.wav")
        voices[i] = sf.read(BUILD / "r.wav")[0]
    at, starts = 0.25, []
    for sc, v in zip(s["scenes"], voices):
        starts.append(at)
        sc["start"] = max(0.0, at - gap / 2) if starts[1:] else 0.0
        at += len(v) / SR + gap
    total = round((at + 0.55) * FPS) / FPS
    for i, sc in enumerate(s["scenes"]):
        sc["end"] = s["scenes"][i + 1]["start"] if i + 1 < len(s["scenes"]) else total
    s["duration"] = total
    sf.write(BUILD / "mix.wav", soundtrack(voices, starts, total), SR)
    json.dump(s, open(BUILD / "story.json", "w"), indent=2)
    print(s["title"], total, "seconds")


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
        for f in range(a, b, int(os.getenv("OMAR_STEP", "1"))):
            try:
                url = pg.evaluate("([s, f]) => draw(s, f)", [s["scenes"], f])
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
        "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5", "-ar", SR, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", video)
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)]))
    log = subprocess.run(["ffmpeg", "-i", str(video), "-vf", "blackdetect=d=0.4", "-an", "-f", "null", "-"], capture_output=True, text=True).stderr
    ok = 55.0 <= dur <= 60.0 and "black_start" not in log
    slug = re.sub(r"[^a-z0-9]+", "-", s["title"].lower()).strip("-")[:50]
    meta = {"pipeline": "omar-shorts", "title": s["title"], "description": s.get("description", "") + "\n\nSources: " + "; ".join(s.get("sources", [])),
            "hashtags": s.get("hashtags", [])[:5], "duration_s": round(dur, 2), "publish_ok": ok, "factcheck": s.get("factcheck", {}), "llm": s.get("llm"),
            "folder": f"omar_shorts/published/{datetime.date.today()}_{slug}", "video_url": None}
    json.dump(meta, open(BUILD / "meta.json", "w"), indent=2)
    print(json.dumps(meta, indent=2))
    if not ok:
        sys.exit("Quality gate failed (duration or black frames).")


if __name__ == "__main__":
    cmd = sys.argv[1]
    plan() if cmd == "plan" else finish() if cmd == "finish" else render(int(sys.argv[2]), int(sys.argv[3]))
