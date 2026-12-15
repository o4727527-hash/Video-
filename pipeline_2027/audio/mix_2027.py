#!/usr/bin/env python3
"""
Procedural Music, Foley SFX, Voice Ducking, and Loudness Master for 2027 Shorts.
Uses the cartoon-3d-short synthesis engine (dsp.py, instruments.py, sfx_gen.py).
Outputs plan/mix.wav (48 kHz stereo 24-bit, -15 LUFS integrated, <= -1.2 dBTP) and plan/cues.md.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage, signal

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import dsp  # noqa: E402
import instruments as I  # noqa: E402
import sfx_gen as G  # noqa: E402

ROOT = HERE.parent.parent
PLAN_DIR = Path(os.getenv("PLAN_DIR", ROOT / "plan"))

TARGET_LUFS = -15.0
CEIL_DBTP = -1.2
DUCK_DB = -3.0


def load_voice(voice_path: Path, n_samples: int) -> np.ndarray:
    x, sr = dsp.read_wav(str(voice_path))
    if x.ndim > 1:
        x = x.mean(axis=0)
    if sr != dsp.SR:
        g = int(np.gcd(sr, dsp.SR))
        x = signal.resample_poly(x, dsp.SR // g, sr // g)
    out = np.zeros(n_samples, dtype=np.float64)
    m = min(len(x), n_samples)
    out[:m] = x[:m]
    return dsp.st(dsp.fades(out, 0.005, 0.02))


def speech_envelope(words: list[dict], n_samples: int) -> np.ndarray:
    env = np.zeros(n_samples, dtype=np.float64)
    for w in words:
        a = max(0, dsp.ns(float(w["start"]) - 0.06))
        b = min(n_samples, dsp.ns(float(w["end"]) + 0.12))
        if b > a:
            env[a:b] = 1.0
    env = ndimage.gaussian_filter1d(env, sigma=dsp.ns(0.06))
    return np.clip(env, 0.0, 1.0)


def synth_music(spec: dict, dur: float) -> np.ndarray:
    n = dsp.ns(dur)
    r = dsp.rng(abs(hash(spec.get("title", "2027"))) % (1 << 30))
    bpm = float(spec.get("bpm", 116))
    beat_sec = 60.0 / bpm
    mood = spec.get("musicMood", "march")
    analogy_id = int(spec.get("analogyShotId", 7))
    shots = spec.get("shots", [])

    analogy_t = (0.0, 0.0)
    for sh in shots:
        if int(sh["id"]) == analogy_id:
            analogy_t = (sh["a"] / 30.0, sh["b"] / 30.0)
            break

    chords = [
        (46, [58, 62, 65]),
        (41, [53, 57, 60]),
        (43, [55, 58, 62]),
        (39, [55, 58, 63]),
    ]
    melody_scale = [70, 72, 74, 77, 79, 82, 84, 86] if mood != "mystery" else [67, 70, 72, 74, 77, 79, 82]

    buf = np.zeros((2, n), dtype=np.float64)
    t = 0.0
    step = 0
    while t < dur - 0.15:
        in_analogy = analogy_t[0] <= t <= analogy_t[1]
        c_idx = (step // 4) % len(chords)
        bass_m, triad = chords[c_idx]

        if in_analogy:
            if step % 3 == 0:
                p = I.pad([I.m2f(m) for m in triad], beat_sec * 3.0, vel=0.35, r=r, att=0.25, rel=0.4)
                dsp.place(buf, dsp.st(p) * 0.25, t)
            note_m = melody_scale[(step * 3 + 1) % len(melody_scale)]
            mb = I.musicbox(I.m2f(note_m), vel=0.55, r=r, dur=beat_sec * 1.4)
            dsp.place(buf, dsp.pan(mb, 0.15) * 0.28, t)
        else:
            if step % 2 == 0:
                b_tone = I.brass(I.m2f(bass_m), beat_sec * 0.85, vel=0.6, r=r, kind="tuba")
                dsp.place(buf, dsp.pan(b_tone, -0.1) * 0.30, t)
            else:
                for k, m in enumerate(triad):
                    pk = I.pluck(I.m2f(m), vel=0.5, r=r, dur=beat_sec * 0.7)
                    dsp.place(buf, dsp.pan(pk, -0.25 + k * 0.25) * 0.14, t)

            if step % 2 == 0 and (step % 8 != 6):
                mel_m = melody_scale[(step + c_idx * 2) % len(melody_scale)]
                if mood == "march":
                    lead = I.fife(I.m2f(mel_m), beat_sec * 0.75, vel=0.55, r=r)
                else:
                    lead = I.vibes(I.m2f(mel_m), vel=0.55, r=r, dur=beat_sec * 0.9)
                dsp.place(buf, dsp.pan(lead, 0.12) * 0.22, t)

            if step % 4 == 0:
                sn = I.snare(vel=0.4, r=r, dur=0.18, snappy=0.6)
                dsp.place(buf, dsp.pan(sn, 0.05) * 0.15, t)

        t += beat_sec
        step += 1

    ir = dsp.make_ir(0.65, seed=2027, hf=0.65)
    wet = dsp.convolve_st(buf, ir)
    mix = 0.82 * buf + 0.18 * wet
    return dsp.fades(mix, 0.25, 1.2)


def synth_sfx(spec: dict, dur: float) -> tuple[np.ndarray, list[dict]]:
    n = dsp.ns(dur)
    r = dsp.rng(202701)
    buf = np.zeros((2, n), dtype=np.float64)
    cues_log: list[dict] = []

    amb = G.breeze(dur, r, level=0.22, gust=0.16, bright=850)
    birds = dsp.pan(G.bird_chirps(dur, r, density=0.35, kind="sparrow") * 0.05, 0.45)
    buf += dsp.fades(amb + birds, 0.4, 0.8) * 0.14
    cues_log.append({"t": 0.0, "name": "amb_breeze", "desc": "day/golden breeze + distant sparrows"})

    flash_t = float(spec.get("flashAt", 90)) / 30.0
    w_flash = G.whoosh(0.42, r, peak=0.35)
    dsp.place(buf, w_flash * 0.28, max(0.0, flash_t - 0.1))
    cues_log.append({"t": round(flash_t, 2), "name": "flash_whoosh", "desc": "post-hook flash transition"})

    for ev in spec.get("sfxEvents", []):
        t = float(ev.get("t", 0.5))
        kind = str(ev.get("kind", "whoosh")).lower()
        if t >= dur - 0.2:
            continue
        if "splash" in kind:
            clip = G.splash_big(r) * 0.35
        elif "creak" in kind:
            clip = dsp.pan(G.creak(0.55, r) * 0.28, r.uniform(-0.3, 0.3))
        elif "impact" in kind or "hit" in kind or "snap" in kind:
            clip = dsp.st(G.hammer_hit(r, big=0.75) * 0.30)
        elif "crowd" in kind or "foot" in kind:
            clip = G.column_stomp(r, intensity=0.8, boots=16) * 0.25
        elif "chime" in kind or "bell" in kind:
            clip = dsp.pan(I.glock(I.m2f(82), vel=0.6, r=r, dur=0.9) * 0.28, 0.15)
        else:
            clip = G.whoosh(0.35, r, peak=0.3) * 0.24
        dsp.place(buf, clip, t)
        cues_log.append({"t": round(t, 2), "name": kind, "desc": f"beat={ev.get('beat', '')}"})

    return dsp.fades(buf, 0.05, 0.5), cues_log


def lookahead_limiter(x: np.ndarray, ceil_db: float = CEIL_DBTP) -> np.ndarray:
    ceil = dsp.dbg(ceil_db)
    peak = np.max(np.abs(x), axis=0)
    win = dsp.ns(0.004)
    held = ndimage.maximum_filter1d(peak, size=max(3, win))
    need = np.minimum(1.0, ceil / np.maximum(held, 1e-9))
    smooth_g = ndimage.gaussian_filter1d(need, sigma=max(1, dsp.ns(0.002)))
    return np.clip(x * smooth_g, -ceil, ceil)


def main() -> int:
    spec = json.loads((PLAN_DIR / "story_spec.json").read_text(encoding="utf-8"))
    words = json.loads((PLAN_DIR / "words.json").read_text(encoding="utf-8"))
    dur = float(spec["durationSeconds"])
    n = dsp.ns(dur)

    voice = load_voice(PLAN_DIR / "voice.wav", n)
    music = synth_music(spec, dur)
    sfx, cues = synth_sfx(spec, dur)

    v_lufs = dsp.integrated(voice)
    if np.isfinite(v_lufs) and v_lufs > -60:
        m_lufs = dsp.integrated(music)
        if np.isfinite(m_lufs) and m_lufs > -70:
            music *= dsp.dbg((v_lufs - 11.5) - m_lufs)
        s_lufs = dsp.integrated(sfx)
        if np.isfinite(s_lufs) and s_lufs > -70:
            sfx *= dsp.dbg((v_lufs - 14.0) - s_lufs)

    env = speech_envelope(words, n)
    duck_gain = dsp.dbg(DUCK_DB * env)
    mix = voice + music * duck_gain + sfx

    cur_lufs = dsp.integrated(mix)
    if np.isfinite(cur_lufs) and cur_lufs > -70:
        mix *= dsp.dbg(TARGET_LUFS - cur_lufs)
    mix = lookahead_limiter(mix, CEIL_DBTP)

    out_wav = PLAN_DIR / "mix.wav"
    dsp.write_wav(str(out_wav), mix, bits=24)

    lines = [
        f"# Audio Cue Sheet — {spec['title']}",
        f"- Duration: {dur:.2f} s ({spec['totalFrames']} frames @ 30 fps)",
        f"- Music mood: {spec['musicMood']} @ {spec['bpm']} BPM",
        f"- Integrated loudness: {dsp.integrated(mix):.2f} LUFS | True peak: {dsp.true_peak(mix):.2f} dBTP",
        "",
        "| Time (s) | Cue | Note |",
        "|---|---|---|",
    ]
    for c in cues:
        lines.append(f"| {c['t']:.2f} | `{c['name']}` | {c['desc']} |")
    (PLAN_DIR / "cues.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[mix_2027] Wrote {out_wav} ({dur:.2f}s, {dsp.integrated(mix):.2f} LUFS)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
