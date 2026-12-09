"""Kokoro-82M CPU-friendly TTS synthesis with deterministic offline fallback."""

from __future__ import annotations

import array
import json
import math
import os
import wave
from pathlib import Path
from typing import Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"


def load_voices_config() -> dict:
    with open(CONFIG_DIR / "voices.json", "r", encoding="utf-8") as f:
        return json.load(f)


def list_voices() -> List[str]:
    return sorted(load_voices_config().get("voices", {}).keys())


def _write_pcm16_wav(path: Path, samples: List[float], sample_rate: int = 24000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    arr = array.array("h", (max(-32767, min(32767, int(s * 32767.0))) for s in samples))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(arr.tobytes())


def _synthesize_procedural_speech(
    text: str,
    out_wav: Path,
    base_freq_hz: float = 118.0,
    speed: float = 1.0,
    sample_rate: int = 24000,
) -> float:
    """Deterministic formant-cadence fallback when Kokoro weights are unavailable offline."""
    words = [w for w in text.strip().split() if w]
    wpm = 148.0 * max(0.5, speed)
    dur_sec = max(1.2, (len(words) / wpm) * 60.0 + 0.35)
    total_samples = int(dur_sec * sample_rate)
    samples = [0.0] * total_samples

    if not words:
        _write_pcm16_wav(out_wav, samples, sample_rate)
        return dur_sec

    word_slot = total_samples / len(words)
    for wi, word in enumerate(words):
        start = int(wi * word_slot)
        active_len = max(1, int(word_slot * 0.80))
        end = min(total_samples, start + active_len)
        syllables = max(1, min(4, len(word) // 3))
        f0 = base_freq_hz * (0.94 + 0.12 * ((sum(ord(c) for c in word) % 7) / 6.0))
        for i in range(start, end):
            u = (i - start) / active_len
            env = math.sin(math.pi * u) ** 0.65
            mod = 0.65 + 0.35 * abs(math.sin(math.pi * syllables * u))
            t = i / sample_rate
            sig = (
                0.55 * math.sin(2.0 * math.pi * f0 * t)
                + 0.25 * math.sin(2.0 * math.pi * f0 * 2.0 * t)
                + 0.12 * math.sin(2.0 * math.pi * f0 * 3.0 * t)
            )
            samples[i] = 0.42 * env * mod * sig

    _write_pcm16_wav(out_wav, samples, sample_rate)
    return dur_sec


def synthesize_narration(
    text: str,
    out_wav: str | Path,
    voice: Optional[str] = None,
    allow_fallback: bool = True,
) -> Dict[str, object]:
    """Synthesize speech using Kokoro-82M (with optional offline deterministic fallback)."""
    cfg = load_voices_config()
    voices = cfg["voices"]
    chosen = voice or cfg.get("default_voice", "am_michael")
    if chosen not in voices:
        raise ValueError(f"Unknown voice '{chosen}'. Available: {sorted(voices.keys())}")

    vcfg = voices[chosen]
    sample_rate = int(cfg.get("sample_rate", 24000))
    speed = float(vcfg.get("speed", 1.0))
    lang_code = str(vcfg.get("lang_code", "a"))
    out_path = Path(out_wav)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    use_kokoro = os.environ.get("STICKMAN_FORCE_FALLBACK_TTS", "0") != "1"
    if use_kokoro:
        try:
            from kokoro import KPipeline  # type: ignore
            import numpy as np  # type: ignore
            import soundfile as sf  # type: ignore

            pipeline = KPipeline(lang_code=lang_code)
            chunks = []
            for _, _, audio in pipeline(text, voice=chosen, speed=speed):
                chunks.append(audio)
            if not chunks:
                raise RuntimeError("Kokoro produced empty audio.")
            merged = np.concatenate(chunks)
            sf.write(str(out_path), merged, sample_rate)
            duration_sec = float(len(merged)) / float(sample_rate)
            return {
                "wav_path": str(out_path),
                "voice": chosen,
                "sample_rate": sample_rate,
                "duration_sec": round(duration_sec, 3),
                "backend": "kokoro-82m",
            }
        except Exception as exc:
            if not allow_fallback:
                raise RuntimeError(f"Kokoro-82M synthesis failed: {exc}") from exc

    dur = _synthesize_procedural_speech(
        text=text,
        out_wav=out_path,
        base_freq_hz=float(vcfg.get("base_freq_hz", 118.0)),
        speed=speed,
        sample_rate=sample_rate,
    )
    return {
        "wav_path": str(out_path),
        "voice": chosen,
        "sample_rate": sample_rate,
        "duration_sec": round(dur, 3),
        "backend": "procedural_fallback",
    }
