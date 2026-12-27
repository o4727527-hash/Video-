#!/usr/bin/env python3
"""
2030 "What If" educational English Shorts Planner (1080x1920, full 50-60s / test ~13-17.5s):
1. Picks an unused safe educational "What if ..." topic (or uses INPUT_TOPIC).
2. Writes a 6-beat What-If script (full: 114-132 words; test: 29-36 words) with
   per-claim sources and hedging, fact-checked via Gemini; hard word/source gates
   fail BEFORE render.
3. Synthesizes narration with Kokoro-82M (am_michael, fallback am_fenrir) at 24kHz;
   speed/atempo kept natural (0.92-1.10); no opening silence; trailing silence <=0.12s.
4. Whisper supplies WORD TIMINGS ONLY; reference script text replaces every word so
   subtitles never show ASR mishearings; corrected words.json written.
5. build_storyboard() writes plan_2030/storyboard.json (per-shot camera/motion/arrows/
   sfx/visualGoal) BEFORE render and merges shots[] into story_spec.json; camera loop
   closure enforced (last camera pose == first).
6. Prompts Gemini for a beat-synced Three.js 0.169.0 scene_active.mjs using ToonKit,
   validates via headless Chromium (--probe) with automatic repair & built-in fallback.

Immutable contract preserved (see immutable_inventory.md): env keys, GH output keys
(ok/chunks/total_chunks/title/duration_seconds), chunk lists, file names, voice codecs,
and the test-mode no-publish flag are unchanged.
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

ROOT = Path(__file__).resolve().parent.parent
PLAN_DIR = Path(os.getenv("PLAN_DIR", ROOT / "plan_2030"))
PLAN_DIR.mkdir(parents=True, exist_ok=True)
RENDER_JS = ROOT / "pipeline_2030" / "render" / "render_video.mjs"

# Working Gemini chain for script/scene generation (runtime fallback order; the
# multimodal vision chain lives in qa_2030.py per its own spec).
MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
]

# Safe educational "What if" topics: science / space / earth / human body / engineering.
# Tuple shape (topic, fallbackTemplate) preserved; fallbackTemplate values resolve to
# BUILTIN_SCENES keys; "what_if" is the generic What-If scene added in scenes_builtin.mjs.
CURATED_TOPICS = [
    ("What if Earth stopped spinning for 5 seconds?", "what_if"),
    ("What if the Moon disappeared tomorrow?", "what_if"),
    ("What if the Sun went out for 10 seconds?", "what_if"),
    ("What if all the oceans froze instantly?", "what_if"),
    ("What if your heart stopped for 10 seconds?", "what_if"),
    ("What if ants were human-sized?", "what_if"),
    ("What if Earth's gravity doubled for one minute?", "mass_damper"),
    ("What if you could see ultraviolet light?", "what_if"),
    ("What if a submarine sank to the deepest ocean point?", "what_if"),
    ("What if an elevator cable snapped in free fall?", "what_if"),
    ("What if trees could walk?", "moving_stadium"),
    ("What if lightning hit every city at once?", "what_if"),
    ("What if the Amazon rainforest vanished in one day?", "what_if"),
    ("What if you fell into space without a suit for 10 seconds?", "what_if"),
]

# Visual goal vocabulary allowed inside storyboard shots[].visualGoal.
VISUAL_GOALS = {
    "hook", "crossSection", "explode", "zoom", "beforeAfter",
    "humanScale", "counter", "surprise", "loopReturn",
}

SAFE_AREA = {"leftPct": 6, "rightPct": 6, "topPct": 12, "bottomPct": 22}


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


def _gemini_client():
    # Lazy import: module must remain importable where the SDK / weights are absent.
    from google import genai
    from google.genai import types
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is required")
    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(api_version="v1beta"))
    return client, types


def call_gemini(client: Any, prompt: str, system: str, json_mode: bool = True) -> Any:
    from google.genai import types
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
        # Extended keyword routing for the What-If catalog (old engineering keys kept
        # so a forced legacy topic still maps to a template).
        if any(k in low for k in ("stadium", "turf", "grass", "pitch", "tree", "forest")):
            return t, "moving_stadium"
        if any(k in low for k in ("train", "wheel", "rail", "flange")):
            return t, "train_wheel"
        if any(k in low for k in ("damper", "skyscraper", "pendulum", "tower", "gravity")):
            return t, "mass_damper"
        if any(k in low for k in ("bridge", "dam", "canal", "lock", "coaster")):
            return t, "suspension_bridge"
        return t, "what_if"
    used_low = {u.lower() for u in used}
    for topic, tpl in CURATED_TOPICS:
        if topic.lower() not in used_low:
            return topic, tpl
    return "", "what_if"


_FORBIDDEN_CLOSING = re.compile(
    r"(thanks for watching|follow for more|subscribe|like and|hit the bell|"
    r"see you next|don'?t forget to (like|subscribe)|comment below)",
    re.I,
)


def _clean_beats(raw_beats: list[dict[str, Any]], mode: str) -> list[dict[str, Any]]:
    """Normalize beat fields; keep existing beat ids when provided."""
    out: list[dict[str, Any]] = []
    default_labels = (
        ["FIRST SECOND", "AFTER 1 MINUTE", "AFTER 1 DAY", "MECHANISM", "SURPRISE END", "LOOP FRAGMENT"]
        if mode != "test"
        else ["FIRST SECOND", "MECHANISM", "RESULT"]
    )
    for i, b in enumerate(raw_beats or []):
        text = str(b.get("text", "")).strip()
        text = _FORBIDDEN_CLOSING.sub("", text).strip()
        sources = b.get("sources") or []
        clean_sources = []
        for s in sources:
            if isinstance(s, dict) and s.get("url"):
                clean_sources.append({"claim": str(s.get("claim", "")), "url": str(s["url"])})
        conf = str(b.get("confidence", "")).strip().lower()
        if conf not in ("fact", "hedged"):
            conf = "hedged" if re.search(r"\b(could|would|may|might|likely|probably|maybe)\b", text, re.I) else "fact"
        out.append({
            "id": str(b.get("id", f"beat_{i + 1}")),
            "text": text,
            "callout": str(b.get("callout", "")).upper()[:28],
            "arrowColor": str(b.get("arrowColor", "#249ce0")),
            "timeLabel": str(b.get("timeLabel", default_labels[min(i, len(default_labels) - 1)])).upper(),
            "sources": clean_sources,
            "confidence": conf,
        })
    return out


def _numeric_claims(beats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Beat entries that contain a main numeric/quantitative claim."""
    flagged = []
    for b in beats:
        nums = re.findall(r"\d+(?:[.,]\d+)?\s*(?:percent|%|tons?|km|km/h|m/s|meters?|metres?|"
                          r"seconds?|minutes?|hours?|days?|years?|feet|miles?|kg|watts?|celsius|°C)",
                          b["text"], re.I)
        if nums and not b["sources"]:
            flagged.append({"beat": b["id"], "text": b["text"][:160], "numbers": nums})
    return flagged


def generate_script(client: Any, mode: str, topic: str, fallback_tpl: str, used: list[str]) -> dict[str, Any]:
    if mode == "test":
        word_rule = "29 to 36 words total (STRICTLY <= 36 words so spoken duration is ~13 to 17.5 seconds)"
        beat_rule = """3 tight What-If visual beats (29-36 words MAX):
- beat_1_hook: shocking What-if question + immediate weighted result image (~10-12 words), timeLabel "FIRST SECOND"
- beat_2_mechanism: the science mechanism behind it (~11-13 words), timeLabel "MECHANISM"
- beat_3_result: short result beat that ends on an incomplete fragment the opener can finish (~8-10 words), timeLabel "RESULT" """
        min_w, max_w = 29, 36
    else:
        word_rule = "114 to 132 words total (STRICTLY 114-132 words so spoken duration is 50 to 60 seconds)"
        beat_rule = """6 progressive What-If escalation beats (114-132 words MAX):
- beat_1_hook (0-3s): the shocking "What if" question plus a one-line weighted result image; timeLabel "FIRST SECOND"
- beat_2_escalation_1: what changes in the FIRST SECOND / after one minute; timeLabel "AFTER 1 MINUTE"
- beat_3_escalation_2: what changes AFTER 1 DAY at scale; timeLabel "AFTER 1 DAY"
- beat_4_mechanism: the real science mechanism (section / parts / physics); timeLabel "MECHANISM"
- beat_5_surprise: the strangest / least-known result near the end (~48-54s); timeLabel "SURPRISE END"
- beat_6_loop_fragment: an intentionally incomplete closing fragment whose meaning is completed by the opening question when the loop wraps; it MUST NOT stand alone as a finished sentence; timeLabel "LOOP FRAGMENT" """
        min_w, max_w = 114, 132
    topic_line = (
        f'Topic MUST be: "{topic}".'
        if topic
        else f"Pick one safe educational What-if science/space/earth/human-body/engineering topic NOT in: {json.dumps(used[-40:])}"
    )
    prompt = f"""{topic_line}
Write an American-English YouTube Shorts science explainer in the punchy What-if educational style (hook question, time escalation, mechanism, surprise, loop fragment).
Target length: {word_rule}.
Structure:
{beat_rule}
Hard style rules:
- The FIRST spoken sentence MUST begin with the literal words "What if ".
- Natural crisp American English. No stage directions, no emojis, no hashtags inside narration.
- FORBIDDEN closing lines: "thanks for watching", "follow for more", "like and subscribe", "comment below", any call-to-action. There is NO end-card CTA.
- Every quantitative claim (numbers, distances, forces, temperatures, counts) MUST be supported by a source entry in that beat's "sources": [{{"claim": "...", "url": "https://..."}}] using a credible public reference (NASA, NOAA, USGS, WHO, Encyclopaedia/Britannica, university or official organization pages).
- Uncertain or counterfactual claims MUST be hedged with could / would / may / might / likely, and marked "confidence": "hedged". Established facts use "confidence": "fact".
- beat_6_loop_fragment must trail off mid-thought (e.g. "and that is when you realize the planet we...") so the opening question completes it on the loop.
- Descriptions/title/hashtags are English; title <= 58 chars.
Return strict JSON:
{{
  "topic": "canonical topic name",
  "hookTitle": "short 'WHAT IF ...' hook line shown on screen in 0-3s",
  "title": "punchy YouTube Shorts title <= 58 chars",
  "description": "2 engaging English sentences",
  "hashtags": ["#Shorts", "#WhatIf", "#Science", "#Space", "#Education"],
  "fallbackTemplate": "{fallback_tpl}",
  "openingFragment": "the exact opening sentence fragment of beat_1_hook",
  "closingFragment": "the exact trailing fragment of beat_6_loop_fragment",
  "unsupported_claims": [],
  "beats": [
    {{"id": "beat_1_hook", "text": "...", "callout": "SHORT TAG", "arrowColor": "#249ce0",
      "timeLabel": "FIRST SECOND", "confidence": "fact",
      "sources": [{{"claim": "...", "url": "https://..."}}]}}
  ]
}}"""
    data = call_gemini(client, prompt, "You are an expert English science Shorts writer and fact-checker. Output valid JSON only.", json_mode=True)
    data["beats"] = _clean_beats(data.get("beats", []), mode)

    # Second pass: scientific verification + hedging + word-count trim.
    full_text = " ".join(b["text"] for b in data["beats"])
    fc_prompt = f"""Fact-check this English What-if science narration and enforce length ({word_rule}).
Title: {data.get('title','')}
Narration beats: {json.dumps(data['beats'], ensure_ascii=False)}
Requirements:
1. Keep EVERY numeric claim with at least one sources entry (claim+url). If you cannot support a number, remove the number or hedge it with could/would/may and list it in unsupported_claims.
2. Counterfactual What-if effects that are not directly measured must use could/would/may and confidence "hedged".
3. Return the same beat ids.
Return JSON:
{{
  "verdict": "VERIFIED" or "FIXED",
  "notes": "brief verification note",
  "unsupported_claims": ["claim that lacks a reliable source"],
  "beats": [ ...same beat objects with sources... ]
}}
Only change beat text if a fact is wrong, a source is missing, or total words are outside the target range."""
    fc = call_gemini(client, fc_prompt, "You are a strict science fact-checker with web knowledge. Return valid JSON only.", json_mode=True)
    if fc.get("beats"):
        data["beats"] = _clean_beats(fc["beats"], mode)
    data["factcheck"] = {
        "verdict": fc.get("verdict", "VERIFIED"),
        "notes": fc.get("notes", ""),
        "unsupported_claims": list(fc.get("unsupported_claims", []) or []),
    }

    # Hard word-count gate: after at most two trim/expand attempts, fail BEFORE render.
    for adj_try in range(2):
        wc = len(" ".join(b["text"] for b in data["beats"]).split())
        if min_w <= wc <= max_w:
            break
        action = (
            f"EXPAND beats with concrete science details so total is {min_w + 4}-{max_w - 2} words"
            if wc < min_w
            else f"TIGHTEN sentences so total is {min_w + 2}-{max_w - 2} words"
        )
        adj_prompt = f"""Current narration is {wc} words, outside {min_w}-{max_w} words.
{action}. Keep the exact same {len(data['beats'])} beat ids, keep every sources array, and return JSON {{"beats": [...]}}.
Current beats:
{json.dumps(data['beats'], indent=2, ensure_ascii=False)}"""
        adj = call_gemini(client, adj_prompt, "You are a precise script editor. Output valid JSON only.", json_mode=True)
        if adj.get("beats") and len(adj["beats"]) == len(data["beats"]):
            data["beats"] = _clean_beats(adj["beats"], mode)

    wc = len(" ".join(b["text"] for b in data["beats"]).split())
    if not (min_w <= wc <= max_w):
        reason = f"word_count_out_of_range: {wc} words outside {min_w}-{max_w} after 2 edit attempts"
        (PLAN_DIR / "meta_draft.json").write_text(json.dumps({
            "mode": mode,
            "publish_ok": False,
            "publishBlockedReason": reason,
            "word_count": wc,
            "word_range": [min_w, max_w],
        }, indent=2), encoding="utf-8")
        raise RuntimeError(f"PLAN GATE FAILED: {reason}. Failing before render to avoid wasted chunk jobs.")

    # Source gate: central numeric claims without support block publishing.
    unsupported = list(data["factcheck"].get("unsupported_claims", []) or [])
    unsupported += [f"{x['beat']}: {x['numbers']}" for x in _numeric_claims(data["beats"])]
    data["factcheck"]["unsupported_claims"] = unsupported
    central = [u for u in unsupported if u]
    if central and mode != "test":
        reason = "unsupported_central_claims: " + "; ".join(str(u)[:200] for u in central[:6])
        (PLAN_DIR / "meta_draft.json").write_text(json.dumps({
            "mode": mode,
            "publish_ok": False,
            "publishBlockedReason": reason,
            "factcheck": data["factcheck"],
        }, indent=2, ensure_ascii=False), encoding="utf-8")
        raise RuntimeError(f"PLAN GATE FAILED: {reason}. Failing before render.")

    if not str(data.get("hookTitle", "")).strip():
        data["hookTitle"] = topic if topic else data["title"]
    if not str(data.get("openingFragment", "")).strip():
        data["openingFragment"] = data["beats"][0]["text"]
    if not str(data.get("closingFragment", "")).strip():
        data["closingFragment"] = data["beats"][-1]["text"]
    return data


def synth_kokoro_voice(script_text: str, out_wav: Path, min_dur: float, max_dur: float, target_dur: float) -> tuple[float, dict[str, Any]]:
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline
    pipeline = KPipeline(lang_code="a")
    voice = "am_michael"
    speed = 1.0
    atempo_applied: float | None = None
    tail_pad_s = 0.0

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
        # Natural-speed band only; harsh stretching (0.85-1.16) removed per spec.
        speed = float(np.clip(speed * ratio, 0.94, 1.08))
        audio, dur = render_once(speed, voice)
        log(f"Kokoro pass {attempt + 2}: speed={speed:.3f}, dur={dur:.2f}s")
    sf.write(str(out_wav), audio, 24000, subtype="PCM_16")

    # ffmpeg atempo stays inside the gentle 0.92-1.10 band; no slowdown below 0.92.
    if dur > max_dur:
        tempo = min(1.10, max(1.01, dur / target_dur))
        tmp_wav = out_wav.with_name("voice_tmp.wav")
        out_wav.rename(tmp_wav)
        subprocess.run(["ffmpeg", "-y", "-i", str(tmp_wav), "-af", f"atempo={tempo:.3f}",
                        "-ar", "24000", "-ac", "1", str(out_wav)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        tmp_wav.unlink(missing_ok=True)
        dur = float(sf.info(str(out_wav)).duration)
        atempo_applied = round(tempo, 4)
        log(f"Applied gentle ffmpeg atempo={tempo:.3f} -> dur={dur:.2f}s")
    elif dur < min_dur:
        # Mild pull-down only (>=0.92); no harsh slow tempo.
        tempo = max(0.92, min(0.99, dur / (min_dur + 0.4)))
        if tempo < 0.985:
            tmp_wav = out_wav.with_name("voice_tmp.wav")
            out_wav.rename(tmp_wav)
            subprocess.run(["ffmpeg", "-y", "-i", str(tmp_wav), "-af", f"atempo={tempo:.3f}",
                            "-ar", "24000", "-ac", "1", str(out_wav)],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            tmp_wav.unlink(missing_ok=True)
            dur = float(sf.info(str(out_wav)).duration)
            atempo_applied = round(tempo, 4)
            log(f"Applied gentle slow atempo={tempo:.3f} -> dur={dur:.2f}s")
        # Opening leading silence removed; trailing silence capped at 0.12s total.
        if dur < min_dur:
            import numpy as _np
            cur, _ = sf.read(str(out_wav), dtype="float32")
            pad_s = min(0.12, max(0.0, min_dur - dur))
            tail_pad_s = pad_s
            if pad_s > 0.005:
                pad = _np.zeros(int(pad_s * 24000), dtype="float32")
                cur = _np.concatenate([cur, pad])
                sf.write(str(out_wav), cur, 24000, subtype="PCM_16")
                dur = len(cur) / 24000.0
                log(f"Added capped tail silence +{pad_s:.3f}s -> dur={dur:.2f}s")

    metrics = {
        "voice": voice,
        "speed": round(speed, 4),
        "atempo_applied": atempo_applied,
        "duration_s": round(dur, 3),
        "target_dur": target_dur,
        "min_dur": min_dur,
        "max_dur": max_dur,
        "trailing_silence_s": round(tail_pad_s, 3),
        "opening_silence_s": 0.0,
        "sample_rate": 24000,
    }
    (PLAN_DIR / "voice_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return dur, metrics


def _reference_tokens(beats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flatten beat narration into reference tokens carrying beat index and raw text."""
    tokens: list[dict[str, Any]] = []
    for bi, b in enumerate(beats):
        for tok in b["text"].split():
            tokens.append({"beat": bi, "text": tok})
    return tokens


def extract_word_timings(wav_path: Path, beats: list[dict[str, Any]], total_dur: float) -> tuple[list[dict[str, Any]], list[float]]:
    """Whisper provides timings ONLY; reference script text replaces ASR words.

    Simple sequential alignment: walk whisper tokens and reference tokens together;
    if whisper has fewer tokens, distribute reference timestamps proportionally inside
    each whisper span; if transcription fails entirely, proportional fallback across
    total_dur. Output words.json always carries the CORRECT reference wording.
    """
    raw_words: list[dict[str, Any]] = []
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel("tiny.en", device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(wav_path), word_timestamps=True, language="en")
        for seg in segments:
            for w in getattr(seg, "words", []) or []:
                txt = (w.word or "").strip()
                if txt:
                    raw_words.append({"start": float(w.start), "end": float(w.end)})
    except Exception as e:
        log(f"Whisper unavailable ({e}); using proportional timing fallback")

    ref = _reference_tokens(beats)
    words: list[dict[str, Any]] = []
    if raw_words and len(raw_words) >= len(ref):
        # Greedy sequential alignment: assign the next whisper slot to each reference
        # token; ASR wording is discarded in favor of the correct reference text.
        wi = 0
        for tok in ref:
            slot = raw_words[min(wi, len(raw_words) - 1)]
            words.append({"start": round(slot["start"], 3), "end": round(slot["end"], 3), "word": tok["text"]})
            wi += 1
    elif raw_words:
        # Fewer whisper slots than reference tokens: split each slot among tokens.
        slot_dur = max(0.05, total_dur / len(raw_words))
        ri = 0
        for slot in raw_words:
            # how many reference tokens belong here (roughly by proportional share)
            share = max(1, round(len(ref) * (slot["end"] - slot["start"]) / max(0.01, total_dur)))
            share = min(share, len(ref) - ri)
            for k in range(share):
                st = slot["start"] + (slot["end"] - slot["start"]) * (k / share)
                en = slot["start"] + (slot["end"] - slot["start"]) * ((k + 1) / share)
                words.append({"start": round(st, 3), "end": round(en, 3), "word": ref[ri]["text"]})
                ri += 1
            if ri >= len(ref):
                break
        while ri < len(ref):
            words.append({"start": round(total_dur - 0.5, 3), "end": round(total_dur - 0.1, 3), "word": ref[ri]["text"]})
            ri += 1
    else:
        step = total_dur / max(1, len(ref))
        for i, tok in enumerate(ref):
            words.append({"start": round(i * step, 3), "end": round((i + 0.85) * step, 3), "word": tok["text"]})

    # Map each beat's first reference token to its spoken timestamp.
    beat_times: list[float] = []
    token_cursor = 0
    for b_idx, b in enumerate(beats):
        b_count = len(b["text"].split())
        if b_idx == 0:
            beat_times.append(0.0)
        else:
            idx = min(token_cursor, len(words) - 1)
            beat_times.append(round(words[idx]["start"], 2))
        token_cursor += b_count
    return words, beat_times


# ---------------------------------------------------------------------------
# Storyboard JSON (written BEFORE render; feeds renderer, QA vision and HUD)
# ---------------------------------------------------------------------------
VISUAL_GOAL_BY_BEAT = {
    "beat_1_hook": "hook",
    "beat_2_escalation_1": "counter",
    "beat_3_escalation_2": "beforeAfter",
    "beat_4_mechanism": "crossSection",
    "beat_5_surprise": "surprise",
    "beat_6_loop_fragment": "loopReturn",
    "beat_2_mechanism": "crossSection",
    "beat_3_result": "loopReturn",
}
SFX_BY_GOAL = {
    "hook": "whoosh", "crossSection": "clang", "explode": "pop", "zoom": "whoosh",
    "beforeAfter": "thud", "humanScale": "pop", "counter": "pop",
    "surprise": "spark", "loopReturn": None,
}
# Simple orbit anchors reused per shot; last shot mirrors first for loop closure.
_CAM_ANCHORS = [
    {"position": [0, 7.5, 30.0], "lookAt": [0, 3.0, 0.0]},
    {"position": [6.5, 5.0, 24.0], "lookAt": [0, 2.2, 2.0]},
    {"position": [-7.0, 6.5, 22.0], "lookAt": [0, 3.4, -1.0]},
    {"position": [0.0, 4.2, 18.5], "lookAt": [0, 2.6, 0.0]},
    {"position": [8.0, 9.0, 20.0], "lookAt": [0, 4.5, -2.0]},
    {"position": [-5.5, 8.0, 26.0], "lookAt": [0, 4.0, 1.0]},
]


def build_storyboard(
    script_data: dict[str, Any],
    beat_times: list[float],
    dur: float,
    mode: str,
    plan_dir: Path | None = None,
    spec: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Pure-logic storyboard builder: deterministic, no network/IO side effects except
    the optional storyboard.json write and optional spec.shots merge."""
    plan_dir = plan_dir or PLAN_DIR
    beats = script_data.get("beats", [])
    shots: list[dict[str, Any]] = []

    def cam_for(i: int) -> dict[str, Any]:
        a = _CAM_ANCHORS[i % len(_CAM_ANCHORS)]
        return {"position": list(a["position"]), "lookAt": list(a["lookAt"]), "easing": "smoothstep"}

    # Shot 0: hook preview (0-3s) — weighted result image + What-if question.
    if beats:
        shots.append({
            "index": 0,
            "start": 0.0,
            "end": round(min(3.0, dur * 0.08), 3),
            "sentence": beats[0]["text"],
            "beatId": beats[0]["id"],
            "elements": ["hookTitleCard", "resultPreview", "counterChip"],
            "camera": cam_for(0),
            "motion": [{"type": "zoom", "t0": 0.0, "t1": 2.6, "detail": "slow push-in on result image"}],
            "overlayText": script_data.get("hookTitle", beats[0]["text"]),
            "arrows": [],
            "sfx": [{"t": 0.25, "kind": "whoosh"}],
            "visualGoal": "hook",
        })
    # One shot per beat.
    for i, b in enumerate(beats):
        start = float(beat_times[i]) if i < len(beat_times) else (dur * (i / max(1, len(beats))))
        end = float(beat_times[i + 1]) if i + 1 < len(beat_times) else max(start + 1.5, dur - 1.2)
        goal = VISUAL_GOAL_BY_BEAT.get(b["id"], "zoom")
        sfx_kind = SFX_BY_GOAL.get(goal)
        sfx = []
        if sfx_kind and start + 0.4 <= dur - 1.0:
            sfx = [{"t": round(min(start + 0.35, dur - 1.1), 3), "kind": sfx_kind}]
        arrows = []
        if b.get("arrowColor"):
            arrows.append({"from": [0, 0, 0], "to": [1.6, 0.4, 0], "color": b["arrowColor"]})
        shots.append({
            "index": len(shots),
            "start": round(start, 3),
            "end": round(min(end, dur), 3),
            "sentence": b["text"],
            "beatId": b["id"],
            "elements": [b.get("callout", "").lower().replace(" ", "_") or "part"] + (["sourceStrip"] if b.get("sources") else []),
            "camera": cam_for(i + 1),
            "motion": [
                {"type": "parallax", "t0": round(start, 3), "t1": round(end, 3), "detail": "breathing parallax so no static shot exceeds 2s"},
                {"type": goal, "t0": round(start, 3), "t1": round(min(start + 1.6, end), 3), "detail": f"visualGoal:{goal}"},
            ],
            "overlayText": b.get("callout", ""),
            "arrows": arrows,
            "sfx": sfx,
            "visualGoal": goal,
        })
    # Final loop-return shot: camera pose identical to shot 0 (loop closure); no SFX
    # in the last second; incomplete fragment ties back to the opener.
    first_cam = shots[0]["camera"] if shots else cam_for(0)
    shots.append({
        "index": len(shots),
        "start": round(max(0.0, dur - 1.2), 3),
        "end": round(dur, 3),
        "sentence": script_data.get("closingFragment", beats[-1]["text"] if beats else ""),
        "beatId": beats[-1]["id"] if beats else "beat_6_loop_fragment",
        "elements": ["loopHint"],
        "camera": {"position": list(first_cam["position"]), "lookAt": list(first_cam["lookAt"]), "easing": "smoothstep"},
        "motion": [{"type": "rewindCounter", "t0": round(dur - 3.0, 3), "t1": round(dur, 3), "detail": "counter rewinds to opening value"}],
        "overlayText": "",
        "arrows": [],
        "sfx": [],
        "visualGoal": "loopReturn",
    })

    storyboard = {
        "mode": mode,
        "duration": round(dur, 3),
        "cameraClosure": True,
        "shots": shots,
        "loop": {
            "cameraClosure": True,
            "musicLoop": True,
            "openingFragment": script_data.get("openingFragment", ""),
            "closingFragment": script_data.get("closingFragment", ""),
        },
    }
    plan_dir.mkdir(parents=True, exist_ok=True)
    (plan_dir / "storyboard.json").write_text(json.dumps(storyboard, indent=2, ensure_ascii=False), encoding="utf-8")
    if isinstance(spec, dict):
        spec["shots"] = shots
        spec["loop"] = storyboard["loop"]
    return shots


def generate_custom_scene(
    client: Any,
    script_data: dict[str, Any],
    beat_times: list[float],
    total_dur: float,
    error_feedback: str = "",
    shots: list[dict[str, Any]] | None = None,
) -> str:
    beats_summary = [
        {"t": beat_times[i] if i < len(beat_times) else 0.0, **b}
        for i, b in enumerate(script_data["beats"])
    ]
    repair_note = f"\nPREVIOUS ATTEMPT ERROR (FIX THIS CAREFULLY):\n{error_feedback}\n" if error_feedback else ""
    shots_summary = json.dumps(shots[:12], indent=2) if shots else "(no storyboard shots; derive one per beat)"
    prompt = f"""Generate a bespoke Three.js 0.169.0 cel-shaded "What If" educational science Short scene module (`scene_active.mjs`) for a vertical 1080x1920 video.
Topic: {script_data['topic']}
Hook title (shown 0-3s by the central HUD, you do NOT draw it): {script_data.get('hookTitle','')}
Total duration: {total_dur:.2f} seconds
Timed beats (each element appears/animates at its `t`):
{json.dumps(beats_summary, indent=2, ensure_ascii=False)}
Storyboard shots (CONSUME spec.shots[] for camera/motion/visualGoal; camera per shot = shot.camera.position/lookAt with smoothstep easing):
{shots_summary}
{repair_note}
Available `ToonKit` API (`kit` passed into `export function createScene(kit, spec)`):
- `const {{ THREE, scene, camera }} = kit;`
- `kit.setupLighting({{ skyTop, skyBottom, shadowExtent }})`
- `kit.addToonMesh(parent, geometry, colorOrMat, opts)`
- `kit.makeIBeam(length, height, width, color, {{ hatchCap: true }})`
- `kit.makeFlangedWheel(radius, width, rimColor)`, `kit.makeCoilSpring(...)`, `kit.makeSteelTruss(...)`, `kit.makeCableCatenary(p1,p2,sag,radius,segments,color)` -> {{mesh, curve}}
- `kit.makeWorker(opts)`, `kit.makeBogieAssembly()`
- NEW teaching tools:
  - `kit.makeCrossSection(mesh, opts)` -> half-visible section with hatched cut face (opts: {{ plane:'x'|'y'|'z', color }})
  - `kit.makeExplodable(group, opts)` -> {{ group, setExplode(p) }} separates child parts along their axis (opts: {{ axis:'y', gap:1.2 }})
  - `kit.makeScaleFigure(heightM=1.8)` -> human-sized reference figure at real 1.8 m height
  - standalone `zoomCamera(t0, t1, target, scale)` imported from '/toon_kit.mjs' returns a camera zoom helper
- Math imports from '/toon_kit.mjs': `import {{ clamp, lerp, smoothstep, appearProgress, zoomCamera }} from '/toon_kit.mjs';`
STRICT DESIGN RULES:
1. Return ONLY valid ES module JavaScript exporting `export function createScene(kit, spec)`. No markdown fences, no commentary.
2. WHAT-IF STYLE: open on a striking hypothetical result image; escalate with time labels (spec.counter.beats); explain the mechanism with a cross-section or exploded parts; end on a surprise beat; the final camera pose MUST equal the opening pose (last keyframe == first keyframe) so the loop wraps seamlessly.
3. Respect the safe area: key geometry and all HUD anchors stay within spec.safeArea (left/right 6%, top 12%, bottom 22% reserved for subtitles).
4. Use spec.shots[] camera positions; when a shot has no camera motion, add a tiny deterministic breathing parallax so no static camera holds longer than 2 seconds.
5. Natural cel-shaded palette; no giant opaque hulls; ground/water/sky base always present.
6. NO closing phrases, no end-card, no subscribe/like text anywhere in the scene.
7. `update(t, totalDur)` MUST be 100% stateless/deterministic from `t` (compute camera.position.set(...) and lookAt(...) directly via lerp + smoothstep; never incremental lerp toward a target).
8. `createScene` returns: `{{ update(t, totalDur) {{...}}, getHUD(t, totalDur) {{ return {{ callouts, arrows, sparks }}; }} }}`
   - callouts: `[{{ start, end, worldPos:[x,y,z], offsetX, offsetY, label }}]`
   - arrows: `[{{ start, end, worldFrom:[x,y,z], worldTo:[x,y,z], color }}]`
   - sparks: `[{{ start, end, worldPos:[x,y,z], count }}]`
   - Optional `getLoopPose()` may return the opening `{{position, lookAt}}` for QA loop verification."""
    return call_gemini(
        client,
        prompt,
        "You are an expert Three.js 0.169.0 technical illustrator for What-if science Shorts. Output pure valid ES module JS code only.",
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

    client, _types = _gemini_client()
    mode = os.getenv("INPUT_MODE", "full").strip().lower()
    if mode not in ("full", "test"):
        mode = "full"
    forced_topic = os.getenv("INPUT_TOPIC", "").strip()
    publish_flag = os.getenv("INPUT_PUBLISH", "true").strip().lower() == "true" and mode != "test"
    min_dur, max_dur, target_dur = (13.0, 16.5, 14.8) if mode == "test" else (50.0, 60.0, 55.5)

    used = load_used_topics()
    picked_topic, fallback_tpl = pick_topic(used, forced_topic)
    log(f"Mode={mode} | Picked topic='{picked_topic}' | fallback='{fallback_tpl}'")
    script_data = generate_script(client, mode, picked_topic, fallback_tpl, used)
    full_narration = " ".join(b["text"].strip() for b in script_data["beats"])
    log(f"Title='{script_data['title']}' | Words={len(full_narration.split())}")

    voice_wav = PLAN_DIR / "voice.wav"
    voice_metrics: dict[str, Any] = {}
    if args.use_wav:
        import shutil
        shutil.copy2(args.use_wav, voice_wav)
        words = json.loads(Path(args.use_words).read_text(encoding="utf-8"))
        import soundfile as sf
        dur = float(sf.info(str(voice_wav)).duration)
        beat_times = [round((i / max(1, len(script_data["beats"]))) * dur * 0.88, 2)
                      for i in range(len(script_data["beats"]))]
    else:
        dur, voice_metrics = synth_kokoro_voice(full_narration, voice_wav, min_dur, max_dur, target_dur)
        words, beat_times = extract_word_timings(voice_wav, script_data["beats"], dur)
    (PLAN_DIR / "words.json").write_text(json.dumps(words, indent=2), encoding="utf-8")

    # Counter escalation chips: labels/values shown by the central HUD.
    counter_labels = [b.get("timeLabel", "") for b in script_data["beats"]]
    counter_values = ["0:00", "0:01", "1:00", "1 DAY", "SURPRISE", "LOOP"]
    counter_beats = [
        {"t": float(beat_times[i]) if i < len(beat_times) else 0.0,
         "label": counter_labels[i] if i < len(counter_labels) else "",
         "value": counter_values[min(i, len(counter_values) - 1)]}
        for i in range(len(script_data["beats"]))
    ]

    spec: dict[str, Any] = {
        # ---- existing immutable keys (unchanged) ----
        "width": 1080,
        "height": 1920,
        "fps": 30,
        "duration": round(dur, 2),
        "totalFrames": int(round(dur * 30)),
        "sceneMode": "builtin",
        # Round 4 (real runs 52144181759 full1 / test4): both modes ship the
        # deterministic 'what_if' builtin. The Gemini custom scene passed its probe
        # yet produced weak, near-static visuals and freeze spans; the builtin is
        # reproducible and tunable. generate_custom_scene() remains in source but is
        # never selected on this path.
        "fallbackTemplate": "what_if",
        "beatTimes": beat_times,
        "beats": script_data["beats"],
        "words": words,
        # No injected closing ding: SFX fire only at storyboard events, never in the
        # final second (audio_2030.py also drops tail events).
        "sfxEvents": [],
        # ---- new additive What-If fields ----
        "shots": [],
        "counter": {"beats": counter_beats},
        "hookTitle": script_data.get("hookTitle", picked_topic),
        "safeArea": dict(SAFE_AREA),
        "loop": {
            "cameraClosure": True,
            "musicLoop": True,
            "openingFragment": script_data.get("openingFragment", ""),
            "closingFragment": script_data.get("closingFragment", ""),
        },
    }

    # Storyboard BEFORE render (pure logic + file write); merges shots[] into spec.
    shots = build_storyboard(script_data, beat_times, dur, mode, PLAN_DIR, spec)
    # Derive beat-aligned sfxEvents from storyboard (never in the last second).
    sfx_events = []
    for sh in shots:
        for ev in sh.get("sfx", []):
            if float(ev.get("t", 0)) <= dur - 1.0:
                sfx_events.append({"t": float(ev["t"]), "kind": str(ev["kind"])})
    spec["sfxEvents"] = sfx_events

    three_dir = Path(args.three_dir) if args.three_dir else None
    exact_builtin_topics = {
        "how stadiums roll out real grass pitches",
        "how train wheels turn curves without steering",
        "how suspension bridges stop twisting in wind",
        "how skyscrapers stop swaying with a 700-ton pendulum",
    }
    # Round 2 fix: test mode always uses the deterministic builtin scene (the short QA
    # run must not depend on a brittle bespoke Gemini scene). Full mode still attempts the
    # Round 4: deterministic builtin 'what_if' for BOTH modes. Real-run evidence:
    # the custom Gemini scene passed the Chromium probe but rendered a single Lambert
    # sphere with camera jumps and 16 freeze spans (full1 52144181759); the builtin
    # built scene passed every deterministic gate on test4. The custom generator below
    # is retained for future experiments but this path never calls it.
    prefer_builtin = True
    custom_ok = False
    err_fb = ""
    if prefer_builtin:
        log(f"Using deterministic builtin 3D assembly '{spec['fallbackTemplate']}' for '{picked_topic}'")
    else:  # pragma: no cover — kept for future experiments; not selected in this path
        for attempt in range(3):
            log(f"Generating custom 3D scene_active.mjs (attempt {attempt + 1}/3)...")
            js_code = generate_custom_scene(client, script_data, beat_times, dur, err_fb, shots)
            (PLAN_DIR / "scene_active.mjs").write_text(js_code, encoding="utf-8")
            (PLAN_DIR / "story_spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
            ok, probe_out = run_chromium_probe(PLAN_DIR, three_dir)
            if ok:
                custom_ok = True
                log("Custom 3D scene validated by headless Chromium!")
                break
            err_fb = probe_out[-1200:]
    if not custom_ok:
        log(f"Shipping builtin template '{spec['fallbackTemplate']}' (sceneMode=builtin)")
        spec["sceneMode"] = "builtin"
        (PLAN_DIR / "story_spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")
        ok, probe_out = run_chromium_probe(PLAN_DIR, three_dir)
        if not ok:
            raise RuntimeError(f"Even builtin probe failed: {probe_out}")

    meta_draft = {
        # ---- existing immutable keys (unchanged) ----
        "topic": script_data["topic"],
        "title": script_data["title"][:60],
        "description": script_data["description"],
        "hashtags": script_data.get("hashtags", ["#Shorts", "#WhatIf", "#Science", "#Education"])[:5],
        "factcheck": script_data.get("factcheck", {}),
        "mode": mode,
        "publish_ok": publish_flag,
        "duration_seconds": round(dur, 2),
        # ---- additive metadata ----
        "hook_title": script_data.get("hookTitle", ""),
        "word_count": len(full_narration.split()),
        "beat_count": len(script_data["beats"]),
        "storyboard_shots": len(shots),
        "voice_metrics": voice_metrics,
    }
    (PLAN_DIR / "meta_draft.json").write_text(json.dumps(meta_draft, indent=2, ensure_ascii=False), encoding="utf-8")

    chunks = [0, 1, 2, 3] if mode == "test" else [0, 1, 2, 3, 4, 5, 6, 7]
    set_gh_output("ok", "true")
    set_gh_output("chunks", json.dumps(chunks))
    set_gh_output("total_chunks", str(len(chunks)))
    set_gh_output("title", meta_draft["title"])
    set_gh_output("duration_seconds", f"{dur:.2f}")
    log(f"Plan complete! dur={dur:.2f}s | sceneMode={spec['sceneMode']} | chunks={chunks} | shots={len(shots)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
