#!/usr/bin/env python3
"""Mix Kokoro narration + seamless-loop underscore (~-20 dB, ducked) + synced SFX
(~-20 dB under narration, RMS-leveled) -> 48kHz EBU R128 mix.wav.

What changed vs. the engineering-style original:
- Music is a click-free loop: exact duration, integer-cycle oscillators, equal-power
  40 ms end->start crossfade; NO fade-in / fade-out envelope.
- No closing "ding": SFX fire only at storyboard/beat events and nothing is scheduled
  in the final second.
- SFX gain is measured against the narration RMS (~-20 dB under voice); the voice path
  itself is never reduced (held at 0.92).
- Music comes from `pipeline_2030/assets/music_loop.wav` when present (honest source
  label), otherwise an original procedural synth released as CC0
  (`musicLicense: "original-synth-CC0"`).
- Head/tail silence (s) are measured and recorded; the mix is not extended past duration.
"""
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
MUSIC_ASSET = ROOT / "pipeline_2030" / "assets" / "music_loop.wav"
SFX_TARGET_DB_UNDER_VOICE = -20.0
LOOP_XFADE_MS = 40
# SFX kinds never scheduled (removed closing ding / finish chime).
BANNED_SFX_KINDS = {"ding", "finish"}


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
    # ding/finish retained for API compatibility but never scheduled by this pipeline.
    if kind in ("ding", "finish"):
        n = int(1.1 * SR)
        t = np.arange(n) / SR
        m = (
            np.sin(2 * np.pi * 784.0 * t) * np.exp(-3.4 * t) * 0.25
            + np.sin(2 * np.pi * 1174.66 * t) * np.exp(-4.2 * t) * 0.16
        ).astype(np.float32)
        return np.stack([m, m * 0.98])
    return np.zeros((2, int(0.2 * SR)), dtype=np.float32)


def equal_power_loop_crossfade(stereo: np.ndarray, ms: int = LOOP_XFADE_MS) -> np.ndarray:
    """Blend the last `ms` seconds into the first `ms` seconds with equal-power ramps
    so that sample n-1 -> sample 0 loops without a click (no audible fade envelope)."""
    n = stereo.shape[1]
    L = int(round(SR * ms / 1000.0))
    if n <= 2 * L:
        return stereo
    head = stereo[:, :L].copy()
    tail = stereo[:, -L:].copy()
    a = np.linspace(0.0, 1.0, L, dtype=np.float32)
    sin_g = np.sin(a * np.pi / 2.0)
    cos_g = np.cos(a * np.pi / 2.0)
    # Tail ramp out (cos), head ramp in (sin); energy sums to ~1 (equal power).
    stereo[:, -L:] = tail * cos_g[None, :] + head * sin_g[None, :]
    return stereo


def synth_ambient_music(dur: float, rng: np.random.Generator) -> np.ndarray:
    """Original procedural CC0 underscore: integer-cycle oscillators over the exact
    duration so the equal-power splice loops seamlessly; no fade in/out envelope."""
    n = int(round(dur * SR))
    t = np.arange(n, dtype=np.float64) / SR
    # Snap every oscillator to an integer number of cycles over n samples.
    def int_cycle(f0: float) -> float:
        k = max(1, int(round(f0 * n / SR)))
        return k * SR / n
    lfo = 0.5 + 0.5 * np.sin(2 * np.pi * int_cycle(0.14) * t)
    freqs = [int_cycle(f) for f in (73.42, 110.0, 146.83, 220.0, 293.66)]
    amps = [0.22, 0.16, 0.14, 0.08, 0.05]
    pad = sum(
        a * np.sin(2 * np.pi * f * t + 0.35 * np.sin(2 * np.pi * int_cycle(0.08) * t + i))
        for i, (f, a) in enumerate(zip(freqs, amps))
    )
    bps = 76.0 / 60.0
    beat_t = (t * bps) % 1.0
    pulse = np.exp(-18.0 * beat_t) * np.sin(2 * np.pi * freqs[0] * beat_t) * 0.065
    air = lp(rng.standard_normal(n), 360) * (0.025 + 0.015 * lfo)
    left = pad * 0.72 + pulse + air
    right = pad * 0.70 + pulse * 0.94 + np.roll(air, 900)
    stereo = np.stack([left, right]).astype(np.float32)
    stereo = equal_power_loop_crossfade(stereo)
    return np.stack([lp(stereo[0], 4200), lp(stereo[1], 4200)])


def load_music_loop(dur: float, rng: np.random.Generator) -> tuple[np.ndarray, str, str, str | None]:
    """Return (stereo, musicSource, musicLicense, assetPath). Prefers the shipped asset
    when present; otherwise the original CC0 synth."""
    n = int(round(dur * SR))
    if MUSIC_ASSET.exists():
        try:
            mono = read_wav_mono(MUSIC_ASSET)
            if len(mono) < n:
                reps = int(np.ceil(n / max(1, len(mono))))
                mono = np.tile(mono, reps)
            mono = mono[:n]
            stereo = np.stack([mono, mono * 0.98]).astype(np.float32)
            stereo = equal_power_loop_crossfade(stereo)
            return stereo, "asset-file", "external-asset-unverified-license", str(MUSIC_ASSET)
        except Exception as e:
            print(f"[audio_2030] music asset unreadable ({e}); falling back to CC0 synth", flush=True)
    return synth_ambient_music(dur, rng), "synth-original", "original-synth-CC0", None


def rms_db(x: np.ndarray) -> float:
    r = float(np.sqrt(np.mean(x.astype(np.float64) ** 2) + 1e-12))
    if r <= 0:
        return -120.0
    return float(20.0 * np.log10(r))


def measure_edge_silence(stereo: np.ndarray, edge_s: float = 1.2, win_ms: int = 10, thr_db: float = -40.0) -> tuple[float, float]:
    """Longest consecutive silent run (s) at the head and tail using RMS windows."""
    win = int(SR * win_ms / 1000.0)
    thr = 10 ** (thr_db / 20.0)

    def longest_silence(block: np.ndarray) -> float:
        longest = 0.0
        run = 0.0
        for i in range(0, block.shape[1] - win, win):
            seg = block[:, i:i + win]
            if float(np.sqrt(np.mean(seg ** 2))) < thr:
                run += win_ms / 1000.0
                longest = max(longest, run)
            else:
                run = 0.0
        return round(longest, 3)

    n_edge = int(edge_s * SR)
    head = stereo[:, :min(n_edge, stereo.shape[1])]
    tail = stereo[:, -min(n_edge, stereo.shape[1]):]
    return longest_silence(head), longest_silence(tail)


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

    # Speech activity mask for music ducking (music only; voice untouched at 0.92).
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

    music_buf, music_source, music_license, music_path = load_music_loop(dur, rng)
    m_rms = float(np.sqrt(np.mean(music_buf ** 2) + 1e-9))
    if m_rms > 0:
        music_buf = music_buf * (0.14 / m_rms)
    music_gain_base = 0.10
    music_gain = music_gain_base * (1.0 - 0.50 * dk)  # ~-20 dB base, deeper during speech

    # SFX events: beats + storyboard events; nothing in the final second; no ding/finish.
    sfx_buf = np.zeros((2, n_total), dtype=np.float32)
    beat_times = spec.get("beatTimes", [])
    sfx_events: list[tuple[float, str]] = []
    for idx, bt in enumerate(beat_times):
        kind = ["whoosh", "thud", "clang", "pop", "spark", "whoosh"][idx % 6]
        sfx_events.append((float(bt), kind))
    for ev in spec.get("sfxEvents", []):
        sfx_events.append((float(ev.get("t", 0.0)), str(ev.get("kind", "pop"))))
    sfx_events.sort(key=lambda x: x[0])
    last_t = -10.0
    scheduled: list[dict[str, Any]] = []
    sfx_cache: dict[str, np.ndarray] = {}
    for t_ev, kind in sfx_events:
        if kind in BANNED_SFX_KINDS:
            continue
        # Hard rule: no event in the last second (loop tail stays clean).
        if t_ev - last_t < 0.85 or t_ev < 0.05 or t_ev > dur - 1.0:
            continue
        last_t = t_ev
        if kind not in sfx_cache:
            sfx_cache[kind] = synth_sfx(kind, rng)
        sx = sfx_cache[kind]
        s0 = int(round(t_ev * SR))
        s1 = min(n_total, s0 + sx.shape[1])
        if s1 > s0:
            sfx_buf[:, s0:s1] += sx[:, : s1 - s0]
            scheduled.append({"t": round(t_ev, 3), "kind": kind})

    # RMS leveling: SFX target ~-20 dB under the narration RMS; voice path untouched.
    voice_rms = float(np.sqrt(np.mean(voice_buf[:, :nv] ** 2) + 1e-12))
    sfx_rms_raw = float(np.sqrt(np.mean(sfx_buf ** 2) + 1e-12))
    sfx_gain = 1.0
    if sfx_rms_raw > 1e-9:
        target_rms = voice_rms * (10 ** (SFX_TARGET_DB_UNDER_VOICE / 20.0))
        sfx_gain = float(np.clip(target_rms / sfx_rms_raw, 0.0, 2.0))
        sfx_buf = sfx_buf * sfx_gain
    sfx_rms_used = float(np.sqrt(np.mean(sfx_buf ** 2) + 1e-12))
    sfx_to_voice_db = float(20.0 * np.log10((sfx_rms_used + 1e-12) / (voice_rms + 1e-12)))

    mix = voice_buf * 0.92 + music_buf * music_gain[None, :] + sfx_buf
    mix = np.tanh(mix * 1.08) * 0.88
    # Keep the mix inside the requested duration (trailing slack <=30 ms after loudnorm).
    mix = mix[:, :n_total]

    head_silence_s, tail_silence_s = measure_edge_silence(mix)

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

    audio_mix = {
        "duration_s": round(dur, 3),
        "sample_rate": SR,
        "voice_gain": 0.92,
        "music_gain_base": music_gain_base,
        "musicSource": music_source,
        "musicLicense": music_license,
        "musicAsset": music_path,
        "loop_crossfade_ms": LOOP_XFADE_MS,
        "music_fade_in_out": False,
        "sfx_to_voice_db": round(sfx_to_voice_db, 2),
        "sfx_target_db_under_voice": SFX_TARGET_DB_UNDER_VOICE,
        "sfx_gain_applied": round(sfx_gain, 4),
        "sfx_event_count": len(scheduled),
        "sfx_events": scheduled,
        "closing_ding_scheduled": False,
        "head_silence_s": head_silence_s,
        "tail_silence_s": tail_silence_s,
    }
    (PLAN_DIR / "audio_mix.json").write_text(json.dumps(audio_mix, indent=2), encoding="utf-8")
    print(f"[audio_2030] Mixed {dur:.2f}s | music={music_source}/{music_license} | "
          f"sfx_under_voice={sfx_to_voice_db:.1f}dB | head={head_silence_s}s tail={tail_silence_s}s -> {out_wav}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
