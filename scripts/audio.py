import numpy as np
from pydub import AudioSegment

SAMPLE_RATE = 44100


def generate_ambient_music(out_path: str, duration: float):
    n = int(SAMPLE_RATE * duration)
    t = np.linspace(0, duration, n, endpoint=False)

    freqs = [110.0, 130.81, 164.81, 220.0]
    weights = [0.20, 0.16, 0.16, 0.08]
    signal = np.zeros(n, dtype=np.float64)
    for f, w in zip(freqs, weights):
        signal += w * np.sin(2 * np.pi * f * t)
        signal += 0.02 * np.sin(2 * np.pi * f * 1.002 * t)

    env = np.ones(n)
    fade = min(int(SAMPLE_RATE * 2), n // 4)
    env[:fade] = np.linspace(0, 1, fade)
    env[-fade:] = np.linspace(1, 0, fade)
    signal *= env

    peak = np.max(np.abs(signal)) or 1.0
    signal = signal / peak * 0.30

    pcm = (signal * 32767).astype(np.int16)
    audio = AudioSegment(
        pcm.tobytes(), frame_rate=SAMPLE_RATE, sample_width=2, channels=1
    )
    audio.export(out_path, format="wav")


def _whoosh(duration=0.15):
    n = int(SAMPLE_RATE * duration)
    noise = np.random.normal(0, 1, n)
    kernel = np.ones(20) / 20
    noise = np.convolve(noise, kernel, mode="same")
    env = np.linspace(1, 0, n) ** 2
    noise *= env * 0.25
    pcm = (noise * 32767).astype(np.int16)
    return AudioSegment(
        pcm.tobytes(), frame_rate=SAMPLE_RATE, sample_width=2, channels=1
    )


def build_final_audio(voice_path: str, music_path: str, scene_timings: list):
    voice = AudioSegment.from_file(voice_path)
    music = AudioSegment.from_file(music_path)

    if len(music) < len(voice):
        loops = len(voice) // len(music) + 1
        music = music * loops
    music = music[: len(voice)]

    music = music - 18

    combined = voice.overlay(music)

    for i, (start, _end) in enumerate(scene_timings):
        if i == 0 or start <= 0:
            continue
        ms = int(start * 1000)
        if ms < len(combined):
            combined = combined.overlay(_whoosh(), position=ms)

    return combined
