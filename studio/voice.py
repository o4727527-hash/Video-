"""Voice: Kokoro-82M (voice am_adam) + word timings from faster-whisper (fallback: proportional)."""
import difflib
import re
import wave
import numpy as np

SR_TTS = 24000


def _norm(w):
    return re.sub(r"[^a-z0-9']", "", w.lower())


def synth(text, out_wav, voice="am_adam", speed=1.0, stub=False):
    """Returns (duration_seconds, engine)."""
    if stub:
        dur = len(text.split()) / 2.6
        audio = np.zeros(int(dur * SR_TTS), np.float32)
        engine = "stub-silent"
    else:
        from kokoro import KPipeline
        pipe = KPipeline(lang_code="a")
        parts = []
        for _, _, a in pipe(text, voice=voice, speed=speed, split_pattern=r"\n+"):
            parts.append(a.detach().cpu().numpy() if hasattr(a, "detach") else np.asarray(a))
        audio = np.concatenate(parts).astype(np.float32)
        nz = np.where(np.abs(audio) > 0.01)[0]
        if len(nz):
            audio = audio[max(0, nz[0] - int(0.04 * SR_TTS)):]
        engine = f"kokoro:{voice}"
    import soundfile as sf
    sf.write(out_wav, audio, SR_TTS)
    return len(audio) / SR_TTS, engine


def timings(wav_path, tokens, duration, stub=False):
    """Per-token (start,end) aligned to the script tokens. Uses faster-whisper word timestamps when available."""
    n = len(tokens)
    prop = []
    weights = np.array([max(1, len(_norm(t))) + 2 for t in tokens], float)
    cum = np.concatenate([[0], np.cumsum(weights)]) / weights.sum() * duration
    prop = [(float(cum[i]), float(cum[i + 1])) for i in range(n)]
    if stub:
        return prop, "proportional"
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel("base.en", device="cpu", compute_type="int8")
        segs, _ = model.transcribe(wav_path, word_timestamps=True, language="en")
        heard = [(_norm(w.word), w.start, w.end) for s in segs for w in (s.words or []) if _norm(w.word)]
        a = [_norm(t) for t in tokens]
        sm = difflib.SequenceMatcher(None, a, [h[0] for h in heard], autojunk=False)
        out = [None] * n
        for blk in sm.get_matching_blocks():
            for k in range(blk.size):
                out[blk.a + k] = (heard[blk.b + k][1], heard[blk.b + k][2])
        known = [i for i, v in enumerate(out) if v]
        if len(known) < n * 0.6:
            return prop, "proportional (whisper match too low)"
        for i in range(n):  # interpolate gaps
            if out[i]:
                continue
            lo = max([k for k in known if k < i], default=None)
            hi = min([k for k in known if k > i], default=None)
            if lo is None:
                out[i] = (0.0, out[hi][0])
            elif hi is None:
                out[i] = (out[lo][1], duration)
            else:
                span = hi - lo
                t0, t1 = out[lo][1], out[hi][0]
                out[i] = (t0 + (t1 - t0) * (i - lo) / span, t0 + (t1 - t0) * (i - lo + 1) / span)
        fixed, last = [], 0.0
        for s, e in out:
            s = max(s, last)
            e = max(e, s + 0.05)
            fixed.append((s, e))
            last = s
        return fixed, "faster-whisper"
    except Exception as e:
        return prop, f"proportional ({e.__class__.__name__})"


def read_wav(path, target_sr=44100):
    import soundfile as sf
    from scipy.signal import resample_poly
    y, sr = sf.read(path, dtype="float32")
    if y.ndim > 1:
        y = y.mean(axis=1)
    if sr != target_sr:
        from math import gcd
        g = gcd(sr, target_sr)
        y = resample_poly(y, target_sr // g, sr // g).astype(np.float32)
    return y
