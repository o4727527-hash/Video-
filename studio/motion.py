"""Per-frame camera, breathing, blinking, particles, beat pulses and the film look."""
import math
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from .art.scene import SW, SH, OUT_W, OUT_H, font

CAMS = ("push_in", "pull_out", "pan_left", "pan_right", "tilt_up", "crash_zoom", "drift")


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def camera(kind, u, seed):
    """Returns zoom, dx, dy (in scene px) for scene progress u in [0,1]."""
    e = ease(u)
    if kind == "push_in":
        return 1.0 + 0.13 * e, 0, 0
    if kind == "pull_out":
        return 1.13 - 0.13 * e, 0, 0
    if kind == "pan_left":
        return 1.08, 70 * (0.5 - e) * 2, 0
    if kind == "pan_right":
        return 1.08, -70 * (0.5 - e) * 2, 0
    if kind == "tilt_up":
        return 1.08, 0, 90 * (0.5 - e) * 2
    if kind == "crash_zoom":
        return 1.0 + 0.2 * (1 - math.exp(-6 * u)), 0, 0
    return 1.04 + 0.03 * math.sin(u * math.pi), 20 * math.sin(u * math.pi * 2 + seed), 0


def _warp(img, zoom, dx, dy, out_w=OUT_W, out_h=OUT_H, rot=0.0):
    s = zoom * (out_w / (SW / 1.2))  # base: 1.0 zoom shows the central 1080 px of the 1296 px scene
    cx, cy = SW / 2 + dx, SH / 2 + dy
    th = math.radians(rot)
    co, si = s * math.cos(th), s * math.sin(th)
    M = np.array([[co, -si, out_w / 2 - (co * cx - si * cy)], [si, co, out_h / 2 - (si * cx + co * cy)]], np.float32)
    return cv2.warpAffine(img, M, (out_w, out_h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


class Look:
    """Warm film grain, vignette and paper texture."""

    def __init__(self, seed=3, grade=None):
        g = grade or {}
        self.sat, self.contrast = g.get("sat", 1.0), g.get("contrast", 1.0)
        self.tint = np.array(g.get("tint", (1, 1, 1)), np.float32)
        self.gmul = g.get("grain", 1.0)
        rs = np.random.RandomState(seed)
        yy, xx = np.mgrid[0:OUT_H, 0:OUT_W].astype(np.float32)
        r = np.sqrt(((xx - OUT_W / 2) / (OUT_W * 0.75)) ** 2 + ((yy - OUT_H / 2) / (OUT_H * 0.75)) ** 2)
        self.vig = (1.0 - 0.38 * np.clip(r - 0.35, 0, 1) ** 1.4)[..., None].astype(np.float32)
        paper = cv2.resize(rs.rand(OUT_H // 6, OUT_W // 6).astype(np.float32), (OUT_W, OUT_H), interpolation=cv2.INTER_CUBIC)
        fib = cv2.GaussianBlur(rs.rand(OUT_H, OUT_W).astype(np.float32), (0, 0), 1.2)
        self.paper = ((paper - 0.5) * 0.06 + (fib - 0.5) * 0.9)[..., None].astype(np.float32) * 14.0
        self.grain = [((cv2.resize(rs.randn(OUT_H // 2, OUT_W // 2).astype(np.float32), (OUT_W, OUT_H))) * 6.5)[..., None] for _ in range(6)]
        self.warm = np.array([1.03, 1.0, 0.95], np.float32)
        import os
        if os.getenv("STUDIO_STYLE", "flat") == "flat":   # clean vector look: light grain, soft vignette, no paper
            self.paper = self.paper * 0.0
            self.gmul *= 0.22
            self.vig = 1.0 - (1.0 - self.vig) * 0.55
            self.warm = np.array([1.0, 1.0, 1.0], np.float32)

    def apply(self, frame, i):
        f = frame.astype(np.float32)
        if self.sat != 1.0:
            gray = f.mean(axis=2, keepdims=True)
            f = gray + (f - gray) * self.sat
        if self.contrast != 1.0:
            f = (f - 128.0) * self.contrast + 128.0
        f = f * self.vig * self.warm * self.tint + self.paper + self.grain[i % 6] * self.gmul * np.array([1.0, 0.95, 0.85], np.float32)
        return np.clip(f, 0, 255).astype(np.uint8)


def _blend(bg, fg_rgba):
    a = fg_rgba[..., 3:4].astype(np.uint16)
    return ((bg.astype(np.uint16) * (255 - a) + fg_rgba[..., :3].astype(np.uint16) * a) // 255).astype(np.uint8)


class Particles:
    def __init__(self, kind, seed):
        rs = np.random.RandomState(seed)
        self.kind = kind
        n = {"rain": 140, "snow": 120, "embers": 60, "dust": 50, "smoke": 14, "stars": 0}.get(kind, 0)
        self.p = rs.rand(n, 4).astype(np.float32)  # x,y,speed,size
        self.sprite = None
        if kind == "smoke":
            sp = Image.new("RGBA", (260, 260), (0, 0, 0, 0))
            ImageDraw.Draw(sp).ellipse([40, 40, 220, 220], fill=(70, 66, 78, 150))
            self.sprite = np.asarray(sp.filter(ImageFilter.GaussianBlur(26)))

    def draw(self, frame, t):
        n = len(self.p)
        if not n:
            return frame
        k = self.kind
        if k == "rain":
            ov = np.zeros_like(frame)
            for x, y0, sp, sz in self.p:
                y = ((y0 + t * (1.6 + sp)) % 1.0) * (OUT_H + 200) - 100
                xx = int(x * OUT_W - y * 0.18)
                cv2.line(ov, (xx, int(y)), (xx - 10, int(y) + 44), (210, 224, 245), 2, cv2.LINE_AA)
            return cv2.addWeighted(frame, 1.0, ov, 0.55, 0)
        if k in ("snow", "dust"):
            for x, y0, sp, sz in self.p:
                y = ((y0 + t * (0.10 + sp * 0.12)) % 1.0) * OUT_H
                xx = int((x + 0.03 * math.sin(t * 1.3 + sp * 9)) % 1.0 * OUT_W)
                cv2.circle(frame, (xx, int(y)), int(2 + sz * (4 if k == "snow" else 2)), (250, 246, 238) if k == "snow" else (236, 214, 170), -1, cv2.LINE_AA)
            return frame
        if k == "embers":
            for x, y0, sp, sz in self.p:
                y = (1.0 - ((y0 + t * (0.14 + sp * 0.2)) % 1.0)) * OUT_H
                xx = int((x + 0.04 * math.sin(t * 2 + sp * 7)) % 1.0 * OUT_W)
                cv2.circle(frame, (xx, int(y)), int(2 + sz * 3), (255, int(150 + 80 * sz), 60), -1, cv2.LINE_AA)
            return frame
        if k == "smoke":
            for x, y0, sp, sz in self.p:
                ph = (y0 + t * (0.05 + sp * 0.05)) % 1.0
                cx = int(x * OUT_W + 40 * math.sin(t + sp * 6)); cy = int(OUT_H * (0.95 - ph * 0.8))
                s = int(180 + 260 * ph)
                spr = cv2.resize(self.sprite, (s, s))
                x0, y1 = cx - s // 2, cy - s // 2
                xa, ya = max(0, x0), max(0, y1)
                xb, yb = min(OUT_W, x0 + s), min(OUT_H, y1 + s)
                if xb <= xa or yb <= ya:
                    continue
                part = spr[ya - y1:yb - y1, xa - x0:xb - x0]
                a = (part[..., 3:4].astype(np.float32) / 255.0) * (1 - ph) * 0.8
                frame[ya:yb, xa:xb] = (frame[ya:yb, xa:xb] * (1 - a) + part[..., :3] * a).astype(np.uint8)
            return frame
        return frame


def anchor_fx(frame, anchors, t, cam):
    """Animated bits tied to the background: water glints, lamp / window flicker, flags."""
    z, dx, dy = cam
    s = z * (OUT_W / (SW / 1.2)) * 0.8  # background moves slower (parallax)
    def to_out(x, y):
        return int(OUT_W / 2 + (x - SW / 2 - dx * 0.6) * s), int(OUT_H / 2 + (y - SH / 2 - dy * 0.6) * s)
    glow = None
    for (lx, ly, r) in anchors.get("lamps", []):
        ox, oy = to_out(lx, ly)
        fl = 0.8 + 0.2 * math.sin(t * 11 + lx) + 0.05 * math.sin(t * 37)
        if glow is None:
            glow = np.zeros((OUT_H // 4, OUT_W // 4, 3), np.float32)
        cv2.circle(glow, (ox // 4, oy // 4), max(1, int(r * s * fl / 4)), (60, 40, 10), -1, cv2.LINE_AA)
    if glow is not None:
        glow = cv2.GaussianBlur(glow, (0, 0), 9)
        up = cv2.resize(glow, (OUT_W, OUT_H), interpolation=cv2.INTER_LINEAR)
        frame = np.clip(frame.astype(np.float32) + up * 2.2, 0, 255).astype(np.uint8)
    if anchors.get("water"):
        y0, y1 = anchors["water"]
        _, oy0 = to_out(0, y0)
        _, oy1 = to_out(0, y1)
        for k in range(26):
            ph = (k * 0.137 + t * (0.05 + 0.02 * (k % 3))) % 1.0
            yy = int(oy0 + (oy1 - oy0) * (ph ** 1.5))
            if 0 <= yy < OUT_H:
                xx = int((k * 211 + 90 * math.sin(t * 1.2 + k)) % OUT_W)
                ln = int(30 + (yy - oy0) * 0.12)
                cv2.line(frame, (xx, yy), (xx + ln, yy), (255, 226, 170), 2, cv2.LINE_AA)
    for (fx, fy, ln) in anchors.get("flags", []):
        ox, oy = to_out(fx, fy)
        pts = []
        for i in range(0, 14):
            x = ox + i * ln * s / 13
            y = oy + 8 * math.sin(t * 5 - i * 0.7) * (i / 13) * s
            pts.append((int(x), int(y)))
        poly = np.array(pts + [(p[0], p[1] + int(70 * s)) for p in reversed(pts)], np.int32)
        cv2.fillPoly(frame, [poly], (200, 70, 50), cv2.LINE_AA)
        cv2.polylines(frame, [poly], True, (30, 23, 28), 3, cv2.LINE_AA)
    return frame


def render_frame(sc, scene_t, scene_dur, cam_kind, seed, beat_phase, look, i, parts, flash=0.0, talk=0):
    """sc = rendered scene dict; scene_t seconds into the scene; beat_phase = seconds since last beat."""
    u = scene_t / max(scene_dur, 1e-3)
    z, dx, dy = camera(cam_kind, u, seed)
    z += 0.012 * math.exp(-beat_phase / 0.11)            # beat punch
    breath = 1.0 + 0.0055 * math.sin(2 * math.pi * 0.33 * (scene_t + seed))
    bgz = 1 + (z - 1) * 0.55
    bg = _warp(sc["bg"], bgz, dx * 0.6, dy * 0.6)
    blink_cycle = (scene_t + seed * 0.37) % 3.1
    blink = blink_cycle < 0.13
    fgs = sc.get("fg")
    if fgs:
        fg = fgs[(1 if blink else 0, talk)]
    else:
        fg = sc["fg_blink"] if blink else sc["fg_open"]
    sway = 0.45 * math.sin(2 * math.pi * 0.27 * (scene_t + seed)) if fgs else 0.0
    bob = (5 if talk else 0) + 6 * math.sin(2 * math.pi * 0.33 * scene_t)
    fgw = _warp(fg, z * breath, dx, dy + bob, rot=sway)
    bg = anchor_fx(bg, sc["anchors"], scene_t, (z, dx, dy))   # glints / glow live BEHIND the characters
    frame = _blend(bg, fgw)
    for p in parts:
        frame = p.draw(frame, scene_t + seed)
    if flash > 0:
        frame = np.clip(frame.astype(np.float32) + 255 * flash * np.array([1.0, 0.86, 0.7], np.float32), 0, 255).astype(np.uint8)
    return look.apply(frame, i)
