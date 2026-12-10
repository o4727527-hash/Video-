"""Thumbnail generator — Pillow only (no external image services).

Design: black/gold/white identity, gradient background, bold title,
category pill, small logo badge, channel footer. Works fully offline.
"""
from __future__ import annotations

import logging
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from scripts.utils import config_loader as cfg

log = logging.getLogger("vynix.thumbnail")

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
]


def _font(size: int) -> ImageFont.FreeTypeFont:
    for candidate in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(candidate, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _rgb(hex_value: str, fallback=(10, 10, 15)):
    h = (hex_value or "").lstrip("#")
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return fallback


def _gradient(width: int, height: int, top: tuple, bottom: tuple) -> Image.Image:
    img = Image.new("RGB", (width, height), top)
    draw = ImageDraw.Draw(img)
    for y in range(height):
        ratio = y / max(1, height - 1)
        draw.line(
            [(0, y), (width, y)],
            fill=tuple(int(top[i] + (bottom[i] - top[i]) * ratio) for i in range(3)),
        )
    return img


def make_thumbnail(title: str, category: str, output_path: str | Path,
                   size: tuple[int, int] = (1280, 720), logo_path: str | Path | None = None) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    width, height = size
    style = cfg.get("style", "colors", {}) or {}
    black = _rgb(style.get("bg_black", "#0A0A0F"), (10, 10, 15))
    gold = _rgb(style.get("gold", "#D4AF37"), (212, 175, 55))
    white = _rgb(style.get("white", "#FFFFFF"), (255, 255, 255))

    img = _gradient(width, height, black, (34, 26, 8))
    draw = ImageDraw.Draw(img, "RGBA")
    draw.rectangle([14, 14, width - 15, height - 15], outline=gold, width=4)

    # Category pill
    pill_font = _font(max(24, height // 24))
    label = str(category or "documentary").upper()
    pb = draw.textbbox((0, 0), label, font=pill_font)
    pw, ph = pb[2] - pb[0], pb[3] - pb[1]
    px, py = 56, 52
    draw.rounded_rectangle([px - 18, py - 12, px + pw + 18, py + ph + 16], radius=14, fill=gold)
    draw.text((px, py), label, font=pill_font, fill=black)

    # Title, wrapped in bold gold/white two-tone
    title_font = _font(max(44, height // 10))
    wrapped: list[str] = []
    for raw in (title or "Vynix Factory").split("\n"):
        wrapped.extend(textwrap.wrap(raw, width=24) or [""])
    wrapped = wrapped[:4]
    line_h = int(height * 0.13)
    total_h = line_h * len(wrapped)
    y = height // 2 - total_h // 2
    for index, line in enumerate(wrapped):
        bb = draw.textbbox((0, 0), line, font=title_font)
        tw = bb[2] - bb[0]
        color = gold if index == 0 else white
        draw.text(((width - tw) // 2, y), line, font=title_font, fill=color,
                  stroke_width=2, stroke_fill=black)
        y += line_h

    # Footer
    footer_font = _font(max(20, height // 32))
    footer = "VYNiX FACTORY"
    fb = draw.textbbox((0, 0), footer, font=footer_font)
    draw.text(((width - (fb[2] - fb[0])) // 2, height - 70), footer, font=footer_font, fill=gold)

    # Logo badge (1x1 transparent placeholder; harmless when missing)
    if logo_path and Path(logo_path).exists():
        try:
            logo = Image.open(logo_path).convert("RGBA").resize((96, 96))
            img.paste(logo, (width - 130, 40), logo)
        except Exception as exc:
            log.warning("Logo badge skipped: %s", exc)

    img.save(output_path, format="PNG")
    return output_path
