"""Flat-vector drawing kit: supersampled RGBA canvas (premultiplied), clean shapes, one-step rim shading, no outlines."""
import math
import numpy as np
import cv2

S = 2  # supersampling


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def shade(c, f=0.8):
    """Darker, slightly cooler (flat-style shadow tone)."""
    return (int(c[0] * f * 0.97), int(c[1] * f * 0.98), min(255, int(c[2] * f * 1.04 + 4)))


def light(c, f=0.18):
    return mix(c, (255, 250, 238), f)


def chaikin(pts, n=2, closed=True):
    pts = [tuple(p) for p in pts]
    for _ in range(n):
        out = []
        m = len(pts)
        rng = range(m) if closed else range(m - 1)
        for i in rng:
            a, b = pts[i], pts[(i + 1) % m]
            out += [(0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]), (0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1])]
        pts = out if closed else [pts[0]] + out + [pts[-1]]
    return pts


def ellipse_pts(cx, cy, rx, ry, n=40, rot=0.0, a0=0.0, a1=2 * math.pi):
    pts = []
    cr, sr = math.cos(rot), math.sin(rot)
    for i in range(n + 1 if a1 - a0 < 6.28 else n):
        a = a0 + (a1 - a0) * i / n
        x, y = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + x * cr - y * sr, cy + x * sr + y * cr))
    return pts


def rrect_pts(x0, y0, x1, y1, r, n=8):
    r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
    pts = []
    for (cx, cy, a) in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(n + 1):
            t = math.radians(a + 90 * i / n)
            pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    return pts


class FC:
    """Premultiplied RGBA canvas at S x resolution."""

    def __init__(self, W, H, bg=None):
        self.W, self.H = W, H
        self.im = np.zeros((H * S, W * S, 4), np.uint8)
        if bg is not None:
            self.im[..., :3] = bg
            self.im[..., 3] = 255

    # -- low level
    def _P(self, pts):
        return (np.asarray(pts, np.float32) * (S * 16)).round().astype(np.int32)

    def _box(self, P, pad):
        x0 = max(0, int(P[:, 0].min() / 16) - pad)
        y0 = max(0, int(P[:, 1].min() / 16) - pad)
        x1 = min(self.im.shape[1], int(P[:, 0].max() / 16) + pad + 1)
        y1 = min(self.im.shape[0], int(P[:, 1].max() / 16) + pad + 1)
        return x0, y0, x1, y1

    def _mask(self, P, box):
        x0, y0, x1, y1 = box
        m = np.zeros((max(1, y1 - y0), max(1, x1 - x0)), np.uint8)
        if x1 > x0 and y1 > y0:
            cv2.fillPoly(m, [P - np.array([x0 * 16, y0 * 16], np.int32)], 255, cv2.LINE_AA, 4)
        return m

    def _paint(self, box, m, col, a=255):
        x0, y0, x1, y1 = box
        if x1 <= x0 or y1 <= y0:
            return
        reg = self.im[y0:y1, x0:x1]
        al = (m.astype(np.float32) * (a / 65025.0))[..., None]
        newc = np.array([col[0], col[1], col[2], 255], np.float32)
        reg[:] = np.clip(reg.astype(np.float32) * (1 - al) + newc * al, 0, 255).astype(np.uint8)

    # -- shapes
    def poly(self, pts, col, a=255, rim=0.0, hi=0.0, d=9, clip=None):
        P = self._P(pts)
        if a >= 255 and not rim and not hi and clip is None:
            cv2.fillPoly(self.im, [P], (col[0], col[1], col[2], 255), cv2.LINE_AA, 4)
            return
        dd = int(d * S)
        box = self._box(P, dd + 3)
        m = self._mask(P, box)
        if clip is not None:
            m = cv2.min(m, clip(box))
        self._paint(box, m, col, a)
        if rim:
            t = np.roll(np.roll(m, -dd, 0), -dd, 1)
            self._paint(box, cv2.subtract(m, t), shade(col, 1 - rim), 255)
        if hi:
            t = np.roll(np.roll(m, dd // 2 + 1, 0), dd // 2 + 1, 1)
            self._paint(box, cv2.subtract(m, t), light(col, hi), 255)

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0, **kw):
        self.poly(ellipse_pts(cx, cy, rx, ry, 44, rot), col, **kw)

    def circle(self, cx, cy, r, col, **kw):
        self.ellipse(cx, cy, r, r, col, **kw)

    def rrect(self, x0, y0, x1, y1, r, col, **kw):
        self.poly(rrect_pts(x0, y0, x1, y1, r), col, **kw)

    def line(self, pts, w, col, a=255, round_caps=True):
        P = self._P(pts)
        cv2.polylines(self.im, [P], False, (col[0], col[1], col[2], 255), max(1, int(round(w * S))), cv2.LINE_AA, 4) if a >= 255 else None
        if a < 255:
            box = self._box(P, int(w * S) + 3)
            m = np.zeros((max(1, box[3] - box[1]), max(1, box[2] - box[0])), np.uint8)
            cv2.polylines(m, [P - np.array([box[0] * 16, box[1] * 16], np.int32)], False, 255, max(1, int(round(w * S))), cv2.LINE_AA, 4)
            self._paint(box, m, col, a)

    def limb(self, p0, p1, r0, r1, col, **kw):
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L, dx / L
        self.poly([(p0[0] + nx * r0, p0[1] + ny * r0), (p1[0] + nx * r1, p1[1] + ny * r1),
                   (p1[0] - nx * r1, p1[1] - ny * r1), (p0[0] - nx * r0, p0[1] - ny * r0)], col, **kw)
        self.circle(p0[0], p0[1], r0, col)
        self.circle(p1[0], p1[1], r1, col)

    def glow(self, cx, cy, r, col, a=0.5):
        """Soft radial light (cheap, at 1/4 res)."""
        s = 4
        n = int(r * 2 * S / s) + 2
        yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
        d = np.sqrt((xx - n / 2) ** 2 + (yy - n / 2) ** 2) / (n / 2)
        al = np.clip(1 - d, 0, 1) ** 2 * a
        al = cv2.resize(al, (n * s, n * s), interpolation=cv2.INTER_LINEAR)
        x0, y0 = int(cx * S - n * s / 2), int(cy * S - n * s / 2)
        xa, ya = max(0, x0), max(0, y0)
        xb, yb = min(self.im.shape[1], x0 + n * s), min(self.im.shape[0], y0 + n * s)
        if xb <= xa or yb <= ya:
            return
        al = al[ya - y0:yb - y0, xa - x0:xb - x0, None]
        reg = self.im[ya:yb, xa:xb].astype(np.float32)
        newc = np.array([col[0], col[1], col[2], 255], np.float32)
        self.im[ya:yb, xa:xb] = np.clip(reg * (1 - al) + newc * al, 0, 255).astype(np.uint8)

    def gradient(self, y0, y1, c0, c1, x0=0, x1=None):
        x1 = self.W if x1 is None else x1
        ys, ye = int(y0 * S), int(y1 * S)
        xs, xe = int(x0 * S), int(x1 * S)
        n = max(1, ye - ys)
        t = np.linspace(0, 1, n, dtype=np.float32)[:, None, None]
        col = np.array(c0, np.float32) * (1 - t) + np.array(c1, np.float32) * t
        reg = np.empty((n, xe - xs, 4), np.uint8)
        reg[..., :3] = np.broadcast_to(col, (n, xe - xs, 3)).astype(np.uint8)
        reg[..., 3] = 255
        self.im[ys:ye, xs:xe] = reg

    def copy(self):
        c = FC.__new__(FC)
        c.W, c.H, c.im = self.W, self.H, self.im.copy()
        return c

    def final(self):
        """Downsample to 1x; return straight-alpha RGBA uint8 with colour bled into transparent pixels (no dark fringes)."""
        small = cv2.resize(self.im, (self.W, self.H), interpolation=cv2.INTER_AREA).astype(np.float32)
        a = small[..., 3:4]
        rgb = np.where(a > 0.5, small[..., :3] * 255.0 / np.maximum(a, 1.0), 0)
        rgb = np.clip(rgb, 0, 255).astype(np.uint8)
        if a.min() < 255:
            bleed = cv2.dilate(rgb, np.ones((3, 3), np.uint8), iterations=2)
            rgb = np.where(a > 0.5, rgb, bleed)
        return np.dstack([rgb, np.clip(a[..., 0], 0, 255).astype(np.uint8)])

    def final_rgb(self):
        return cv2.cvtColor(cv2.resize(self.im[..., :3], (self.W, self.H), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)[..., ::-1].copy() if False else cv2.resize(self.im[..., :3], (self.W, self.H), interpolation=cv2.INTER_AREA)
