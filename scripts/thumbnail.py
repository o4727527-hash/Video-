"""YouTube thumbnail generation: Pollinations background plus Pillow overlay.

A category-specific prompt is sent to Pollinations.ai (no API key required)
for a cinematic background; Pillow then adds a bold title with a gold shadow
and the channel logo. If the network image fails, a dark gradient fallback
guarantees a thumbnail is still produced. Heavy libraries (``requests``,
``PIL``) are imported lazily inside functions.
"""

from __future__ import annotations

import logging
from pathlib import Path
from urllib.parse import quote

logger = logging.getLogger(__name__)

#: Category -> Pollinations art style prompt.
CATEGORY_PROMPTS: dict[str, str] = {
    "history": (
        "dark cinematic historical scene, dramatic lighting, high contrast, "
        "Netflix documentary style"
    ),
    "crime": (
        "dark crime scene, foggy, mysterious, cinematic lighting, "
        "Netflix documentary style"
    ),
    "world_events": (
        "global event, dramatic sky, cinematic lighting, documentary style"
    ),
    "mysteries": (
        "mysterious scene, dark, atmospheric, cinematic, documentary style"
    ),
}

_FALLBACK_SHADOW = "#D4AF37"
_FALLBACK_FILL = "#FFFFFF"
_LOGO_SIZE = (80, 80)


def _fetch_pollinations_image(prompt: str, width: int, height: int) -> bytes:
    """Download a generated background image from Pollinations.ai.

    Args:
        prompt: Art-style prompt describing the background.
        width: Target image width in pixels.
        height: Target image height in pixels.

    Returns:
        Raw image bytes.

    Raises:
        requests.RequestException: On network or HTTP error (logged before
        re-raising so callers can switch to the gradient fallback).
    """
    import requests

    encoded = quote(prompt)
    url = (
        f"https://image.pollinations.ai/prompt/{encoded}"
        f"?width={width}&height={height}&nologo=true"
    )
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        if not response.content:
            raise ValueError("Empty image payload from Pollinations")
        logger.info("Pollinations background fetched (%d bytes)", len(response.content))
        return response.content
    except Exception as exc:
        logger.exception("Pollinations fetch failed: %s", exc)
        raise


def _load_font(name: str, size: int):
    """Load a TrueType font with a documented fallback chain.

    Args:
        name: Preferred font file name without extension.
        size: Font size in pixels.

    Returns:
        A Pillow font object; falls back to the built-in default font when no
        TrueType file can be opened.
    """
    from PIL import ImageFont

    candidates = [
        Path(f"assets/fonts/{name}.ttf"),
        Path(f"assets/fonts/Oswald-Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(str(candidate), size)
        except (OSError, IOError):
            continue
    logger.warning("No TrueType font found; using Pillow default font")
    return ImageFont.load_default()


def _draw_text_with_shadow(draw, text: str, font, position: tuple[int, int],
                           fill: str = _FALLBACK_FILL,
                           shadow: str = _FALLBACK_SHADOW) -> None:
    """Draw text with a gold offset shadow behind the white fill.

    Args:
        draw: Pillow ImageDraw instance.
        text: Text line to render.
        font: Font used for the line.
        position: Top-left ``(x, y)`` position.
        fill: Main text color (white).
        shadow: Shadow color (gold).
    """
    x, y = position
    for offset in ((3, 3), (2, 2)):
        draw.text((x + offset[0], y + offset[1]), text, font=font, fill=shadow)
    draw.text((x, y), text, font=font, fill=fill)


def _fallback_gradient(width: int, height: int):
    """Build a dark blue-black vertical gradient when no photo is available.

    Args:
        width: Image width in pixels.
        height: Image height in pixels.

    Returns:
        A Pillow RGB image.
    """
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (width, height), (10, 10, 18))
    draw = ImageDraw.Draw(image)
    for y in range(height):
        ratio = y / max(height - 1, 1)
        red = int(8 + ratio * 22)
        green = int(8 + ratio * 14)
        blue = int(16 + ratio * 34)
        draw.line([(0, y), (width, y)], fill=(red, green, blue))
    return image


def _wrap_title(title: str, max_words: int = 6, max_lines: int = 2) -> list[str]:
    """Truncate the title to at most six words and split into short lines.

    Args:
        title: Raw video title.
        max_words: Hard word limit for thumbnail legibility.
        max_lines: Maximum wrapped lines.

    Returns:
        List of title lines (possibly empty when title is blank).
    """
    words = [word for word in title.split() if word][:max_words]
    if not words:
        return []
    per_line = max(1, (len(words) + max_lines - 1) // max_lines)
    lines = [
        " ".join(words[index : index + per_line])
        for index in range(0, len(words), per_line)
    ]
    return lines


def generate_thumbnail(
    title: str, category: str, video_type: str, output_path: Path
) -> Path:
    """Render a complete thumbnail image for a video.

    Args:
        title: Video title (truncated to six words on the canvas).
        category: One of history/crime/world_events/mysteries.
        video_type: ``long`` (1280x720) or ``reels`` (1080x1920).
        output_path: Destination image file (``.jpg`` recommended).

    Returns:
        Path to the written thumbnail.
    """
    from PIL import Image, ImageDraw

    width, height = (1280, 720) if video_type == "long" else (1080, 1920)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    prompt = CATEGORY_PROMPTS.get(category, CATEGORY_PROMPTS["history"])
    try:
        image_bytes = _fetch_pollinations_image(prompt, width, height)
        from io import BytesIO

        image = Image.open(BytesIO(image_bytes)).convert("RGB")
        image = image.resize((width, height), Image.Resampling.LANCZOS)
    except Exception:
        logger.warning("Using gradient fallback thumbnail background")
        image = _fallback_gradient(width, height)

    draw = ImageDraw.Draw(image)
    font_size = 100 if video_type == "long" else 120
    font = _load_font("BebasNeue-Regular", font_size)
    lines = _wrap_title(title)

    if lines:
        line_heights = []
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=font)
            line_heights.append(bbox[3] - bbox[1])
        spacing = int(font_size * 0.15)
        total_height = sum(line_heights) + spacing * (len(lines) - 1)
        if video_type == "long":
            start_x, start_y = 48, height - total_height - 48
        else:
            start_x = (width - max(draw.textbbox((0, 0), line, font=font)[2]
                                   for line in lines)) // 2
            start_y = (height - total_height) // 2
        cursor_y = start_y
        for line, line_height in zip(lines, line_heights):
            bbox = draw.textbbox((0, 0), line, font=font)
            line_width = bbox[2] - bbox[0]
            if video_type == "reels":
                line_x = (width - line_width) // 2
            else:
                line_x = start_x
            _draw_text_with_shadow(draw, line, font, (line_x, cursor_y))
            cursor_y += line_height + spacing

    logo_path = Path("assets/logo.png")
    if logo_path.is_file():
        try:
            logo = Image.open(logo_path).convert("RGBA").resize(_LOGO_SIZE)
            logo_pos = (
                width - _LOGO_SIZE[0] - 24,
                height - _LOGO_SIZE[1] - 24,
            )
            image.paste(logo, logo_pos, logo)
        except Exception:
            logger.exception("Logo overlay skipped")

    if output_path.suffix.lower() in {".jpg", ".jpeg"}:
        image.save(output_path, format="JPEG", quality=92)
    else:
        image.save(output_path, format="PNG")
    logger.info("Thumbnail saved: %s (%s)", output_path, video_type)
    return output_path
