"""Compose one full scene (background layer + character/prop layer) at headroom size, ready for camera moves."""
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from .core import Canvas, INK, CREAM, PAL, shade, mix, SS
from .chars import Spec, draw_head, draw_torso, draw_figure
from .backgrounds import make_background, finish_haze

OUT_W, OUT_H = 1080, 1920
SW, SH = 1296, 2304          # scene size = 1.2x headroom for push-ins and pans
FONT = None
import os
_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def font(size):
    for p in (os.path.join(_HERE, "assets", "LilitaOne-Regular.ttf"), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _prop(cv, kind, x, y, s=1.0):
    """Small hand-drawn props. (x,y) = bottom-centre."""
    if kind == "document":
        cv.poly([(x - 150 * s, y), (x + 150 * s, y - 10 * s), (x + 140 * s, y - 420 * s), (x - 140 * s, y - 410 * s)], fill=(240, 226, 188), lw=3, wob=1.5)
        for i in range(11):
            cv.line([(x - 100 * s, y - (60 + i * 32) * s), (x + (60 + (i % 3) * 20) * s, y - (64 + i * 32) * s)], w=2.2, alpha=170)
        cv.poly([(x + 40 * s, y - 70 * s), (x + 120 * s, y - 72 * s), (x + 118 * s, y - 130 * s), (x + 42 * s, y - 128 * s)], fill=PAL["brick"], lw=2, alpha=210)
    elif kind == "clock":
        cv.ellipse(x, y - 190 * s, 180 * s, 180 * s, fill=(244, 232, 200), lw=5)
        for k in range(12):
            a = k * math.pi / 6
            cv.line([(x + 150 * s * math.sin(a), y - 190 * s - 150 * s * math.cos(a)), (x + 168 * s * math.sin(a), y - 190 * s - 168 * s * math.cos(a))], w=4)
        cv.line([(x, y - 190 * s), (x + 20 * s, y - 310 * s)], w=7)
        cv.line([(x, y - 190 * s), (x + 100 * s, y - 150 * s)], w=5)
    elif kind == "coins":
        for r in range(4):
            for c in range(5 - r):
                cv.ellipse(x - (4 - r) * 40 * s + c * 80 * s, y - r * 28 * s - 24 * s, 44 * s, 20 * s, fill=PAL["mustard"], lw=2.6)
    elif kind == "crate":
        cv.poly([(x - 150 * s, y), (x + 150 * s, y), (x + 150 * s, y - 250 * s), (x - 150 * s, y - 250 * s)], fill=(168, 118, 70), lw=3.4, wob=1.2)
        for yy in (80, 165):
            cv.line([(x - 150 * s, y - yy * s), (x + 150 * s, y - yy * s)], w=3)
        cv.line([(x - 150 * s, y), (x + 150 * s, y - 250 * s)], w=4)
        cv.line([(x - 150 * s, y - 250 * s), (x + 150 * s, y)], w=4)
    elif kind == "briefcase":
        cv.poly([(x - 150 * s, y), (x + 150 * s, y), (x + 150 * s, y - 200 * s), (x - 150 * s, y - 200 * s)], fill=(92, 58, 44), lw=3.4, smooth_n=1)
        cv.poly([(x - 40 * s, y - 200 * s), (x + 40 * s, y - 200 * s), (x + 40 * s, y - 250 * s), (x - 40 * s, y - 250 * s)], fill=None, lw=4)
        cv.poly([(x - 20 * s, y - 110 * s), (x + 20 * s, y - 110 * s), (x + 20 * s, y - 80 * s), (x - 20 * s, y - 80 * s)], fill=PAL["mustard"], lw=2)
    elif kind == "book":
        cv.poly([(x - 170 * s, y), (x + 170 * s, y - 8 * s), (x + 170 * s, y - 70 * s), (x - 170 * s, y - 62 * s)], fill=PAL["cobalt"], lw=3.2)
        cv.line([(x - 150 * s, y - 28 * s), (x + 150 * s, y - 34 * s)], w=2.5, color=CREAM)
    elif kind == "lantern":
        cv.line([(x, y), (x, y - 300 * s)], w=5)
        cv.poly([(x - 50 * s, y - 300 * s), (x + 50 * s, y - 300 * s), (x + 40 * s, y - 400 * s), (x - 40 * s, y - 400 * s)], fill=(255, 214, 120), lw=3.4)
        cv.poly([(x - 56 * s, y - 400 * s), (x + 56 * s, y - 400 * s), (x, y - 450 * s)], fill=INK, lw=2)
    elif kind == "gavel":
        cv.line([(x - 20 * s, y), (x + 60 * s, y - 250 * s)], w=18 * s, color=(120, 80, 50))
        cv.poly([(x + 10 * s, y - 250 * s), (x + 150 * s, y - 280 * s), (x + 160 * s, y - 220 * s), (x + 20 * s, y - 190 * s)], fill=(140, 92, 60), lw=3.4)
    elif kind == "key":
        cv.ellipse(x - 60 * s, y - 200 * s, 70 * s, 70 * s, fill=None, lw=9)
        cv.line([(x - 10 * s, y - 200 * s), (x + 200 * s, y - 200 * s)], w=11)
        cv.line([(x + 160 * s, y - 200 * s), (x + 160 * s, y - 150 * s)], w=9)
        cv.line([(x + 200 * s, y - 200 * s), (x + 200 * s, y - 140 * s)], w=9)


def _ground_shadow(cv, x, y, w):
    cv.ellipse(x, y, w, w * 0.12, fill=(30, 20, 50), ink=False, alpha=90)


def _plate(cv, text, x, y):
    f = font(54)
    d = ImageDraw.Draw(Image.new("RGB", (4, 4)))
    tw = d.textlength(text, font=f)
    pad = 26
    cv.poly([(x - tw / 2 - pad, y - 42), (x + tw / 2 + pad, y - 46), (x + tw / 2 + pad, y + 30), (x - tw / 2 - pad, y + 34)], fill=(240, 222, 170), lw=4, wob=1.2)
    tmp = Image.new("RGBA", cv.img.size, (0, 0, 0, 0))
    ImageDraw.Draw(tmp).text(((x - tw / 2) * SS, (y - 38) * SS), text, font=font(54 * SS), fill=INK + (255,))
    cv.img.alpha_composite(tmp)


def render_scene(spec, seed):
    """spec: {location,tod,shot,characters:[{id,emotion,pose,spec{...}}],props:[...],plate:str|None,date:str|None}
    Returns dict(bg=RGB np, fg_open=RGBA np, fg_blink=RGBA np, anchors)"""
    loc, tod, shot = spec.get("location", "city_street"), spec.get("tod", "sunset"), spec.get("shot", "medium")
    bgcv, anchors = make_background(loc, tod, seed, SW, SH)
    finish_haze(bgcv, SW, SH, tod)
    bg = np.asarray(bgcv.final().convert("RGB"))
    chars = spec.get("characters") or []
    gy = anchors["ground_y"]
    out = {}
    for variant in ("open", "blink"):
        cv = Canvas(SW, SH, seed=seed + 11)
        blink = variant == "blink"
        n = len(chars)
        specs = [Spec(c.get("spec", c)) for c in chars]
        if shot == "closeup" and n:
            c, sp = chars[0], specs[0]
            cx = SW / 2 + (n > 1) * -150
            Hh = 1020
            draw_torso(cv, sp, cx, SH * 0.575, 1120, 900)
            draw_head(cv, sp, cx, SH * 0.40, Hh, c.get("emotion", "neutral"), blink=blink, turn=c.get("turn", 0.0), talk=0.0)
            if n > 1:
                sp2 = specs[1]
                draw_torso(cv, sp2, SW * 0.86, SH * 0.66, 560, 600)
                draw_head(cv, sp2, SW * 0.86, SH * 0.58, 520, chars[1].get("emotion", "neutral"), blink=blink, turn=-0.5)
        elif shot == "medium" and n:
            xs = [SW / 2] if n == 1 else [SW * 0.32, SW * 0.70] if n == 2 else [SW * 0.2, SW * 0.5, SW * 0.8]
            for i, (c, sp) in enumerate(zip(chars[:3], specs[:3])):
                Hh = 620 if n == 1 else 480 if n == 2 else 360
                cx = xs[i]
                top = SH * 0.52 if n == 1 else SH * 0.55
                draw_torso(cv, sp, cx, top, Hh * 1.7, Hh * 1.5)
                draw_head(cv, sp, cx, top - Hh * 0.52, Hh, c.get("emotion", "neutral"), blink=blink, turn=(0.5 if i % 2 == 0 else -0.5) if n > 1 else c.get("turn", 0.0))
        else:  # wide: full figures on the ground
            xs = [SW / 2] if n == 1 else [SW * 0.32, SW * 0.7] if n == 2 else [SW * 0.2, SW * 0.5, SW * 0.8]
            for i, (c, sp) in enumerate(zip(chars[:3], specs[:3])):
                ht = 980 if n == 1 else 860 if n == 2 else 720
                _ground_shadow(cv, xs[i], gy + 6, ht * 0.24)
                draw_figure(cv, sp, xs[i], gy, ht, c.get("pose", "idle"), c.get("emotion", "neutral"), blink=blink, turn=0.0, tphase=i)
        for p in spec.get("props", [])[:2]:
            _prop(cv, p, SW * (0.18 if shot != "wide" else 0.5), gy if shot == "wide" else SH * 0.86, 1.1 if shot != "wide" else 0.8)
        if spec.get("plate"):
            _plate(cv, spec["plate"], SW / 2, SH * 0.18)
        out[variant] = np.asarray(cv.final())
    out["bg"] = bg
    out["fg_open"], out["fg_blink"] = out.pop("open"), out.pop("blink")
    out["anchors"] = anchors
    return out


# Default look: clean flat-vector (set STUDIO_STYLE=retro for the old hatched ink style)
if os.getenv("STUDIO_STYLE", "flat") == "flat":
    from .flat.scene import render_scene, font  # noqa: F401,F811
