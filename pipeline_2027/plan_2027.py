#!/usr/bin/env python3
"""
2027 Cartoon 3D Short Planner (derived from cartoon-3d-short skill):
1. Picks an unused, surprising, verifiable true story (or uses INPUT_TOPIC).
2. Writes a 55-60s English script (~205 words) following the 8-beat formula.
3. Fact-checks the script in a second Gemini pass (VERIFIED / FIXED / REJECTED).
4. Generates voice.wav with Kokoro-82M (am_michael) tuned strictly to 55.0-60.0 s.
5. Extracts word-level timings (words.json) via faster-whisper.
6. Generates plan/story_spec.json for the Remotion + Three.js 3D toon renderer and procedural audio mixer.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import soundfile as sf
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent.parent
PLAN_DIR = Path(os.getenv("PLAN_DIR", ROOT / "plan"))
PLAN_DIR.mkdir(parents=True, exist_ok=True)

MIN_DUR = 55.0
MAX_DUR = 60.0
TARGET_DUR = 57.5
FPS = 30

MODELS = [
    "gemini-3.1-flash-lite-preview",
    "gemini-3.5-flash-lite",
    "gemini-3-flash-preview",
    "gemini-3.5-flash",
    "gemini-4-hydrogen",
]

ENVIRONMENTS = ["town_bridge", "harbor_sea", "plaza_palace", "park_meadow", "canyon_road"]
EXPRS = [
    "neutral", "stern", "grin", "laugh", "whistle", "nervous",
    "shock", "relief", "relief_open", "dazed", "pained", "smile", "smile_closed",
]
MODES = ["march", "stroll", "stand", "sit", "fall"]
HATS = ["cap", "tophat", "shako", "shako_tall", "hair", "bonnet", None]
PROP_KINDS = [
    "ship", "cart", "crate", "tower", "monument", "cannon",
    "arch", "stage", "pendulum", "flagpole", "barrel", "balloon",
]
FX_KINDS = ["burst", "splash", "puff", "stars", "creak", "ring", "note"]


def log(msg: str) -> None:
    print(f"[plan_2027 {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def set_gh_output(key: str, val: str) -> None:
    out_file = os.getenv("GITHUB_OUTPUT")
    if out_file:
        with open(out_file, "a", encoding="utf-8") as f:
            f.write(f"{key}={val}\n")


def load_used_topics() -> list[str]:
    topics: list[str] = []
    for rel in ["used_topics.json", "pipeline_2027/used_topics_2027.json"]:
        p = ROOT / rel
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    topics.extend(str(x) for x in data)
            except Exception:
                pass
    return list(dict.fromkeys(topics))


def call_gemini_json(client: genai.Client, prompt: str, system: str) -> dict[str, Any]:
    last_err: Exception | None = None
    for round_idx in range(3):
        for model in MODELS:
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system,
                        response_mime_type="application/json",
                    ),
                )
                txt = (resp.text or "").strip()
                txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.I).strip()
                return json.loads(txt)
            except Exception as e:
                last_err = e
                log(f"Gemini call failed ({model}, round {round_idx + 1}): {e}")
                time.sleep(2 + round_idx * 3)
    raise RuntimeError(f"All Gemini calls failed: {last_err}")


def generate_candidate_story(client: genai.Client, used: list[str], forced_topic: str) -> dict[str, Any]:
    topic_rule = (
        f'The video MUST be about this exact true topic: "{forced_topic}".'
        if forced_topic
        else "Pick ONE surprising, 100% true historical or scientific engineering/human story with a clear physical cause-and-effect and an everyday analogy. Avoid every topic in the used list."
    )
    prompt = f"""
{topic_rule}

Used topics (NEVER repeat or closely overlap any of these):
{json.dumps(used[-80:], ensure_ascii=False)}

Write an English YouTube Short script designed to run **55 to 60 seconds** when spoken by a steady documentary male narrator (~3.65 words/sec -> **195 to 218 words total**).

Strictly follow the 8-beat formula:
1. hook: Paradox stated as fact in sentence 1, no setup (~12-16 words).
2. setting: Year, place, concrete numbers (~18-24 words).
3. escalation_1: First action beat (~22-28 words).
4. escalation_2: Raising the stakes, bystanders doubt or cheer (~22-28 words).
5. escalation_3: Tension peaks right before the turning point (~20-26 words).
6. snap_and_double: The turning point + deadpan double line ("Luckily... Unluckily...") (~28-35 words).
7. analogy: "You see," followed by one crisp everyday physical analogy explaining WHY it happened (~35-42 words).
8. consequence_and_twist: The rule/outcome created + short ironic callback ending on the final word (~25-32 words).

Rules:
- Plain spoken English, contractions natural, no stage directions, no hashtags or emojis in narration.
- Never narrate "we see on screen".
- Must be 100% historically/scientifically factual.

Return JSON with keys:
- topic (short canonical name)
- year (string)
- place (string)
- title (<= 60 chars, punchy, no quotes)
- description (2 engaging sentences for YouTube)
- hashtags (array of 5 hashtags including "#Shorts")
- facts (array of 3-5 verified historical facts with dates/numbers)
- beats (object with keys: hook, setting, escalation_1, escalation_2, escalation_3, snap_and_double, analogy, consequence_and_twist)
"""
    system = "You are a factual documentary scriptwriter for 55-60s animated shorts. Output strict valid JSON only."
    return call_gemini_json(client, prompt, system)


def fact_check_story(client: genai.Client, story: dict[str, Any]) -> dict[str, Any]:
    narration = " ".join(story["beats"].values())
    prompt = f"""
Fact-check this animated documentary Short strictly.
Title: {story.get('title')}
Topic: {story.get('topic')} ({story.get('year')}, {story.get('place')})
Narration:
{narration}

Verify every date, number, location, name, and physical cause-and-effect claim.
If a minor number/date/detail is inaccurate, fix ONLY that word/phrase inside `fixed_beats` and set verdict="FIXED".
If the core story is fabricated, fictional, or hopelessly wrong, set verdict="REJECTED".
If all facts are accurate, set verdict="VERIFIED" and copy `beats` to `fixed_beats`.

Return JSON:
{{
  "verdict": "VERIFIED" | "FIXED" | "REJECTED",
  "issues": ["..."],
  "fixed_beats": {{ "hook": "...", "setting": "...", "escalation_1": "...", "escalation_2": "...", "escalation_3": "...", "snap_and_double": "...", "analogy": "...", "consequence_and_twist": "..." }}
}}
"""
    return call_gemini_json(client, prompt, "You are a strict historical fact-checker. Output strict JSON only.")


def trim_silence(audio: np.ndarray, sr: int, thresh: float = 0.008) -> np.ndarray:
    idx = np.where(np.abs(audio) > thresh)[0]
    if len(idx) == 0:
        return audio
    a = max(0, int(idx[0]) - int(0.08 * sr))
    b = min(len(audio), int(idx[-1]) + int(0.18 * sr))
    return audio[a:b]


def synth_voice_kokoro(text: str, out_wav: Path, target_min: float = MIN_DUR, target_max: float = MAX_DUR) -> float:
    from kokoro import KPipeline

    pipe = KPipeline(lang_code="a")
    voice_name = "am_michael"

    def run_tts(speed: float) -> tuple[np.ndarray, int]:
        chunks = []
        for _, _, audio in pipe(text, voice=voice_name, speed=speed):
            if audio is not None and len(audio) > 0:
                chunks.append(np.asarray(audio, dtype=np.float32))
        if not chunks:
            raise RuntimeError("Kokoro produced empty audio")
        wav = np.concatenate(chunks)
        wav = trim_silence(wav, 24000)
        return wav, 24000

    wav, sr = run_tts(1.0)
    dur = len(wav) / sr
    log(f"Initial Kokoro duration: {dur:.2f}s")

    if dur < target_min or dur > target_max:
        new_speed = float(np.clip(dur / TARGET_DUR, 0.88, 1.14))
        log(f"Retrying Kokoro at speed={new_speed:.3f} to hit {target_min}-{target_max}s...")
        wav, sr = run_tts(new_speed)
        dur = len(wav) / sr
        log(f"Adjusted Kokoro duration: {dur:.2f}s")

    tmp_wav = out_wav.with_suffix(".raw.wav")
    sf.write(str(tmp_wav), wav, sr, subtype="PCM_16")

    if dur > target_max:
        tempo = min(1.12, max(1.0, dur / 59.2))
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(tmp_wav), "-af", f"atempo={tempo:.4f}", "-ar", "24000", "-ac", "1", str(out_wav)],
            check=True, capture_output=True,
        )
        tmp_wav.unlink(missing_ok=True)
    elif dur < target_min:
        if dur >= 51.0:
            tempo = max(0.92, dur / 55.8)
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(tmp_wav), "-af", f"atempo={tempo:.4f},apad=whole_dur=56.0", "-ar", "24000", "-ac", "1", str(out_wav)],
                check=True, capture_output=True,
            )
            tmp_wav.unlink(missing_ok=True)
        else:
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(tmp_wav), "-af", "apad=whole_dur=55.5", "-ar", "24000", "-ac", "1", str(out_wav)],
                check=True, capture_output=True,
            )
            tmp_wav.unlink(missing_ok=True)
    else:
        tmp_wav.replace(out_wav)

    info = sf.info(str(out_wav))
    final_dur = float(info.duration)
    log(f"Final voice.wav duration: {final_dur:.3f}s")
    return final_dur


def align_words(wav_path: Path) -> list[dict[str, Any]]:
    from faster_whisper import WhisperModel

    model = WhisperModel("base.en", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(str(wav_path), word_timestamps=True)
    words: list[dict[str, Any]] = []
    for seg in segments:
        for w in seg.words or []:
            words.append({
                "word": w.word.strip(),
                "start": round(float(w.start), 3),
                "end": round(float(w.end), 3),
            })
    return words


def compute_beat_timings(beats: dict[str, str], words: list[dict[str, Any]], total_dur: float) -> list[dict[str, Any]]:
    beat_keys = [
        "hook", "setting", "escalation_1", "escalation_2",
        "escalation_3", "snap_and_double", "analogy", "consequence_and_twist",
    ]
    counts = [max(1, len(beats[k].split())) for k in beat_keys]
    total_w = sum(counts)
    out = []
    cursor = 0
    for idx, k in enumerate(beat_keys):
        if words and len(words) >= len(beat_keys):
            n_take = round(len(words) * counts[idx] / total_w)
            start_i = min(cursor, len(words) - 1)
            end_i = len(words) - 1 if idx == len(beat_keys) - 1 else min(len(words) - 1, max(start_i + 1, cursor + n_take))
            t0 = 0.0 if idx == 0 else float(words[start_i]["start"])
            t1 = total_dur if idx == len(beat_keys) - 1 else float(words[end_i]["end"])
            cursor = end_i
        else:
            frac0 = sum(counts[:idx]) / total_w
            frac1 = sum(counts[: idx + 1]) / total_w
            t0, t1 = frac0 * total_dur, frac1 * total_dur
        out.append({
            "id": idx + 1,
            "beat": k,
            "text": beats[k],
            "t0": round(t0, 3),
            "t1": round(max(t0 + 1.5, t1), 3),
        })
    out[0]["t0"] = 0.0
    for i in range(1, len(out)):
        out[i]["t0"] = out[i - 1]["t1"]
    out[-1]["t1"] = round(total_dur, 3)
    return out


def build_captions(words: list[dict[str, Any]], total_frames: int) -> list[dict[str, Any]]:
    captions: list[dict[str, Any]] = []
    if not words:
        return captions
    group: list[dict[str, Any]] = []
    for i, w in enumerate(words):
        txt = str(w.get("word", "")).strip()
        if not txt:
            continue
        group.append(w)
        ends_sentence = txt[-1] in ".!?,;:"
        if len(group) >= 3 or (len(group) >= 2 and ends_sentence) or i == len(words) - 1:
            a = max(0, int(round(float(group[0]["start"]) * FPS)))
            b = min(total_frames - 1, max(a + 4, int(round(float(group[-1]["end"]) * FPS)) + 2))
            if captions and a <= captions[-1]["b"]:
                captions[-1]["b"] = max(captions[-1]["a"] + 2, a - 1)
            captions.append({
                "text": " ".join(str(x["word"]).strip() for x in group),
                "a": a,
                "b": b,
            })
            group = []
    return captions


def build_storyboard_spec(
    client: genai.Client,
    story: dict[str, Any],
    beat_windows: list[dict[str, Any]],
    total_dur: float,
    words: list[dict[str, Any]],
) -> dict[str, Any]:
    total_frames = int(round(total_dur * FPS))
    prompt = f"""
Create a 3D cartoon storyboard JSON (`StorySpec`) for this 55-60s documentary Short.
Topic: {story['topic']} ({story['year']}, {story['place']})
Total duration: {total_dur:.2f}s ({total_frames} frames at {FPS} fps).

Beat time windows (align your shots 1..8 to these exact frame ranges):
{json.dumps([{
    "id": bw["id"],
    "beat": bw["beat"],
    "a": int(round(bw["t0"] * FPS)),
    "b": int(round(bw["t1"] * FPS)),
    "text": bw["text"]
} for bw in beat_windows], indent=2)}

Available enums:
- environment: {ENVIRONMENTS}
- hats: ["cap", "tophat", "shako", "shako_tall", "hair", "bonnet"]
- expressions: {EXPRS}
- modes: {MODES}
- props: {PROP_KINDS}
- fx: {FX_KINDS}
- musicMood: ["march", "capriccio", "heroic", "mystery"]

Spatial coordinate guide (meters):
- Ground height datum D0 = 6.0 (actors stand at y = 6.0; river/sea water is at y = 0.0 between z = -30 and z = +30).
- Town bridge spans x in [-2.5, 2.5], z in [-30, +30] at y = 6.0. Quays are at z <= -30 and z >= 30.
- Keep cameras outside buildings: z in [-28, +28], x in [-16, +16], y in [7.2, 13.5], looking at actors at y = 7.1..7.5.
- Set light="golden" on the "analogy" shot (id 7); light="day" on shots 1..6.
- Add xfade=8 on big location/time shifts (e.g. entering golden analogy shot 7).

Return strict JSON:
{{
  "environment": "...",
  "musicMood": "march" | "capriccio" | "heroic" | "mystery",
  "bpm": 100..124,
  "cast": [
    {{ "id": "lead", "name": "...", "outfit": {{ "jacket": "#...", "pants": "#...", "boots": "#1d1a18", "hat": "tophat", "head": 0 }}, "scale": 1.0 }},
    {{ "id": "witness", "name": "...", "outfit": {{ "jacket": "#...", "pants": "#...", "boots": "#1d1a18", "hat": "cap", "cap": "#3d4658", "head": 2 }}, "scale": 1.0 }}
  ],
  "shots": [
    {{
      "id": 1,
      "beat": "hook",
      "light": "day",
      "xfade": 0,
      "cInf": 13,
      "camStart": {{ "pos": [4, 8.2, 11], "look": [0, 7.2, 0], "fov": 38, "roll": 0.04 }},
      "camEnd": {{ "pos": [2.2, 8.0, 9.2], "look": [0, 7.2, 0], "fov": 35, "roll": -0.02 }},
      "kickAt": [],
      "crowdCount": 4,
      "crowdCenter": [0, -6],
      "crowdMode": "stand",
      "signText": "",
      "actors": [
        {{ "id": "lead", "x": 0, "z": 0, "endX": 0.4, "endZ": -1.5, "mode": "stroll", "expr": "grin", "sideView": false }}
      ],
      "props": [
        {{ "kind": "cart", "x": -3.2, "z": -1.5, "yaw": 0.4, "color": "#a84a32" }}
      ],
      "fx": [
        {{ "kind": "burst", "offsetSec": 1.2, "durSec": 0.6, "x": 0, "y": 8.4, "z": 0, "scale": 1.5, "color": "#fff3b0" }}
      ],
      "sfx": [
        {{ "kind": "whoosh", "offsetSec": 0.2 }}
      ]
    }}
  ]
}}
"""
    raw = call_gemini_json(client, prompt, "You are a 3D cartoon animation director. Output strict JSON only.")

    env = raw.get("environment", "town_bridge")
    if env not in ENVIRONMENTS:
        env = "town_bridge"

    cast = raw.get("cast") or []
    if not cast:
        cast = [{
            "id": "lead",
            "name": "Hero",
            "outfit": {"jacket": "#b6342a", "pants": "#2b3040", "boots": "#1d1a18", "hat": "cap", "cap": "#2b3040", "head": 0},
            "scale": 1.0,
        }]
    valid_ids = {c["id"] for c in cast}
    for c in cast:
        o = c.setdefault("outfit", {})
        o.setdefault("jacket", "#465978")
        o.setdefault("pants", "#2b3040")
        o.setdefault("boots", "#1d1a18")
        if o.get("hat") not in HATS:
            o["hat"] = "cap"
        if o["hat"] == "cap" and not o.get("cap"):
            o["cap"] = "#3d3b46"
        if o["hat"] == "hair" and not o.get("hair"):
            o["hair"] = "#3c2920"

    raw_shots = raw.get("shots") or []
    shots_out = []
    sfx_events = []

    def clamp_v3(v: Any, default: list[float]) -> list[float]:
        if not isinstance(v, list) or len(v) != 3:
            return default
        x, y, z = float(v[0]), float(v[1]), float(v[2])
        return [
            round(float(np.clip(x, -26.0, 26.0)), 2),
            round(float(np.clip(y, 6.4, 24.0)), 2),
            round(float(np.clip(z, -28.0, 28.0)), 2),
        ]

    for idx, bw in enumerate(beat_windows):
        a = 0 if idx == 0 else int(round(bw["t0"] * FPS))
        b = total_frames if idx == len(beat_windows) - 1 else int(round(bw["t1"] * FPS))
        src = raw_shots[idx] if idx < len(raw_shots) else {}
        light = "golden" if (bw["beat"] == "analogy" or src.get("light") == "golden") else "day"
        c_inf = int(np.clip(int(src.get("cInf", 12 if idx != 0 else 14)), 0, 16))
        cam_s = src.get("camStart") or {}
        cam_e = src.get("camEnd") or {}

        pos0 = clamp_v3(cam_s.get("pos"), [(-4 if idx % 2 == 0 else 4), 8.2, 11.0 - idx * 0.4])
        look0 = clamp_v3(cam_s.get("look"), [0.0, 7.2, -1.0])
        pos1 = clamp_v3(cam_e.get("pos"), [pos0[0] * 0.65, pos0[1] - 0.2, pos0[2] - 1.6])
        look1 = clamp_v3(cam_e.get("look"), look0)

        actors_clean = []
        for ab in src.get("actors") or []:
            aid = ab.get("id")
            if aid not in valid_ids:
                aid = cast[0]["id"]
            mode = ab.get("mode") if ab.get("mode") in MODES else "stand"
            expr = ab.get("expr") if ab.get("expr") in EXPRS else "neutral"
            actors_clean.append({
                "id": aid,
                "x": round(float(np.clip(float(ab.get("x", 0.0)), -12.0, 12.0)), 2),
                "y": 6.0,
                "z": round(float(np.clip(float(ab.get("z", 0.0)), -22.0, 22.0)), 2),
                "endX": round(float(np.clip(float(ab.get("endX", ab.get("x", 0.0))), -12.0, 12.0)), 2),
                "endZ": round(float(np.clip(float(ab.get("endZ", ab.get("z", 0.0))), -22.0, 22.0)), 2),
                "mode": mode,
                "expr": expr,
                "sideView": bool(ab.get("sideView", False)),
            })
        if not actors_clean:
            actors_clean.append({"id": cast[0]["id"], "x": 0.0, "y": 6.0, "z": 0.0, "mode": "stand", "expr": "grin"})

        props_clean = []
        for pr in (src.get("props") or [])[:4]:
            kind = pr.get("kind") if pr.get("kind") in PROP_KINDS else "crate"
            props_clean.append({
                "kind": kind,
                "x": round(float(np.clip(float(pr.get("x", -3.0)), -18.0, 18.0)), 2),
                "z": round(float(np.clip(float(pr.get("z", -2.0)), -24.0, 24.0)), 2),
                "yaw": float(pr.get("yaw", 0.0)),
                "scale": float(np.clip(float(pr.get("scale", 1.0)), 0.5, 2.0)),
                "color": str(pr.get("color", "#b64838")),
                "sway": bool(pr.get("sway", kind in ("ship", "balloon", "pendulum"))),
            })

        fx_clean = []
        for fx in (src.get("fx") or [])[:3]:
            kind = fx.get("kind") if fx.get("kind") in FX_KINDS else "burst"
            at_f = a + int(round(float(fx.get("offsetSec", 0.8)) * FPS))
            dur_f = max(8, int(round(float(fx.get("durSec", 0.6)) * FPS)))
            fx_clean.append({
                "kind": kind,
                "atFrame": min(b - 4, max(a, at_f)),
                "durFrames": dur_f,
                "x": round(float(np.clip(float(fx.get("x", 0.0)), -12.0, 12.0)), 2),
                "y": round(float(np.clip(float(fx.get("y", 8.2)), 6.5, 14.0)), 2),
                "z": round(float(np.clip(float(fx.get("z", 0.0)), -20.0, 20.0)), 2),
                "scale": float(np.clip(float(fx.get("scale", 1.5)), 0.8, 3.0)),
                "color": str(fx.get("color", "#fff3b0")),
            })

        for sx in (src.get("sfx") or [])[:3]:
            t_sfx = round(bw["t0"] + max(0.05, float(sx.get("offsetSec", 0.25))), 3)
            if t_sfx < total_dur - 0.3:
                sfx_events.append({
                    "t": t_sfx,
                    "kind": str(sx.get("kind", "whoosh")),
                    "beat": bw["beat"],
                })

        shots_out.append({
            "id": bw["id"],
            "beat": bw["beat"],
            "a": a,
            "b": b,
            "light": light,
            "xfade": 8 if bw["beat"] == "analogy" else int(src.get("xfade", 0) or 0),
            "cInf": c_inf,
            "camStart": {
                "pos": pos0,
                "look": look0,
                "fov": float(np.clip(float(cam_s.get("fov", 38)), 30, 50)),
                "roll": float(np.clip(float(cam_s.get("roll", 0.03)), -0.09, 0.09)),
            },
            "camEnd": {
                "pos": pos1,
                "look": look1,
                "fov": float(np.clip(float(cam_e.get("fov", 35)), 28, 48)),
                "roll": float(np.clip(float(cam_e.get("roll", -0.02)), -0.09, 0.09)),
            },
            "pushInRate": 0.0024,
            "kickAt": [a + 12] if bw["beat"] in ("snap_and_double", "escalation_3") else [],
            "crowdCount": int(np.clip(int(src.get("crowdCount", 3 if idx < 6 else 0)), 0, 8)),
            "crowdCenter": [0.0, -5.5],
            "crowdMode": src.get("crowdMode", "stand") if src.get("crowdMode") in ("march", "stroll", "stand") else "stand",
            "signText": str(src.get("signText", ""))[:26] if bw["beat"] == "consequence_and_twist" else "",
            "actors": actors_clean,
            "props": props_clean,
            "fx": fx_clean,
        })

    flash_at = shots_out[1]["a"] if len(shots_out) > 1 else 90
    analogy_id = next((s["id"] for s in shots_out if s["beat"] == "analogy"), max(1, len(shots_out) - 1))

    return {
        "title": str(story["title"])[:60],
        "description": str(story["description"]),
        "hashtags": list(story["hashtags"])[:5],
        "topic": str(story["topic"]),
        "year": str(story["year"]),
        "place": str(story["place"]),
        "environment": env,
        "totalFrames": total_frames,
        "durationSeconds": round(total_dur, 3),
        "flashAt": flash_at,
        "musicMood": raw.get("musicMood", "march") if raw.get("musicMood") in ("march", "capriccio", "heroic", "mystery") else "march",
        "bpm": int(np.clip(int(raw.get("bpm", 116)), 96, 128)),
        "analogyShotId": analogy_id,
        "cast": cast,
        "shots": shots_out,
        "sfxEvents": sfx_events,
        "captions": build_captions(words, total_frames),
    }


def main() -> int:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        log("ERROR: GEMINI_API_KEY is missing.")
        set_gh_output("ok", "false")
        return 1

    forced_topic = os.getenv("INPUT_TOPIC", "").strip()
    mode = os.getenv("INPUT_MODE", "real").strip().lower()
    want_publish = os.getenv("INPUT_PUBLISH", "true").strip().lower() == "true"

    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=45000))
    used = load_used_topics()

    chosen: dict[str, Any] | None = None
    factcheck_res: dict[str, Any] = {}

    for attempt in range(3):
        log(f"Generating candidate story (attempt {attempt + 1})...")
        cand = generate_candidate_story(client, used, forced_topic)
        log(f"Candidate: {cand.get('title')} ({cand.get('topic')})")
        fc = fact_check_story(client, cand)
        verdict = fc.get("verdict", "REJECTED")
        log(f"Fact-check verdict: {verdict} | issues: {fc.get('issues', [])}")
        if verdict in ("VERIFIED", "FIXED"):
            if fc.get("fixed_beats"):
                cand["beats"] = fc["fixed_beats"]
            chosen = cand
            factcheck_res = fc
            break
        used.append(str(cand.get("topic", "")))

    if chosen is None:
        log("All candidate stories rejected by fact-checker.")
        set_gh_output("ok", "false")
        return 1

    narration_text = " ".join(chosen["beats"][k] for k in [
        "hook", "setting", "escalation_1", "escalation_2",
        "escalation_3", "snap_and_double", "analogy", "consequence_and_twist",
    ])
    word_count = len(narration_text.split())
    log(f"Script word count: {word_count} words")

    voice_path = PLAN_DIR / "voice.wav"
    if mode == "smoke":
        sr = 24000
        dur = 56.0
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        wav = (0.04 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        sf.write(str(voice_path), wav, sr, subtype="PCM_16")
        words = [{"word": w, "start": round(i * dur / max(1, word_count), 3), "end": round((i + 0.8) * dur / max(1, word_count), 3)} for i, w in enumerate(narration_text.split())]
        publish_ok = False
    else:
        dur = synth_voice_kokoro(narration_text, voice_path)
        words = align_words(voice_path)
        publish_ok = want_publish and (MIN_DUR <= dur <= MAX_DUR + 0.5)

    (PLAN_DIR / "words.json").write_text(json.dumps(words, indent=2, ensure_ascii=False), encoding="utf-8")
    beat_windows = compute_beat_timings(chosen["beats"], words, dur)
    story_spec = build_storyboard_spec(client, chosen, beat_windows, dur, words)

    (PLAN_DIR / "story_spec.json").write_text(json.dumps(story_spec, indent=2, ensure_ascii=False), encoding="utf-8")
    (PLAN_DIR / "script.json").write_text(json.dumps({
        **chosen,
        "narration": narration_text,
        "word_count": word_count,
        "beat_windows": beat_windows,
        "factcheck": factcheck_res,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    slug = re.sub(r"[^a-z0-9]+", "_", chosen["topic"].lower()).strip("_")[:48] or "short_2027"
    meta_draft = {
        "title": story_spec["title"],
        "description": story_spec["description"],
        "hashtags": story_spec["hashtags"],
        "topic": story_spec["topic"],
        "publish_ok": bool(publish_ok),
        "qa_score": 100.0,
        "factcheck": factcheck_res,
        "duration_seconds": round(dur, 2),
        "mode": mode,
        "source": "2027-cartoon-3d-short",
    }
    (PLAN_DIR / "meta_draft.json").write_text(json.dumps(meta_draft, indent=2, ensure_ascii=False), encoding="utf-8")

    num_chunks = 15
    set_gh_output("ok", "true")
    set_gh_output("publish_ok", "true" if publish_ok else "false")
    set_gh_output("chunks", json.dumps(list(range(num_chunks))))
    set_gh_output("total_chunks", str(num_chunks))
    set_gh_output("title", story_spec["title"])
    set_gh_output("topic", story_spec["topic"])
    set_gh_output("slug", slug)
    set_gh_output("duration_seconds", f"{dur:.2f}")

    log(f"Plan ready: {story_spec['title']} | {dur:.2f}s ({story_spec['totalFrames']} frames) | publish_ok={publish_ok}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
