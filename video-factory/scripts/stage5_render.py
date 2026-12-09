"""Stage 5: render the final MP4 from a scene plan, script and topic.

Pipeline inside :func:`render_full_video`:

1. Compose one instrumental music stem (mood per first beat; silent fallback).
2. Synthesize the full voiceover with retries (fatal after 3 attempts).
3. Duck-mix voice (100%) over music (30%) with 2-second fades.
4. Render each scene as a Pillow image (other techniques degrade to Pillow).
5. Compose clips with cut / fade 0.5s / Ken Burns slow zoom / glitch 0.3s.
6. Always write an SRT file; burn reel subtitles in when the backend allows.
7. Encode H.264 (libx264), AAC 192k / 48 kHz, 30 fps.

Heavy libraries (moviepy, PIL) are imported lazily so the pure validation
helpers can be imported and tested without them installed.
"""

from __future__ import annotations

import logging
import os
import tempfile
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_TARGET_DURATION = {"long": 600.0, "reels": 80.0}
_VALID_TECHNIQUES = {"pillow", "matplotlib", "manim", "moviepy"}
_VALID_TRANSITIONS = {"cut", "fade", "ken_burns", "glitch"}


def scene_duration_sum(scenes: list[dict[str, Any]]) -> float:
    """Sum the declared durations of a scene list.

    Args:
        scenes: Scene dicts containing a numeric ``duration_s`` key.

    Returns:
        Total duration in seconds (non-numeric entries count as zero).
    """
    total = 0.0
    for scene in scenes:
        duration = scene.get("duration_s", 0)
        if isinstance(duration, (int, float)):
            total += float(duration)
    return total


def validate_scenes(scenes_json: dict[str, Any], video_type: str) -> list[str]:
    """Validate a scene plan against the target duration and schema.

    Args:
        scenes_json: Mapping with a ``scenes`` list.
        video_type: ``long`` (target 600s) or ``reels`` (target 80s).

    Returns:
        List of human-readable error strings; empty list means valid.
    """
    errors: list[str] = []
    target = _TARGET_DURATION.get(video_type, 600.0)
    scenes = scenes_json.get("scenes", []) if isinstance(scenes_json, dict) else []

    if not scenes:
        errors.append("Scene plan contains no scenes")
        return errors

    total = scene_duration_sum(scenes)
    tolerance = target * 0.10
    if abs(total - target) > tolerance:
        errors.append(
            f"Total scene duration {total:.1f}s outside +/-10% of "
            f"target {target:.0f}s for {video_type}"
        )

    for index, scene in enumerate(scenes):
        duration = scene.get("duration_s", 0)
        if not isinstance(duration, (int, float)) or duration <= 0:
            errors.append(f"Scene {index} has invalid duration_s: {duration!r}")
        technique = scene.get("technique", "pillow")
        if technique not in _VALID_TECHNIQUES:
            errors.append(f"Scene {index} has unknown technique: {technique}")
        for key in ("transition_in", "transition_out"):
            transition = scene.get(key, "cut")
            if transition not in _VALID_TRANSITIONS:
                errors.append(f"Scene {index} has unknown {key}: {transition}")
    return errors


def render_pillow_scene(
    scene: dict[str, Any], output_dir: Path, size: tuple[int, int]
) -> Path:
    """Render one scene as a dark branded PNG using Pillow.

    Args:
        scene: Scene dict; ``content.text`` supplies the headline.
        output_dir: Directory for scene images.
        size: ``(width, height)`` in pixels.

    Returns:
        Path to the saved PNG image.
    """
    from PIL import Image, ImageDraw, ImageFont

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    image = Image.new("RGB", size, (10, 10, 18))
    draw = ImageDraw.Draw(image)
    draw.rectangle([(0, 0), (size[0], 14)], fill=(212, 175, 55))

    text = str(scene.get("content", {}).get("text", "")).strip()
    beat_index = scene.get("beat_index", 0)
    if not text:
        text = f"Beat {beat_index + 1}"

    font = None
    font_candidates = [
        "assets/fonts/BebasNeue-Regular.ttf",
        "assets/fonts/Oswald-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    font_size = int(size[1] * 0.08)
    for candidate in font_candidates:
        try:
            font = ImageFont.truetype(candidate, font_size)
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()

    words = text.split()[:6]
    lines = [" ".join(words[i : i + 3]) for i in range(0, len(words), 3)] or [""]
    line_boxes = [draw.textbbox((0, 0), line, font=font) for line in lines]
    line_heights = [box[3] - box[1] for box in line_boxes]
    spacing = int(font_size * 0.2)
    total_height = sum(line_heights) + spacing * (len(lines) - 1)
    y = (size[1] - total_height) // 2
    for line, box, height in zip(lines, line_boxes, line_heights):
        line_width = box[2] - box[0]
        x = (size[0] - line_width) // 2
        draw.text((x + 2, y + 2), line, font=font, fill=(212, 175, 55))
        draw.text((x, y), line, font=font, fill=(255, 255, 255))
        y += height + spacing

    out_path = output_dir / f"scene_{beat_index}.png"
    image.save(out_path, format="PNG")
    return out_path


def _extract_narration(script: dict[str, Any]) -> str:
    """Concatenate beat voiceovers when a full narration field is absent.

    Args:
        script: Script dict with optional ``full_narration`` and ``beats``.

    Returns:
        Plain narration text for TTS.
    """
    full = str(script.get("full_narration", "")).strip()
    if full:
        return full
    beats = script.get("beats", [])
    return "\n".join(str(beat.get("voiceover", "")) for beat in beats).strip()


def render_full_video(
    scenes_json: dict[str, Any],
    script: dict[str, Any],
    topic: dict[str, Any],
    video_type: str,
    output_dir: Path,
) -> Path:
    """Render the complete video file from scenes, script and topic metadata.

    Args:
        scenes_json: Scene plan with a ``scenes`` list.
        script: Script dict with narration and beats.
        topic: Topic metadata used for voice selection and mood default.
        video_type: ``long`` (1920x1080) or ``reels`` (1080x1920).
        output_dir: Directory receiving the MP4, SRT and assets.

    Returns:
        Path to the encoded ``video_{type}.mp4``.

    Raises:
        RuntimeError: On fatal failures (voiceover exhausted retries, no
        renderable scenes, or final encode failure).
    """
    # Lazy sibling imports (their own heavy deps are lazy as well).
    from voiceover import generate_voiceover_sync, select_voice_for_category
    from utils.music_generator import generate_music
    from utils.audio_mixer import mix_voice_and_music
    from subtitles import build_srt

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    size = (1920, 1080) if video_type == "long" else (1080, 1920)
    bitrate = os.getenv(
        "VIDEO_LONG_BITRATE" if video_type == "long" else "VIDEO_REELS_BITRATE",
        "6M" if video_type == "long" else "8M",
    )

    errors = validate_scenes(scenes_json, video_type)
    for error in errors:
        logger.warning("Scene validation: %s", error)

    scenes = scenes_json.get("scenes", [])
    total_scene_s = scene_duration_sum(scenes)
    work_dir = Path(tempfile.mkdtemp(prefix="vf_render_"))
    clips: list[Any] = []
    audio_clip: Any = None

    try:
        narration = _extract_narration(script)
        if not narration:
            raise RuntimeError("Script contains no narration text")

        # --- Voiceover (fatal after 3 attempts) ---------------------------
        voice = select_voice_for_category(str(topic.get("category", "")))
        voice_path = work_dir / "voice.mp3"
        boundaries: list[dict[str, Any]] = []
        last_error: Exception | None = None
        for attempt in range(1, 4):
            try:
                boundaries = generate_voiceover_sync(
                    narration, voice, "0%", voice_path
                )
                break
            except Exception as exc:
                last_error = exc
                logger.warning("Voiceover attempt %d/3 failed: %s", attempt, exc)
                time.sleep(2 ** attempt)
        else:
            raise RuntimeError(f"Voiceover failed after retries: {last_error}")

        # --- Music (non-fatal; silent stem on failure) --------------------
        beats = script.get("beats", [])
        mood = str(beats[0].get("music_mood", "dramatic")) if beats else "dramatic"
        music_path = work_dir / "music.wav"
        try:
            generate_music(mood, max(total_scene_s, 1.0), music_path)
            if not music_path.is_file():
                music_path = None
        except Exception:
            logger.exception("Music generation failed; continuing without music")
            music_path = None

        # --- Mix (fall back to raw voice if mixing fails) ------------------
        music_vol = float(os.getenv("MUSIC_VOLUME", "0.30"))
        mixed_path = work_dir / "mixed.wav"
        try:
            mix_voice_and_music(
                voice_path,
                music_path if music_path else voice_path,
                mixed_path,
                music_vol=music_vol,
            )
        except Exception:
            logger.exception("Audio mix failed; using raw voiceover")
            mixed_path = voice_path

        # --- Scene images (failed scenes are skipped with a warning) -------
        scene_images: list[tuple[Path, dict[str, Any]]] = []
        scenes_dir = work_dir / "scenes"
        for index, scene in enumerate(scenes):
            try:
                image_path = render_pillow_scene(scene, scenes_dir, size)
                scene_images.append((image_path, scene))
            except Exception:
                logger.exception("Skipping unrenderable scene %d", index)

        if not scene_images:
            raise RuntimeError("No scenes could be rendered")

        # --- MoviePy composition -------------------------------------------
        from moviepy import (
            AudioFileClip,
            ImageClip,
            concatenate_videoclips,
            vfx,
        )

        for image_path, scene in scene_images:
            duration = float(scene.get("duration_s", 3.0))
            clip = ImageClip(str(image_path)).with_duration(duration)
            transition_in = scene.get("transition_in", "cut")
            try:
                if transition_in == "fade":
                    clip = clip.with_effects([vfx.CrossFadeIn(0.5)])
                elif transition_in == "glitch":
                    clip = clip.with_effects([vfx.CrossFadeIn(0.3)])
                elif transition_in == "ken_burns":
                    clip = clip.with_effects(
                        [vfx.Resize(lambda t: 1.0 + 0.04 * t)]
                    )
            except Exception:
                logger.exception("Transition %s skipped on scene", transition_in)
            clips.append(clip)

        video = concatenate_videoclips(clips, method="compose")

        try:
            audio_clip = AudioFileClip(str(mixed_path))
            video = video.with_audio(audio_clip)
        except Exception:
            logger.exception("Audio track attachment failed; video stays silent")

        # --- Reel subtitle burn-in (best effort; SRT always written) ------
        srt_path = output_dir / f"subtitles_{video_type}.srt"
        build_srt(boundaries, srt_path, video_type)

        if video_type == "reels":
            try:
                from voiceover import group_words_into_cues
                from moviepy import TextClip, CompositeVideoClip

                cues = group_words_into_cues(boundaries, 3)
                overlay_clips = []
                for cue in cues:
                    text_clip = TextClip(
                        text=cue["text"],
                        font_size=64,
                        color="white",
                        stroke_color="black",
                        stroke_width=2,
                        method="label",
                    )
                    text_clip = (
                        text_clip.with_start(cue["start_ms"] / 1000.0)
                        .with_end(cue["end_ms"] / 1000.0)
                        .with_position(("center", size[1] - 320))
                    )
                    overlay_clips.append(text_clip)
                    clips.append(text_clip)
                if overlay_clips:
                    video = CompositeVideoClip([video, *overlay_clips])
            except Exception:
                logger.exception("Reel subtitle burn-in skipped; SRT remains")

        # --- Encode --------------------------------------------------------
        output_file = output_dir / f"video_{video_type}.mp4"
        video.write_videofile(
            str(output_file),
            fps=30,
            codec="libx264",
            bitrate=bitrate,
            audio_codec="aac",
            audio_bitrate="192k",
            audio_fps=48000,
            preset="medium",
            threads=3,
            logger=None,
            temp_audiofile=str(work_dir / "temp_audio.m4a"),
            remove_temp=True,
        )
        logger.info("Rendered %s: %s (%.1fs)",
                    video_type, output_file, total_scene_s)
        return output_file

    finally:
        for clip in clips:
            try:
                clip.close()
            except Exception:
                logger.debug("Clip close ignored", exc_info=True)
        if audio_clip is not None:
            try:
                audio_clip.close()
            except Exception:
                logger.debug("Audio close ignored", exc_info=True)
