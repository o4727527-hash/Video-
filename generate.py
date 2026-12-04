"""
Style 7: Zelva Studio Retro Cartoons - daily generator.
Idea -> script -> Kokoro voice -> SVG scenes -> FFmpeg video -> thumbnail -> meta.json
Output: videos/<date>_<slug>/{video.mp4, thumbnail.jpg, meta.json, script.txt}
"""
import os, re, json, time, subprocess, datetime, pathlib
import numpy as np
import soundfile as sf
import cairosvg
from PIL import Image, ImageDraw, ImageFont
from google import genai
from google.genai import types

W, H, FPS = 1080, 1920, 30
MODELS = [os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash"), "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
client = genai.Client(api_key=os.environ["GEMINI_API_KEY"].strip())
ROOT = pathlib.Path(__file__).parent
TODAY = datetime.date.today().isoformat()
FONT = ROOT / "fonts" / "LilitaOne-Regular.ttf"
FONT_PATH = str(FONT) if FONT.exists() else "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_NAME = "Lilita One" if FONT.exists() else "DejaVu Sans"

STYLE = """Retro 1950s-60s cartoon story Short, drawn as detailed SVG like a modern indie comic: grown-up cartoon
people with slightly exaggerated real proportions (long faces, strong jaws, big hands), long pointed noses, small eyes
with heavy brows, skin tones that fit each real person with a rosy flush and freckles, never round clown noses or a
childish look. Thin black ink outlines with lots of small detail lines: hatching on skin and clothes, fabric folds,
hair strands, wood grain and brick. Period clothes and props that fit the story. Bold flat colours (cobalt blue,
salmon pink, mustard yellow, teal green, burnt orange) with warm salmon light on one side and cool blue shadows.
Detailed backgrounds that fill the whole frame with depth and haze: sunset skies, moonlit water, glowing lamps and
windows. Full-screen vertical scene, no text or letters in the picture."""


# ---------- helpers ----------
def ask(prompt, as_json=False, images=None):
    contents = [prompt] + (images or [])
    cfg = types.GenerateContentConfig(response_mime_type="application/json") if as_json else None
    last = None
    for model in MODELS:
        for attempt in range(2):
            try:
                text = client.models.generate_content(model=model, contents=contents, config=cfg).text.strip()
                if as_json:
                    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
                    return json.loads(text)
                return text
            except Exception as e:
                last = e
                msg = str(e)
                print(f"[{model}] {msg[:160]}")
                if "NOT_FOUND" in msg or "404" in msg:
                    break  # model not available -> try the next model
                time.sleep(5 * (attempt + 1))
    raise last


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:50]


# ---------- 1) idea ----------
used_file = ROOT / "used_topics.json"
used = json.loads(used_file.read_text()) if used_file.exists() else []
idea = ask(
    "Give me 5 ideas for a viral animated YouTube Short that tells a true story from history, like the retro "
    "cartoon story channels: one surprising real person, one dramatic moment, and a twist at the end. One line "
    "each, with a short punchy title. Then choose the single most viral one. Do NOT reuse any of these already "
    f"used topics: {json.dumps(used)}. Return JSON: "
    '{"ideas":[{"title":"","line":""}],"chosen":{"title":"","line":""}}',
    as_json=True,
)["chosen"]
topic = f'{idea["title"]} - {idea["line"]}'
print("TOPIC:", topic)

# ---------- 2) script ----------
script = ask(
    f"Write the voiceover script for a 50-second animated history Short about this topic: {topic}. Tell it like a "
    "story in the present tense: a dramatic hook in the first line, short punchy sentences, about 120 words, only "
    "true facts, and end on the twist. Give me only the words to read out loud."
)
script = re.sub(r"\s+", " ", script).strip()

out_dir = ROOT / "videos" / f"{TODAY}_{slugify(idea['title'])}"
tmp = out_dir / "_tmp"
tmp.mkdir(parents=True, exist_ok=True)
(out_dir / "script.txt").write_text(script)

# ---------- 3) voice (Kokoro-82M, am_adam) ----------
from kokoro import KPipeline

pipe = KPipeline(lang_code="a")
chunks = []
for _, _, a in pipe(script, voice="am_adam"):
    chunks.append(a.numpy() if hasattr(a, "numpy") else np.asarray(a))
audio = np.concatenate(chunks)
voice = tmp / "voice.wav"
sf.write(voice, audio, 24000)
dur = len(audio) / 24000

# word timings
from faster_whisper import WhisperModel

segs, _ = WhisperModel("base", device="cpu", compute_type="int8").transcribe(str(voice), word_timestamps=True)
words = [(w.word.strip(), w.start, w.end) for s in segs for w in s.words]

# ---------- 4) scenes ----------
cuts = [0.0]
for _, s, _e in words:
    if s - cuts[-1] >= 2.5:
        cuts.append(s)
if len(cuts) > 1 and dur - cuts[-1] < 1.2:
    cuts.pop()
cuts.append(dur)
scenes = list(zip(cuts[:-1], cuts[1:]))
texts = [" ".join(w for w, s, _e in words if a <= s < b) for a, b in scenes]

board = ask(
    "You are the art director of a retro cartoon history Short. Script:\n" + script +
    "\n\nNarration per scene (in order):\n" + json.dumps(texts) +
    "\n\nReturn JSON: {\"bible\":\"a fixed visual description of every recurring character and the colour palette so "
    "they look identical in every scene\",\"scenes\":[{\"shot\":\"wide|medium|closeup\",\"description\":\"what is "
    f"drawn, showing exactly what the narration says\"}}]}} with exactly {len(texts)} scenes. Scene 1 must be the "
    "most dramatic image.",
    as_json=True,
)
bible = board["bible"]
sb = board["scenes"]
while len(sb) < len(texts):
    sb.append(sb[-1])


def png_part(path):
    return types.Part.from_bytes(data=pathlib.Path(path).read_bytes(), mime_type="image/png")


def draw_scene(i):
    png = tmp / f"scene_{i:02d}.png"
    prompt = (
        f"{STYLE}\n\nCharacter and palette bible (keep identical): {bible}\n\n"
        f"Scene {i+1} of {len(texts)}. Narration: \"{texts[i]}\". Shot: {sb[i]['shot']}. "
        f"Draw: {sb[i]['description']}\n\n"
        f"Return ONLY one complete SVG, viewBox=\"0 0 {W} {H}\" width=\"{W}\" height=\"{H}\", filling the whole "
        "frame, no markdown, no explanations."
    )
    rendered = False
    for attempt in range(3):
        try:
            raw = ask(prompt)
            svg = re.search(r"<svg.*</svg>", raw, re.S).group(0)
            cairosvg.svg2png(bytestring=svg.encode(), write_to=str(png), output_width=W, output_height=H)
            rendered = True
        except Exception as e:
            print(f"scene {i} attempt {attempt} failed: {e}")
            continue
        try:
            v = ask(
                "Check this still from a retro cartoon history Short. Reject it if it looks empty, flat, childish "
                "or unclear, or if it does not show: " + sb[i]["description"] +
                ' Return JSON {"ok":true|false,"issue":"what to fix"}.',
                as_json=True, images=[png_part(png)],
            )
        except Exception:
            break
        if v.get("ok"):
            break
        prompt += f"\n\nThe previous attempt was rejected: {v.get('issue')}. Redraw it better."
    if not rendered:
        Image.new("RGB", (W, H), (30, 40, 70)).save(png)
    return png


pngs = [draw_scene(i) for i in range(len(texts))]

# ---------- 5) motion: every scene pushes in or pans, hard cuts ----------
clips = []
for i, ((a, b), png) in enumerate(zip(scenes, pngs)):
    n = max(1, round((b - a) * FPS))
    if i % 2 == 0:
        z = f"z='min(1+0.15*on/{n},1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    else:
        z = f"z='1.12':x='(iw-iw/zoom)*on/{n}':y='ih/2-(ih/zoom/2)'"
    clip = tmp / f"clip_{i:02d}.mp4"
    run(["ffmpeg", "-y", "-i", str(png), "-vf",
         f"scale=1620:2880,zoompan={z}:d={n}:s={W}x{H}:fps={FPS},format=yuv420p",
         "-frames:v", str(n), "-c:v", "libx264", "-crf", "18", str(clip)])
    clips.append(clip)
(tmp / "list.txt").write_text("".join(f"file '{c.name}'\n" for c in clips))
run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"), "-c", "copy", str(tmp / "silent.mp4")])

# ---------- 6) captions (2-3 words, yellow, 78% height) ----------
def ts(t):
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


ass = [
    "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "",
    "[V4+ Styles]",
    "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,"
    "StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
    f"Style: Cap,{FONT_NAME},96,&H001ED2F7,&H001ED2F7,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,6,4,5,40,40,40,1",
    "", "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text",
]
groups, cur = [], []
for w in words:
    cur.append(w)
    if len(cur) == 3 or re.search(r"[.!?]$", w[0]):
        groups.append(cur)
        cur = []
if cur:
    groups.append(cur)
for g in groups:
    start, end = g[0][1], g[-1][2]
    text = " ".join(x[0] for x in g)
    ass.append(f"Dialogue: 0,{ts(start)},{ts(end)},Cap,,0,0,0,,{{\\an5\\pos({W//2},{int(H*0.78)})}}{text}")
(tmp / "captions.ass").write_text("\n".join(ass))

# ---------- 7) sound: composed music bed + whoosh on every cut ----------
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
bed = bed / (np.abs(bed).max() + 1e-9) * 0.10
rng = np.random.default_rng(7)
for a, _b in scenes[1:]:
    L = int(0.35 * sr)
    i0 = int(a * sr) - L // 3
    if i0 < 0 or i0 + L > len(bed):
        continue
    noise = rng.standard_normal(L)
    noise = np.convolve(noise, np.ones(40) / 40, mode="same")  # soften
    env = np.sin(np.linspace(0, np.pi, L)) ** 2
    bed[i0:i0 + L] += noise * env * 0.35
sf.write(tmp / "bed.wav", bed, sr)

# ---------- 8) final mix: grain + vignette + captions + audio ----------
final = out_dir / "video.mp4"
vf = (f"noise=alls=10:allf=t,vignette=PI/5,"
      f"subtitles={tmp / 'captions.ass'}:fontsdir={ROOT / 'fonts'}")
MAX_BYTES = 90 * 1024 * 1024  # GitHub rejects files over 100 MB
for crf in (26, 30, 34, 38):
    run(["ffmpeg", "-y", "-i", str(tmp / "silent.mp4"), "-i", str(voice), "-i", str(tmp / "bed.wav"),
         "-filter_complex", "[1:a]volume=1.0[v];[2:a]volume=1.0[m];[v][m]amix=inputs=2:duration=first:normalize=0[a]",
         "-vf", vf, "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
         "-maxrate", "6M", "-bufsize", "12M", "-pix_fmt", "yuv420p",
         "-r", str(FPS), "-c:a", "aac", "-b:a", "160k", "-t", f"{dur:.2f}", str(final)])
    size_mb = final.stat().st_size / 1024 / 1024
    print(f"video size at crf {crf}: {size_mb:.1f} MB")
    if final.stat().st_size < MAX_BYTES:
        break

# ---------- 9) thumbnail ----------
meta = ask(
    f"For a YouTube Short about: {topic}\nScript: {script}\nReturn JSON: "
    '{"title":"viral title under 70 characters","thumb_text":"3-4 word punchy thumbnail text",'
    '"description":"2-3 sentence description based only on facts in the script","hashtags":["#HistoryShorts",'
    '"#TrueHistory","#AnimatedHistory","plus 2-3 topic hashtags"]}',
    as_json=True,
)
img = Image.open(pngs[0]).convert("RGB").crop((0, 300, W, 908)).resize((1280, 720))
d = ImageDraw.Draw(img)
f = ImageFont.truetype(FONT_PATH, 110)
lines, line = [], ""
for wd in meta["thumb_text"].split():
    if d.textlength((line + " " + wd).strip(), font=f) > 1150:
        lines.append(line)
        line = wd
    else:
        line = (line + " " + wd).strip()
lines.append(line)
y = 720 - 40 - len(lines) * 125
for ln in lines:
    x = (1280 - d.textlength(ln, font=f)) / 2
    d.text((x, y), ln, font=f, fill=(247, 210, 30), stroke_width=8, stroke_fill=(16, 16, 16))
    y += 125
img.save(out_dir / "thumbnail.jpg", quality=92)

# ---------- 10) metadata + cleanup ----------
meta.update({"topic": topic, "date": TODAY, "video": "video.mp4", "thumbnail": "thumbnail.jpg", "duration_sec": round(dur, 1)})
(out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
used.append(idea["title"])
used_file.write_text(json.dumps(used, ensure_ascii=False, indent=2))
for p in tmp.glob("*"):
    p.unlink()
tmp.rmdir()
print("DONE:", out_dir)
