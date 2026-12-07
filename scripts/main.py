#!/usr/bin/env python3
import os
import sys
import json
import time
import shutil
import random
import datetime
import tempfile
import asyncio
from pathlib import Path

import google.generativeai as genai
import edge_tts
from faster_whisper import WhisperModel
from moviepy import ImageClip, CompositeVideoClip, AudioFileClip
import numpy as np
from PIL import Image
from pydub import AudioSegment

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate_scene import build_svg_scene, render_svg_to_png
from captions import build_captions_from_words
from audio import build_final_audio, generate_ambient_music

# Secret comes ONLY from the environment (GitHub Actions secret). Never hardcode it.
GEMINI_KEY = os.environ.get("GEMINI_API_KEY")
if not GEMINI_KEY:
    raise SystemExit("GEMINI_API_KEY is missing (add it in repo Settings > Secrets > Actions)")

ROOT = Path(os.environ.get("GITHUB_WORKSPACE", Path.cwd()))
VIDEOS_DIR = ROOT / "videos"
DEBUG_DIR = ROOT / "debug"

MODEL_CANDIDATES = [
    "gemini-3.8-flash",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
]

FPS = 30
W, H = 1080, 1920
TTS_VOICE = "en-US-GuyNeural"
WHISPER_MODEL_SIZE = "base"

SYSTEM_PROMPT = """You are a short-form video scriptwriter for YouTube Shorts about TRUE history and real events.
Return STRICT JSON only, no markdown, no backticks. Format:
{
  "title": "string (max 60 chars)",
  "description": "1-2 sentence YouTube description",
  "hashtags": ["#history", "#facts", "#storytime"],
  "scenes": [
    {"text": "exact spoken words", "visual": "detailed visual description"}
  ]
}
Rules:
- Only real, verifiable events. Never invent people, dates or numbers.
- First scene = most dramatic hook.
- 28 to 36 scenes, each scene 1-2 short sentences. Total narration about 80 to 100 seconds.
- Visual MUST enforce: modern indie comic, detailed ink linework, adult cartoon characters with slightly exaggerated realistic proportions, long faces, strong jaws, large hands, long pointed noses, small eyes, heavy eyebrows. Skin with pink blush and freckles. No clown-round noses, no childish look. Fine black ink lines with dense hatching on skin and clothes, fabric folds, hair strands, wood grain, brick. Bold flat colors: cobalt blue, salmon pink, mustard yellow, teal green, burnt orange. Warm salmon key light one side, cool blue shadows the other. Detailed backgrounds filling the frame with depth and haze. Mix of wide, medium, close-up. Keep each character's appearance consistent across scenes.
"""

FACTCHECK_PROMPT = """You are a strict history fact-checker. Check every claim (people, dates, places, numbers, events) in this Short script.
Reply STRICT JSON only:
{"verdict": "VERIFIED" | "FIXED" | "REJECTED", "issues": ["short note per problem"], "texts": ["corrected spoken text for each scene, same order and same count"]}
- VERIFIED: everything is correct. texts = the original texts.
- FIXED: some details were wrong and you corrected them. texts = corrected texts.
- REJECTED: the story is invented, unverifiable or cannot be fixed.
Be conservative: if unsure about a key claim, REJECTED.
"""


def _call_gemini_json(parts, check):
    genai.configure(api_key=GEMINI_KEY)
    for model_name in MODEL_CANDIDATES:
        for attempt in range(4):
            try:
                model = genai.GenerativeModel(model_name)
                response = model.generate_content(
                    parts,
                    generation_config={
                        "response_mime_type": "application/json",
                        "temperature": 0.9 if check is None else 0.2,
                    },
                )
                raw = response.text.strip()
                if raw.startswith("```"):
                    raw = raw.split("```")[1]
                    if raw.startswith("json"):
                        raw = raw[4:]
                    raw = raw.strip()
                data = json.loads(raw)
                if check is None or check(data):
                    print(f"[Gemini] OK avec {model_name}")
                    return data
                print(f"[Gemini] {model_name} retour incomplet, nouvel essai.")
            except Exception as e:
                err = str(e)
                print(f"[Gemini] {model_name} echec (t{attempt+1}): {err[:200]}")
                if "429" in err or "exhausted" in err.lower():
                    time.sleep(min(60, 2 ** attempt * 5))
                else:
                    break
    raise RuntimeError("Aucun modele Gemini n'a produit un JSON valide.")


def generate_script_json(topic_seed: int) -> dict:
    user_prompt = (
        f"Random seed: {topic_seed}. Pick a fresh, surprising TRUE story suitable "
        f"for a dramatic short. Follow the JSON schema exactly."
    )
    return _call_gemini_json(
        [SYSTEM_PROMPT, user_prompt],
        lambda d: "scenes" in d and len(d["scenes"]) >= 5 and all("text" in s and "visual" in s for s in d["scenes"]),
    )


def fact_check(script: dict):
    """Returns (verdict, issues). Applies corrections to script in place when FIXED."""
    payload = json.dumps(
        {"title": script["title"], "texts": [s["text"] for s in script["scenes"]]},
        ensure_ascii=False,
    )
    try:
        res = _call_gemini_json(
            [FACTCHECK_PROMPT, payload],
            lambda d: d.get("verdict") in ("VERIFIED", "FIXED", "REJECTED"),
        )
    except Exception as e:
        print(f"[FactCheck] erreur: {e}")
        return "REJECTED", ["fact-check failed to run"]

    verdict = res["verdict"]
    issues = [str(i) for i in res.get("issues", [])]
    if verdict == "FIXED":
        texts = res.get("texts", [])
        if len(texts) == len(script["scenes"]):
            for sc, t in zip(script["scenes"], texts):
                sc["text"] = str(t)
        else:
            verdict = "REJECTED"
            issues.append("fixed texts did not match scene count")
    return verdict, issues


async def _tts_async(text: str, out_path: str):
    communicate = edge_tts.Communicate(text, TTS_VOICE)
    await communicate.save(out_path)


def synthesize_voice(full_text: str, out_path: str):
    asyncio.run(_tts_async(full_text, out_path))


def transcribe_words(audio_path: str):
    model = WhisperModel(WHISPER_MODEL_SIZE, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(audio_path, word_timestamps=True)
    words = []
    for seg in segments:
        for w in seg.words:
            words.append({"word": w.word.strip(), "start": w.start, "end": w.end})
    return words


def timings_from_voice(script: dict, voice_dur: float):
    """Scene timings that follow the REAL voice length (not Gemini's guesses)."""
    counts = [max(1, len(s["text"].split())) for s in script["scenes"]]
    total = sum(counts)
    t = 0.0
    out = []
    for c in counts:
        d = voice_dur * c / total
        out.append((t, t + d))
        t += d
    out[-1] = (out[-1][0], out[-1][1] + 0.4)
    return out


def apply_film_effects(png_in: Path, png_out: Path):
    img = np.array(Image.open(png_in).convert("RGB")).astype(np.float32)
    grain = np.random.normal(0, 7, img.shape)
    img = img + grain
    h, w = img.shape[:2]
    yy, xx = np.ogrid[:h, :w]
    cy, cx = h / 2, w / 2
    dist = np.sqrt(((xx - cx) / cx) ** 2 + ((yy - cy) / cy) ** 2)
    vignette = np.clip(1.0 - 0.28 * (dist ** 2), 0.55, 1.0)
    img = img * vignette[..., None]
    img[..., 0] *= 1.02
    img[..., 2] *= 0.98
    img = np.clip(img, 0, 255).astype(np.uint8)
    Image.fromarray(img).save(png_out, "PNG")


def render_all_scenes(script: dict, out_dir: Path) -> list:
    out_dir.mkdir(parents=True, exist_ok=True)
    character_refs = {}
    paths = []
    for i, sc in enumerate(script["scenes"]):
        svg = build_svg_scene(sc["visual"], i, character_refs)
        raw_png = out_dir / f"scene_{i:03d}_raw.png"
        final_png = out_dir / f"scene_{i:03d}.png"
        render_svg_to_png(svg, str(raw_png))
        arr = np.array(Image.open(raw_png).convert("RGB"))
        if arr.std() < 5:
            print(f"[Scene {i}] image trop plate, regeneration.")
            svg = build_svg_scene(
                sc["visual"] + " (add much more contrast, details, hatching)",
                i + 1000,
                character_refs,
            )
            render_svg_to_png(svg, str(raw_png))
        apply_film_effects(raw_png, final_png)
        paths.append(final_png)
    return paths


def build_video(scene_pngs, scene_timings, words, voice_path, music_path, out_path, tmp_dir):
    clips = []
    for png, (t_start, t_end) in zip(scene_pngs, scene_timings):
        dur = max(0.5, t_end - t_start)
        clip = ImageClip(str(png)).with_duration(dur).with_start(t_start)
        clip = clip.resized(lambda t, d=dur: 1.0 + 0.05 * (t / d))
        clip = clip.with_position(("center", "center"))
        clips.append(clip)

    total_dur = scene_timings[-1][1]
    base = CompositeVideoClip(clips, size=(W, H)).with_duration(total_dur)

    caption_clips = build_captions_from_words(words, fps=FPS, size=(W, H))
    if caption_clips:
        video = CompositeVideoClip([base] + caption_clips, size=(W, H)).with_duration(total_dur)
    else:
        video = base

    final_seg = build_final_audio(voice_path, music_path, scene_timings)
    final_audio_path = tmp_dir / "final_audio.wav"
    final_seg.export(str(final_audio_path), format="wav")
    audio_clip = AudioFileClip(str(final_audio_path))
    video = video.with_audio(audio_clip)

    video.write_videofile(
        str(out_path),
        fps=FPS,
        codec="libx264",
        audio_codec="aac",
        preset="medium",
        threads=2,
        logger=None,
    )
    return out_path


def make_thumbnail(scene_png: Path, title: str, out_path: Path):
    from PIL import ImageDraw, ImageFont

    img = Image.open(scene_png).convert("RGB").resize((W, H))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 96
        )
    except Exception:
        font = ImageFont.load_default()

    draw.rectangle([0, H - 340, W, H], fill=(0, 0, 0))
    text = title[:40]
    x, y = 60, H - 280
    for dx in (-3, 0, 3):
        for dy in (-3, 0, 3):
            draw.text((x + dx, y + dy), text, font=font, fill=(0, 0, 0))
    draw.text((x, y), text, font=font, fill="#F7D21E")
    img.save(out_path, "JPEG", quality=92)


def main():
    seed = random.randint(0, 10_000_000)
    print(f"[Main] Seed = {seed}")

    script = generate_script_json(seed)
    title = " ".join(str(script.get("title", "History Short")).split())[:60]
    script["title"] = title
    print(f"[Main] Titre : {title}")

    verdict, issues = fact_check(script)
    print(f"[Main] Fact-check : {verdict} {issues}")

    tmp = Path(tempfile.mkdtemp(prefix="shortgen_"))
    DEBUG_DIR.mkdir(exist_ok=True)

    voice_path = tmp / "voice.mp3"
    full_text = " ".join(s["text"] for s in script["scenes"])
    synthesize_voice(full_text, str(voice_path))
    voice_dur = len(AudioSegment.from_file(str(voice_path))) / 1000.0
    print(f"[Main] Voix OK ({voice_dur:.1f}s)")
    shutil.copy(voice_path, DEBUG_DIR / "voice.mp3")

    words = transcribe_words(str(voice_path))
    print(f"[Main] {len(words)} mots transcrits")

    scene_pngs = render_all_scenes(script, tmp / "scenes")
    print(f"[Main] {len(scene_pngs)} scenes render")
    shutil.copytree(tmp / "scenes", DEBUG_DIR / "scenes", dirs_exist_ok=True)

    scene_timings = timings_from_voice(script, voice_dur)

    music_path = tmp / "music.wav"
    generate_ambient_music(str(music_path), duration=scene_timings[-1][1] + 1)
    print("[Main] Musique OK")

    video_path = tmp / "video.mp4"
    build_video(scene_pngs, scene_timings, words, str(voice_path),
                str(music_path), video_path, tmp)
    print(f"[Main] Video : {video_path}")

    thumb_path = tmp / "thumbnail.jpg"
    make_thumbnail(scene_pngs[0], title, thumb_path)

    # Quality gate: fact-check passed + sensible length + enough words transcribed
    publish_ok = (
        verdict in ("VERIFIED", "FIXED")
        and 45 <= voice_dur <= 175
        and len(words) >= 80
    )

    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M")
    folder = VIDEOS_DIR / ts
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(video_path, folder / "video.mp4")
    shutil.copy(thumb_path, folder / "thumbnail.jpg")

    hashtags = [h for h in script.get("hashtags", []) if isinstance(h, str)] or ["#history", "#facts"]
    meta = {
        "title": title,
        "description": str(script.get("description", "")).strip(),
        "hashtags": hashtags,
        "publish_ok": publish_ok,
        "factcheck": {"verdict": verdict, "issues": issues},
        "duration_seconds": round(voice_dur, 1),
    }
    with open(folder / "meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    with open(folder / "script.json", "w", encoding="utf-8") as f:
        json.dump(script, f, ensure_ascii=False, indent=2)

    # Zapier only publishes commits whose message starts with "New Short"
    prefix = "New Short" if publish_ok else "Rejected Short"
    (ROOT / "commit_msg.txt").write_text(f"{prefix}: {title}\n", encoding="utf-8")
    print(f"[Main] Termine ({prefix}).")


if __name__ == "__main__":
    main()
