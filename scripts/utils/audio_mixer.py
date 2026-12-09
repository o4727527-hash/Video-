"""Mix the narration voiceover with the generated background music stem.

The voice stem stays at full volume while music is ducked to 30% under it,
with a 2-second fade in/out on the music track. The preferred implementation
uses ``pydub``; when it is unavailable, a MoviePy fallback renders the mix.
Both libraries are imported lazily so the module can be imported in lean test
environments.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path

logger = logging.getLogger(__name__)


def _ratio_to_db(ratio: float) -> float:
    """Convert a linear volume ratio to decibels for ``apply_gain``.

    Args:
        ratio: Linear gain (1.0 = unity, 0.30 = soft bed under voice).

    Returns:
        Gain in decibels; very small ratios clamp to -60 dB.
    """
    return 20.0 * math.log10(max(ratio, 1e-6))


def _mix_with_pydub(
    voice_path: Path,
    music_path: Path,
    output_path: Path,
    voice_vol: float,
    music_vol: float,
    fade_in: float,
    fade_out: float,
) -> Path:
    """Render the mix with pydub.

    Args:
        voice_path: Path to the voiceover audio file.
        music_path: Path to the music stem; missing files use voice-only mix.
        output_path: Destination mix file (format follows its suffix).
        voice_vol: Linear voice gain (1.0 = full volume).
        music_vol: Linear music gain (0.30 under the voice).
        fade_in: Music fade-in length in seconds.
        fade_out: Music fade-out length in seconds.

    Returns:
        The output path.
    """
    from pydub import AudioSegment

    voice = AudioSegment.from_file(str(voice_path))
    voice = voice.apply_gain(_ratio_to_db(voice_vol))

    music_file = Path(music_path)
    if music_file.is_file():
        music = AudioSegment.from_file(str(music_file))
        music = music.apply_gain(_ratio_to_db(music_vol))
        music = music.fade_in(int(fade_in * 1000)).fade_out(int(fade_out * 1000))
        if len(music) < len(voice):
            loops = (len(voice) // len(music)) + 1
            music = music * loops
        music = music[: len(voice)]
        mixed = voice.overlay(music)
        logger.info(
            "Mixed voice (%.0fs) over music (%.0fs)",
            len(voice) / 1000,
            len(music) / 1000,
        )
    else:
        logger.warning("Music file missing (%s); exporting voice-only mix", music_file)
        mixed = voice

    output_format = output_path.suffix.lstrip(".") or "wav"
    if output_format == "mp3":
        mixed.export(
            str(output_path),
            format="mp3",
            bitrate="192k",
            parameters=["-ar", "48000"],
        )
    else:
        mixed.export(str(output_path), format="wav", parameters=["-ar", "48000"])
    return output_path


def _mix_with_moviepy(
    voice_path: Path,
    music_path: Path,
    output_path: Path,
    voice_vol: float,
    music_vol: float,
) -> Path:
    """Render the mix with MoviePy when pydub is unavailable.

    Args:
        voice_path: Path to the voiceover audio file.
        music_path: Path to the music stem; missing files use voice-only mix.
        output_path: Destination WAV mix file.
        voice_vol: Linear voice gain.
        music_vol: Linear music gain.

    Returns:
        The output path.
    """
    from moviepy import AudioFileClip, CompositeAudioClip

    voice_clip = AudioFileClip(str(voice_path))
    if hasattr(voice_clip, "with_volume_scaled"):
        voice_clip = voice_clip.with_volume_scaled(voice_vol)
    elif hasattr(voice_clip, "volumex"):
        voice_clip = voice_clip.volumex(voice_vol)

    clips = [voice_clip]
    music_clip = None
    if Path(music_path).is_file():
        music_clip = AudioFileClip(str(music_path))
        if hasattr(music_clip, "with_volume_scaled"):
            music_clip = music_clip.with_volume_scaled(music_vol)
        elif hasattr(music_clip, "volumex"):
            music_clip = music_clip.volumex(music_vol)
        clips.append(music_clip)

    mixed = CompositeAudioClip(clips)
    try:
        mixed.write_audiofile(
            str(output_path),
            fps=48000,
            nbytes=2,
            bitrate="192k",
            logger=None,
        )
    finally:
        voice_clip.close()
        if music_clip is not None:
            music_clip.close()
        mixed.close()
    return output_path


def mix_voice_and_music(
    voice_path: Path,
    music_path: Path,
    output_path: Path,
    voice_vol: float = 1.0,
    music_vol: float = 0.30,
    fade_in: float = 2.0,
    fade_out: float = 2.0,
) -> Path:
    """Combine the voiceover and music into a single audio track.

    Args:
        voice_path: Path to the primary voiceover audio file.
        music_path: Path to the background music stem (may be missing).
        output_path: Destination for the mixed audio file.
        voice_vol: Linear voice gain, default full volume (1.0).
        music_vol: Linear music gain, default 0.30 under the voice.
        fade_in: Music fade-in duration in seconds (default 2).
        fade_out: Music fade-out duration in seconds (default 2).

    Returns:
        Path to the written mix file.

    Raises:
        FileNotFoundError: If the voiceover file does not exist.
        RuntimeError: If neither pydub nor MoviePy can render the mix.
    """
    voice_file = Path(voice_path)
    if not voice_file.is_file():
        raise FileNotFoundError(f"Voiceover file not found: {voice_path}")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        return _mix_with_pydub(
            voice_file, Path(music_path), output_path,
            voice_vol, music_vol, fade_in, fade_out,
        )
    except ImportError:
        logger.warning("pydub unavailable; falling back to MoviePy mixer")
    except Exception:
        logger.exception("pydub mix failed; falling back to MoviePy mixer")

    try:
        fallback = (
            output_path
            if output_path.suffix == ".wav"
            else output_path.with_suffix(".wav")
        )
        return _mix_with_moviepy(
            voice_file, Path(music_path), fallback, voice_vol, music_vol
        )
    except ImportError as exc:
        logger.exception("No audio mixing backend available (pydub/moviepy)")
        raise RuntimeError(
            "Audio mixer backend missing (install pydub or moviepy)"
        ) from exc
    except Exception as exc:
        logger.exception("MoviePy mix failed")
        raise RuntimeError(f"Audio mix failed: {exc}") from exc
