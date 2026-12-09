"""Procedural background-music generation via MIDI and FluidSynth.

This module renders original, royalty-free instrumental tracks for each video
mood. A MIDI file is composed with ``midiutil`` (lazy import) from a scale and
a chord progression, then synthesized to WAV with the external ``fluidsynth``
binary and a SoundFont. If ``fluidsynth``, the SoundFont, or ``midiutil`` are
unavailable, the module never crashes: it writes a silent WAV placeholder so
the audio pipeline can continue with a warning logged instead of failing.

Volume ducking (music at 30% under the voiceover) happens at the mix stage in
``utils.audio_mixer``; this module only renders the raw music stem.
"""

from __future__ import annotations

import logging
import shutil
import struct
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

#: Mood -> (scale name, BPM, chord progression roman numerals).
MOOD_CONFIG: dict[str, dict[str, object]] = {
    "tense": {"scale": "D_minor", "tempo": 75, "progression": "i-VI-III-VII"},
    "sad": {"scale": "A_minor", "tempo": 60, "progression": "i-iv-v-i"},
    "epic": {"scale": "G_minor", "tempo": 90, "progression": "I-V-vi-IV"},
    "mysterious": {"scale": "E_minor", "tempo": 70, "progression": "i-iv-VII-III"},
    "hopeful": {"scale": "C_major", "tempo": 80, "progression": "I-V-vi-IV"},
    "dramatic": {"scale": "C_minor", "tempo": 85, "progression": "i-VI-III-VII"},
}

#: MIDI note numbers (one octave) for each supported scale.
SCALES: dict[str, list[int]] = {
    "D_minor": [62, 64, 65, 67, 69, 70, 72, 74],
    "A_minor": [57, 59, 60, 62, 64, 65, 67, 69],
    "G_minor": [55, 57, 58, 60, 62, 63, 65, 67],
    "E_minor": [52, 54, 55, 57, 59, 60, 62, 64],
    "C_major": [60, 62, 64, 65, 67, 69, 71, 72],
    "C_minor": [60, 62, 63, 65, 67, 68, 70, 72],
}

#: Chord roman numeral -> semitone offsets from the scale root.
CHORDS: dict[str, list[int]] = {
    "i": [0, 3, 7],
    "iv": [5, 8, 12],
    "v": [7, 10, 14],
    "VI": [8, 12, 15],
    "III": [3, 7, 10],
    "VII": [10, 14, 17],
    "I": [0, 4, 7],
    "V": [7, 11, 14],
    "vi": [9, 12, 16],
    "IV": [5, 9, 12],
}

_SAMPLE_RATE = 48000


def _get_scale_notes(scale_name: str) -> list[int]:
    """Return the MIDI note numbers for a scale, defaulting to C major.

    Args:
        scale_name: Key of the scale, e.g. ``"D_minor"``.

    Returns:
        List of MIDI note numbers belonging to the scale.
    """
    return list(SCALES.get(scale_name, SCALES["C_major"]))


def _build_chord_progression(
    progression: str, scale_notes: list[int]
) -> list[list[int]]:
    """Resolve a roman-numeral progression into concrete MIDI chords.

    Args:
        progression: Hyphen-separated roman numerals, e.g. ``"i-VI-III-VII"``.
        scale_notes: MIDI notes of the current scale; index 0 is the root.

    Returns:
        List of chords; each chord is a list of three MIDI note numbers.
    """
    root = scale_notes[0]
    chords: list[list[int]] = []
    for numeral in progression.split("-"):
        intervals = CHORDS.get(numeral.strip(), [0, 4, 7])
        chords.append([root + offset for offset in intervals])
    return chords


def _write_silent_wav(target: Path, duration_s: float) -> Path:
    """Write a zero-amplitude mono WAV as a rendering fallback.

    Args:
        target: Destination WAV path.
        duration_s: Length of the silent file in seconds.

    Returns:
        The path to the written WAV file.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    frames_per_chunk = _SAMPLE_RATE
    total_chunks = max(1, int(duration_s))
    remainder_frames = int((duration_s - int(duration_s)) * _SAMPLE_RATE)
    try:
        with wave.open(str(target), "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(_SAMPLE_RATE)
            silence_chunk = struct.pack(
                "<" + "h" * frames_per_chunk, *([0] * frames_per_chunk)
            )
            for _ in range(total_chunks):
                wav_file.writeframes(silence_chunk)
            if remainder_frames > 0:
                tail = struct.pack(
                    "<" + "h" * remainder_frames,
                    *([0] * remainder_frames),
                )
                wav_file.writeframes(tail)
        logger.warning("Wrote silent WAV fallback: %s (%.1fs)", target, duration_s)
    except (OSError, wave.Error) as exc:
        logger.exception("Failed to write silent WAV fallback: %s", exc)
        raise
    return target


def _compose_midi(
    mood: str, duration_s: float, midi_path: Path
) -> Optional[Path]:
    """Compose the MIDI file for a mood.

    Args:
        mood: One of the keys in ``MOOD_CONFIG``.
        duration_s: Target track length in seconds.
        midi_path: Where to write the ``.mid`` file.

    Returns:
        The MIDI path on success, or ``None`` when ``midiutil`` is unavailable.
    """
    try:
        from midiutil import MIDIFile
    except ImportError:
        logger.warning("midiutil not installed; skipping MIDI composition")
        return None

    config = MOOD_CONFIG.get(mood, MOOD_CONFIG["dramatic"])
    tempo = int(config["tempo"])  # type: ignore[arg-type]
    scale_notes = _get_scale_notes(str(config["scale"]))
    chords = _build_chord_progression(str(config["progression"]), scale_notes)

    midi = MIDIFile(numTracks=1, deinterleave=False)
    track = 0
    channel = 0
    midi.addTempo(track, 0, tempo)
    midi.addProgramChange(track, channel, 0, 0)  # Acoustic grand piano

    total_beats = max(1.0, duration_s * tempo / 60.0)
    beats_per_chord = max(1.0, total_beats / len(chords))

    for index, chord in enumerate(chords):
        start_beat = index * beats_per_chord
        for note in chord:
            midi.addNote(
                track, channel, note, start_beat, beats_per_chord, volume=78
            )
        bass_note = chord[0] - 12
        midi.addNote(
            track, channel, bass_note, start_beat, beats_per_chord, volume=64
        )

    midi_path.parent.mkdir(parents=True, exist_ok=True)
    with open(midi_path, "wb") as handle:
        midi.writeFile(handle)
    return midi_path


def generate_music(
    mood: str,
    duration_s: float,
    output_path: Path,
    soundfont_path: str = "assets/soundfonts/FluidR3_GM.sf2",
) -> Path:
    """Render an instrumental music stem for the requested mood.

    The track is synthesized with FluidSynth when available; otherwise a
    silent WAV placeholder is produced so the pipeline keeps running.

    Args:
        mood: Music mood key (tense/sad/epic/mysterious/hopeful/dramatic).
        duration_s: Desired track length in seconds.
        output_path: Desired output location; a ``.wav`` suffix enforced.
        soundfont_path: Path to the SoundFont used by FluidSynth.

    Returns:
        Path to the produced audio file (always a ``.wav`` stem).
    """
    safe_duration = max(1.0, float(duration_s))
    output = (
        output_path
        if output_path.suffix == ".wav"
        else output_path.with_suffix(".wav")
    )
    output.parent.mkdir(parents=True, exist_ok=True)

    fluidsynth_bin = shutil.which("fluidsynth")
    soundfont = Path(soundfont_path)
    if not fluidsynth_bin:
        logger.warning("fluidsynth binary not found; using silent fallback")
        return _write_silent_wav(output, safe_duration)
    if not soundfont.is_file():
        logger.warning("SoundFont missing: %s; using silent fallback", soundfont_path)
        return _write_silent_wav(output, safe_duration)

    with tempfile.TemporaryDirectory(prefix="vf_midi_") as tmp_dir:
        midi_path = Path(tmp_dir) / "track.mid"
        composed = _compose_midi(mood, safe_duration, midi_path)
        if composed is None:
            return _write_silent_wav(output, safe_duration)

        command = [
            fluidsynth_bin,
            "-ni",
            "-g",
            "0.7",
            "-r",
            str(_SAMPLE_RATE),
            str(soundfont),
            str(midi_path),
            "-F",
            str(output),
        ]
        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=180,
                check=False,
            )
            if result.returncode != 0:
                logger.error(
                    "fluidsynth exited %s: %s",
                    result.returncode,
                    (result.stderr or result.stdout)[-400:],
                )
                return _write_silent_wav(output, safe_duration)
        except (OSError, subprocess.SubprocessError) as exc:
            logger.exception("fluidsynth render failed: %s", exc)
            return _write_silent_wav(output, safe_duration)

    if not output.is_file():
        logger.error("fluidsynth reported success but %s is missing", output)
        return _write_silent_wav(output, safe_duration)

    logger.info("Music rendered: %s (mood=%s, %.1fs)", output, mood, safe_duration)
    return output
