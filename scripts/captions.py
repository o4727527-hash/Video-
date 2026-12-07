import os
import tempfile
from PIL import Image, ImageDraw, ImageFont
from moviepy import ImageClip

CAPTION_COLOR = "#F7D21E"
STROKE_COLOR = "#1A1A1A"
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
FONT_SIZE = 76
Y_POS = int(1920 * 0.78)


def _load_font():
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return ImageFont.truetype(p, FONT_SIZE)
    return ImageFont.load_default()


def _group_words(words, max_words=3):
    groups = []
    current = []
    for w in words:
        current.append(w)
        if len(current) >= max_words:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return groups


def _make_caption_png(text, path):
    font = _load_font()
    dummy = Image.new("RGBA", (10, 10))
    draw = ImageDraw.Draw(dummy)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    pad = 24
    img = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    d.text((pad + 4, pad + 4), text, font=font, fill=(0, 0, 0, 130))
    for dx in (-3, -1, 1, 3):
        for dy in (-3, -1, 1, 3):
            d.text((pad + dx, pad + dy), text, font=font, fill=STROKE_COLOR)
    d.text((pad, pad), text, font=font, fill=CAPTION_COLOR)
    img.save(path, "PNG")


def build_captions_from_words(words, fps=30, size=(1080, 1920)):
    if not words:
        return []

    groups = _group_words(words, 3)
    clips = []
    tmpdir = tempfile.mkdtemp(prefix="captions_")

    for idx, group in enumerate(groups):
        start = float(group[0]["start"])
        end = float(group[-1]["end"])
        duration = max(0.2, end - start)

        text = " ".join(w["word"] for w in group).strip()
        if not text:
            continue
        text = text[0].upper() + text[1:]

        png_path = os.path.join(tmpdir, f"cap_{idx:04d}.png")
        _make_caption_png(text, png_path)

        clip = (
            ImageClip(png_path)
            .with_start(start)
            .with_duration(duration)
            .with_position(("center", Y_POS))
        )
        clips.append(clip)

    return clips
