#!/usr/bin/env python3
"""
2030 3D Engineering Short Planner:
1. Picks an unused, visual 3D engineering / how-it-works topic (or uses INPUT_TOPIC).
2. Writes a 50-60s script (full) or ~15s script (test) and fact-checks it via Gemini.
3. Synthesizes narration with Kokoro-82M (am_michael, fallback am_fenrir) at 24kHz.
4. Extracts word-level timings (words.json) via faster-whisper.
5. Prompts Gemini to write beat-synced Three.js 0.169.0 scene_active.mjs using ToonKit,
   and validates it via headless Chromium (--probe) with automatic repair & built-in fallback.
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
PLAN_DIR = Path(os.getenv("PLAN_DIR", ROOT / "plan_2030"))
PLAN_DIR.mkdir(parents=True, exist_ok=True)
RENDER_JS = ROOT / "pipeline_2030" / "render" / "render_video.mjs"

MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
]

CURATED_TOPICS = [
    ("What If Earth Stopped Spinning for 5 Seconds?", "moving_stadium"),
    ("What If Atmospheric Oxygen Doubled Overnight?", "mass_damper"),
    ("What If the Moon Orbit Twice as Close to Earth?", "suspension_bridge"),
    ("What If All Ocean Salt Disappeared Instantly?", "moving_stadium"),
    ("What If the Sun Turned Off for Exactly 7 Days?", "suspension_bridge"),
    ("What If Earth Had Massive Rings Like Saturn?", "mass_damper"),
    ("What If All Ice on Earth Melted in 1 Minute?", "moving_stadium"),
    ("What If Gravity Became 50 Percent Weaker for a Day?", "mass_damper"),
]


def log(msg: str) -> None:
    print(f"[plan_2030 {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def set_gh_output(key: str, val: str) -> None:
    out_file = os.getenv("GITHUB_OUTPUT")
    if out_file:
        with open(out_file, "a", encoding="utf-8") as f:
            f.write(f"{key}={val}\n")


def load_used_topics() -> list[str]:
    p = ROOT / "pipeline_2030" / "used_topics_2030.json"
    if p.exists():
        try:
            arr = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(arr, list):
                return [str(x) for x in arr]
        except Exception:
            pass
    return []


def call_gemini(client: genai.Client, prompt: str, system: str, json_mode: bool = True) -> Any:
    last_err: Exception | None = None
    for round_idx in range(2):
        for model in MODELS:
            try:
                cfg = types.GenerateContentConfig(
                    system_instruction=system,
                    **({"response_mime_type": "application/json"} if json_mode else {}),
                )
                resp = client.models.generate_content(model=model, contents=prompt, config=cfg)
                txt = (resp.text or "").strip()
                if json_mode:
                    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.I).strip()
                    return json.loads(txt)
                txt = re.sub(r"^```(?:javascript|js|mjs)?\s*|\s*```$", "", txt, flags=re.I).strip()
                return txt
            except Exception as e:
                last_err = e
                log(f"Gemini error ({model}): {str(e)[:180]}")
                time.sleep(2 + round_idx * 3)
    raise RuntimeError(f"All Gemini calls failed: {last_err}")


def pick_topic(used: list[str], forced: str) -> tuple[str, str]:
    if forced.strip():
        t = forced.strip()
        low = t.lower()
        if "stadium" in low or "turf" in low or "grass" in low or "pitch" in low:
            return t, "moving_stadium"
        if "train" in low or "wheel" in low or "rail" in low or "flange" in low:
            return t, "train_wheel"
        if "damper" in low or "skyscraper" in low or "pendulum" in low or "tower" in low:
            return t, "mass_damper"
        return t, "suspension_bridge"

    used_low = {u.lower() for u in used}
    for topic, tpl in CURATED_TOPICS:
        if topic.lower() not in used_low:
            return topic, tpl
    return "", "suspension_bridge"


def generate_script(client: genai.Client, mode: str, topic: str, fallback_tpl: str, used: list[str]) -> dict[str, Any]:
    if mode == "test":
        word_rule = "30 to 35 words total (STRICTLY <= 36 words so spoken duration is ~14 to 15.8 seconds at ~2.15 words/sec)"
        beat_rule = """3 tight visual beats with escalation time counter (total 30-35 words MAX):
- beat_1_hook: Hook 'What if...' question + instantaneous shock result (~10-12 words)
- beat_2_escalation: Time counter '1 MINUTE' escalation and physical mechanism (~11-13 words)
- beat_3_loop: Time counter rewinds and sentence ends incomplete to seamlessly loop with beat 1 (~9-10 words)"""
    else:
        word_rule = "115 to 132 words total (STRICTLY 112-135 words so spoken duration is 50 to 59 seconds at ~2.15 words/sec)"
        beat_rule = """6 progressive escalation beats (total 115-132 words MAX) with time counter escalation:
- beat_1_hook (0-3s): Hook 'What if...' question spoken + on-screen, immediate shocking physical result (~16-18 words, timeLabel: 'FIRST SECOND')
- beat_2_escalation_a: Escalation to '1 MINUTE' - shockwave / thermal / mechanical reaction (~18-22 words, timeLabel: '1 MINUTE')
- beat_3_escalation_b: Escalation to '1 HOUR' - structural cutaway / atmospheric shift (~20-24 words, timeLabel: '1 HOUR')
- beat_4_escalation_c: Escalation to '1 DAY' - planetary / human scale consequences (~20-24 words, timeLabel: '1 DAY')
- beat_5_strangest: Escalation to '1 YEAR' - the strangest / most counter-intuitive scientific phenomenon (~20-24 words, timeLabel: '1 YEAR')
- beat_6_loop: Time counter rewinds inside the story ('REWIND'). MANDATORY SEAMLESS LOOP: this final sentence MUST be grammatically incomplete and perfectly completed by the first word of beat_1_hook! NO outro, no 'subscribe', no sign-off (~18-22 words, timeLabel: 'REWIND')"""

    topic_line = (
        f'Topic MUST be: "{topic}".'
        if topic
        else f"Pick one fascinating 'What If' scientific/engineering scenario NOT in: {json.dumps(used[-40:])}"
    )

    prompt = f"""{topic_line}

Write a high-retention English YouTube Shorts 'What If' educational script.
Target length: {word_rule}.
Structure:
{beat_rule}

Rules:
- Natural, engaging American English spoken narration. No stage directions, no emojis, no hashtags inside narration.
- Every claim must be scientifically correct. Use 'could' or 'would likely' for probabilistic estimates.
- No gore, no real human tragedies or graphic violence.
- MANDATORY SEAMLESS LOOP: The very last sentence of beat_6 MUST end on a natural incomplete phrase (e.g., '...which makes you wonder, exactly', '...which resets everything right back to when') so that when the video restarts, the opening question of beat_1 completes it seamlessly.

Return strict JSON:
{{
  "topic": "short canonical topic name",
  "title": "What If... punchy title <= 58 chars",
  "description": "2 engaging sentences explaining the scientific consequence",
  "hashtags": ["#Shorts", "#WhatIf", "#Science", "#Engineering", "#3DAnimation"],
  "fallbackTemplate": "{fallback_tpl}",
  "beats": [
    {{"id": "beat_1_hook", "text": "...", "timeLabel": "FIRST SECOND", "callout": "SHORT TAG", "arrowColor": "#249ce0"}},
    ...
  ]
}}"""
    data = call_gemini(client, prompt, "You are an expert 3D engineering documentary writer. Output valid JSON only.", json_mode=True)

    # Second pass fact-check & word-count trim
    full_text = " ".join(b["text"] for b in data["beats"])
    fc_prompt = f"""Fact-check this English engineering narration and enforce length ({word_rule}).
Title: {data['title']}
Narration: {full_text}
Return JSON:
{{
  "verdict": "VERIFIED" or "FIXED",
  "notes": "brief verification note",
  "beats": {json.dumps(data['beats'], ensure_ascii=False)}
}}
Only change beat text if a fact is wrong or total words is outside target range."""
    fc = call_gemini(client, fc_prompt, "You are a strict engineering fact-checker. Return valid JSON only.", json_mode=True)
    if fc.get("beats"):
        data["beats"] = fc["beats"]
    data["factcheck"] = {"verdict": fc.get("verdict", "VERIFIED"), "notes": fc.get("notes", "")}

    # Enforce strict word count target so spoken duration always hits 50-60s (full) or 13.5-16.5s (test)
    min_w, max_w = (29, 36) if mode == "test" else (114, 132)
    for adj_try in range(2):
        wc = len(" ".join(b["text"] for b in data["beats"]).split())
        if min_w <= wc <= max_w:
            break
        action = f"EXPAND each beat with concrete 3D engineering details so total is {min_w + 4}-{max_w - 2} words" if wc < min_w else f"TIGHTEN sentences so total is {min_w + 2}-{max_w - 2} words"
        adj_prompt = f"""Current narration is {wc} words, which is outside {min_w}-{max_w} words.
{action}. Keep the exact same {len(data['beats'])} beat IDs and return valid JSON {{"beats": [...]}}.
Current beats:
{json.dumps(data['beats'], indent=2)}"""
        adj = call_gemini(client, adj_prompt, "You are a precise script editor. Output valid JSON only.", json_mode=True)
        if adj.get("beats") and len(adj["beats"]) == len(data["beats"]):
            data["beats"] = adj["beats"]
    return data


def synth_kokoro_voice(script_text: str, out_wav: Path, min_dur: float, max_dur: float, target_dur: float) -> float:
    from kokoro import KPipeline

    pipeline = KPipeline(lang_code="a")
    voice = "am_michael"
    speed = 1.0

    def render_once(sp: float, v: str) -> tuple[np.ndarray, float]:
        chunks = []
        for _, _, audio in pipeline(script_text, voice=v, speed=sp, split_pattern=r"\n+"):
            chunks.append(np.asarray(audio, dtype=np.float32))
        if not chunks:
            raise RuntimeError("Kokoro returned empty audio")
        full = np.concatenate(chunks)
        return full, len(full) / 24000.0

    try:
        audio, dur = render_once(speed, voice)
    except Exception as e:
        log(f"am_michael failed ({e}), trying fallback am_fenrir")
        voice = "am_fenrir"
        audio, dur = render_once(speed, voice)

    log(f"Kokoro pass 1: voice={voice}, speed={speed:.2f}, dur={dur:.2f}s (target {min_dur}..{max_dur}s)")

    for attempt in range(2):
        if min_dur <= dur <= max_dur:
            break
        ratio = dur / target_dur
        speed = float(np.clip(speed * ratio, 0.85, 1.16))
        audio, dur = render_once(speed, voice)
        log(f"Kokoro pass {attempt + 2}: speed={speed:.3f}, dur={dur:.2f}s")

    sf.write(str(out_wav), audio, 24000, subtype="PCM_16")
    if dur > max_dur:
        tempo = min(1.38, max(1.01, dur / target_dur))
        tmp_wav = out_wav.with_name("voice_tmp.wav")
        out_wav.rename(tmp_wav)
        subprocess.run(["ffmpeg", "-y", "-i", str(tmp_wav), "-af", f"atempo={tempo:.3f}", "-ar", "24000", "-ac", "1", str(out_wav)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        tmp_wav.unlink(missing_ok=True)
        dur = float(sf.info(str(out_wav)).duration)
        log(f"Applied ffmpeg atempo={tempo:.3f} -> dur={dur:.2f}s")
    elif dur < min_dur:
        if dur < min_dur - 1.5:
            tempo = max(0.84, min(0.98, dur / (min_dur + 0.5)))
            tmp_wav = out_wav.with_name("voice_tmp.wav")
            out_wav.rename(tmp_wav)
            subprocess.run(["ffmpeg", "-y", "-i", str(tmp_wav), "-af", f"atempo={tempo:.3f}", "-ar", "24000", "-ac", "1", str(out_wav)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            tmp_wav.unlink(missing_ok=True)
            dur = float(sf.info(str(out_wav)).duration)
            log(f"Applied ffmpeg slow atempo={tempo:.3f} -> dur={dur:.2f}s")
        if dur < min_dur:
            # Adjust tempo subtly without silence padding to preserve seamless loop
            tempo = max(0.85, dur / (min_dur + 0.2))
            tmp_wav = out_wav.with_name("voice_tmp.wav")
            out_wav.rename(tmp_wav)
            subprocess.run(["ffmpeg", "-y", "-i", str(tmp_wav), "-af", f"atempo={tempo:.3f}", "-ar", "24000", "-ac", "1", str(out_wav)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            tmp_wav.unlink(missing_ok=True)
            dur = float(sf.info(str(out_wav)).duration)
            log(f"Adjusted tempo for loop alignment -> dur={dur:.2f}s")
    return dur


def extract_word_timings(wav_path: Path, beats: list[dict[str, Any]], total_dur: float) -> tuple[list[dict[str, Any]], list[float]]:
    from faster_whisper import WhisperModel

    model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(str(wav_path), word_timestamps=True, language="en")
    words: list[dict[str, Any]] = []
    for seg in segments:
        for w in getattr(seg, "words", []) or []:
            txt = (w.word or "").strip()
            if txt:
                words.append({"start": round(float(w.start), 3), "end": round(float(w.end), 3), "word": txt})

    if not words:
        # Proportional fallback
        all_tokens = " ".join(b["text"] for b in beats).split()
        step = total_dur / max(1, len(all_tokens))
        words = [{"start": round(i * step, 3), "end": round((i + 0.85) * step, 3), "word": tok} for i, tok in enumerate(all_tokens)]

    # Map each beat's starting word index to exact spoken timestamp
    beat_times: list[float] = []
    cursor = 0
    for b_idx, b in enumerate(beats):
        btokens = b["text"].split()
        if b_idx == 0:
            beat_times.append(0.0)
        else:
            frac = min(len(words) - 1, cursor)
            beat_times.append(round(words[frac]["start"], 2))
        cursor += len(btokens)

    return words, beat_times


def generate_custom_scene(
    client: genai.Client,
    script_data: dict[str, Any],
    beat_times: list[float],
    total_dur: float,
    error_feedback: str = "",
) -> str:
    beats_summary = [
        {"t": beat_times[i] if i < len(beat_times) else 0.0, **b}
        for i, b in enumerate(script_data["beats"])
    ]
    repair_note = f"\nPREVIOUS ATTEMPT ERROR (FIX THIS CAREFULLY):\n{error_feedback}\n" if error_feedback else ""

    prompt = f"""Generate a bespoke, high-detail Three.js 0.169.0 cel-shaded 3D engineering scene module (`scene_active.mjs`) for this YouTube Short.

Topic: {script_data['topic']}
Total duration: {total_dur:.2f} seconds
Timed Beats (each structure MUST appear/animate at its exact `t` when explained!):
{json.dumps(beats_summary, indent=2)}
{repair_note}
Available `ToonKit` API (`kit` passed into `export function createScene(kit, spec)`):
- `const {{ THREE, scene, camera }} = kit;`
- `kit.setupLighting({{ skyTop: '#5eb0e5', skyBottom: '#dcf0ff', shadowExtent: 42 }})`
- `kit.addToonMesh(parent, geometry, colorOrMat, opts)`
  - opts: `{{ tex: 'concrete'|'steel'|'dirt'|'turf'|'asphalt'|'rock'|'hatch', rx: 4, ry: 4, outlineWidth: 0.018, outline: true, edges: true }}`
- `kit.makeIBeam(length, height, width, color, {{ hatchCap: true }})` (great for steel rails/girders with yellow-orange cross-section cut!)
- `kit.makeFlangedWheel(radius, width, rimColor)` (detailed orange/steel flanged wheel with hub & bolts)
- `kit.makeCoilSpring(radius, height, turns, wireR, color)`
- `kit.makeSteelTruss(length, height, width, bays, color)`
- `kit.makeCableCatenary(p1, p2, sag, radius, segments, color)` -> returns `{{ mesh, curve }}`
- `kit.makeWorker(opts)` -> proportional 3D worker with `.setPose('push'|'walk'|'stand', phase)` (NO stick figures!)
- Helper math imported from `/toon_kit.mjs`:
  `import {{ clamp, lerp, smoothstep, appearProgress }} from '/toon_kit.mjs';`

STRICT DESIGN RULES (99.99% fidelity to Zack D. Films / Build-It-Yourself 3D Shorts):
1. Return ONLY valid ES module JavaScript exporting `export function createScene(kit, spec)`. No markdown fences, no commentary.
2. Always include a concrete or ground/water base (`y = 0` or `-0.5`) so nothing floats in empty void.
3. Use bright readable cel-shaded colors: steel `#687887` or `#eb7134`, concrete `#d0c9ba`, grass `#3aa832`, teal `#3fb594`, gold `#ebad28`, blue `#3988b8`. Never pitch-black materials.
4. Keep focal 3D geometry in the upper-middle 62% of the 9:16 portrait screen (because subtitles appear at 73% screen height!).
5. `update(t)` MUST be 100% stateless/deterministic from `t` (NEVER use incremental `camera.position.lerp(target, 0.05)`! Always compute `camera.position.set(...)` and `camera.lookAt(...)` directly from `t` using `lerp` + `smoothstep(t0, t1, t)`). Keep base ground/environment always visible at scale 1.
6. NEVER create giant solid opaque `BoxGeometry` hulls/walls larger than 3.5 units covering or hiding the mechanism, and NEVER move `camera.position` closer than 9 units from `camLook` or inside any mesh (`camera.position.y >= 1.8`, `z >= 6.0` or safe exterior orbit)! Use open steel trusses (`kit.makeSteelTruss`), `kit.makeBogieAssembly()`, `kit.makeIBeam(..., {{ hatchCap: true }})`, `kit.makeFlangedWheel`, `kit.makeCoilSpring`, and `kit.makeWorker` so moving engineering parts are 100% exposed!
7. For `arrows`, keep `worldFrom` -> `worldTo` spanning 1.8 to 3.4 units horizontally or diagonally PERPENDICULAR to the camera view (never along the camera Z ray).
SEAMLESS LOOP: camera position, look target and every object at t = totalDur must equal their state at t = 0.
7. `createScene` must return:
   `{{ update(t, totalDur) {{ ... }}, getHUD(t, totalDur) {{ return {{ callouts, arrows, sparks }}; }} }}`
   - `callouts`: `[{{ start, end, worldPos: [x,y,z], offsetX: 0.18, offsetY: -0.14, label: 'SHORT LABEL' }}]`
   - `arrows`: `[{{ start, end, worldFrom: [x,y,z], worldTo: [x,y,z], color: '#249ce0' or '#44d644' }}]`
   - `sparks`: `[{{ start, end, worldPos: [x,y,z], count: 10 }}]`"""

    return call_gemini(
        client,
        prompt,
        "You are an expert Three.js 0.169.0 3D technical illustrator. Output pure valid ES module JS code only.",
        json_mode=False,
    )


def run_chromium_probe(work_dir: Path, three_dir: Path | None = None) -> tuple[bool, str]:
    cmd = ["node", str(RENDER_JS), "--work-dir", str(work_dir), "--probe"]
    if three_dir:
        cmd.extend(["--three-dir", str(three_dir)])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    out = (proc.stdout + "\n" + proc.stderr).strip()
    log(f"Probe exit={proc.returncode}: {out[-400:]}")
    return proc.returncode == 0, out


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--use-wav", default="")
    ap.add_argument("--use-words", default="")
    ap.add_argument("--three-dir", default="")
    args = ap.parse_args()

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is required")

    mode = os.getenv("INPUT_MODE", "full").strip().lower()
    if mode not in ("full", "test"):
        mode = "full"
    forced_topic = os.getenv("INPUT_TOPIC", "").strip()
    publish_flag = os.getenv("INPUT_PUBLISH", "true").strip().lower() == "true" and mode != "test"

    min_dur, max_dur, target_dur = (13.0, 16.5, 14.8) if mode == "test" else (50.0, 60.0, 55.5)

    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(api_version='v1beta'))
    used = load_used_topics()
    picked_topic, fallback_tpl = pick_topic(used, forced_topic)
    log(f"Mode={mode} | Picked topic='{picked_topic}' | fallback='{fallback_tpl}'")

    script_data = generate_script(client, mode, picked_topic, fallback_tpl, used)
    full_narration = " ".join(b["text"].strip() for b in script_data["beats"])
    log(f"Title='{script_data['title']}' | Words={len(full_narration.split())}")

    voice_wav = PLAN_DIR / "voice.wav"
    if args.use_wav:
        import shutil
        shutil.copy2(args.use_wav, voice_wav)
        words = json.loads(Path(args.use_words).read_text(encoding="utf-8"))
        info = sf.info(str(voice_wav))
        dur = float(info.duration)
        # Re-map beat_times proportionally across provided wav
        beat_times = [round((i / max(1, len(script_data["beats"]))) * dur * 0.88, 2) for i in range(len(script_data["beats"]))]
    else:
        dur = synth_kokoro_voice(full_narration, voice_wav, min_dur, max_dur, target_dur)
        words, beat_times = extract_word_timings(voice_wav, script_data["beats"], dur)

    (PLAN_DIR / "words.json").write_text(json.dumps(words, indent=2), encoding="utf-8")

    spec: dict[str, Any] = {
        "width": 1080,
        "height": 1920,
        "fps": 30,
        "duration": round(dur, 2),
        "totalFrames": int(round(dur * 30)),
        "sceneMode": "custom",
        "fallbackTemplate": script_data.get("fallbackTemplate", fallback_tpl),
        "beatTimes": beat_times,
        "beats": script_data["beats"],
        "words": words,
        "sfxEvents": [{"t": round(max(0.2, dur - 1.2), 2), "kind": "ding"}],
    }

    three_dir = Path(args.three_dir) if args.three_dir else None
    exact_builtin_topics = {
        "how stadiums roll out real grass pitches",
        "how train wheels turn curves without steering",
        "how suspension bridges stop twisting in wind",
        "how skyscrapers stop swaying with a 700-ton pendulum",
    }
    prefer_builtin = picked_topic.strip().lower() in exact_builtin_topics
    custom_ok = False
    err_fb = ""
    if prefer_builtin:
        log(f"Using high-detail builtin 3D assembly '{spec['fallbackTemplate']}' for '{picked_topic}'")
    else:
        for attempt in range(3):
            log(f"Generating custom 3D scene_active.mjs (attempt {attempt + 1}/3)...")
            js_code = generate_custom_scene(client, script_data, beat_times, dur, err_fb)
            (PLAN_DIR / "scene_active.mjs").write_text(js_code, encoding="utf-8")
            (PLAN_DIR / "story_spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
            ok, probe_out = run_chromium_probe(PLAN_DIR, three_dir)
            if ok:
                custom_ok = True
                log("Custom 3D scene validated by headless Chromium!")
                break
            err_fb = probe_out[-1200:]
    if not custom_ok and picked_topic.strip().lower().startswith("what if"):
        raise RuntimeError("Custom 3D scene failed: builtin templates do not match a What If topic")
    if not custom_ok:
        log(f"Custom scene fell back to high-detail builtin template '{spec['fallbackTemplate']}'")
        spec["sceneMode"] = "builtin"
        (PLAN_DIR / "story_spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
        ok, probe_out = run_chromium_probe(PLAN_DIR, three_dir)
        if not ok:
            raise RuntimeError(f"Even builtin probe failed: {probe_out}")

    meta_draft = {
        "topic": script_data["topic"],
        "title": script_data["title"][:60],
        "description": script_data["description"],
        "hashtags": script_data.get("hashtags", ["#Shorts", "#Engineering", "#3DAnimation", "#HowItWorks", "#Science"])[:5],
        "factcheck": script_data.get("factcheck", {}),
        "mode": mode,
        "publish_ok": publish_flag,
        "duration_seconds": round(dur, 2),
    }
    (PLAN_DIR / "meta_draft.json").write_text(json.dumps(meta_draft, indent=2, ensure_ascii=False), encoding="utf-8")

    chunks = [0, 1, 2, 3] if mode == "test" else [0, 1, 2, 3, 4, 5, 6, 7]
    set_gh_output("ok", "true")
    set_gh_output("chunks", json.dumps(chunks))
    set_gh_output("total_chunks", str(len(chunks)))
    set_gh_output("title", meta_draft["title"])
    set_gh_output("duration_seconds", f"{dur:.2f}")
    log(f"Plan complete! dur={dur:.2f}s | sceneMode={spec['sceneMode']} | chunks={chunks}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
