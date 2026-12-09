"""100% procedural CC0-safe sound effects and ambient beds (zero Content ID risk)."""

from __future__ import annotations

import array
import math
import random
import wave
from pathlib import Path
from typing import Dict, List

SAMPLE_RATE = 24000

SFX_TYPES = ("whoosh", "impact", "pop", "step", "sword_clash", "page_turn", "coin", "ui_tick")
AMBIENT_BEDS = ("wind", "waves", "crowd", "battle", "hum")


def _write_wav(path: Path, samples: List[float], sample_rate: int = SAMPLE_RATE) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    arr = array.array("h", (max(-32767, min(32767, int(s * 32767.0))) for s in samples))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(arr.tobytes())
    return str(path)


def _one_pole_lowpass(samples: List[float], alpha: float) -> List[float]:
    out = [0.0] * len(samples)
    prev = 0.0
    for i, x in enumerate(samples):
        prev = prev + alpha * (x - prev)
        out[i] = prev
    return out


def generate_sfx_samples(kind: str, seed: int = 42, sample_rate: int = SAMPLE_RATE) -> List[float]:
    if kind not in SFX_TYPES:
        raise ValueError(f"Unknown SFX '{kind}'. Allowed: {SFX_TYPES}")
    rng = random.Random(seed + hash(kind) % 997)

    if kind == "whoosh":
        n = int(0.45 * sample_rate)
        raw = [rng.uniform(-1.0, 1.0) for _ in range(n)]
        filt = _one_pole_lowpass(raw, 0.14)
        return [filt[i] * (math.sin(math.pi * (i / n)) ** 1.4) * 0.65 for i in range(n)]

    if kind == "impact":
        n = int(0.35 * sample_rate)
        out: List[float] = []
        for i in range(n):
            t = i / sample_rate
            freq = 140.0 * math.exp(-10.0 * t) + 38.0
            env = math.exp(-11.0 * t)
            thump = math.sin(2.0 * math.pi * freq * t)
            click = rng.uniform(-0.3, 0.3) * math.exp(-35.0 * t)
            out.append((thump * 0.8 + click) * env * 0.8)
        return out

    if kind == "pop":
        n = int(0.12 * sample_rate)
        out = []
        for i in range(n):
            t = i / sample_rate
            freq = 420.0 + 380.0 * math.exp(-25.0 * t)
            env = math.exp(-24.0 * t)
            out.append(math.sin(2.0 * math.pi * freq * t) * env * 0.65)
        return out

    if kind == "step":
        n = int(0.16 * sample_rate)
        raw = [rng.uniform(-1.0, 1.0) * math.exp(-22.0 * (i / sample_rate)) for i in range(n)]
        return [s * 0.55 for s in _one_pole_lowpass(raw, 0.22)]

    if kind == "sword_clash":
        n = int(0.42 * sample_rate)
        out = []
        for i in range(n):
            t = i / sample_rate
            env = math.exp(-8.5 * t)
            ring = (
                0.45 * math.sin(2.0 * math.pi * 1480.0 * t)
                + 0.35 * math.sin(2.0 * math.pi * 2310.0 * t)
                + 0.20 * math.sin(2.0 * math.pi * 3420.0 * t)
            )
            out.append(ring * env * 0.7)
        return out

    if kind == "page_turn":
        n = int(0.28 * sample_rate)
        raw = [rng.uniform(-1.0, 1.0) * math.sin(math.pi * (i / n)) for i in range(n)]
        lp = _one_pole_lowpass(raw, 0.45)
        return [lp[i] * 0.45 for i in range(n)]

    if kind == "coin":
        n = int(0.32 * sample_rate)
        out = []
        for i in range(n):
            t = i / sample_rate
            env = math.exp(-9.0 * t)
            tone = 0.6 * math.sin(2.0 * math.pi * 1318.5 * t) + 0.4 * math.sin(2.0 * math.pi * 1975.5 * t)
            out.append(tone * env * 0.55)
        return out

    # ui_tick
    n = int(0.08 * sample_rate)
    return [math.sin(2.0 * math.pi * 880.0 * (i / sample_rate)) * math.exp(-42.0 * (i / sample_rate)) * 0.5 for i in range(n)]


def generate_ambient_samples(bed: str, duration_sec: float, seed: int = 42, sample_rate: int = SAMPLE_RATE) -> List[float]:
    if bed not in AMBIENT_BEDS:
        raise ValueError(f"Unknown ambient bed '{bed}'. Allowed: {AMBIENT_BEDS}")
    n = max(1, int(duration_sec * sample_rate))
    rng = random.Random(seed + hash(bed) % 991)
    noise = [rng.uniform(-1.0, 1.0) for _ in range(n)]

    if bed == "wind":
        lp = _one_pole_lowpass(noise, 0.035)
        return [lp[i] * (0.28 + 0.18 * math.sin(2.0 * math.pi * 0.18 * (i / sample_rate))) for i in range(n)]

    if bed == "waves":
        lp = _one_pole_lowpass(noise, 0.05)
        return [lp[i] * (0.22 + 0.25 * (0.5 + 0.5 * math.sin(2.0 * math.pi * 0.14 * (i / sample_rate)))) for i in range(n)]

    if bed == "crowd":
        lp = _one_pole_lowpass(noise, 0.09)
        return [lp[i] * 0.22 + 0.04 * math.sin(2.0 * math.pi * 165.0 * (i / sample_rate)) for i in range(n)]

    if bed == "battle":
        lp = _one_pole_lowpass(noise, 0.07)
        out = [lp[i] * 0.25 for i in range(n)]
        # Distant drum rumbles every ~1.8s
        step = int(1.8 * sample_rate)
        for start in range(int(0.4 * sample_rate), n, step):
            for j in range(min(int(0.35 * sample_rate), n - start)):
                t = j / sample_rate
                out[start + j] += 0.28 * math.sin(2.0 * math.pi * 58.0 * t) * math.exp(-7.0 * t)
        return out

    # hum (lab / space_station / mine / prison / jungle)
    return [
        0.10 * math.sin(2.0 * math.pi * 60.0 * (i / sample_rate))
        + 0.05 * math.sin(2.0 * math.pi * 120.0 * (i / sample_rate))
        + 0.04 * noise[i]
        for i in range(n)
    ]


def render_sfx_wav(kind: str, out_wav: str | Path, seed: int = 42) -> str:
    samples = generate_sfx_samples(kind, seed=seed)
    return _write_wav(Path(out_wav), samples, SAMPLE_RATE)


def render_ambient_wav(bed: str, duration_sec: float, out_wav: str | Path, seed: int = 42) -> str:
    samples = generate_ambient_samples(bed, duration_sec=duration_sec, seed=seed)
    return _write_wav(Path(out_wav), samples, SAMPLE_RATE)


def build_sfx_timeline_wav(
    cues: List[Dict[str, object]],
    total_duration_sec: float,
    out_wav: str | Path,
    seed: int = 42,
) -> str:
    """Place procedural SFX cues at timestamps into a single track."""
    n = max(1, int(total_duration_sec * SAMPLE_RATE))
    buf = [0.0] * n
    for idx, cue in enumerate(cues):
        kind = str(cue.get("sfx", "pop"))
        ts = float(cue.get("time_sec", 0.0))
        gain_db = float(cue.get("gain_db", 0.0))
        gain = 10.0 ** (gain_db / 20.0)
        start = max(0, int(ts * SAMPLE_RATE))
        sfx_samples = generate_sfx_samples(kind, seed=seed + idx * 17)
        for j, s in enumerate(sfx_samples):
            if start + j >= n:
                break
            buf[start + j] = max(-0.98, min(0.98, buf[start + j] + s * gain))
    return _write_wav(Path(out_wav), buf, SAMPLE_RATE)
