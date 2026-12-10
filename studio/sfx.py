"""Soft whoosh on each cut, mixed at the cut time."""
import numpy as np
from scipy import signal
from .music import SR


def whoosh(dur=0.42, seed=1):
    rs = np.random.RandomState(seed)
    n = int(dur * SR)
    noise = rs.randn(n)
    t = np.linspace(0, 1, n)
    out = np.zeros(n)
    fc = 600 + 5200 * np.sin(np.pi * t) ** 1.5  # rising then falling band centre
    blocks = 24
    for b in range(blocks):
        s, e = b * n // blocks, (b + 1) * n // blocks
        f = float(np.clip(fc[(s + e) // 2], 300, 9000))
        sos = signal.butter(2, [f * 0.7 / (SR / 2), min(0.99, f * 1.3 / (SR / 2))], "band", output="sos")
        out[s:e] = signal.sosfilt(sos, noise[s:e])
    env = np.sin(np.pi * t) ** 2
    out *= env
    return (out / (np.max(np.abs(out)) + 1e-9) * 0.5).astype(np.float32)


def place(buf, cut_times, gain=0.35):
    w = whoosh()
    for i, ct in enumerate(cut_times):
        s = int(max(0, ct - 0.16) * SR)
        e = min(len(buf), s + len(w))
        if s >= len(buf):
            continue
        buf[s:e] += w[:e - s] * gain
    return buf
