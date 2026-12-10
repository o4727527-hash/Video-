"""Tense orchestral-style music bed composed in code, then ANALYSED with librosa so every cut can land on a real beat."""
import math
import numpy as np
from scipy import signal

SR = 44100


def _lp(x, hz, order=3):
    b, a = signal.butter(order, hz / (SR / 2), "low")
    return signal.lfilter(b, a, x)


def _saw(f, n, detune=0.004, voices=3):
    t = np.arange(n) / SR
    out = np.zeros(n)
    for v in range(voices):
        fv = f * (1 + detune * (v - voices // 2))
        out += 2 * ((t * fv + v * 0.31) % 1.0) - 1
    return out / voices


def compose(duration, bpm=96, seed=0, key=0):
    """Minor-key bed: sustained string drone + rising pad, plucked ostinato on the 8ths, timpani on beats 1 and 3, swell every 8 bars."""
    rs = np.random.RandomState(seed)
    n = int(duration * SR)
    beat = 60.0 / bpm
    root = 55.0 * 2 ** (key / 12)  # A1 by default
    mix = np.zeros(n)
    t = np.arange(n) / SR
    # drone + fifth, slow filter swell
    drone = _saw(root, n, 0.006, 4) * 0.5 + _saw(root * 1.5, n, 0.005, 3) * 0.25 + _saw(root * 2, n, 0.004, 3) * 0.2
    swell = 0.55 + 0.45 * (0.5 - 0.5 * np.cos(2 * math.pi * t / (beat * 32)))
    mix += _lp(drone, 700) * swell * 0.55
    # minor chord pad that climbs in the last third
    prog = [0, -4, -2, -5]  # semitone offsets per 2 bars
    bar = beat * 4
    for b in range(int(duration / (bar * 2)) + 1):
        s = int(b * bar * 2 * SR)
        e = min(n, int((b + 1) * bar * 2 * SR))
        if s >= n:
            break
        off = prog[b % 4] + (3 if t[min(s, n - 1)] > duration * 0.66 else 0)
        L = e - s
        env = np.minimum(1, np.arange(L) / (0.9 * SR)) * np.minimum(1, (L - np.arange(L)) / (0.9 * SR))
        for iv in (0, 3, 7, 12):
            f = root * 4 * 2 ** ((off + iv) / 12)
            mix[s:e] += _lp(_saw(f, L, 0.006, 4), 2400) * env * 0.07
    # staccato strings ostinato on 8ths
    step = beat / 2
    pat = [1, 0, 1, 1, 0, 1, 0, 1]
    for i in range(int(duration / step)):
        if not pat[i % 8]:
            continue
        s = int(i * step * SR)
        L = int(step * 0.8 * SR)
        if s + L >= n:
            break
        off = prog[(i // 16) % 4]
        f = root * 4 * 2 ** (([0, 3, 7, 3][i % 4] + off) / 12)
        env = np.exp(-np.arange(L) / (0.09 * SR))
        mix[s:s + L] += _lp(_saw(f, L, 0.003, 2), 3200) * env * 0.16
    # timpani: pitched sine drop + noise thump on beats 1 and 3 (and a soft hit on 2 and 4)
    for i in range(int(duration / beat)):
        s = int(i * beat * SR)
        L = int(0.55 * SR)
        if s + L >= n:
            break
        strong = i % 4 in (0, 2)
        amp = 0.95 if i % 4 == 0 else 0.75 if strong else 0.28
        tt = np.arange(L) / SR
        f = 62 + 42 * np.exp(-tt * 14)
        body = np.sin(2 * math.pi * np.cumsum(f) / SR) * np.exp(-tt * 5.5)
        body += _lp(rs.randn(L), 220) * np.exp(-tt * 24) * 1.4
        mix[s:s + L] += body * amp * 0.5
    # high tension riser into the last 6 seconds
    rl = min(n, int(6 * SR))
    ramp = np.linspace(0, 1, rl) ** 2.2
    mix[-rl:] += _lp(rs.randn(rl), 5200) * ramp * 0.05 + _saw(root * 16, rl, 0.01, 3) * ramp * 0.03
    # fade out
    fo = int(1.2 * SR)
    mix[-fo:] *= np.linspace(1, 0, fo)
    mix = np.tanh(mix * 1.25)
    return (mix / (np.max(np.abs(mix)) + 1e-9) * 0.9).astype(np.float32)


def analyse(y, sr=SR):
    """librosa beat tracking + least-squares equal-grid fit (the recipe in video-shotcraft/references/music-beat-sync.md).
    Returns dict(bpm, beats[list of seconds], strong[list of downbeat seconds], onset_env_energy)."""
    import librosa
    yl = librosa.resample(y, orig_sr=sr, target_sr=22050)
    tempo, bt = librosa.beat.beat_track(y=yl, sr=22050, tightness=400, units="time")
    bt = np.asarray(bt, float)
    if len(bt) < 8:
        raise RuntimeError("librosa found too few beats")
    k = np.arange(len(bt))
    period, phase = np.polyfit(k, bt, 1)  # beats ≈ phase + k * period
    n_beats = int((len(y) / sr - phase) / period) + 1
    grid = phase + np.arange(max(0, int(-phase / period) + 1), n_beats) * period
    grid = grid[(grid >= 0) & (grid < len(y) / sr)]
    onset = librosa.onset.onset_strength(y=yl, sr=22050)
    return {"bpm": 60.0 / period, "beats": grid.tolist(), "downbeats": grid[::4].tolist(), "period": period,
            "librosa_tempo": float(np.atleast_1d(tempo)[0]), "onset_mean": float(onset.mean())}
