"""Procedural full-frame backgrounds: sunset skies, moonlit water, lamps and windows, brick and haze.
Each returns (RGBA image, anchors) where anchors tell the motion layer where to animate."""
import math
from PIL import Image, ImageDraw, ImageFilter
import numpy as np
from .core import Canvas, INK, PAL, CREAM, shade, mix, SS, noise_field

TOD = {  # sky top, sky mid, horizon, sun/moon, light-side tint, shadow tint
    "sunset": ((52, 70, 150), (222, 118, 112), (246, 190, 96), (255, 226, 150)),
    "dusk": ((30, 40, 100), (120, 80, 130), (232, 140, 100), (255, 206, 140)),
    "night": ((12, 20, 56), (28, 52, 110), (60, 96, 150), (236, 238, 214)),
    "day": ((70, 140, 200), (150, 200, 226), (236, 226, 190), (255, 244, 190)),
    "dawn": ((70, 90, 160), (230, 150, 150), (250, 206, 140), (255, 236, 190)),
    "overcast": ((92, 104, 126), (140, 150, 160), (186, 186, 180), (226, 226, 220)),
}


def _sky(cv, W, H, tod, hz):
    top, mid, hor, sun = TOD.get(tod, TOD["sunset"])
    h1 = int(hz * 0.55)
    cv.grad_rect((0, 0, W, h1), top, mid)
    cv.grad_rect((0, h1, W, hz), mid, hor)
    return sun


def _clouds(cv, W, hz, tod, seed_off=0):
    top, mid, hor, sun = TOD.get(tod, TOD["sunset"])
    lit = mix(sun, (255, 190, 170), 0.5) if tod in ("sunset", "dusk", "dawn") else mix(sun, (210, 214, 230), 0.5)
    dark = shade(mid, 0.78)
    for k in range(7):
        cx = cv.rng.u(0, W)
        cy = cv.rng.u(hz * 0.12, hz * 0.78)
        w = cv.rng.u(220, 520)
        pts = [(cx - w / 2, cy), (cx - w * 0.35, cy - 34), (cx - w * 0.1, cy - 52), (cx + w * 0.15, cy - 40), (cx + w * 0.4, cy - 24), (cx + w / 2, cy),
               (cx + w * 0.25, cy + 16), (cx - w * 0.3, cy + 14)]
        p = cv.poly(pts, fill=lit, lw=1.8, smooth_n=2, wob=2.0, alpha=235)
        low = [(x * 1, y * 1) for x, y in p]
        cv.shade_poly([(x, y + 6 * SS) for x, y in low], dark, 70)
        cv.hatch(p, angle=18, gap=7, w=0.9, alpha=70)


def _orb(cv, W, hz, tod, sun, x=None, y=None, r=90):
    x = W * 0.72 if x is None else x
    y = hz * 0.62 if y is None else y
    g = Image.new("RGBA", cv.img.size, (0, 0, 0, 0))
    ImageDraw.Draw(g).ellipse([(x - r * 2.6) * SS, (y - r * 2.6) * SS, (x + r * 2.6) * SS, (y + r * 2.6) * SS], fill=tuple(sun) + (120,))
    cv.img.alpha_composite(g.filter(ImageFilter.GaussianBlur(r * 1.2 * SS)))
    cv.ellipse(x, y, r, r, fill=sun, lw=2.4)
    if tod == "night":
        for dx, dy, rr in ((-24, -10, 16), (18, 22, 10), (6, -30, 8)):
            cv.ellipse(x + dx, y + dy, rr, rr, fill=shade(sun, 0.8), ink=False, alpha=140)
        for k in range(46):
            sx, sy = cv.rng.u(0, W), cv.rng.u(0, hz * 0.7)
            cv.ellipse(sx, sy, 1.6, 1.6, fill=(255, 250, 224), ink=False, alpha=200)


def _ridge(cv, W, base, amp, col, seed, n=14, haze=0.0, lw=2.0, jag=0.6):
    pts = [(0, base + 400)]
    for i in range(n + 1):
        x = W * i / n
        pts.append((x, base - amp * (0.35 + 0.65 * cv.rng.u(0, 1) ** (1 - jag * 0.4)) - amp * 0.2 * math.sin(i * 1.3)))
    pts.append((W, base + 400))
    p = cv.poly(pts, fill=col, lw=lw, smooth_n=1, wob=1.5)
    cv.hatch(p, angle=75, gap=9, w=0.8, alpha=55)
    return p


def _building(cv, x, y_base, w, h, col, win_col, lit_frac=0.5, brick=True, roof="flat", lw=2.4):
    x0, x1, y0 = x, x + w, y_base - h
    p = cv.poly([(x0, y_base), (x0, y0), (x1, y0), (x1, y_base)], fill=col, lw=lw, wob=1.0)
    sh = [((x0 + w * 0.62) * SS, y0 * SS), (x1 * SS, y0 * SS), (x1 * SS, y_base * SS), ((x0 + w * 0.62) * SS, y_base * SS)]
    cv.shade_poly(sh, (36, 52, 120), 80)
    cv.hatch(sh, angle=60, gap=5, w=0.9, alpha=90)
    if brick:
        ph = 15
        for r in range(int(h / ph)):
            yy = y_base - r * ph
            cv.line([(x0 + 2, yy), (x1 - 2, yy)], w=0.7, alpha=70)
            off = (r % 2) * 14
            for cxp in range(int(x0 + off), int(x1), 28):
                cv.line([(cxp, yy), (cxp, yy - ph)], w=0.6, alpha=55)
    if roof == "gable":
        cv.poly([(x0 - 8, y0), (x0 + w / 2, y0 - w * 0.36), (x1 + 8, y0)], fill=shade(col, 0.72), lw=2.4)
    elif roof == "cornice":
        cv.poly([(x0 - 6, y0), (x1 + 6, y0), (x1 + 6, y0 - 12), (x0 - 6, y0 - 12)], fill=shade(col, 0.8), lw=2.0)
    wins = []
    cols = max(1, int(w // 46))
    rows = max(1, int((h - 40) // 70))
    for r in range(rows):
        for c in range(cols):
            wx = x0 + 16 + c * ((w - 32) / cols)
            wy = y0 + 22 + r * 70
            ww, wh = (w - 32) / cols - 12, 44
            lit = cv.rng.u(0, 1) < lit_frac
            cv.poly([(wx, wy), (wx + ww, wy), (wx + ww, wy + wh), (wx, wy + wh)], fill=win_col if lit else shade(col, 0.55), lw=1.8)
            if lit:
                wins.append((wx + ww / 2, wy + wh / 2, ww))
                cv.line([(wx + ww / 2, wy), (wx + ww / 2, wy + wh)], w=1.2, alpha=170)
            else:
                cv.line([(wx, wy + wh * 0.5), (wx + ww, wy + wh * 0.5)], w=1.0, alpha=100)
    return wins


def _lamp(cv, x, y_base, h, glow=(255, 214, 120)):
    cv.line([(x, y_base), (x, y_base - h)], w=5, smooth_n=0)
    cv.poly([(x - 12, y_base - h), (x + 12, y_base - h), (x + 9, y_base - h - 34), (x - 9, y_base - h - 34)], fill=glow, lw=2.4)
    cv.poly([(x - 16, y_base - h - 34), (x + 16, y_base - h - 34), (x, y_base - h - 52)], fill=INK, lw=2.0)
    return (x, y_base - h - 16, 150)


def _water(cv, W, hz, H, tod, sun, sunx):
    top, mid, hor, _ = TOD.get(tod, TOD["sunset"])
    wt = shade(mid, 0.85) if tod != "night" else (20, 40, 90)
    wb = shade(top, 0.8)
    cv.grad_rect((0, hz, W, H), wt, wb)
    for i in range(54):
        yy = hz + (H - hz) * (i / 54) ** 1.6
        ln = 40 + (yy - hz) * 0.5
        xx = cv.rng.u(-40, W)
        cv.line([(xx, yy), (xx + ln, yy + cv.rng.u(-1, 1))], w=1.2 + (yy - hz) / 160, color=mix(sun, (255, 255, 255), 0.2), alpha=int(70 + 80 * math.exp(-((xx - sunx) / 340) ** 2)), smooth_n=0)
    return (hz, H)


def _ground(cv, W, y0, H, col):
    cv.grad_rect((0, y0, W, H), col, shade(col, 0.6))
    for i in range(70):
        yy = y0 + (H - y0) * (i / 70) ** 1.5
        xx = cv.rng.u(0, W)
        cv.line([(xx, yy), (xx + cv.rng.u(30, 120), yy)], w=1.0 + (yy - y0) / 200, alpha=60)


def _ship(cv, x, y, s, col=(60, 44, 40), sail=CREAM):
    hull = [(x - 230 * s, y - 40 * s), (x + 250 * s, y - 50 * s), (x + 190 * s, y + 40 * s), (x - 170 * s, y + 44 * s)]
    cv.poly(hull, fill=col, lw=2.6, smooth_n=1, wob=1.0)
    for m, h in ((-80, 300), (40, 360), (150, 260)):
        cv.line([(x + m * s, y - 44 * s), (x + m * s, y - h * s)], w=6 * s + 1)
        cv.poly([(x + m * s + 4, y - (h - 10) * s), (x + (m + 100) * s, y - (h * 0.55) * s), (x + (m + 96) * s, y - 70 * s), (x + m * s + 4, y - 70 * s)], fill=sail, lw=2.2, smooth_n=1, wob=1.2)
        cv.hatch([(x + (m + 40) * s) * SS, (y - (h * 0.8) * s) * SS] and [((x + (m + 40) * s) * SS, (y - (h * 0.9) * s) * SS), ((x + (m + 100) * s) * SS, (y - (h * 0.55) * s) * SS), ((x + (m + 96) * s) * SS, (y - 70 * s) * SS), ((x + (m + 40) * s) * SS, (y - 70 * s) * SS)], angle=70, gap=6, w=0.8, alpha=80)
    return (x + 140 * s, y - 300 * s)


def make_background(loc, tod, seed, W, H):
    cv = Canvas(W, H, bg=(0, 0, 0, 255), seed=seed)
    hz = int(H * 0.46)
    anchors = {"water": None, "lamps": [], "windows": [], "smoke": [], "flags": [], "stars": tod == "night", "ground_y": int(H * 0.80)}
    sun = _sky(cv, W, H, tod, hz)
    if loc in ("sea", "harbor", "ship_deck"):
        hz = int(H * 0.50)
        _orb(cv, W, hz, tod, sun, x=W * 0.30, y=hz - 80, r=80)
        _clouds(cv, W, hz, tod)
        anchors["water"] = _water(cv, W, hz, H, tod, sun, W * 0.30)
        if loc == "harbor":
            _ridge(cv, W, hz + 4, 90, shade(TOD[tod][1], 0.6), seed, haze=0.4)
            for i in range(5):
                anchors["windows"] += _building(cv, 40 + i * 230, hz + 6, 180, cv.rng.u(130, 260), shade((150, 90, 80), 0.9), (255, 220, 130), 0.6, roof=cv.rng.c(["gable", "cornice"]))
            cv.poly([(0, int(H * 0.72)), (W, int(H * 0.72)), (W, H), (0, H)], fill=(110, 80, 64), lw=3)
            for k in range(14):
                cv.line([(k * 100, int(H * 0.72)), (k * 100 - 40, H)], w=1.6, alpha=120)
            anchors["ground_y"] = int(H * 0.76)
        elif loc == "sea":
            anchors["flags"] = []
            _ship(cv, W * 0.7, hz + 20, 0.9)
            _ridge(cv, W, hz + 6, 40, shade(TOD[tod][1], 0.7), seed + 1, 20)
            anchors["ground_y"] = int(H * 0.86)
        else:
            _ship(cv, W * 0.5, hz + 26, 0.5)
            cv.poly([(0, int(H * 0.70)), (W, int(H * 0.70)), (W, H), (0, H)], fill=(120, 86, 60), lw=3)
            for k in range(22):
                cv.line([(0, int(H * 0.70) + k * 40), (W, int(H * 0.70) + k * 40)], w=1.4, alpha=110)
            for x in (80, W - 80):
                cv.line([(x, int(H * 0.70)), (x, int(H * 0.34))], w=10)
            cv.line([(80, int(H * 0.40)), (W - 80, int(H * 0.46))], w=2.6)
            anchors["flags"] = [(W - 80, int(H * 0.34), 150)]
            anchors["ground_y"] = int(H * 0.84)
    elif loc in ("city_street", "old_town"):
        _orb(cv, W, hz, tod, sun, r=70)
        _clouds(cv, W, hz, tod)
        _ridge(cv, W, hz + 30, 80, shade(TOD[tod][1], 0.6), seed)
        base = int(H * 0.72)
        bcol = [(176, 98, 86), (190, 140, 84), (86, 120, 140), (150, 90, 96), (110, 120, 96)]
        xx = -30
        k = 0
        while xx < W:
            bw = int(cv.rng.u(170, 260))
            hh = cv.rng.u(H * 0.30, H * 0.52)
            anchors["windows"] += _building(cv, xx, base, bw, hh, shade(bcol[k % 5], 0.95), (255, 214, 120), 0.45 if tod != "day" else 0.15, roof=cv.rng.c(["gable", "cornice", "flat"]))
            xx += bw - 6
            k += 1
        cv.poly([(0, base), (W, base), (W, H), (0, H)], fill=(96, 84, 88), lw=3)
        for i in range(40):
            cv.line([(cv.rng.u(0, W), cv.rng.u(base + 10, H)), (cv.rng.u(0, W), cv.rng.u(base + 10, H))], w=1.2, alpha=70)
        for lx in (140, W - 160):
            anchors["lamps"].append(_lamp(cv, lx, base + 40, 360))
        anchors["ground_y"] = int(H * 0.80)
    elif loc in ("interior", "office", "courtroom", "library", "lab"):
        wall = {"interior": (170, 110, 90), "office": (126, 150, 140), "courtroom": (120, 86, 66), "library": (110, 70, 60), "lab": (130, 156, 160)}[loc]
        cv.grad_rect((0, 0, W, H), shade(wall, 1.05), shade(wall, 0.62))
        for x in range(0, W, 54):
            cv.line([(x, 0), (x, int(H * 0.74))], w=1.2, alpha=60)
        # window with moon/sun
        wx0, wy0, ww, wh = int(W * 0.58), int(H * 0.16), 300, 420
        cv.poly([(wx0, wy0), (wx0 + ww, wy0), (wx0 + ww, wy0 + wh), (wx0, wy0 + wh)], fill=TOD[tod][1], lw=6)
        cv.grad_rect((wx0 + 6, wy0 + 6, wx0 + ww - 6, wy0 + wh - 6), TOD[tod][0], TOD[tod][2])
        cv.ellipse(wx0 + 200, wy0 + 130, 40, 40, fill=sun, lw=2)
        cv.line([(wx0 + ww / 2, wy0), (wx0 + ww / 2, wy0 + wh)], w=6)
        cv.line([(wx0, wy0 + wh * 0.5), (wx0 + ww, wy0 + wh * 0.5)], w=6)
        anchors["windows"].append((wx0 + ww / 2, wy0 + wh / 2, 260))
        if loc == "library":
            for r in range(5):
                yy = int(H * 0.12) + r * 160
                cv.line([(40, yy), (int(W * 0.5), yy)], w=6)
                for b in range(18):
                    bx = 50 + b * 24
                    bh = cv.rng.u(70, 120)
                    cv.poly([(bx, yy), (bx + 20, yy), (bx + 20, yy - bh), (bx, yy - bh)], fill=cv.rng.c([PAL["cobalt"], PAL["brick"], PAL["mustard"], PAL["teal"], PAL["plum"]]), lw=1.6)
        if loc == "courtroom":
            cv.poly([(int(W * 0.1), int(H * 0.55)), (int(W * 0.7), int(H * 0.55)), (int(W * 0.7), int(H * 0.74)), (int(W * 0.1), int(H * 0.74))], fill=(92, 60, 44), lw=3)
        fl = int(H * 0.74)
        cv.grad_rect((0, fl, W, H), (120, 80, 60), (70, 46, 40))
        for i in range(16):
            cv.line([(0, fl + i * (H - fl) / 16), (W, fl + i * (H - fl) / 16)], w=1.4, alpha=110)
        for i in range(10):
            cv.line([(W * i / 9, fl), (W * (i - 4.5) / 2.2 + W / 2, H)], w=1.2, alpha=90)
        anchors["lamps"].append((int(W * 0.22), int(H * 0.28), 240))
        cv.line([(int(W * 0.22), 0), (int(W * 0.22), int(H * 0.25))], w=3)
        cv.poly([(int(W * 0.22) - 40, int(H * 0.25)), (int(W * 0.22) + 40, int(H * 0.25)), (int(W * 0.22) + 22, int(H * 0.285)), (int(W * 0.22) - 22, int(H * 0.285))], fill=(250, 214, 120), lw=2.4)
        anchors["ground_y"] = int(H * 0.86)
    elif loc in ("desert", "mountains", "snow", "forest", "battlefield"):
        _orb(cv, W, hz, tod, sun, r=76)
        _clouds(cv, W, hz, tod)
        gcol = {"desert": (214, 160, 96), "mountains": (116, 130, 110), "snow": (214, 224, 236), "forest": (66, 100, 70), "battlefield": (120, 100, 76)}[loc]
        far = shade(mix(TOD[tod][1], gcol, 0.3), 0.75)
        _ridge(cv, W, hz + 20, 240 if loc in ("mountains", "snow") else 90, far, seed, 11 if loc != "desert" else 6, jag=1.0 if loc == "mountains" else 0.5)
        _ridge(cv, W, hz + 70, 150, shade(gcol, 0.72), seed + 3, 10)
        _ground(cv, W, hz + 100, H, gcol)
        if loc == "forest":
            for i in range(14):
                tx = cv.rng.u(0, W)
                ty = cv.rng.u(hz + 110, H * 0.86)
                s = 0.6 + (ty - hz) / H * 1.6
                cv.poly([(tx - 8 * s, ty), (tx + 8 * s, ty), (tx + 6 * s, ty - 170 * s), (tx - 6 * s, ty - 170 * s)], fill=(78, 56, 44), lw=2.2)
                for j in range(3):
                    cv.poly([(tx - (90 - j * 18) * s, ty - (110 + j * 60) * s), (tx, ty - (230 + j * 60) * s), (tx + (90 - j * 18) * s, ty - (110 + j * 60) * s)], fill=shade(gcol, 0.8 + j * 0.1), lw=2.2, smooth_n=1, wob=1.2)
        if loc == "battlefield":
            for i in range(5):
                anchors["smoke"].append((cv.rng.u(80, W - 80), hz + cv.rng.u(80, 300)))
            for i in range(9):
                fx = cv.rng.u(40, W - 40)
                fy = cv.rng.u(hz + 140, H * 0.82)
                cv.line([(fx, fy), (fx, fy - 90)], w=4)
        anchors["ground_y"] = int(H * 0.84)
    else:  # fallback: generic dramatic horizon
        _orb(cv, W, hz, tod, sun)
        _clouds(cv, W, hz, tod)
        _ridge(cv, W, hz + 20, 120, shade(TOD[tod][1], 0.6), seed)
        _ground(cv, W, hz + 60, H, (110, 90, 80))
    return cv, anchors


def finish_haze(cv, W, H, tod):
    """Cool depth haze toward the horizon and a warm salmon light wash from one side (applied last)."""
    a = np.zeros((H * SS, W * SS, 4), np.uint8)
    top, mid, hor, sun = TOD.get(tod, TOD["sunset"])
    ys = np.linspace(0, 1, H * SS, dtype=np.float32)
    haze = np.exp(-((ys - 0.50) / 0.14) ** 2)
    a[..., 0] = hor[0]
    a[..., 1] = hor[1]
    a[..., 2] = hor[2]
    a[..., 3] = (haze * 70).astype(np.uint8)[:, None]
    cv.img.alpha_composite(Image.fromarray(a, "RGBA"))
    xs = np.linspace(0, 1, W * SS, dtype=np.float32)
    warm = np.zeros((H * SS, W * SS, 4), np.uint8)
    warm[..., 0], warm[..., 1], warm[..., 2] = 255, 150, 120
    warm[..., 3] = ((1 - xs) ** 1.6 * 46).astype(np.uint8)[None, :]
    cv.img.alpha_composite(Image.fromarray(warm, "RGBA"))
    cool = np.zeros((H * SS, W * SS, 4), np.uint8)
    cool[..., 0], cool[..., 1], cool[..., 2] = 40, 60, 140
    cool[..., 3] = (xs ** 1.8 * 52).astype(np.uint8)[None, :]
    cv.img.alpha_composite(Image.fromarray(cool, "RGBA"))
