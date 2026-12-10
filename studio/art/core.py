"""Drawing helpers: wobbly ink lines, hatching, gradients, palette. Pure PIL + numpy."""
import math
import random
import numpy as np
from PIL import Image, ImageDraw, ImageChops, ImageFilter

SS = 2  # supersampling factor for every layer

INK = (30, 23, 28)
CREAM = (245, 230, 202)
PAL = {
    "cobalt": (44, 88, 168), "salmon": (238, 138, 116), "mustard": (224, 172, 52),
    "teal": (38, 138, 128), "orange": (200, 92, 42), "ink": INK, "cream": CREAM,
    "navy": (24, 38, 82), "brick": (160, 70, 52), "olive": (110, 118, 58), "plum": (96, 52, 90),
}
SKIN = {
    "fair": (246, 208, 182), "light": (240, 196, 162), "tan": (214, 160, 120),
    "brown": (166, 108, 76), "dark": (112, 72, 54),
}


def mix(a, b, t):
    return tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3))


def shade(c, f):
    """f<1 darker (shifted cool), f>1 lighter (shifted warm)."""
    if f < 1:
        d = 1 - f
        return (int(c[0] * f * (1 - 0.15 * d)), int(c[1] * f * (1 - 0.05 * d)), int(min(255, c[2] * f + 40 * d)))
    t = min(1.0, f - 1)
    return mix(c, (255, 210, 180), t)


def hex2rgb(h, default=(120, 120, 120)):
    try:
        h = h.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return default


class Rng:
    def __init__(self, seed):
        self.r = random.Random(seed)

    def u(self, a=0.0, b=1.0):
        return self.r.uniform(a, b)

    def i(self, a, b):
        return self.r.randint(a, b)

    def c(self, seq):
        return self.r.choice(seq)


def wobble(pts, rng, amt=1.2, closed=True):
    out = []
    for (x, y) in pts:
        out.append((x + rng.u(-amt, amt) * SS, y + rng.u(-amt, amt) * SS))
    return out


def smooth(pts, n=4, closed=True):
    """Chaikin corner cutting for organic curves."""
    p = list(pts)
    for _ in range(n):
        q = []
        m = len(p)
        rng_ = range(m) if closed else range(m - 1)
        for i in rng_:
            a, b = p[i], p[(i + 1) % m]
            q.append((0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]))
            q.append((0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]))
        p = q if closed else [p[0]] + q + [p[-1]]
    return p


class Canvas:
    """An RGBA layer with ink helpers. All coordinates are in logical px (scaled by SS)."""

    def __init__(self, w, h, bg=(0, 0, 0, 0), seed=1):
        self.w, self.h = int(w), int(h)
        self.img = Image.new("RGBA", (self.w * SS, self.h * SS), bg)
        self.d = ImageDraw.Draw(self.img, "RGBA")
        self.rng = Rng(seed)

    def s(self, v):
        return v * SS

    def _comp(self, layer, x0, y0):
        """alpha_composite with clipping (Image.alpha_composite cannot take negative / overflowing offsets)."""
        x0, y0 = int(x0), int(y0)
        W, H = self.img.size
        lx0, ly0 = max(0, -x0), max(0, -y0)
        lx1, ly1 = min(layer.width, W - x0), min(layer.height, H - y0)
        if lx1 <= lx0 or ly1 <= ly0:
            return
        self.img.alpha_composite(layer.crop((lx0, ly0, lx1, ly1)), (x0 + lx0, y0 + ly0))

    def pts(self, pts):
        return [(x * SS, y * SS) for x, y in pts]

    def poly(self, pts, fill=None, ink=True, lw=2.2, wob=0.8, smooth_n=0, alpha=255):
        p = self.pts(pts)
        if smooth_n:
            p = smooth(p, smooth_n)
        p = wobble(p, self.rng, wob)
        if fill is not None:
            if alpha >= 255:
                self.d.polygon(p, fill=tuple(fill[:3]) + (255,))
            else:
                xs, ys = [q[0] for q in p], [q[1] for q in p]
                bx, by = int(min(xs)) - 2, int(min(ys)) - 2
                tmp = Image.new("RGBA", (int(max(xs)) - bx + 4, int(max(ys)) - by + 4), (0, 0, 0, 0))
                ImageDraw.Draw(tmp).polygon([(a - bx, b - by) for a, b in p], fill=tuple(fill[:3]) + (alpha,))
                self._comp(tmp, bx, by)
        if ink:
            self.d.line(p + [p[0]], fill=INK + (255,), width=max(1, int(lw * SS)), joint="curve")
        return p

    def ellipse(self, cx, cy, rx, ry, fill=None, ink=True, lw=2.2, alpha=255):
        n = 28
        pts = [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)]
        return self.poly(pts, fill, ink, lw, 0.5, 0, alpha)

    def line(self, pts, w=2.0, color=INK, alpha=255, smooth_n=0, wob=0.5):
        p = self.pts(pts)
        if smooth_n:
            p = smooth(p, smooth_n, closed=False)
        p = wobble(p, self.rng, wob)
        wd = max(1, int(w * SS))
        if alpha >= 255:
            self.d.line(p, fill=tuple(color[:3]) + (255,), width=wd, joint="curve")
            return
        xs, ys = [q[0] for q in p], [q[1] for q in p]
        bx, by = int(min(xs)) - wd - 2, int(min(ys)) - wd - 2
        tmp = Image.new("RGBA", (int(max(xs)) - bx + wd * 2 + 4, int(max(ys)) - by + wd * 2 + 4), (0, 0, 0, 0))
        ImageDraw.Draw(tmp).line([(a - bx, b - by) for a, b in p], fill=tuple(color[:3]) + (alpha,), width=wd, joint="curve")
        self._comp(tmp, bx, by)

    def mask_of(self, p):
        m = Image.new("L", self.img.size, 0)
        ImageDraw.Draw(m).polygon(p, fill=255)
        return m

    def hatch(self, p, angle=45, gap=6, w=1.0, color=INK, alpha=110, cross=False, jitter=1.0):
        """Fill polygon p (already in SS px) with parallel hatch lines."""
        xs = [q[0] for q in p]
        ys = [q[1] for q in p]
        x0, x1, y0, y1 = int(min(xs)), int(max(xs)), int(min(ys)), int(max(ys))
        if x1 - x0 < 4 or y1 - y0 < 4:
            return
        bw, bh = x1 - x0 + 2, y1 - y0 + 2
        m = Image.new("L", (bw, bh), 0)
        ImageDraw.Draw(m).polygon([(a - x0, b - y0) for a, b in p], fill=255)
        L = Image.new("L", (bw, bh), 0)
        dl = ImageDraw.Draw(L)
        angs = [angle] + ([angle + 90] if cross else [])
        diag = int(math.hypot(bw, bh))
        for ang in angs:
            a = math.radians(ang)
            dx, dy = math.cos(a), math.sin(a)
            nx, ny = -dy, dx
            k = -diag
            while k < diag:
                j = self.rng.u(-jitter, jitter) * SS
                cx, cy = bw / 2 + nx * (k + j), bh / 2 + ny * (k + j)
                ln = diag * (0.6 + self.rng.u(0, 0.4))
                dl.line([(cx - dx * ln, cy - dy * ln), (cx + dx * ln, cy + dy * ln)], fill=255, width=max(1, int(w * SS)))
                k += gap * SS
        L = ImageChops.multiply(L, m)
        col = Image.new("RGBA", (bw, bh), tuple(color[:3]) + (alpha,))
        col.putalpha(L.point(lambda v: int(v * alpha / 255)))
        self._comp(col, x0, y0)

    def shade_poly(self, p, color, alpha):
        ov = Image.new("RGBA", self.img.size, (0, 0, 0, 0))
        ImageDraw.Draw(ov).polygon(p, fill=tuple(color[:3]) + (alpha,))
        self.img.alpha_composite(ov)

    def grad_rect(self, box, c0, c1, vertical=True):
        x0, y0, x1, y1 = [int(v * SS) for v in box]
        w, h = x1 - x0, y1 - y0
        if w <= 0 or h <= 0:
            return
        t = np.linspace(0, 1, h if vertical else w, dtype=np.float32)
        a = np.array(c0, np.float32)[None, :]
        b = np.array(c1, np.float32)[None, :]
        g = a + (b - a) * t[:, None]
        arr = np.repeat(g[:, None, :], w, axis=1) if vertical else np.repeat(g[None, :, :], h, axis=0)
        im = Image.fromarray(arr.astype(np.uint8), "RGB").convert("RGBA")
        self.img.paste(im, (x0, y0))

    def final(self, size=None):
        im = self.img
        if size:
            return im.resize(size, Image.LANCZOS)
        return im.resize((self.w, self.h), Image.LANCZOS)


def noise_field(w, h, scale, seed):
    rs = np.random.RandomState(seed)
    gh, gw = max(2, h // scale + 2), max(2, w // scale + 2)
    g = rs.rand(gh, gw).astype(np.float32)
    im = Image.fromarray((g * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
    return np.asarray(im, np.float32) / 255.0
