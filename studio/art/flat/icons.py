"""Flat info-graphic overlays: pop-in icons (flags, hand-stop, thermometer, ...) and a ranked-level pill, composited over any frame."""
import math
import os
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont
from .core import FC, shade, light, ellipse_pts, rrect_pts, chaikin

ICONS = ["flag_uk", "flag_us", "flag_de", "flag_fr", "flag_ru", "flag_jp", "flag_ma", "flag_it", "flag_es", "flag_cn", "hand_stop", "thermometer", "sun", "wrench_x", "check",
         "cross", "question", "drop", "clock", "arrow_up", "arrow_down", "skull", "bolt", "fire", "star", "coin", "gear", "heart", "warning", "lock", "magnifier", "shield"]
_FONT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "assets", "LilitaOne-Regular.ttf")
_cache = {}
RED, BLUE, WHITE, YEL, GRN, DK = (214, 52, 56), (40, 72, 170), (248, 246, 240), (246, 196, 40), (52, 176, 110), (34, 30, 44)


def _star(cx, cy, r, n=5, rot=-90, inner=.4):
    pts = []
    for i in range(n * 2):
        a = math.radians(rot + i * 180 / n)
        rr = r if i % 2 == 0 else r * inner
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


def _flag(c, name):
    x0, y0, x1, y1 = 8, 22, 92, 78
    w, h = x1 - x0, y1 - y0

    def clip(col, a, b, c2, d):
        c.poly([(a, b), (c2, b), (c2, d), (a, d)], col)
    c.rrect(x0 - 2, y0 - 2, x1 + 2, y1 + 2, 8, (255, 255, 255))
    if name in ("flag_de", "flag_ru", "flag_es"):
        cols = {"flag_de": [(20, 20, 24), RED, YEL], "flag_ru": [WHITE, (30, 70, 170), RED], "flag_es": [RED, YEL, RED]}[name]
        for i, col in enumerate(cols):
            clip(col, x0, y0 + h * i / 3, x1, y0 + h * (i + 1) / 3 + .5)
    elif name in ("flag_fr", "flag_it"):
        cols = {"flag_fr": [(30, 70, 170), WHITE, RED], "flag_it": [GRN, WHITE, RED]}[name]
        for i, col in enumerate(cols):
            clip(col, x0 + w * i / 3, y0, x0 + w * (i + 1) / 3 + .5, y1)
    elif name == "flag_jp":
        clip(WHITE, x0, y0, x1, y1); c.circle(50, 50, 15, RED)
    elif name == "flag_ma":
        clip(RED, x0, y0, x1, y1)
        pts = _star(50, 51, 17, 5, -90, .382); c.line(pts + [pts[0]], 3.5, (30, 120, 70))
        c.line([(50, 36), (58, 61), (38, 45), (62, 45), (42, 61), (50, 36)], 3.0, (30, 120, 70))
    elif name == "flag_cn":
        clip(RED, x0, y0, x1, y1); c.poly(_star(26, 38, 11), YEL)
        for (sx, sy) in ((40, 29), (46, 36), (46, 45), (40, 52)):
            c.poly(_star(sx, sy, 4), YEL)
    elif name == "flag_us":
        for i in range(7):
            clip(RED if i % 2 == 0 else WHITE, x0, y0 + h * i / 7, x1, y0 + h * (i + 1) / 7 + .5)
        clip(BLUE, x0, y0, x0 + w * .45, y0 + h * 4 / 7)
        for i in range(3):
            for j in range(4):
                c.circle(x0 + 7 + j * 8, y0 + 7 + i * 9, 1.6, WHITE)
    else:  # uk
        clip(BLUE, x0, y0, x1, y1)
        c.line([(x0, y0), (x1, y1)], 9, WHITE); c.line([(x0, y1), (x1, y0)], 9, WHITE)
        c.line([(x0, y0), (x1, y1)], 4, RED); c.line([(x0, y1), (x1, y0)], 4, RED)
        clip(WHITE, x0, 43, x1, 57); clip(WHITE, 43, y0, 57, y1)
        clip(RED, x0, 46, x1, 54); clip(RED, 46, y0, 54, y1)


def _draw(name, c):
    if name.startswith("flag_"):
        _flag(c, name)
    elif name == "hand_stop":
        c.rrect(30, 40, 72, 86, 12, (250, 214, 170), rim=.18)
        for i, (x, top) in enumerate(((28, 22), (40, 12), (52, 10), (64, 16))):
            c.rrect(x, top, x + 11, 56, 5, (250, 214, 170), rim=.14)
        c.poly([(14, 52), (32, 66), (34, 58), (20, 44)], (250, 214, 170))
        c.circle(50, 88, 3, (250, 214, 170))
    elif name == "thermometer":
        c.rrect(40, 10, 60, 66, 10, (240, 240, 244), rim=.15); c.circle(50, 76, 17, (240, 240, 244), rim=.15)
        c.rrect(46, 30, 54, 70, 4, RED); c.circle(50, 76, 11, RED)
        for y in (20, 30, 40):
            c.line([(64, y), (72, y)], 3, DK)
    elif name == "sun":
        for i in range(12):
            a = math.radians(i * 30)
            c.line([(50 + 28 * math.cos(a), 50 + 28 * math.sin(a)), (50 + 42 * math.cos(a), 50 + 42 * math.sin(a))], 6, YEL)
        c.circle(50, 50, 22, YEL, rim=.2)
    elif name == "wrench_x":
        c.limb((24, 76), (62, 38), 6, 6, (170, 176, 188), rim=.2)
        c.circle(68, 32, 16, (170, 176, 188)); c.circle(72, 28, 8, (255, 255, 255, ), a=255)
        c.line([(60, 60), (92, 92)], 9, RED); c.line([(92, 60), (60, 92)], 9, RED)
    elif name == "check":
        c.circle(50, 50, 40, GRN, rim=.2); c.line([(30, 52), (44, 66), (72, 36)], 10, WHITE)
    elif name == "cross":
        c.circle(50, 50, 40, RED, rim=.2); c.line([(33, 33), (67, 67)], 10, WHITE); c.line([(67, 33), (33, 67)], 10, WHITE)
    elif name == "question":
        c.circle(50, 50, 40, BLUE, rim=.2)
        c.line(chaikin([(36, 38), (40, 26), (54, 24), (62, 34), (56, 46), (50, 54)], 2, False), 8, WHITE); c.circle(50, 70, 5, WHITE)
    elif name == "drop":
        c.poly(chaikin([(50, 8), (78, 52), (74, 72), (50, 90), (26, 72), (22, 52)], 3), (60, 150, 235), rim=.2, hi=.25)
    elif name == "clock":
        c.circle(50, 50, 40, (250, 248, 240), rim=.15); c.circle(50, 50, 34, (255, 255, 255))
        c.line([(50, 50), (50, 24)], 6, DK); c.line([(50, 50), (68, 58)], 5, DK); c.circle(50, 50, 4, RED)
    elif name in ("arrow_up", "arrow_down"):
        s = -1 if name == "arrow_up" else 1
        col = GRN if s < 0 else RED
        c.poly([(50, 50 + s * 40), (18, 50 - s * 4), (38, 50 - s * 4), (38, 50 - s * 38), (62, 50 - s * 38), (62, 50 - s * 4), (82, 50 - s * 4)], col, rim=.2)
    elif name == "skull":
        c.ellipse(50, 42, 30, 28, (246, 244, 236), rim=.15); c.rrect(36, 58, 64, 82, 6, (246, 244, 236))
        c.ellipse(38, 44, 8, 9, DK); c.ellipse(62, 44, 8, 9, DK); c.poly([(50, 52), (45, 62), (55, 62)], DK)
        for x in (42, 50, 58):
            c.line([(x, 70), (x, 80)], 2, DK)
    elif name == "bolt":
        c.poly([(58, 6), (24, 56), (46, 56), (38, 94), (76, 40), (54, 40)], YEL, rim=.2, hi=.2)
    elif name == "fire":
        c.poly(chaikin([(50, 6), (74, 38), (80, 62), (66, 88), (34, 88), (20, 62), (30, 36), (42, 44)], 3), (240, 110, 40), rim=.2)
        c.poly(chaikin([(50, 40), (64, 62), (60, 82), (40, 82), (36, 62)], 3), YEL)
    elif name == "star":
        c.poly(_star(50, 54, 42), YEL, rim=.2, hi=.2)
    elif name == "coin":
        c.circle(50, 50, 38, (240, 188, 52), rim=.25); c.circle(50, 50, 28, (250, 214, 100)); c.line([(50, 32), (50, 68)], 6, (210, 150, 30))
    elif name == "gear":
        for i in range(8):
            a = math.radians(i * 45)
            c.limb((50 + 24 * math.cos(a), 50 + 24 * math.sin(a)), (50 + 36 * math.cos(a), 50 + 36 * math.sin(a)), 7, 7, (170, 176, 190))
        c.circle(50, 50, 28, (170, 176, 190), rim=.2); c.circle(50, 50, 11, (60, 64, 80))
    elif name == "heart":
        c.poly(chaikin([(50, 86), (14, 50), (16, 28), (34, 20), (50, 34), (66, 20), (84, 28), (86, 50)], 3), RED, rim=.2, hi=.2)
    elif name == "warning":
        c.poly(chaikin([(50, 10), (92, 84), (8, 84)], 1), YEL, rim=.2); c.line([(50, 36), (50, 62)], 8, DK); c.circle(50, 74, 5, DK)
    elif name == "lock":
        c.line(chaikin([(32, 46), (32, 28), (50, 14), (68, 28), (68, 46)], 2, False), 8, (170, 176, 190))
        c.rrect(24, 44, 76, 88, 8, YEL, rim=.2); c.circle(50, 62, 6, DK); c.rrect(47, 62, 53, 76, 2, DK)
    elif name == "magnifier":
        c.circle(42, 42, 26, (220, 240, 255), rim=.1); c.line(ellipse_pts(42, 42, 26, 26, 36), 7, (90, 96, 120)); c.line([(62, 62), (88, 88)], 11, (90, 96, 120))
    elif name == "shield":
        c.poly(chaikin([(50, 8), (86, 20), (84, 56), (50, 92), (16, 56), (14, 20)], 2), BLUE, rim=.2, hi=.15); c.line([(50, 24), (50, 70)], 5, WHITE); c.line([(32, 40), (68, 40)], 5, WHITE)
    else:
        c.circle(50, 50, 38, YEL)


def icon(name, size=170):
    key = (name, size)
    if key not in _cache:
        c = FC(100, 100)
        _draw(name if name in ICONS else "star", c)
        im = c.final()
        sh = np.zeros_like(im)  # soft drop shadow
        sh[..., 3] = (im[..., 3] * .35).astype(np.uint8); sh[..., :3] = (10, 8, 30)
        sh = cv2.GaussianBlur(sh, (0, 0), 2.2)
        out = np.zeros((106, 106, 4), np.uint8)
        out[5:105, 3:103] = sh[0:100, 0:100] if False else sh
        a = out[..., 3:4].astype(np.float32) / 255
        big = np.zeros((106, 106, 4), np.float32)
        big[..., :3] = sh[..., :3].mean() if False else 0
        res = np.zeros((106, 106, 4), np.float32)
        sh_full = np.zeros((106, 106, 4), np.float32); sh_full[4:104, 3:103] = sh
        ic = np.zeros((106, 106, 4), np.float32); ic[2:102, 3:103] = im
        a_s, a_i = sh_full[..., 3:4] / 255, ic[..., 3:4] / 255
        oa = a_i + a_s * (1 - a_i)
        rgb = (ic[..., :3] * a_i + sh_full[..., :3] * a_s * (1 - a_i)) / np.maximum(oa, 1e-4)
        arr = np.dstack([rgb, oa * 255]).astype(np.uint8)
        _cache[key] = cv2.resize(arr, (size, size), interpolation=cv2.INTER_AREA)
    return _cache[key]


def _blend(frame, spr, cx, cy, scale=1.0, alpha=1.0):
    if scale <= 0.02 or alpha <= 0:
        return frame
    h0, w0 = spr.shape[:2]
    w, h = max(2, int(w0 * scale)), max(2, int(h0 * scale))
    s = cv2.resize(spr, (w, h), interpolation=cv2.INTER_LINEAR if scale < 1 else cv2.INTER_CUBIC)
    x0, y0 = int(cx - w / 2), int(cy - h / 2)
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(frame.shape[1], x0 + w), min(frame.shape[0], y0 + h)
    if xb <= xa or yb <= ya:
        return frame
    s = s[ya - y0:yb - y0, xa - x0:xb - x0]
    a = (s[..., 3:4].astype(np.float32) / 255.0) * alpha
    reg = frame[ya:yb, xa:xb].astype(np.float32)
    frame[ya:yb, xa:xb] = np.clip(reg * (1 - a) + s[..., :3].astype(np.float32) * a, 0, 255).astype(np.uint8)
    return frame


def _pop(t, delay):
    x = (t - delay) / 0.38
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0 + 0.02 * math.sin((t - delay) * 3)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def level_pill(n, of, label):
    key = ("lvl", n, of, label)
    if key in _cache:
        return _cache[key]
    W, H = 760, 190
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([4, 14, W - 4, 150], 56, fill=(20, 18, 34, 235), outline=(246, 196, 40, 255), width=5)
    f1, f2 = ImageFont.truetype(_FONT, 54), ImageFont.truetype(_FONT, 36)
    d.text((40, 60), f"LEVEL {n}", font=f1, fill=(255, 255, 255, 255), anchor="lm")
    seg = 36
    for i in range(of):
        x = 330 + i * (seg + 12)
        d.rounded_rectangle([x, 44, x + seg, 76], 8, fill=(246, 196, 40, 255) if i < n else (80, 76, 98, 255))
    if label:
        d.text((W / 2, 112), label[:30], font=f2, fill=(246, 196, 40, 255), anchor="mm")
    arr = np.asarray(im).copy()
    _cache[key] = arr
    return arr


def apply(frame, sc, t, W=1080, H=1920):
    """Draw this scene's icons + level pill. t = seconds since the scene started."""
    ic = [x for x in (sc.get("icons") or []) if x in ICONS][:4]
    for i, name in enumerate(ic):
        n = len(ic)
        cx = W * (i + 1) / (n + 1) if n > 1 else W * .5
        cy = H * .205 + 8 * math.sin(t * 2.2 + i)
        frame = _blend(frame, icon(name, 190), cx, cy, _pop(t, .18 + .12 * i))
    lv = sc.get("level")
    if isinstance(lv, dict) and lv.get("n"):
        frame = _blend(frame, level_pill(int(lv["n"]), int(lv.get("of") or 5), str(lv.get("label") or "")), W / 2, H * .095, _pop(t, .05) * .95)
    return frame
