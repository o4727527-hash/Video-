#!/usr/bin/env python3
"""Daily Short pipeline: Gemini script -> fact-check -> voice -> 3D stickman engine -> QA -> commit."""
import os
import re
import sys
import json
import time
import shutil
import random
import asyncio
import datetime
import subprocess
import tempfile
from pathlib import Path

import google.generativeai as genai
import edge_tts
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_video import render_video
from audio import generate_ambient_music
from engine.rasterizer import warmup
from engine.compose import render_scene_frame
from engine.validation import (VALID_WORLDS, VALID_ACTIONS, VALID_CAMERAS,
                               VALID_TRANSITIONS, VALID_GRAPHICS)

# Secret comes ONLY from the environment (GitHub Actions secret). Never hardcode it.
GEMINI_KEY = os.environ.get("GEMINI_API_KEY")

ROOT = Path(os.environ.get("GITHUB_WORKSPACE", Path.cwd()))
VIDEOS_DIR = ROOT / "videos"
DEBUG_DIR = ROOT / "debug"

MODEL_CANDIDATES = ["gemini-3.8-flash", "gemini-2.5-flash", "gemini-2.5-flash-lite"]
TTS_VOICE = "en-US-GuyNeural"
XFADE = 0.30  # must match T in render_video._compose
HATS = ["cap", "beanie", "helmet", "tophat"]
HAND_PROPS = ["box", "wheel", "flag", "baton"]
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")

SYSTEM_PROMPT = f"""You are a short-form video scriptwriter AND director for YouTube Shorts about TRUE history and real events.
The video is rendered by a 3D stickman engine, so you describe each scene with the engine's vocabulary.
Return STRICT JSON only, no markdown. Format:
{{
  "title": "max 60 chars",
  "description": "1-2 sentence YouTube description",
  "hashtags": ["#history", "#facts", "#storytime"],
  "cast": [{{"id": "hero", "color": "#FA8072", "hat": "cap", "prop": "flag"}}],
  "scenes": [
    {{"text": "1-2 short spoken sentences",
      "world": "harbor_night",
      "characters": [{{"id": "hero", "action": "sneak", "from": [-1.0, 0, 1.5], "to": [1.2, 0, 0.5]}}],
      "camera": {{"move": "push_in"}},
      "graphics": [{{"type": "date_stamp", "text": "May 13, 1862"}}],
      "transition": "fade"}}
  ]
}}
Rules:
- Only real, verifiable events. Never invent people, dates or numbers.
- 24 to 32 scenes; total narration about 80 to 100 seconds. First scene = dramatic hook.
- cast: 1 to 4 recurring characters. Keep each id, color, hat and prop the same in every scene. Use distinct colors from: #FA8072 #2E4A9E #E0AD01 #1F7A7A #CC5500 #8E44AD. hat is one of {HATS} or null; prop is one of {HAND_PROPS} or null.
- world is one of {sorted(VALID_WORLDS)}. Pick the world that best matches each scene's location and era (e.g. battlefield/wwii_trench for wars, castle/palace/medieval_village for kings, pyramid_site/desert for Egypt, ocean_ship_deck/harbor_night for sea stories, courtroom/prison for law, lab/space_station for science). Change worlds when the story changes place.
- action is one of {sorted(VALID_ACTIONS)}. Moving actions (walk, run, sneak) need from != to; all others use from == to. Positions are meters: x in [-3,3], y always 0, z in [-3,2].
- camera.move is one of {sorted(VALID_CAMERAS)}. Vary camera moves between scenes.
- graphics (optional, 0-2 per scene) type is one of {sorted(VALID_GRAPHICS)}; date_stamp/lower_third need "text", counter needs numeric "value". Use date_stamp for the year/place in the first scenes, lower_third to name people, counter for real numbers.
- transition is one of {sorted(VALID_TRANSITIONS)}.
"""

FACTCHECK_PROMPT = """You are a strict history fact-checker. Check every claim (people, dates, places, numbers, events) in this Short script.
Reply STRICT JSON only:
{"verdict": "VERIFIED" | "FIXED" | "REJECTED", "issues": ["short note per problem"], "texts": ["corrected spoken text for each scene, same order and same count"]}
- VERIFIED: everything is correct. texts = the original texts.
- FIXED: some details were wrong and you corrected them. texts = corrected texts.
- REJECTED: the story is invented, unverifiable or cannot be fixed.
Be conservative: if unsure about a key claim, REJECTED.
"""


def _call_gemini_json(parts, check, temperature):
    genai.configure(api_key=GEMINI_KEY)
    for model_name in MODEL_CANDIDATES:
        for attempt in range(4):
            try:
                model = genai.GenerativeModel(model_name)
                response = model.generate_content(
                    parts,
                    generation_config={"response_mime_type": "application/json",
                                       "temperature": temperature},
                )
                raw = response.text.strip()
                if raw.startswith("```"):
                    raw = raw.split("```")[1]
                    if raw.startswith("json"):
                        raw = raw[4:]
                    raw = raw.strip()
                data = json.loads(raw)
                if check(data):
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


def generate_script_json(seed):
    user_prompt = (f"Random seed: {seed}. Pick a fresh, surprising TRUE story suitable "
                   f"for a dramatic short. Follow the JSON schema exactly.")
    return _call_gemini_json(
        [SYSTEM_PROMPT, user_prompt],
        lambda d: isinstance(d.get("scenes"), list) and len(d["scenes"]) >= 5
        and all(isinstance(s, dict) and s.get("text") for s in d["scenes"]),
        0.9,
    )


def fact_check(script):
    payload = json.dumps({"title": script["title"],
                          "texts": [s["text"] for s in script["scenes"]]}, ensure_ascii=False)
    try:
        res = _call_gemini_json([FACTCHECK_PROMPT, payload],
                                lambda d: d.get("verdict") in ("VERIFIED", "FIXED", "REJECTED"), 0.2)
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


async def _tts_async(text, out_path):
    await edge_tts.Communicate(text, TTS_VOICE).save(out_path)


def synthesize_voice(text, out_path):
    asyncio.run(_tts_async(text, out_path))


def probe_duration(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                   "-of", "default=noprint_wrappers=1:nokey=1", str(path)])
    return float(out.decode().strip())


def _vec(v, default):
    try:
        x, y, z = [float(a) for a in v]
        return [float(np.clip(x, -4, 4)), 0.0, float(np.clip(z, -4, 3))]
    except Exception:
        return list(default)


def _clean_graphics(gfx):
    out = []
    for g in gfx or []:
        if not isinstance(g, dict):
            continue
        g = dict(g)
        if g.get("type") == "counter":
            try:
                g["value"] = float(g.get("value", 100))
            except Exception:
                g["value"] = 100
        elif g.get("type") in ("date_stamp", "lower_third"):
            g["text"] = str(g.get("text", ""))[:40]
        out.append(g)
    return out[:2]


def build_scene_list(script, voice_dur):
    """Engine scene list whose timing follows the REAL voice length.
    Each scene except the last is extended by XFADE so cross-fades don't shorten the video."""
    cast = {}
    for c in script.get("cast", []) or []:
        if isinstance(c, dict) and c.get("id"):
            cast[str(c["id"])] = c

    scenes_in = script["scenes"]
    counts = [max(1, len(s["text"].split())) for s in scenes_in]
    total = float(sum(counts))
    n = len(scenes_in)
    t = 0.0
    out = []
    for i, (sc, cnt) in enumerate(zip(scenes_in, counts)):
        d = voice_dur * cnt / total
        if i == n - 1:
            d += 0.4
        chars = []
        for j, ch in enumerate((sc.get("characters") or [])[:3]):
            if not isinstance(ch, dict):
                continue
            base = cast.get(str(ch.get("id")), {})
            color = base.get("color", ch.get("color", "#FA8072"))
            hat = base.get("hat", ch.get("hat"))
            prop = base.get("prop", ch.get("prop"))
            chars.append({
                "id": str(ch.get("id", f"c{j}")),
                "color": color if isinstance(color, str) and HEX.match(color) else "#FA8072",
                "hat": hat if hat in HATS else None,
                "prop": prop if prop in HAND_PROPS else None,
                "action": ch.get("action", "idle"),
                "from": _vec(ch.get("from"), [0, 0, 0]),
                "to": _vec(ch.get("to"), ch.get("from") or [0, 0, 0]),
            })
        if not chars:
            chars = [{"id": "hero", "color": "#FA8072", "hat": None, "prop": None,
                      "action": "talk", "from": [0, 0, 0], "to": [0, 0, 0]}]
        cam = sc.get("camera") if isinstance(sc.get("camera"), dict) else {}
        out.append({
            "start": t,
            "end": t + d + (XFADE if i < n - 1 else 0.0),
            "text": sc["text"],
            "world": sc.get("world", "default"),
            "characters": chars,
            "props": [],
            "camera": {"move": cam.get("move", "push_in")},
            "graphics": _clean_graphics(sc.get("graphics")),
            "transition": sc.get("transition", "fade"),
        })
        t += d
    return out


MAX_VIDEO_MB = 90  # GitHub rejects files over 100 MB


def video_mb(path):
    return os.path.getsize(path) / 1e6


def shrink_if_needed(path):
    """Safety net: re-encode harder if the file is still too big for GitHub."""
    if video_mb(path) <= MAX_VIDEO_MB:
        return
    tmp = str(path) + ".small.mp4"
    subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path),
                           "-c:v", "libx264", "-preset", "medium", "-crf", "30",
                           "-maxrate", "2000k", "-bufsize", "4000k", "-c:a", "copy",
                           "-movflags", "+faststart", tmp])
    os.replace(tmp, str(path))


def make_thumbnail(scene, title, out_path):
    frame = render_scene_frame(scene, 1.0, 720, 1280)
    img = Image.fromarray(frame).resize((1080, 1920), Image.LANCZOS)
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 96)
    except Exception:
        font = ImageFont.load_default()
    draw.rectangle([0, 1920 - 340, 1080, 1920], fill=(0, 0, 0))
    x, y = 60, 1920 - 280
    for dx in (-3, 0, 3):
        for dy in (-3, 0, 3):
            draw.text((x + dx, y + dy), title[:40], font=font, fill=(0, 0, 0))
    draw.text((x, y), title[:40], font=font, fill="#F7D21E")
    img.save(out_path, "JPEG", quality=92)


def main():
    if not GEMINI_KEY:
        raise SystemExit("GEMINI_API_KEY is missing (add it in repo Settings > Secrets > Actions)")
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
    synthesize_voice(" ".join(s["text"] for s in script["scenes"]), str(voice_path))
    voice_dur = probe_duration(voice_path)
    print(f"[Main] Voix OK ({voice_dur:.1f}s)")
    shutil.copy(voice_path, DEBUG_DIR / "voice.mp3")

    scenes = build_scene_list(script, voice_dur)
    (DEBUG_DIR / "scenes.json").write_text(json.dumps(scenes, indent=1), encoding="utf-8")

    music_path = tmp / "music.wav"
    generate_ambient_music(str(music_path), duration=voice_dur + 2)

    warmup()
    t0 = time.time()
    video_path = tmp / "video.mp4"
    qa = render_video(scenes, str(voice_path), str(music_path), str(video_path))
    print(f"[Main] Rendu 3D : {time.time() - t0:.0f}s, QA={qa}")
    shrink_if_needed(video_path)
    print(f"[Main] Taille video : {video_mb(video_path):.1f} MB")
    shutil.copy(video_path, DEBUG_DIR / "video.mp4")

    thumb_path = tmp / "thumbnail.jpg"
    make_thumbnail(scenes[0], title, thumb_path)

    failed_ratio = len(qa["failed_scenes"]) / max(1, len(scenes))
    publish_ok = (verdict in ("VERIFIED", "FIXED")
                  and 45 <= voice_dur <= 175
                  and qa["score"] >= 70
                  and failed_ratio <= 0.25
                  and video_mb(video_path) <= MAX_VIDEO_MB)

    ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M")
    folder = VIDEOS_DIR / ts
    folder.mkdir(parents=True, exist_ok=True)
    # The big video file goes to a GitHub Release (not into git history, so the repo never bloats).
    # Only small files (meta.json, script.json) are committed.
    tag = f"short-{ts}"
    repo = os.environ.get("GITHUB_REPOSITORY", "o4727527-hash/Video-")
    video_url = None
    if publish_ok:
        rel_dir = ROOT / "release_out"
        rel_dir.mkdir(exist_ok=True)
        shutil.copy(video_path, rel_dir / "video.mp4")
        (ROOT / "release_tag.txt").write_text(tag, encoding="utf-8")
        video_url = f"https://github.com/{repo}/releases/download/{tag}/video.mp4"
    shutil.copy(thumb_path, DEBUG_DIR / "thumbnail.jpg")

    hashtags = [h for h in script.get("hashtags", []) if isinstance(h, str)] or ["#history", "#facts"]
    meta = {
        "title": title,
        "description": str(script.get("description", "")).strip(),
        "hashtags": hashtags,
        "publish_ok": publish_ok,
        "qa_score": round(qa["score"], 1),
        "factcheck": {"verdict": verdict, "issues": issues},
        "duration_seconds": round(voice_dur, 1),
        "video_url": video_url,
        "release_tag": tag if publish_ok else None,
    }
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")

    prefix = "New Short" if publish_ok else "Rejected Short"
    (ROOT / "commit_msg.txt").write_text(f"{prefix}: {title}\n", encoding="utf-8")
    print(f"[Main] Termine ({prefix}).")


if __name__ == "__main__":
    main()
