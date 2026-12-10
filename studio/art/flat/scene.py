"""Flat-vector scene composer: background layer + character layer variants (blink x mouth) + info card + props."""
import os
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont
from .core import FC, shade, light, mix, rrect_pts, chaikin
from .chars import Spec, draw_figure
from .bgs import make_background, desk

SW, SH = 1296, 2304
OUT_W, OUT_H = 1080, 1920
_HERE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INDOOR = ("interior", "office", "library", "lab", "courtroom")
GREEN = (46, 190, 120)


def font(size):
    for p in (os.path.join(_HERE, "assets", "LilitaOne-Regular.ttf"), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _prop(cv, kind, x, y, s=1.0):
    """Flat props. (x, y) = bottom-centre."""
    if kind == "document":
        cv.rrect(x - 120 * s, y - 330 * s, x + 120 * s, y, 10 * s, (244, 238, 220), rim=.12, d=6)
        for i in range(9):
            cv.rrect(x - 84 * s, y - (280 - i * 28) * s, x + (40 + (i % 3) * 30) * s, y - (270 - i * 28) * s, 3, (170, 168, 176))
        cv.circle(x + 70 * s, y - 60 * s, 36 * s, (200, 64, 58))
    elif kind == "clock":
        cv.circle(x, y - 150 * s, 150 * s, (244, 238, 220), rim=.15)
        cv.circle(x, y - 150 * s, 120 * s, (252, 250, 244))
        cv.line([(x, y - 150 * s), (x + 20 * s, y - 240 * s)], 9 * s, (40, 40, 56))
        cv.line([(x, y - 150 * s), (x + 70 * s, y - 120 * s)], 7 * s, (40, 40, 56))
        cv.circle(x, y - 150 * s, 10 * s, (200, 64, 58))
    elif kind == "coins":
        for r in range(4):
            for c in range(5 - r):
                cv.ellipse(x - (4 - r) * 42 * s + c * 84 * s, y - r * 30 * s - 24 * s, 46 * s, 24 * s, (240, 186, 60), rim=.25, d=5)
    elif kind == "crate":
        cv.rrect(x - 130 * s, y - 220 * s, x + 130 * s, y, 8 * s, (176, 124, 76), rim=.2, hi=.1)
        for yy in (70, 150):
            cv.line([(x - 130 * s, y - yy * s), (x + 130 * s, y - yy * s)], 6, (130, 88, 56))
        cv.line([(x - 130 * s, y - 220 * s), (x + 130 * s, y)], 8, (130, 88, 56))
    elif kind == "briefcase":
        cv.rrect(x - 140 * s, y - 190 * s, x + 140 * s, y, 22 * s, (110, 70, 56), rim=.22, hi=.1)
        cv.rrect(x - 40 * s, y - 240 * s, x + 40 * s, y - 180 * s, 12 * s, (74, 50, 44))
        cv.rrect(x - 22 * s, y - 110 * s, x + 22 * s, y - 76 * s, 6, (240, 190, 60))
    elif kind == "book":
        cv.rrect(x - 160 * s, y - 70 * s, x + 160 * s, y, 8 * s, (52, 90, 178), rim=.2)
        cv.rrect(x - 150 * s, y - 52 * s, x + 150 * s, y - 20 * s, 4, (244, 238, 220))
    elif kind == "lantern":
        cv.line([(x, y), (x, y - 280 * s)], 8, (60, 56, 72))
        cv.rrect(x - 50 * s, y - 400 * s, x + 50 * s, y - 280 * s, 14, (255, 214, 120))
        cv.glow(x, y - 340 * s, 220 * s, (255, 214, 120), .45)
        cv.poly([(x - 58 * s, y - 400 * s), (x + 58 * s, y - 400 * s), (x, y - 450 * s)], (60, 56, 72))
    elif kind == "gavel":
        cv.limb((x - 20 * s, y), (x + 60 * s, y - 240 * s), 12 * s, 12 * s, (140, 92, 62), rim=.2)
        cv.rrect(x + 4 * s, y - 280 * s, x + 170 * s, y - 200 * s, 16, (120, 78, 54), rim=.25, hi=.1)
    elif kind == "key":
        cv.circle(x - 60 * s, y - 200 * s, 62 * s, (240, 190, 60), rim=.25)
        cv.circle(x - 60 * s, y - 200 * s, 30 * s, (60, 56, 80))
        cv.rrect(x - 10 * s, y - 214 * s, x + 200 * s, y - 188 * s, 10, (240, 190, 60), rim=.25)
        cv.rrect(x + 150 * s, y - 188 * s, x + 176 * s, y - 140 * s, 8, (240, 190, 60))


def _card(cv_img, text, x, y):
    """Info card (cream rounded card, bold title, green sub line) drawn straight onto an RGBA array with PIL."""
    title, _, sub = text.partition("|")
    title, sub = title.strip(), sub.strip()
    ft, fs = font(66), font(44)
    d = ImageDraw.Draw(Image.new("RGB", (4, 4)))
    tw = d.textlength(title, font=ft)
    sw = d.textlength(sub, font=fs) if sub else 0
    w = max(tw, sw) + 90
    h = 150 if sub else 112
    x0, y0 = x - w / 2, y - h / 2
    im = Image.fromarray(cv_img)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 4, y0 + 12, x0 + w + 4, y0 + h + 12], 34, fill=(10, 8, 30, 90))
    from PIL import ImageFilter
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10)))
    dr = ImageDraw.Draw(im)
    dr.rounded_rectangle([x0, y0, x0 + w, y0 + h], 34, fill=(250, 246, 232, 255))
    dr.text((x, y0 + (46 if sub else h / 2)), title, font=ft, fill=(30, 30, 44, 255), anchor="mm")
    if sub:
        dr.text((x, y0 + 106), sub, font=fs, fill=GREEN + (255,), anchor="mm")
    return np.asarray(im)


def render_scene(spec, seed):
    loc, tod, shot = spec.get("location", "city_street"), spec.get("tod", "sunset"), spec.get("shot", "medium")
    bgcv, anchors = make_background(loc, tod, seed, SW, SH)
    chars = (spec.get("characters") or [])[:3]
    n = len(chars)
    gy = anchors["ground_y"]
    indoor = loc in INDOOR
    use_desk = shot in ("medium", "closeup") and (indoor or spec.get("props")) and shot != "wide"
    if use_desk:
        anchors["desk_y"] = SH * .80
    bg = bgcv.final_rgb()
    specs = [Spec(c.get("spec", c)) for c in chars]

    def build(cv, faces):
        if shot == "closeup" and n:
            H = 690 if n == 1 else 600
            xs = [SW / 2] if n == 1 else [SW * .36, SW * .76]
            for i in range(min(n, 2)):
                draw_figure(cv, specs[i], xs[i], SH * (.455 if n == 1 else .47 + .02 * i), H, "bust", chars[i].get("emotion", "neutral"), chars[i].get("pose", "idle"),
                            turn=0.0 if n == 1 else (.7 if i == 0 else -.7), faces=faces, bust_bottom=SH)
        elif shot == "medium" and n:
            xs = [SW / 2] if n == 1 else [SW * .32, SW * .72] if n == 2 else [SW * .2, SW * .5, SW * .8]
            H = 540 if n == 1 else 400 if n == 2 else 300
            for i in range(n):
                draw_figure(cv, specs[i], xs[i], SH * (.46 if n == 1 else .5), H, "bust", chars[i].get("emotion", "neutral"), chars[i].get("pose", "idle"),
                            turn=0.0 if n == 1 else (.6 if i % 2 == 0 else -.6), faces=faces, bust_bottom=SH)
        elif n:  # wide: full figures standing on the ground
            xs = [SW / 2] if n == 1 else [SW * .33, SW * .69] if n == 2 else [SW * .22, SW * .5, SW * .78]
            Hh = 390 if n == 1 else 330 if n == 2 else 270
            for i in range(n):
                cv.ellipse(xs[i], gy + 6, Hh * .9, Hh * .12, (20, 16, 40), a=110)
                draw_figure(cv, specs[i], xs[i], gy - 2.78 * Hh, Hh, "full", chars[i].get("emotion", "neutral"), chars[i].get("pose", "idle"),
                            turn=0.0 if n == 1 else (.5 if i % 2 == 0 else -.5), faces=faces)
        if use_desk:
            desk(cv, SH * .80)
        for p in (spec.get("props") or [])[:2]:
            if shot == "wide":
                _prop(cv, p, SW * .5 + (n > 1) * 0, gy + 2, .75)
            else:
                _prop(cv, p, SW * (.2 if p != "coins" else .8), SH * .80 + 6, 1.15)

    base = FC(SW, SH)
    faces = []
    build(base, faces)
    out = {"bg": bg, "anchors": anchors, "fg": {}}
    card = spec.get("plate")
    for blink in (0, 1):
        for mouth in (0, 1, 2):
            v = base.copy()
            for k, f in enumerate(faces):
                f(v, bool(blink), mouth if k == 0 else 0)
            arr = v.final()
            if card:
                arr = _card(arr, card, SW / 2, 192 + 1920 * (0.115 if shot != "wide" else 0.12))
            out["fg"][(blink, mouth)] = arr
    out["fg_open"], out["fg_blink"] = out["fg"][(0, 0)], out["fg"][(1, 0)]
    return out
