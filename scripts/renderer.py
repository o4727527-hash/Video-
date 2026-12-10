"""Renderer: Pillow frames + MoviePy assembly.

Only Pillow and MoviePy are used for visuals. Transitions: cut (default) and
best-effort fade. Bitrates/sizes come from config/config.yml.

Long:  1920x1080, 30fps, H.264 6Mbps, AAC 192k 48kHz, ~600s
Reels: 1080x1920, 30fps, H.264 8Mbps, AAC 192k 48kHz, ~80s
"""
from __future__ import annotations

import logging
import textwrap
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scripts.utils import config_loader as cfg

log = logging.getLogger("vynix.renderer")

# ---------------------------------------------------------------------------
# MoviePy import (moviepy 1.0.x exposes the legacy `moviepy.editor` namespace)
# ---------------------------------------------------------------------------
try:
    from moviepy.editor import (
        AudioFileClip,
        CompositeVideoClip,
        ImageClip,
        concatenate_videoclips,
        vfx,
    )
except Exception:  # pragma: no cover - newer moviepy top-level API
    from moviepy import AudioFileClip, ImageClip, concatenate_videoclips, CompositeVideoClip  # type: ignore

    vfx = None

COLORS = {
    "bg_black": "#0A0A0F",
    "gold": "#D4AF37",
    "white": "#FFFFFF",
    "muted": "#8A8A93",
}

MOOD_BOTTOM = {
    "tense": "#2A1410",
    "epic": "#241D08",
    "sad": "#10101C",
}

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "DejaVuSans-Bold.ttf",
]


def _font(size: int) -> ImageFont.FreeTypeFont:
    for candidate in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(candidate, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _hex_rgb(value: str, fallback="#0A0A0F") -> tuple[int, int, int]:
    value = (value or fallback).lstrip("#")
    try:
        return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)
    except ValueError:
        return 10, 10, 15


# ---------------------------------------------------------------------------
# Pillow primitives
# ---------------------------------------------------------------------------
def make_background(width: int, height: int, c1: str, c2: str) -> Image.Image:
    """Vertical linear gradient from c1 (top) to c2 (bottom)."""
    top = _hex_rgb(c1, COLORS["bg_black"])
    bottom = _hex_rgb(c2, MOOD_BOTTOM["tense"])
    img = Image.new("RGB", (width, height), top)
    draw = ImageDraw.Draw(img)
    for y in range(height):
        ratio = y / max(1, height - 1)
        r = int(top[0] + (bottom[0] - top[0]) * ratio)
        g = int(top[1] + (bottom[1] - top[1]) * ratio)
        b = int(top[2] + (bottom[2] - top[2]) * ratio)
        draw.line([(0, y), (width, y)], fill=(r, g, b))
    # Subtle gold frame lines (visual identity: black / gold / white).
    draw.rectangle([18, 18, width - 19, height - 19], outline=_hex_rgb(COLORS["gold"]), width=3)
    return img


def make_text_overlay(img: Image.Image, text, font_size: int, color: str = "#FFFFFF",
                      center=None, max_width_fraction: float = 0.82, line_spacing: int = 10) -> Image.Image:
    """Draw centered wrapped text onto a copy of img. `text` may be str or list[str]."""
    img = img.copy()
    draw = ImageDraw.Draw(img)
    font = _font(font_size)
    lines: list[str] = []
    if isinstance(text, str):
        for paragraph in text.split("\n"):
            lines.extend(textwrap.wrap(paragraph, width=max(20, int(max_width_fraction * img.width / (font_size * 0.55)))) or [""])
    else:
        lines = list(text)
    line_heights = []
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        line_heights.append(bbox[3] - bbox[1])
    total_h = sum(line_heights) + line_spacing * (len(lines) - 1)
    cx, cy = center or (img.width // 2, img.height // 2)
    y = cy - total_h // 2
    fill = _hex_rgb(color, COLORS["white"])
    for line, lh in zip(lines, line_heights):
        bbox = draw.textbbox((0, 0), line, font=font)
        tw = bbox[2] - bbox[0]
        draw.text((cx - tw // 2, y), line, font=font, fill=fill)
        y += lh + line_spacing
    return img


def _caption_strip(img: Image.Image, words: list[str], gold: tuple) -> Image.Image:
    """Burned-in caption line for Reels: bold white words on a translucent band."""
    if not words:
        return img
    img = img.copy()
    draw = ImageDraw.Draw(img, "RGBA")
    text = " ".join(words)
    font = _font(max(34, img.width // 24))
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    band_y = int(img.height * 0.82)
    draw.rectangle(
        [img.width // 2 - tw // 2 - 24, band_y - 16, img.width // 2 + tw // 2 + 24, band_y + th + 22],
        fill=(10, 10, 15, 190),
    )
    draw.text((img.width // 2 - tw // 2, band_y), text, font=font, fill=(255, 255, 255, 255),
              stroke_width=2, stroke_fill=(0, 0, 0, 255))
    return img


# ---------------------------------------------------------------------------
# Scene clips
# ---------------------------------------------------------------------------
def make_scene_clip(scene: dict, size: tuple[int, int], duration: float, video_type: str,
                    caption_words: list[str] | None = None):
    width, height = size
    mood = scene.get("mood", "tense")
    bg = make_background(width, height, COLORS["bg_black"], MOOD_BOTTOM.get(mood, MOOD_BOTTOM["tense"]))

    heading_size = max(34, height // 22) if video_type == "reels" else max(38, height // 18)
    body_size = max(26, height // 30) if video_type == "reels" else max(30, height // 26)

    img = make_text_overlay(
        bg, scene.get("heading", ""), heading_size, color=COLORS["gold"],
        center=(width // 2, int(height * 0.30)),
    )
    img = make_text_overlay(
        img, scene.get("body_text", ""), body_size, color=COLORS["white"],
        center=(width // 2, int(height * 0.52)),
    )
    if caption_words:
        img = _caption_strip(img, caption_words, _hex_rgb(COLORS["gold"]))

    frame = np.array(img.convert("RGB"))
    clip = ImageClip(frame, duration=duration)
    return clip


def combine_scenes(clips: list, transitions: str = "cut"):
    transitions = (transitions or "cut").lower()
    try:
        combined = concatenate_videoclips(clips, method="chain")
    except Exception as exc:
        log.warning("concatenate method=chain failed (%s); fallback chain without effects", exc)
        combined = concatenate_videoclips(clips)

    if transitions == "fade" and vfx is not None:
        try:
            if len(clips) > 1:
                clips[0] = clips[0].fx(vfx.fadein, 0.4)
                clips[-1] = clips[-1].fx(vfx.fadeout, 0.5)
                combined = concatenate_videoclips(clips, method="chain")
        except Exception as exc:
            log.warning("fade effects unavailable (%s); using cuts", exc)
    return combined


# ---------------------------------------------------------------------------
# Final render
# ---------------------------------------------------------------------------
def _audio_duration(audio_path: str | Path, fallback: float) -> float:
    try:
        audio = AudioFileClip(str(audio_path))
        duration = float(audio.duration)
        audio.close()
        return max(1.0, duration)
    except Exception as exc:
        log.warning("Audio duration read failed (%s); using %.0fs fallback", exc, fallback)
        return float(fallback)


def render_video(scenes: list[dict], audio_path: str | Path, video_type: str, output_path: str | Path,
                 captions: list[list[str]] | None = None) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    spec = cfg.get("video", video_type, {}) or {}
    width = int(spec.get("width", 1920 if video_type == "long" else 1080))
    height = int(spec.get("height", 1080 if video_type == "long" else 1920))
    fps = int(spec.get("fps", 30))
    bitrate = str(spec.get("bitrate", "6000k" if video_type == "long" else "8000k"))
    audio_bitrate = str(spec.get("audio_bitrate", "192k"))
    target_s = float(spec.get("target_duration_s", 600 if video_type == "long" else 80))
    transitions = (cfg.get("style", "transitions", ["cut", "fade"]) or ["cut"])[0]

    audio_total = _audio_duration(audio_path, target_s)
    weights = [max(1.0, float(s.get("duration_s", 10))) for s in scenes] or [1.0]
    weight_sum = sum(weights)

    clips = []
    for i, scene in enumerate(scenes):
        duration = audio_total * weights[i] / weight_sum
        caption = captions[i] if captions and i < len(captions) else None
        clips.append(make_scene_clip(scene, (width, height), duration, video_type, caption))

    combined = combine_scenes(clips, transitions)
    try:
        audio_clip = AudioFileClip(str(audio_path))
        if hasattr(combined, "with_audio"):
            combined = combined.with_audio(audio_clip)
        else:  # legacy moviepy.editor API
            combined = combined.set_audio(audio_clip)
    except Exception as exc:
        log.warning("Audio attach failed (%s); rendering silent video", exc)

    last_error: Exception | None = None
    for attempt in range(1, cfg.get("publish", "retry_attempts", 3) + 1):
        try:
            combined.write_videofile(
                str(output_path),
                fps=fps,
                codec="libx264",
                audio_codec="aac",
                bitrate=bitrate,
                audio_bitrate=audio_bitrate,
                preset="veryfast",
                threads=2,
                ffmpeg_params=["-pix_fmt", "yuv420p"],
                logger=None,
            )
            return output_path
        except Exception as exc:
            last_error = exc
            log.warning("Render attempt %d/3 failed: %s", attempt, exc)
    raise RuntimeError(f"video render failed after retries: {last_error}")
