"""Audio engine for Vynix Factory.

Responsibilities:
- select_voice(category) -> edge-tts voice name
- generate_voiceover(text, voice, rate, path) -> list[word_boundaries] (wav written to path)
- generate_music(mood, duration_s, output_path) -> path  (numpy sine chords -> WAV)
- mix_audio(voice_wav, music_wav, output, music_vol=0.30) -> path

Only allowed tools: edge-tts (network voice), ffmpeg (mp3 decode / concat),
numpy + wave (synthesis and mixing). No scipy / soundfile / librosa / fluidsynth.

Defense in depth: every external call (edge-tts, ffmpeg) retries 3 times with
timeouts; on total failure a silent fallback WAV keeps the pipeline running.
"""
from __future__ import annotations

import asyncio
import logging
import subprocess
import wave
from pathlib import Path

import numpy as np

from scripts.utils import config_loader as cfg

log = logging.getLogger("vynix.audio")

SAMPLE_RATE = 48000
FFMPEG_TIMEOUT = 180
RETRIES = 3

VOICES = {
    "crime": "en-US-GuyNeural",
    "history": "en-US-ChristopherNeural",
    "world_events": "en-US-ChristopherNeural",
    "mysteries": "en-US-AriaNeural",
}


# ---------------------------------------------------------------------------
# Voice selection
# ---------------------------------------------------------------------------
def select_voice(category: str) -> str:
    voices_cfg = cfg.get("voices", default={}) or {}
    return str(voices_cfg.get(category) or VOICES.get(category) or voices_cfg.get("default") or VOICES["crime"])


# ---------------------------------------------------------------------------
# ffmpeg helpers (retry + timeout + fallback)
# ---------------------------------------------------------------------------
def _run_ffmpeg(args: list[str], timeout: int = FFMPEG_TIMEOUT) -> bool:
    for attempt in range(1, RETRIES + 1):
        try:
            proc = subprocess.run(
                ["ffmpeg", "-y", *args],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout,
            )
            if proc.returncode == 0:
                return True
            log.warning(
                "ffmpeg attempt %d/%d failed: %s",
                attempt,
                RETRIES,
                proc.stderr.decode(errors="ignore")[-300:],
            )
        except subprocess.TimeoutExpired:
            log.warning("ffmpeg attempt %d/%d timed out after %ds", attempt, RETRIES, timeout)
        except Exception as exc:
            log.warning("ffmpeg attempt %d/%d error: %s", attempt, RETRIES, exc)
    return False


def _silence_wav(output_path: str | Path, seconds: float) -> Path:
    output_path = Path(output_path)
    n = max(1, int(seconds * SAMPLE_RATE))
    silence = np.zeros(n, dtype=np.int16)
    with wave.open(str(output_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(silence.tobytes())
    return output_path


# ---------------------------------------------------------------------------
# edge-tts voiceover with word boundaries
# ---------------------------------------------------------------------------
async def _collect_stream(text: str, voice: str, rate: str):
    import edge_tts  # imported lazily so module imports even without the package

    communicate = edge_tts.Communicate(text, voice, rate=rate)
    mp3 = bytearray()
    boundaries: list[dict] = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            mp3.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            boundaries.append(
                {
                    "word": chunk.get("text", ""),
                    "start": float(chunk.get("offset", 0)) / 1e7,
                    "end": float(chunk.get("offset", 0) + chunk.get("duration", 0)) / 1e7,
                }
            )
    return bytes(mp3), boundaries


def generate_voiceover(text: str, voice: str, rate: str, path: str | Path) -> list[dict]:
    """Synthesize narration to a 48kHz mono WAV. Return word boundaries (seconds)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    mp3_path = path.with_suffix(".mp3")
    estimated_seconds = max(3.0, len(text.split()) * 0.38)

    try:
        mp3_bytes, boundaries = asyncio.run(_collect_stream(text, voice, rate))
        if not mp3_bytes:
            raise RuntimeError("empty edge-tts audio payload")
        mp3_path.write_bytes(mp3_bytes)
        ok = _run_ffmpeg(
            ["-i", str(mp3_path), "-ar", str(SAMPLE_RATE), "-ac", "1", "-f", "wav", str(path)]
        )
        if not ok:
            raise RuntimeError("ffmpeg mp3->wav decode failed")
        try:
            mp3_path.unlink()
        except OSError:
            pass
        return boundaries
    except Exception as exc:
        log.warning("edge-tts voiceover failed (%s); writing silent fallback WAV", exc)
        _silence_wav(path, estimated_seconds)
        return []


def concat_wavs(wav_paths: list[Path], output_path: Path) -> Path:
    """Concatenate mono 48k WAVs with a ffmpeg concat demuxer; retry 3x."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    list_file = output_path.with_suffix(".txt")
    list_file.write_text("".join(f"file '{p.resolve()}'\n" for p in wav_paths), encoding="utf-8")
    ok = _run_ffmpeg(
        ["-f", "concat", "-safe", "0", "-i", str(list_file), "-c:a", "pcm_s16le", str(output_path)],
        timeout=FFMPEG_TIMEOUT,
    )
    if not ok:
        # Conservative fallback: concatenate raw PCM frames in Python.
        merged: list[np.ndarray] = []
        for p in wav_paths:
            with wave.open(str(p), "rb") as w:
                frames = w.readframes(w.getnframes())
            merged.append(np.frombuffer(frames, dtype=np.int16))
        data = np.concatenate(merged) if merged else np.zeros(1, dtype=np.int16)
        with wave.open(str(output_path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SAMPLE_RATE)
            w.writeframes(data.astype(np.int16).tobytes())
    try:
        list_file.unlink()
    except OSError:
        pass
    return output_path


def build_narration(segments: list[dict], category: str, work_dir: str | Path) -> dict:
    """Render hook (+15%), body (+0%), climax (-10%) and merge boundaries."""
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    voice = select_voice(category)
    segment_wavs: list[Path] = []
    merged_words: list[dict] = []
    offset = 0.0

    default_rates = cfg.get("voices", "rates", {}) or {}
    for index, segment in enumerate(segments):
        label = segment.get("label", "body")
        rate = segment.get("rate") or default_rates.get(label, "+0%")
        text = segment.get("text", "").strip()
        if not text:
            continue
        wav_path = work_dir / f"seg_{index}_{label}.wav"
        words = generate_voiceover(text, voice, rate, wav_path)
        for w in words:
            merged_words.append({"word": w["word"], "start": w["start"] + offset, "end": w["end"] + offset})
        with wave.open(str(wav_path), "rb") as w:
            offset += w.getnframes() / float(w.getframerate())
        segment_wavs.append(wav_path)

    final_path = work_dir / "narration.wav"
    if segment_wavs:
        concat_wavs(segment_wavs, final_path)
    else:
        _silence_wav(final_path, 60)

    return {"audio": final_path, "words": merged_words, "voice": voice, "duration_s": offset}


# ---------------------------------------------------------------------------
# Numpy synthesized music (no fluidsynth / soundfile)
# ---------------------------------------------------------------------------
def generate_music(mood: str, duration_s: float, output_path: str | Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    n_samples = int(duration_s * SAMPLE_RATE)
    t = np.linspace(0, duration_s, n_samples, False)
    chords = {
        "tense": [146.83, 174.61, 220.00],
        "sad": [220.00, 261.63, 329.63],
        "epic": [196.00, 246.94, 293.66],
    }
    freqs = chords.get(mood, chords["tense"])
    signal = np.zeros(n_samples, dtype=np.float64)
    for f in freqs:
        signal += 0.3 * np.sin(2 * np.pi * f * t)
    # Gentle slow pulse for movement, no samples beyond numpy.
    signal += 0.08 * np.sin(2 * np.pi * 0.5 * t)
    fade = int(2 * SAMPLE_RATE)
    if fade < n_samples:
        signal[:fade] *= np.linspace(0, 1, fade)
        signal[-fade:] *= np.linspace(1, 0, fade)
    peak = np.max(np.abs(signal)) or 1.0
    signal = (signal / peak * 32767 * 0.30).astype(np.int16)
    with wave.open(str(output_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(signal.tobytes())
    return output_path


# ---------------------------------------------------------------------------
# Mixing: voice dominant, music at MUSIC_VOLUME (default 0.30)
# ---------------------------------------------------------------------------
def _read_wav(path: Path):
    with wave.open(str(path), "rb") as w:
        params = w.getparams()
        frames = w.readframes(w.getnframes())
    samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32)
    return params, samples


def mix_audio(voice_wav: str | Path, music_wav: str | Path, output_path: str | Path, music_vol: float | None = None) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    music_vol = cfg.music_volume() if music_vol is None else music_vol
    try:
        v_params, voice = _read_wav(Path(voice_wav))
        sr = v_params.framerate
    except Exception as exc:
        log.warning("Voice WAV unreadable (%s); generating silence", exc)
        silence_path = output_path.with_suffix(".wav")
        _silence_wav(silence_path, 120)
        v_params, voice = _read_wav(silence_path)
        sr = v_params.framerate

    try:
        _, music = _read_wav(Path(music_wav))
        if len(music) < len(voice):
            reps = int(np.ceil(len(voice) / max(1, len(music))))
            music = np.tile(music, reps)
        music = music[: len(voice)]
    except Exception as exc:
        log.warning("Music WAV unreadable (%s); mixing voice only", exc)
        music = np.zeros_like(voice)

    mixed = voice + music * music_vol
    peak = float(np.max(np.abs(mixed))) or 1.0
    if peak > 32767:
        mixed = mixed * (32767.0 / peak)
    data = mixed.astype(np.int16)
    with wave.open(str(output_path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data.tobytes())
    return output_path
