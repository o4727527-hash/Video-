"""Grown-up retro-cartoon characters: long faces, strong jaws, long pointed noses, small eyes, heavy brows."""
import math
from .core import Canvas, INK, CREAM, PAL, SKIN, shade, mix, hex2rgb, SS

HAIR_COL = {"black": (30, 24, 26), "brown": (96, 58, 36), "auburn": (140, 62, 36), "blond": (214, 176, 90),
            "grey": (168, 168, 172), "white": (232, 230, 224), "red": (178, 66, 34)}
OUTFIT_COL = {"cobalt": PAL["cobalt"], "salmon": PAL["salmon"], "mustard": PAL["mustard"], "teal": PAL["teal"],
              "orange": PAL["orange"], "navy": PAL["navy"], "brick": PAL["brick"], "olive": PAL["olive"],
              "plum": PAL["plum"], "cream": (226, 212, 184), "black": (44, 40, 46), "grey": (118, 120, 128)}


class Spec:
    def __init__(self, d=None):
        d = d or {}
        self.id = str(d.get("id", "hero"))
        self.gender = d.get("gender", "m") if d.get("gender") in ("m", "f") else "m"
        self.age = d.get("age", "mid") if d.get("age") in ("young", "mid", "old") else "mid"
        self.skin = SKIN.get(d.get("skin", "light"), SKIN["light"])
        self.hair = d.get("hair", "short")
        self.hair_col = HAIR_COL.get(d.get("hair_color", "brown"), HAIR_COL["brown"])
        self.beard = d.get("facial_hair", "none")
        self.hat = d.get("headwear", "none")
        self.outfit = d.get("outfit", "coat")
        oc = d.get("outfit_color", "cobalt")
        self.coat = OUTFIT_COL.get(oc, hex2rgb(oc, PAL["cobalt"]) if str(oc).startswith("#") else PAL["cobalt"])
        self.accent = OUTFIT_COL.get(d.get("accent_color", "mustard"), PAL["mustard"])
        self.glasses = bool(d.get("glasses", False))
        self.freckles = bool(d.get("freckles", d.get("age") == "young"))
        self.nose = float(d.get("nose", 1.0))
        self.jaw = float(d.get("jaw", 1.0))


def _face_pts(cx, cy, H, jaw):
    j = 0.27 * jaw
    return [(cx - 0.25 * H, cy - 0.50 * H), (cx, cy - 0.56 * H), (cx + 0.25 * H, cy - 0.50 * H),
            (cx + 0.31 * H, cy - 0.28 * H), (cx + 0.30 * H, cy + 0.02 * H), (cx + j * H, cy + 0.30 * H),
            (cx + 0.11 * H, cy + 0.52 * H), (cx - 0.11 * H, cy + 0.52 * H), (cx - j * H, cy + 0.30 * H),
            (cx - 0.30 * H, cy + 0.02 * H), (cx - 0.31 * H, cy - 0.28 * H)]


def draw_head(cv, sp, cx, cy, H, emotion="neutral", blink=False, turn=0.0, talk=0.0):
    """Head centred at (cx,cy), height H (logical px). Light comes from the left, shadow on the right."""
    skin, sh = sp.skin, shade(sp.skin, 0.74)
    t = turn * 0.07 * H
    # back hair / hood volume behind the head
    _hair_back(cv, sp, cx, cy, H)
    # ears
    for sx in (-1, 1):
        cv.ellipse(cx + sx * 0.31 * H + t * 0.3, cy - 0.02 * H, 0.05 * H, 0.09 * H, fill=skin, lw=1.6)
    # neck
    cv.poly([(cx - 0.12 * H, cy + 0.35 * H), (cx + 0.12 * H, cy + 0.35 * H), (cx + 0.15 * H, cy + 0.66 * H), (cx - 0.15 * H, cy + 0.66 * H)],
            fill=sh, lw=1.8)
    fp = _face_pts(cx, cy, H, sp.jaw)
    p = cv.poly(fp, fill=skin, lw=2.4, smooth_n=2, wob=0.5)
    # shadow side (cool) + hatching
    shadow = [(cx + 0.10 * H + t, cy - 0.55 * H), (cx + 0.31 * H, cy - 0.28 * H), (cx + 0.30 * H, cy + 0.02 * H),
              (cx + 0.27 * H * sp.jaw, cy + 0.30 * H), (cx + 0.11 * H, cy + 0.52 * H), (cx + 0.02 * H + t, cy + 0.40 * H),
              (cx + 0.12 * H + t, cy + 0.0), (cx + 0.10 * H + t, cy - 0.30 * H)]
    sp_ = [(x * SS, y * SS) for x, y in shadow]
    cv.shade_poly(sp_, (70, 90, 170), 62)
    cv.hatch(sp_, angle=60, gap=4.2, w=0.9, alpha=90)
    # jaw line hatch (strong jaw)
    jaw_poly = [((cx - 0.27 * sp.jaw * H) * SS, (cy + 0.30 * H) * SS), ((cx - 0.11 * H) * SS, (cy + 0.52 * H) * SS),
                ((cx + 0.11 * H) * SS, (cy + 0.52 * H) * SS), ((cx + 0.27 * sp.jaw * H) * SS, (cy + 0.30 * H) * SS),
                ((cx + 0.2 * H) * SS, (cy + 0.22 * H) * SS), ((cx - 0.2 * H) * SS, (cy + 0.22 * H) * SS)]
    cv.hatch(jaw_poly, angle=-30, gap=5, w=0.8, alpha=55)
    # cheeks flush + freckles
    for sx in (-1, 1):
        cv.ellipse(cx + sx * 0.17 * H + t, cy + 0.08 * H, 0.085 * H, 0.055 * H, fill=PAL["salmon"], ink=False, alpha=48)
    if sp.freckles:
        for k in range(16):
            fx = cx + t + cv.rng.u(-0.2, 0.2) * H
            fy = cy + cv.rng.u(-0.02, 0.12) * H
            cv.ellipse(fx, fy, 0.008 * H + 0.4, 0.008 * H + 0.4, fill=shade(skin, 0.6), ink=False, alpha=170)
    # age lines
    if sp.age == "old":
        for dy in (-0.33, -0.28):
            cv.line([(cx - 0.17 * H, cy + dy * H), (cx + 0.14 * H, cy + dy * H - 0.01 * H)], w=1.0, alpha=110, smooth_n=2)
        for sx in (-1, 1):
            cv.line([(cx + sx * 0.12 * H + t, cy + 0.12 * H), (cx + sx * 0.14 * H + t, cy + 0.26 * H)], w=1.0, alpha=110, smooth_n=2)
    # eyes: small, deep under heavy brows
    ey = cy - 0.07 * H
    for sx in (-1, 1):
        ex = cx + sx * 0.125 * H + t
        if blink:
            cv.line([(ex - 0.045 * H, ey + 0.005 * H), (ex, ey + 0.018 * H), (ex + 0.045 * H, ey + 0.005 * H)], w=2.0, smooth_n=2)
        else:
            cv.poly([(ex - 0.05 * H, ey), (ex, ey - 0.027 * H), (ex + 0.05 * H, ey), (ex, ey + 0.024 * H)], fill=(250, 246, 236), lw=1.5, smooth_n=2, wob=0.2)
            px = ex + (0.012 * H * turn)
            cv.ellipse(px, ey, 0.017 * H, 0.019 * H, fill=INK, ink=False)
            cv.ellipse(px - 0.005 * H, ey - 0.006 * H, 0.005 * H, 0.005 * H, fill=(255, 255, 255), ink=False)
            cv.line([(ex - 0.055 * H, ey - 0.012 * H), (ex, ey - 0.032 * H), (ex + 0.055 * H, ey - 0.012 * H)], w=1.8, smooth_n=2)
        # bags under the eyes
        cv.line([(ex - 0.04 * H, ey + 0.04 * H), (ex, ey + 0.05 * H), (ex + 0.04 * H, ey + 0.04 * H)], w=0.9, alpha=90, smooth_n=2)
    # heavy brows
    tilt = {"neutral": 0.0, "angry": 0.05, "worried": -0.05, "surprised": -0.02, "smug": 0.02}.get(emotion, 0.0)
    lift = -0.02 * H if emotion == "surprised" else 0.0
    for sx in (-1, 1):
        bx = cx + sx * 0.125 * H + t
        inner = ey - 0.075 * H + lift - tilt * H
        outer = ey - 0.075 * H + lift + tilt * H * 0.4
        x_in, x_out = bx - sx * 0.055 * H, bx + sx * 0.075 * H
        cv.poly([(x_in, inner), (bx, min(inner, outer) - 0.025 * H), (x_out, outer), (x_out, outer + 0.022 * H), (bx, min(inner, outer) + 0.0),
                 (x_in, inner + 0.03 * H)], fill=shade(sp.hair_col, 0.8) if sp.hat != "hood" else INK, lw=1.4, smooth_n=1, wob=0.3)
    # long pointed nose
    n = 0.20 * sp.nose
    nose = [(cx + t * 1.3 - 0.015 * H, ey), (cx + t * 1.3 + 0.03 * H, ey + 0.10 * H), (cx + t * 1.6 + 0.01 * H, cy + n * H),
            (cx + t * 1.6 - 0.065 * H, cy + (n - 0.03) * H), (cx + t * 1.3 - 0.035 * H, ey + 0.08 * H)]
    cv.poly(nose, fill=mix(skin, PAL["salmon"], 0.25), lw=1.9, smooth_n=1, wob=0.3)
    sn = [(x * SS, y * SS) for x, y in [(nose[0][0] + 0.01 * H, ey), nose[1], nose[2], (nose[2][0] - 0.02 * H, nose[2][1]), (nose[1][0] - 0.01 * H, nose[1][1])]]
    cv.hatch(sn, angle=70, gap=3.2, w=0.8, alpha=100)
    cv.line([(cx + t * 1.6 - 0.05 * H, cy + (n - 0.015) * H), (cx + t * 1.6 - 0.02 * H, cy + (n + 0.005) * H)], w=1.3)
    # mouth
    my = cy + 0.31 * H
    mw = 0.09 * H
    if emotion == "smug":
        cv.line([(cx - mw + t, my + 0.01 * H), (cx + t, my + 0.012 * H), (cx + mw + t, my - 0.025 * H)], w=2.0, smooth_n=2)
    elif emotion in ("angry", "worried"):
        cv.line([(cx - mw + t, my + 0.02 * H), (cx + t, my - 0.005 * H), (cx + mw + t, my + 0.02 * H)], w=2.2, smooth_n=2)
    elif emotion == "surprised" or talk > 0.3:
        o = 0.025 * H + 0.04 * H * talk
        cv.poly([(cx - mw * 0.6 + t, my), (cx + t, my - o * 0.4), (cx + mw * 0.6 + t, my), (cx + t, my + o)], fill=(110, 40, 44), lw=1.8, smooth_n=2, wob=0.2)
    else:
        cv.line([(cx - mw + t, my), (cx + t, my + 0.008 * H), (cx + mw + t, my)], w=2.0, smooth_n=2)
    cv.line([(cx - 0.1 * H + t, my + 0.07 * H), (cx + t, my + 0.09 * H), (cx + 0.1 * H + t, my + 0.07 * H)], w=0.9, alpha=80, smooth_n=2)
    _facial_hair(cv, sp, cx, cy, H, t, my)
    if sp.glasses:
        for sx in (-1, 1):
            cv.ellipse(cx + sx * 0.125 * H + t, ey, 0.08 * H, 0.07 * H, fill=None, lw=1.8)
        cv.line([(cx - 0.045 * H + t, ey), (cx + 0.045 * H + t, ey)], w=1.6)
    _hair_front(cv, sp, cx, cy, H)
    _hat(cv, sp, cx, cy, H)


def _hair_back(cv, sp, cx, cy, H):
    c, dk = sp.hair_col, shade(sp.hair_col, 0.7)
    if sp.hat == "hood":
        cv.poly([(cx - 0.42 * H, cy + 0.65 * H), (cx - 0.46 * H, cy - 0.2 * H), (cx - 0.3 * H, cy - 0.7 * H), (cx + 0.3 * H, cy - 0.7 * H),
                 (cx + 0.46 * H, cy - 0.2 * H), (cx + 0.42 * H, cy + 0.65 * H)], fill=shade(sp.coat, 0.8), lw=2.2, smooth_n=2)
        return
    if sp.hair in ("long", "curly") or sp.gender == "f" and sp.hair not in ("bald", "short", "slicked"):
        w = 0.40 if sp.hair != "curly" else 0.46
        cv.poly([(cx - w * H, cy + 0.52 * H), (cx - (w + 0.04) * H, cy - 0.1 * H), (cx - 0.3 * H, cy - 0.6 * H), (cx + 0.3 * H, cy - 0.6 * H),
                 (cx + (w + 0.04) * H, cy - 0.1 * H), (cx + w * H, cy + 0.52 * H), (cx, cy + 0.4 * H)], fill=c, lw=2.0, smooth_n=2)
    if sp.hair == "bun":
        cv.ellipse(cx, cy - 0.64 * H, 0.14 * H, 0.12 * H, fill=c, lw=2.0)


def _hair_front(cv, sp, cx, cy, H):
    if sp.hair == "bald" or sp.hat in ("hood", "helmet"):
        return
    c = sp.hair_col
    top = [(cx - 0.31 * H, cy - 0.18 * H), (cx - 0.31 * H, cy - 0.42 * H), (cx - 0.2 * H, cy - 0.58 * H), (cx, cy - 0.64 * H), (cx + 0.2 * H, cy - 0.58 * H),
           (cx + 0.31 * H, cy - 0.42 * H), (cx + 0.31 * H, cy - 0.18 * H), (cx + 0.25 * H, cy - 0.34 * H), (cx + 0.05 * H, cy - 0.42 * H),
           (cx - 0.12 * H, cy - 0.40 * H), (cx - 0.24 * H, cy - 0.30 * H)]
    if sp.hair == "slicked":
        top[8:] = [(cx + 0.05 * H, cy - 0.46 * H), (cx - 0.15 * H, cy - 0.46 * H), (cx - 0.25 * H, cy - 0.34 * H)]
    p = cv.poly(top, fill=c, lw=2.2, smooth_n=2, wob=0.5)
    for k in range(9):
        a = -0.25 + k * 0.06
        cv.line([(cx + a * H, cy - 0.62 * H), (cx + (a + 0.03) * H, cy - 0.5 * H), (cx + (a - 0.02) * H, cy - 0.40 * H)], w=0.9, color=shade(c, 0.5), alpha=150, smooth_n=2)
    if sp.hair == "curly":
        for k in range(8):
            a = math.pi * (1.05 + 0.1 * k)
            cv.ellipse(cx + 0.36 * H * math.cos(a), cy - 0.22 * H + 0.5 * H * math.sin(a), 0.06 * H, 0.06 * H, fill=c, lw=1.6)


def _facial_hair(cv, sp, cx, cy, H, t, my):
    if sp.gender == "f" or sp.beard == "none":
        return
    c = shade(sp.hair_col, 0.9)
    if sp.beard in ("mustache", "beard", "goatee"):
        cv.poly([(cx - 0.13 * H + t, my - 0.025 * H), (cx + t, my - 0.05 * H), (cx + 0.13 * H + t, my - 0.025 * H), (cx + 0.17 * H + t, my + 0.02 * H),
                 (cx + 0.09 * H + t, my - 0.0), (cx + t, my - 0.008 * H), (cx - 0.09 * H + t, my), (cx - 0.17 * H + t, my + 0.02 * H)], fill=c, lw=1.6, smooth_n=1)
    if sp.beard == "beard":
        cv.poly([(cx - 0.29 * H, cy + 0.0), (cx - 0.26 * H, cy + 0.36 * H), (cx - 0.09 * H, cy + 0.58 * H), (cx + 0.09 * H, cy + 0.58 * H),
                 (cx + 0.26 * H, cy + 0.36 * H), (cx + 0.29 * H, cy + 0.0), (cx + 0.2 * H, cy + 0.22 * H), (cx, cy + 0.2 * H), (cx - 0.2 * H, cy + 0.22 * H)],
                fill=c, lw=2.0, smooth_n=2)
        for k in range(10):
            xx = cx + (k - 4.5) * 0.04 * H
            cv.line([(xx, cy + 0.3 * H), (xx + 0.01 * H, cy + 0.5 * H)], w=0.8, color=shade(c, 0.5), alpha=140)
    if sp.beard == "goatee":
        cv.poly([(cx - 0.06 * H, cy + 0.38 * H), (cx + 0.06 * H, cy + 0.38 * H), (cx + 0.04 * H, cy + 0.56 * H), (cx - 0.04 * H, cy + 0.56 * H)], fill=c, lw=1.6)
    if sp.beard == "sideburns":
        for sx in (-1, 1):
            cv.poly([(cx + sx * 0.3 * H, cy - 0.2 * H), (cx + sx * 0.26 * H, cy + 0.22 * H), (cx + sx * 0.2 * H, cy + 0.22 * H), (cx + sx * 0.25 * H, cy - 0.2 * H)], fill=c, lw=1.4)


def _hat(cv, sp, cx, cy, H):
    h = sp.hat
    ac = sp.accent
    dk = shade(sp.coat, 0.55)
    if h == "top_hat":
        cv.poly([(cx - 0.36 * H, cy - 0.5 * H), (cx + 0.36 * H, cy - 0.5 * H), (cx + 0.3 * H, cy - 0.58 * H), (cx - 0.3 * H, cy - 0.58 * H)], fill=(38, 34, 40), lw=2)
        cv.poly([(cx - 0.24 * H, cy - 0.56 * H), (cx + 0.24 * H, cy - 0.56 * H), (cx + 0.22 * H, cy - 1.12 * H), (cx - 0.22 * H, cy - 1.12 * H)], fill=(44, 40, 48), lw=2.2)
        cv.poly([(cx - 0.24 * H, cy - 0.6 * H), (cx + 0.24 * H, cy - 0.6 * H), (cx + 0.235 * H, cy - 0.68 * H), (cx - 0.235 * H, cy - 0.68 * H)], fill=ac, lw=1.4)
        cv.line([(cx - 0.16 * H, cy - 1.05 * H), (cx - 0.16 * H, cy - 0.72 * H)], w=2.5, color=(150, 140, 160), alpha=130)
    elif h == "bowler":
        cv.poly([(cx - 0.34 * H, cy - 0.5 * H), (cx + 0.34 * H, cy - 0.5 * H), (cx + 0.28 * H, cy - 0.56 * H), (cx - 0.28 * H, cy - 0.56 * H)], fill=(40, 36, 44), lw=2)
        cv.poly([(cx - 0.27 * H, cy - 0.54 * H), (cx - 0.25 * H, cy - 0.8 * H), (cx, cy - 0.88 * H), (cx + 0.25 * H, cy - 0.8 * H), (cx + 0.27 * H, cy - 0.54 * H)],
                fill=(48, 44, 52), lw=2.2, smooth_n=2)
    elif h in ("cap", "flat_cap"):
        cv.poly([(cx - 0.32 * H, cy - 0.44 * H), (cx - 0.3 * H, cy - 0.66 * H), (cx, cy - 0.74 * H), (cx + 0.32 * H, cy - 0.66 * H), (cx + 0.34 * H, cy - 0.44 * H)],
                fill=shade(sp.coat, 0.85), lw=2.2, smooth_n=2)
        cv.poly([(cx - 0.34 * H, cy - 0.46 * H), (cx + 0.3 * H, cy - 0.46 * H), (cx + 0.46 * H, cy - 0.4 * H), (cx - 0.2 * H, cy - 0.38 * H)], fill=dk, lw=1.8)
    elif h in ("navy_hat", "bicorne"):
        cv.poly([(cx - 0.52 * H, cy - 0.46 * H), (cx - 0.3 * H, cy - 0.78 * H), (cx, cy - 0.7 * H), (cx + 0.3 * H, cy - 0.78 * H), (cx + 0.52 * H, cy - 0.46 * H),
                 (cx, cy - 0.54 * H)], fill=(36, 40, 74), lw=2.2, smooth_n=1)
        cv.ellipse(cx, cy - 0.6 * H, 0.04 * H, 0.04 * H, fill=ac, lw=1.4)
    elif h == "bandana":
        cv.poly([(cx - 0.32 * H, cy - 0.3 * H), (cx - 0.28 * H, cy - 0.6 * H), (cx + 0.28 * H, cy - 0.6 * H), (cx + 0.32 * H, cy - 0.3 * H), (cx + 0.3 * H, cy - 0.38 * H), (cx - 0.3 * H, cy - 0.38 * H)],
                fill=PAL["brick"], lw=2.0, smooth_n=1)
        cv.poly([(cx + 0.3 * H, cy - 0.4 * H), (cx + 0.5 * H, cy - 0.32 * H), (cx + 0.46 * H, cy - 0.2 * H)], fill=PAL["brick"], lw=1.6)
    elif h == "helmet":
        cv.poly([(cx - 0.34 * H, cy - 0.2 * H), (cx - 0.33 * H, cy - 0.58 * H), (cx, cy - 0.74 * H), (cx + 0.33 * H, cy - 0.58 * H), (cx + 0.34 * H, cy - 0.2 * H),
                 (cx + 0.22 * H, cy - 0.3 * H), (cx - 0.22 * H, cy - 0.3 * H)], fill=(120, 124, 132), lw=2.4, smooth_n=2)
        cv.line([(cx - 0.3 * H, cy - 0.5 * H), (cx, cy - 0.66 * H), (cx + 0.3 * H, cy - 0.5 * H)], w=1.6, alpha=120, smooth_n=2)
    elif h == "crown":
        cv.poly([(cx - 0.26 * H, cy - 0.52 * H), (cx - 0.28 * H, cy - 0.8 * H), (cx - 0.14 * H, cy - 0.68 * H), (cx, cy - 0.86 * H), (cx + 0.14 * H, cy - 0.68 * H),
                 (cx + 0.28 * H, cy - 0.8 * H), (cx + 0.26 * H, cy - 0.52 * H)], fill=PAL["mustard"], lw=2.2)
    elif h == "bonnet":
        cv.poly([(cx - 0.36 * H, cy + 0.1 * H), (cx - 0.38 * H, cy - 0.5 * H), (cx, cy - 0.72 * H), (cx + 0.38 * H, cy - 0.5 * H), (cx + 0.36 * H, cy + 0.1 * H),
                 (cx + 0.3 * H, cy - 0.3 * H), (cx - 0.3 * H, cy - 0.3 * H)], fill=CREAM, lw=2.0, smooth_n=2)


def draw_torso(cv, sp, cx, top, W, Hh, pose="idle", sway=0.0):
    """Shoulders/torso block from y=top, width W, height Hh. Outfit-dependent."""
    c, sh = sp.coat, shade(sp.coat, 0.66)
    sx0 = sway
    body = [(cx - W * 0.5 + sx0, top + Hh * 0.10), (cx - W * 0.28 + sx0, top), (cx + W * 0.28 + sx0, top), (cx + W * 0.5 + sx0, top + Hh * 0.10),
            (cx + W * 0.46, top + Hh), (cx - W * 0.46, top + Hh)]
    cv.poly(body, fill=c, lw=2.6, smooth_n=1, wob=0.8)
    # shadow side with hatching
    sd = [((cx + W * 0.12) * SS, top * SS), ((cx + W * 0.5 + sx0) * SS, (top + Hh * 0.10) * SS), ((cx + W * 0.46) * SS, (top + Hh) * SS), ((cx + W * 0.2) * SS, (top + Hh) * SS)]
    cv.shade_poly(sd, (50, 70, 150), 85)
    cv.hatch(sd, angle=55, gap=5, w=1.0, alpha=105, cross=True)
    # fold lines
    for k in range(5):
        xx = cx - W * 0.3 + k * W * 0.15
        cv.line([(xx, top + Hh * 0.45), (xx + W * 0.03, top + Hh * 0.75), (xx - W * 0.02, top + Hh)], w=1.1, alpha=130, smooth_n=2)
    o = sp.outfit
    if o in ("coat", "suit", "uniform"):
        cv.poly([(cx - W * 0.2, top), (cx, top + Hh * 0.55), (cx - W * 0.04, top + Hh), (cx - W * 0.46, top + Hh), (cx - W * 0.4, top + Hh * 0.2)], fill=shade(c, 1.12), lw=2.0)
        cv.poly([(cx + W * 0.2, top), (cx, top + Hh * 0.55), (cx + W * 0.04, top + Hh), (cx + W * 0.46, top + Hh), (cx + W * 0.4, top + Hh * 0.2)], fill=shade(c, 0.9), lw=2.0)
        cv.poly([(cx - W * 0.08, top), (cx + W * 0.08, top), (cx, top + Hh * 0.55)], fill=(238, 232, 218), lw=1.8)
        if o != "coat":
            cv.poly([(cx - W * 0.03, top + Hh * 0.08), (cx + W * 0.03, top + Hh * 0.08), (cx + W * 0.04, top + Hh * 0.5), (cx, top + Hh * 0.6), (cx - W * 0.04, top + Hh * 0.5)],
                    fill=sp.accent if o == "uniform" else PAL["brick"], lw=1.4)
        for k in range(3):
            cv.ellipse(cx, top + Hh * (0.62 + k * 0.14), W * 0.014, W * 0.014, fill=sp.accent, lw=1.2)
        if o == "uniform":
            for k in range(3):
                cv.ellipse(cx + W * 0.24, top + Hh * (0.25 + k * 0.1), W * 0.025, W * 0.025, fill=sp.accent, lw=1.2)
            for sx in (-1, 1):
                cv.poly([(cx + sx * W * 0.46, top + Hh * 0.1), (cx + sx * W * 0.28, top), (cx + sx * W * 0.3, top + Hh * 0.07), (cx + sx * W * 0.48, top + Hh * 0.17)], fill=sp.accent, lw=1.4)
    elif o == "dress":
        cv.poly([(cx - W * 0.18, top), (cx, top + Hh * 0.22), (cx + W * 0.18, top), (cx + W * 0.1, top + Hh * 0.06), (cx - W * 0.1, top + Hh * 0.06)], fill=(240, 228, 206), lw=1.8)
        cv.line([(cx - W * 0.2, top + Hh * 0.5), (cx + W * 0.2, top + Hh * 0.5)], w=3, color=sp.accent)
    elif o == "apron":
        cv.poly([(cx - W * 0.3, top + Hh * 0.15), (cx + W * 0.3, top + Hh * 0.15), (cx + W * 0.34, top + Hh), (cx - W * 0.34, top + Hh)], fill=(236, 226, 204), lw=1.8)
    elif o == "robe":
        cv.poly([(cx - W * 0.1, top), (cx, top + Hh * 0.5), (cx + W * 0.1, top)], fill=sp.accent, lw=1.8)
    elif o == "rags":
        for k in range(6):
            cv.line([(cx - W * 0.4 + k * W * 0.16, top + Hh * 0.7), (cx - W * 0.38 + k * W * 0.16, top + Hh)], w=1.4, alpha=160)


def draw_hand(cv, sp, x, y, S, flip=1, hold=None):
    """Big hand (S ~ width). A mitten with finger lines."""
    sk = sp.skin
    cv.poly([(x - S * 0.5, y), (x - S * 0.5 * 0.9, y - S * 0.7), (x - S * 0.1, y - S * 0.95), (x + S * 0.35, y - S * 0.8), (x + S * 0.5, y - S * 0.2), (x + S * 0.3, y + S * 0.2), (x - S * 0.3, y + S * 0.2)],
            fill=sk, lw=2.2, smooth_n=2, wob=0.5)
    for k in range(3):
        cv.line([(x - S * 0.25 + k * S * 0.22, y - S * 0.85 + k * S * 0.05), (x - S * 0.22 + k * S * 0.22, y - S * 0.35)], w=1.2, alpha=160, smooth_n=1)
    cv.poly([(x - S * 0.62, y - S * 0.1), (x - S * 0.4, y - S * 0.55), (x - S * 0.3, y - S * 0.3)], fill=sk, lw=1.8)
    cv.hatch([((x + S * 0.1) * SS, (y - S * 0.8) * SS), ((x + S * 0.5) * SS, (y - S * 0.2) * SS), ((x + S * 0.3) * SS, (y + S * 0.2) * SS), ((x + S * 0.1) * SS, (y + S * 0.2) * SS)], angle=60, gap=4, w=0.8, alpha=100)
    if hold == "cuff":
        cv.poly([(x - S * 0.45, y + S * 0.15), (x + S * 0.4, y + S * 0.15), (x + S * 0.45, y + S * 0.5), (x - S * 0.5, y + S * 0.5)], fill=(238, 232, 218), lw=1.8)


def draw_figure(cv, sp, cx, feet_y, height, pose="idle", emotion="neutral", blink=False, turn=0.0, talk=0.0, tphase=0.0):
    """Full-body figure for wide shots. Head is ~1/5 of the height (long, exaggerated)."""
    H = height * 0.20
    hy = feet_y - height + H * 0.58
    sway = math.sin(tphase) * height * 0.004
    W = height * 0.34
    torso_top = hy + H * 0.56
    torso_h = height * 0.34
    leg_top = torso_top + torso_h
    # legs
    legc = shade(sp.coat, 0.55) if sp.outfit not in ("dress", "robe", "apron") else shade(sp.coat, 0.8)
    if sp.outfit in ("dress", "robe"):
        cv.poly([(cx - W * 0.46, leg_top - height * 0.02), (cx + W * 0.46, leg_top - height * 0.02), (cx + W * 0.62, feet_y - height * 0.02), (cx - W * 0.62, feet_y - height * 0.02)],
                fill=sp.coat, lw=2.4, smooth_n=1)
        shp = [((cx + W * 0.1) * SS, (leg_top) * SS), ((cx + W * 0.46) * SS, leg_top * SS), ((cx + W * 0.62) * SS, (feet_y - height * 0.02) * SS), ((cx + W * 0.2) * SS, (feet_y - height * 0.02) * SS)]
        cv.shade_poly(shp, (50, 70, 150), 85)
        cv.hatch(shp, angle=70, gap=5, w=1.0, alpha=100)
    else:
        step = math.sin(tphase) * height * 0.03 if pose == "walk" else 0
        for sx in (-1, 1):
            lx = cx + sx * W * 0.2 + sx * step * 0.5
            cv.poly([(lx - W * 0.17, leg_top - height * 0.02), (lx + W * 0.17, leg_top - height * 0.02), (lx + W * 0.15 + sx * step, feet_y - height * 0.03), (lx - W * 0.15 + sx * step, feet_y - height * 0.03)],
                    fill=legc, lw=2.2, smooth_n=1)
            cv.poly([(lx - W * 0.2 + sx * step, feet_y - height * 0.035), (lx + W * 0.3 + sx * step, feet_y - height * 0.035), (lx + W * 0.34 + sx * step, feet_y), (lx - W * 0.2 + sx * step, feet_y)],
                    fill=(40, 32, 34), lw=2.0)
        shp = [((cx + W * 0.05) * SS, leg_top * SS), ((cx + W * 0.36) * SS, leg_top * SS), ((cx + W * 0.34) * SS, feet_y * SS), ((cx + W * 0.1) * SS, feet_y * SS)]
        cv.hatch(shp, angle=65, gap=4.5, w=0.9, alpha=90)
    # arms
    sk = sp.skin
    arm = shade(sp.coat, 0.92)
    ay = torso_top + torso_h * 0.1
    for sx in (-1, 1):
        shx = cx + sx * W * 0.46
        up = pose in ("hands_up", "point") and sx == 1
        if up:
            ex, ey = shx + sx * W * 0.55, ay - torso_h * 0.15
            hx, hy2 = ex + sx * W * 0.25, ay - torso_h * 0.55
        else:
            ex, ey = shx + sx * W * 0.12, ay + torso_h * 0.45
            hx, hy2 = shx + sx * W * 0.05 - (W * 0.15 if pose == "hold" else 0) * sx, ay + torso_h * 0.88
        nx, ny = -(hy2 - ay), (hx - shx)
        n = math.hypot(nx, ny) or 1
        wd = W * 0.14
        cv.poly([(shx - nx / n * wd, ay - ny / n * wd), (shx + nx / n * wd, ay + ny / n * wd), (hx + nx / n * wd * 0.8, hy2 + ny / n * wd * 0.8), (hx - nx / n * wd * 0.8, hy2 - ny / n * wd * 0.8)],
                fill=arm, lw=2.2, smooth_n=1)
        draw_hand(cv, sp, hx, hy2 + height * 0.025, height * 0.075, flip=sx)
    draw_torso(cv, sp, cx, torso_top, W, torso_h, pose, sway)
    draw_head(cv, sp, cx + sway, hy, H, emotion, blink, turn, talk)
