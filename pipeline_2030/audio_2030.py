#!/usr/bin/env python3
"""Mix Kokoro narration + warm ambient underscore (-20dB, -6dB ducked) + synced SFX (-12dB) -> 48kHz EBU R128 mix.wav."""
from __future__ import annotations

import json
import os
import subprocess
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

SR = 48000
ROOT = Path(__file__).resolve().parent.parent
PLAN_DIR = Path(os.getenv("PLAN_DIR", ROOT / "plan_2030"))


def read_wav_mono(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        ch = wf.getnchannels()
        sr = wf.getframerate()
        n = wf.getnframes()
        raw = wf.readframes(n)
    data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        data = data.reshape(-1, ch).mean(axis=1)
    if sr != SR:
        x_old = np.linspace(0.0, 1.0, len(data))
        n_new = max(1, int(round(len(data) * SR / sr)))
        x_new = np.linspace(0.0, 1.0, n_new)
        data = np.interp(x_new, x_old, data).astype(np.float32)
    return data


def bp(sig: np.ndarray, lo: float, hi: float) -> np.ndarray:
    sos = butter(3, [max(0.001, lo / (SR / 2)), min(0.95, hi / (SR / 2))], btype="bandpass", output="sos")
    return sosfilt(sos, sig).astype(np.float32)


def lp(sig: np.ndarray, hi: float) -> np.ndarray:
    sos = butter(2, min(0.95, hi / (SR / 2)), btype="lowpass", output="sos")
    return sosfilt(sos, sig).astype(np.float32)


def synth_sfx(kind: str, rng: np.random.Generator) -> np.ndarray:
    if kind in ("thud", "build", "lock"):
        n = int(0.42 * SR)
        t = np.arange(n) / SR
        body = np.sin(2 * np.pi * (105 * np.exp(-13 * t)) * t) * np.exp(-11 * t) * 0.65
        snap = bp(rng.standard_normal(n), 320, 2200) * np.exp(-32 * t) * 0.25
        m = body + snap
        return np.stack([m, m])
    if kind in ("clang", "steel"):
        n = int(0.55 * SR)
        t = np.arange(n) / SR
        m = (
            np.sin(2 * np.pi * 340 * t) * np.exp(-9 * t) * 0.35
            + np.sin(2 * np.pi * 685 * t) * np.exp(-12 * t) * 0.22
            + np.sin(2 * np.pi * 1120 * t) * np.exp(-16 * t) * 0.14
        ).astype(np.float32)
        return np.stack([m, m * 0.96])
    if kind in ("whoosh", "arrow"):
        n = int(0.45 * SR)
        t = np.arange(n) / SR
        env = np.sin(np.pi * t / 0.45) ** 1.4
        w = bp(rng.standard_normal(n), 450, 2600) * env * 0.38
        return np.stack([w, np.roll(w, 220)])
    if kind in ("pop", "callout"):
        n = int(0.18 * SR)
        t = np.arange(n) / SR
        m = np.sin(2 * np.pi * (520 + 420 * np.exp(-35 * t)) * t) * np.exp(-26 * t) * 0.42
        return np.stack([m, m])
    if kind in ("spark", "creak"):
        n = int(0.35 * SR)
        t = np.arange(n) / SR
        m = bp(rng.standard_normal(n), 1800, 6200) * np.exp(-16 * t) * 0.36
        return np.stack([m, m * 0.92])
    if kind in ("ding", "finish"):
        n = int(1.1 * SR)
        t = np.arange(n) / SR
        m = (
            np.sin(2 * np.pi * 784.0 * t) * np.exp(-3.4 * t) * 0.25
            + np.sin(2 * np.pi * 1174.66 * t) * np.exp(-4.2 * t) * 0.16
        ).astype(np.float32)
        return np.stack([m, m * 0.98])
    return np.zeros((2, int(0.2 * SR)), dtype=np.float32)


def synth_ambient_music(dur: float, rng: np.random.Generator) -> np.ndarray:
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    lfo = 0.5 + 0.5 * np.sin(2 * np.pi * 0.14 * t)

    # Calm documentary ambient strings + subtle 76 BPM pulse (no drums/vocals)
    freqs = [73.42, 110.0, 146.83, 220.0, 293.66]
    amps = [0.22, 0.16, 0.14, 0.08, 0.05]
    pad = sum(
        a * np.sin(2 * np.pi * f * t + 0.35 * np.sin(2 * np.pi * 0.08 * t + i))
        for i, (f, a) in enumerate(zip(freqs, amps))
    )
    bps = 76.0 / 60.0
    beat_t = (t * bps) % 1.0
    pulse = np.exp(-18.0 * beat_t) * np.sin(2 * np.pi * 146.83 * beat_t) * 0.065
    air = lp(rng.standard_normal(n), 360) * (0.025 + 0.015 * lfo)

    left = pad * 0.72 + pulse + air
    right = pad * 0.70 + pulse * 0.94 + np.roll(air, 900)

    # Loop-safe edges: 10 ms ramps only (no audible fade, no click at the seam)
    edge = min(n // 4, int(0.01 * SR))
    env = np.ones(n, dtype=np.float64)
    env[:edge] = np.linspace(0.0, 1.0, edge)
    env[-edge:] = np.linspace(1.0, 0.0, edge)
    left, right = left * env, right * env

    stereo = np.stack([left, right]).astype(np.float32)
    return np.stack([lp(stereo[0], 4200), lp(stereo[1], 4200)])


def main() -> int:
    spec = json.loads((PLAN_DIR / "story_spec.json").read_text(encoding="utf-8"))
    dur = float(spec["duration"])
    n_total = int(round(dur * SR))
    rng = np.random.default_rng(2030)

    voice_mono = read_wav_mono(PLAN_DIR / "voice.wav")
    voice_buf = np.zeros((2, n_total), dtype=np.float32)
    nv = min(n_total, len(voice_mono))
    voice_buf[0, :nv] = voice_mono[:nv]
    voice_buf[1, :nv] = voice_mono[:nv]

    # Speech activity mask for -6 dB music ducking
    blk = 480  # 10ms
    padded_len = ((n_total + blk - 1) // blk) * blk
    v_pad = np.zeros(padded_len, dtype=np.float32)
    v_pad[:nv] = np.abs(voice_mono[:nv])
    rms_blk = np.sqrt(np.mean(v_pad.reshape(-1, blk) ** 2, axis=1) + 1e-9)
    active = (rms_blk > 0.018).astype(np.float32)
    dk_blk = np.zeros_like(active)
    cur = 0.0
    for i in range(len(active)):
        target = active[i]
        coef = 0.28 if target > cur else 0.035
        cur += (target - cur) * coef
        dk_blk[i] = cur
    dk = np.repeat(dk_blk, blk)[:n_total]

    music_buf = synth_ambient_music(dur, rng)
    # Normalize music RMS cleanly before -20 dB + -6 dB ducking
    m_rms = float(np.sqrt(np.mean(music_buf ** 2) + 1e-9))
    if m_rms > 0:
        music_buf = music_buf * (0.14 / m_rms)
    music_gain = 0.10 * (1.0 - 0.50 * dk)  # -20 dB base, -6 dB deeper during speech

    sfx_buf = np.zeros((2, n_total), dtype=np.float32)
    beat_times = spec.get("beatTimes", [])
    sfx_events = []
    for idx, bt in enumerate(beat_times):
        t_ev = float(bt)
        kind = ["whoosh", "thud", "clang", "pop", "spark", "ding"][idx % 6]
        sfx_events.append((t_ev, kind))
    for ev in spec.get("sfxEvents", []):
        sfx_events.append((float(ev.get("t", 0.0)), str(ev.get("kind", "pop"))))

    # Enforce max 1 SFX per 0.85s to keep mix clean
    sfx_events.sort(key=lambda x: x[0])
    last_t = -10.0
    sfx_cache: dict[str, np.ndarray] = {}
    for t_ev, kind in sfx_events:
        if t_ev - last_t < 0.85 or t_ev < 0.05 or t_ev > dur - 0.25:
            continue
        last_t = t_ev
        if kind not in sfx_cache:
            sfx_cache[kind] = synth_sfx(kind, rng)
        sx = sfx_cache[kind]
        s0 = int(round(t_ev * SR))
        s1 = min(n_total, s0 + sx.shape[1])
        if s1 > s0:
            sfx_buf[:, s0:s1] += sx[:, : s1 - s0] * 0.25  # ~ -12 dB under narration

    mix = voice_buf * 0.92 + music_buf * music_gain[None, :] + sfx_buf
    mix = np.tanh(mix * 1.08) * 0.88

    raw_wav = PLAN_DIR / "mix_raw.wav"
    pcm = (np.clip(mix.T, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())

    out_wav = PLAN_DIR / "mix.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(raw_wav),
            "-af", "loudnorm=I=-15:TP=-1.5:LRA=9",
            "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(out_wav),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    raw_wav.unlink(missing_ok=True)
    print(f"[audio_2030] Mixed {dur:.2f}s audio -> {out_wav}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
