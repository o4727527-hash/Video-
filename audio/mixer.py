"""Audio mixer with sidechain ducking under narration and -14 LUFS normalization."""

from __future__ import annotations

import array
import math
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Dict, List, Tuple

SAMPLE_RATE = 24000


def _read_pcm16_wav(path: str | Path) -> Tuple[List[float], int]:
    with wave.open(str(path), "rb") as wf:
        sr = wf.getframerate()
        n_channels = wf.getnchannels()
        frames = wf.readframes(wf.getnframes())
    raw = array.array("h")
    raw.frombytes(frames)
    if n_channels > 1:
        mono = [sum(raw[i : i + n_channels]) / (n_channels * 32768.0) for i in range(0, len(raw), n_channels)]
    else:
        mono = [s / 32768.0 for s in raw]
    return mono, sr


def _write_pcm16_wav(path: str | Path, samples: List[float], sr: int) -> str:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    arr = array.array("h", (max(-32767, min(32767, int(s * 32767.0))) for s in samples))
    with wave.open(str(p), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(arr.tobytes())
    return str(p)


def estimate_integrated_lufs(samples: List[float]) -> float:
    """Approximate integrated LUFS (ITU-R BS.1770 style gated RMS) in pure Python."""
    if not samples:
        return -70.0
    block_size = 4800  # 200ms at 24kHz
    powers: List[float] = []
    for i in range(0, len(samples), block_size):
        chunk = samples[i : i + block_size]
        if not chunk:
            continue
        ms = sum(x * x for x in chunk) / len(chunk)
        if ms > 1e-8:
            powers.append(ms)
    if not powers:
        return -70.0
    mean_p = sum(powers) / len(powers)
    return -0.691 + 10.0 * math.log10(max(1e-10, mean_p))


def duck_bed_under_narration(
    narration: List[float],
    bed: List[float],
    bed_base_db: float = -18.0,
    duck_amount_db: float = 8.0,
    sr: int = SAMPLE_RATE,
) -> List[float]:
    """Compute smoothed speech envelope and duck ambient bed under narration."""
    n = max(len(narration), len(bed))
    base_gain = 10.0 ** (bed_base_db / 20.0)
    duck_gain = 10.0 ** ((bed_base_db - duck_amount_db) / 20.0)

    win = max(1, int(0.06 * sr))
    env = 0.0
    attack = 0.08
    release = 0.015
    out = [0.0] * n
    for i in range(n):
        v = abs(narration[i]) if i < len(narration) else 0.0
        coeff = attack if v > env else release
        env = env + coeff * (v - env)
        speech_active = min(1.0, max(0.0, (env - 0.018) / 0.05))
        g = base_gain + (duck_gain - base_gain) * speech_active
        b = bed[i] if i < len(bed) else 0.0
        s = narration[i] if i < len(narration) else 0.0
        out[i] = max(-0.98, min(0.98, s + b * g))
    _ = win
    return out


def mix_audio_tracks(
    narration_wav: str | Path,
    ambient_wav: str | Path,
    sfx_wav: str | Path | None,
    out_wav: str | Path,
    target_lufs: float = -14.0,
    use_ffmpeg_loudnorm: bool = True,
) -> Dict[str, object]:
    """Mix narration + ducked ambient + SFX and normalize integrated loudness to -14 LUFS."""
    narr, sr = _read_pcm16_wav(narration_wav)
    amb, _ = _read_pcm16_wav(ambient_wav)

    # First perform deterministic Python ducking & SFX summing
    mixed = duck_bed_under_narration(narr, amb, bed_base_db=-18.0, duck_amount_db=8.0, sr=sr)
    if sfx_wav and Path(sfx_wav).exists():
        sfx, _ = _read_pcm16_wav(sfx_wav)
        sfx_gain = 10.0 ** (-12.0 / 20.0)
        for i in range(min(len(mixed), len(sfx))):
            mixed[i] = max(-0.98, min(0.98, mixed[i] + sfx[i] * sfx_gain))

    out_path = Path(out_wav)
    pre_norm = out_path.with_suffix(".pre.wav")
    _write_pcm16_wav(pre_norm, mixed, sr)

    if use_ffmpeg_loudnorm and shutil.which("ffmpeg"):
        cmd = [
            "ffmpeg", "-y",
            "-i", str(pre_norm),
            "-af", f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11",
            "-ar", str(sr),
            "-ac", "1",
            str(out_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0 and out_path.exists():
            pre_norm.unlink(missing_ok=True)
            norm_samples, _ = _read_pcm16_wav(out_path)
            return {
                "wav_path": str(out_path),
                "target_lufs": target_lufs,
                "measured_lufs": round(estimate_integrated_lufs(norm_samples), 2),
                "method": "ffmpeg_loudnorm_ducked",
            }

    # Pure-Python LUFS normalization fallback
    cur_lufs = estimate_integrated_lufs(mixed)
    delta_db = target_lufs - cur_lufs
    gain = min(6.0, 10.0 ** (delta_db / 20.0))
    normalized = [max(-0.95, min(0.95, s * gain)) for s in mixed]
    _write_pcm16_wav(out_path, normalized, sr)
    pre_norm.unlink(missing_ok=True)
    return {
        "wav_path": str(out_path),
        "target_lufs": target_lufs,
        "measured_lufs": round(estimate_integrated_lufs(normalized), 2),
        "method": "python_lufs_ducked",
    }
