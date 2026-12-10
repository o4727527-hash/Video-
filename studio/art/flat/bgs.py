"""Flat-vector backgrounds: layered, depth-hazed, lit windows, per-time-of-day palettes."""
import math
import numpy as np
from .core import FC, mix, shade, light, chaikin, ellipse_pts, rrect_pts

TOD = {
    "day": dict(top=(98, 176, 236), bot=(214, 238, 250), orb=(255, 238, 168), ox=.72, oy=.2, night=0, amb=1.0),
    "sunset": dict(top=(66, 58, 138), bot=(255, 152, 112), orb=(255, 214, 140), ox=.3, oy=.43, night=0.3, amb=.9),
    "dusk": dict(top=(38, 38, 108), bot=(196, 98, 132), orb=(246, 232, 200), ox=.75, oy=.2, night=.7, amb=.72),
    "night": dict(top=(14, 16, 52), bot=(56, 54, 124), orb=(246, 240, 206), ox=.76, oy=.17, night=1, amb=.6),
    "dawn": dict(top=(96, 112, 196), bot=(255, 190, 152), orb=(255, 226, 168), ox=.25, oy=.45, night=.15, amb=.95),
    "overcast": dict(top=(120, 130, 152), bot=(196, 202, 214), orb=None, ox=.5, oy=.2, night=0, amb=.85),
}
WIN_ON = (255, 214, 120)


class Rng:
    def __init__(s, seed):
        s.r = np.random.RandomState(seed)

    def u(s, a=0.0, b=1.0):
        return float(s.r.uniform(a, b))

    def i(s, a, b):
        return int(s.r.randint(a, b))

    def c(s, seq):
        return seq[int(s.r.randint(0, len(seq)))]


def _tint(c, t, amb):
    """Base colour -> lit by time of day, hazed toward sky colour."""
    c = tuple(int(v * (0.35 + 0.65 * amb)) for v in c)
    return mix(c, (40, 40, 100), t.get("night", 0) * .35) if t["night"] > 0.5 else c


def sky(cv, t, hz):
    cv.gradient(0, cv.H, t["bot"], t["bot"])
    cv.gradient(0, hz, t["top"], t["bot"])
    W = cv.W
    if t["orb"]:
        ox, oy = W * t["ox"], cv.H * t["oy"]
        cv.glow(ox, oy, 420, t["orb"], .35)
        cv.circle(ox, oy, 120, t["orb"])
        if t["night"] > .6:  # moon craters
            for dx, dy, r in ((-30, -20, 22), (34, 24, 16), (10, -50, 12)):
                cv.circle(ox + dx, oy + dy, r, shade(t["orb"], .9))
    if t["night"] > .55:
        r = Rng(7)
        for _ in range(70):
            cv.circle(r.u(0, W), r.u(0, hz * .7), r.u(1.5, 3.6), (255, 255, 240), a=int(r.u(120, 255)))


def hills(cv, y, amp, col, seed, bot=None, freq=1.0, haze=None):
    r = Rng(seed)
    ph = [r.u(0, 6.28) for _ in range(3)]
    pts = []
    for x in range(-20, cv.W + 40, 24):
        yy = y - amp * (0.55 * math.sin(x * .004 * freq + ph[0]) + .3 * math.sin(x * .0097 * freq + ph[1]) + .15 * math.sin(x * .021 * freq + ph[2]))
        pts.append((x, yy))
    pts += [(cv.W + 40, bot or cv.H), (-20, bot or cv.H)]
    cv.poly(pts, col)


def skyline(cv, y, hmin, hmax, col, t, seed, win=True, wmin=90, wmax=190, gap=0):
    r = Rng(seed)
    x = -40
    on = t["night"] > .35
    while x < cv.W + 40:
        w = r.u(wmin, wmax)
        h = r.u(hmin, hmax)
        c = shade(col, r.u(.92, 1.06))
        cv.rect = None
        cv.poly([(x, y - h), (x + w, y - h), (x + w, y + 400), (x, y + 400)], c, rim=.14, d=8)
        if r.u() < .3:
            cv.poly([(x + w * .5 - 3, y - h - 60), (x + w * .5 + 3, y - h - 60), (x + w * .5 + 3, y - h), (x + w * .5 - 3, y - h)], shade(c, .8))
        if win:
            ww, wh = 16, 24
            cols = max(1, int((w - 24) // 36))
            rows = int((h - 40) // 52)
            for rr in range(rows):
                for cc in range(cols):
                    xx = x + 18 + cc * 36
                    yy = y - h + 28 + rr * 52
                    lit = r.u() < (.45 if on else .1)
                    cv.rrect(xx, yy, xx + ww, yy + wh, 2, WIN_ON if lit else shade(c, .78))
        x += w + gap


def pines(cv, xs, y, h, col, snow=False):
    for k, x in enumerate(xs):
        hh = h * (0.8 + 0.4 * ((k * 37) % 10) / 10)
        for j in range(4):
            yy = y - hh * (j * .24)
            w = hh * (.42 - j * .07)
            cv.poly([(x - w, yy), (x + w, yy), (x, yy - hh * .36)], col, rim=.15, d=6)
            if snow:
                cv.poly([(x - w * .55, yy - hh * .15), (x + w * .55, yy - hh * .15), (x, yy - hh * .36)], (240, 244, 252))
        cv.poly([(x - 8, y + 30), (x + 8, y + 30), (x + 8, y), (x - 8, y)], (92, 60, 44))


def planks(cv, y0, y1, col, seed, horizontal=True, step=46):
    cv.poly([(0, y0), (cv.W, y0), (cv.W, y1), (0, y1)], col)
    r = Rng(seed)
    yy = y0 + step
    while yy < y1:
        cv.line([(0, yy), (cv.W, yy)], 3, shade(col, .8))
        xo = r.u(0, 260)
        for xx in np.arange(xo, cv.W, 260):
            cv.line([(xx, yy - step), (xx, yy)], 3, shade(col, .85))
        yy += step


def bookshelf(cv, x0, y0, w, h, seed, rows=5, frame=(108, 70, 48)):
    r = Rng(seed)
    cv.poly([(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)], shade(frame, .6))
    rh = h / rows
    pal = [(196, 62, 58), (234, 178, 52), (60, 120, 190), (96, 172, 112), (150, 90, 170), (232, 126, 70), (230, 222, 200), (64, 70, 130)]
    for k in range(rows):
        yb = y0 + (k + 1) * rh - 10
        x = x0 + 8
        while x < x0 + w - 18:
            bw = r.u(16, 30)
            bh = rh * r.u(.55, .86)
            if x + bw > x0 + w - 8:
                break
            cv.poly([(x, yb - bh), (x + bw, yb - bh), (x + bw, yb), (x, yb)], r.c(pal), rim=.2, d=5)
            x += bw + 2
        cv.poly([(x0, yb), (x0 + w, yb), (x0 + w, yb + 12), (x0, yb + 12)], frame, rim=.2, d=4)


def window(cv, x0, y0, x1, y1, t, seed, frame=(80, 60, 70)):
    cv.poly([(x0 - 14, y0 - 14), (x1 + 14, y0 - 14), (x1 + 14, y1 + 14), (x0 - 14, y1 + 14)], frame)
    sub = FC(int(x1 - x0), int(y1 - y0))
    sub.gradient(0, sub.H, t["top"], t["bot"])
    if t["night"] > .55:
        r = Rng(seed)
        for _ in range(26):
            sub.circle(r.u(0, sub.W), r.u(0, sub.H * .6), r.u(1.5, 3), (255, 255, 240))
    if t["orb"]:
        sub.circle(sub.W * .72, sub.H * .2, 52, t["orb"])
    skyline(sub, sub.H * .9, 120, 360, mix((70, 66, 128), t["bot"], .35) if t["night"] > .3 else (150, 160, 190), t, seed + 1, True, 60, 120)
    ys, xs = int(y0 * 2), int(x0 * 2)
    cv.im[ys:ys + sub.im.shape[0], xs:xs + sub.im.shape[1]] = sub.im[:min(sub.im.shape[0], cv.im.shape[0] - ys), :min(sub.im.shape[1], cv.im.shape[1] - xs)]
    cv.line([((x0 + x1) / 2, y0), ((x0 + x1) / 2, y1)], 10, frame)
    cv.line([(x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2)], 10, frame)


def lamp(cv, x, y, h, anchors, col=WIN_ON):
    cv.poly([(x - 6, y), (x + 6, y), (x + 6, y - h), (x - 6, y - h)], (44, 44, 60))
    cv.poly(chaikin([(x - 30, y - h), (x + 30, y - h), (x + 20, y - h - 40), (x - 20, y - h - 40)], 1), (44, 44, 60))
    cv.circle(x, y - h + 6, 16, col)
    anchors["lamps"].append((x, y - h, 160))


def waves(cv, y0, y1, t, seed, base=None):
    r = Rng(seed)
    base = base or mix(t["top"], (30, 90, 150), .6)
    n = 7
    for k in range(n):
        yy = y0 + (y1 - y0) * k / n
        f = k / (n - 1)
        col = mix(mix(base, t["bot"], .35 * (1 - f)), (14, 40, 80), .35 * f)
        pts = [(x, yy + 14 * math.sin(x * (.01 + .003 * k) + k * 1.7)) for x in range(-20, cv.W + 40, 20)]
        pts += [(cv.W + 40, cv.H), (-20, cv.H)]
        cv.poly(pts, col)
    if t["orb"] and t["night"] < .95:
        for k in range(14):
            yy = y0 + (y1 - y0) * (k / 14) ** 1.3 + 10
            ww = 30 + k * 12
            cv.rrect(cv.W * t["ox"] - ww / 2 + r.u(-20, 20), yy, cv.W * t["ox"] + ww / 2, yy + 7, 3, t["orb"], a=170)


def ship(cv, x, y, s, col=(60, 44, 52)):
    cv.poly(chaikin([(x - 140 * s, y), (x + 150 * s, y), (x + 110 * s, y + 36 * s), (x - 110 * s, y + 36 * s)], 1), col)
    cv.line([(x, y), (x, y - 260 * s)], 6 * s, col)
    cv.poly([(x + 6 * s, y - 250 * s), (x + 120 * s, y - 60 * s), (x + 6 * s, y - 60 * s)], (236, 228, 206))
    cv.poly([(x - 6 * s, y - 220 * s), (x - 96 * s, y - 60 * s), (x - 6 * s, y - 60 * s)], (220, 210, 186))


def make_background(loc, tod, seed, W, H):
    t = dict(TOD.get(tod, TOD["sunset"]))
    r = Rng(seed)
    cv = FC(W, H)
    amb = t["amb"]
    anchors = {"ground_y": H * .80, "lamps": [], "water": None, "flags": []}
    hz = H * .56
    nightish = t["night"] > .5

    def L(c, haze=0.0):
        return mix(_tint(c, t, amb), t["bot"], haze)

    if loc in ("sea", "harbor", "ship_deck"):
        sky(cv, t, hz)
        hills(cv, hz + 10, 40, L((70, 90, 120), .5), seed + 1)
        waves(cv, hz, H * .8, t, seed)
        ship(cv, W * .72, hz + 40, .8, L((60, 44, 52), .3))
        anchors["water"] = (hz, H * .78)
        if loc == "harbor":
            planks(cv, H * .80, H, L((140, 98, 66)), seed + 2, step=60)
            for x in (W * .1, W * .92):
                cv.poly([(x - 8, H * .8), (x + 8, H * .8), (x + 8, H * .5), (x - 8, H * .5)], L((92, 60, 44)))
            skyline(cv, H * .62, 80, 220, L((120, 90, 100), .45), t, seed + 3, True, 90, 170)
            lamp(cv, W * .12, H * .80, 420, anchors)
            for k in range(3):
                cv.rrect(W * (.62 + .1 * k), H * .74, W * (.62 + .1 * k) + 110, H * .80, 6, L((168, 118, 70)), rim=.2)
        elif loc == "ship_deck":
            planks(cv, H * .74, H, L((150, 104, 68)), seed + 2, step=64)
            cv.poly([(0, H * .74), (W, H * .74), (W, H * .68), (0, H * .68)], L((96, 64, 48)))
            for k in range(14):
                x = k * W / 13
                cv.poly([(x - 8, H * .74), (x + 8, H * .74), (x + 8, H * .62), (x - 8, H * .62)], L((96, 64, 48)))
            cv.line([(0, H * .62), (W, H * .62)], 10, L((96, 64, 48)))
            cv.poly([(W * .2 - 16, H * .8), (W * .2 + 16, H * .8), (W * .2 + 12, 0), (W * .2 - 12, 0)], L((110, 76, 54)), rim=.2)
            cv.poly([(W * .2 + 12, H * .14), (W * .62, H * .17), (W * .62, H * .4), (W * .2 + 12, H * .42)], L((236, 228, 206), 0.05), rim=.1)
            anchors["flags"].append((W * .2, 60, 140))
        anchors["ground_y"] = H * .80
    elif loc in ("city_street", "old_town"):
        sky(cv, t, hz)
        old = loc == "old_town"
        skyline(cv, hz, 200, 700, L((96, 84, 130), .55), t, seed + 1, True, 120, 220)
        skyline(cv, hz + 80, 260, 720, L((134, 96, 108) if old else (84, 78, 140), .3), t, seed + 2, True, 150, 250)
        cv.poly([(0, H * .74), (W, H * .74), (W, H), (0, H)], L((96, 92, 108) if not old else (140, 110, 90)))
        cv.poly([(0, H * .74), (W, H * .74), (W, H * .775), (0, H * .775)], L((170, 166, 176)))
        for k in range(8):
            cv.poly([(k * 190, H * .85), (k * 190 + 100, H * .85), (k * 190 + 90, H * .865), (k * 190 - 10, H * .865)], L((200, 198, 190)), a=90)
        for x in (W * .12, W * .56, W * .96):
            lamp(cv, x, H * .75, 520, anchors)
        if old:
            for x0 in (-40, W * .55):
                cv.poly([(x0, H * .74), (x0 + 330, H * .74), (x0 + 330, H * .42), (x0 + 165, H * .34), (x0, H * .42)], L((196, 150, 112)), rim=.18)
                for wx in (x0 + 50, x0 + 200):
                    cv.rrect(wx, H * .5, wx + 80, H * .6, 4, WIN_ON if nightish else L((90, 120, 160)))
    elif loc in ("interior", "office", "library", "lab", "courtroom"):
        wall = {"interior": (112, 84, 150), "office": (84, 90, 150), "library": (88, 66, 120), "lab": (104, 156, 166), "courtroom": (120, 84, 62)}[loc]
        cv.poly([(0, 0), (W, 0), (W, H), (0, H)], L(wall))
        for k in range(0, W, 120):
            cv.poly([(k, 0), (k + 60, 0), (k + 60, H * .76), (k, H * .76)], shade(L(wall), .94))
        flo = {"lab": (190, 200, 206), "courtroom": (110, 70, 50)}.get(loc, (112, 70, 138))
        cv.poly([(0, H * .76), (W, H * .76), (W, H), (0, H)], L(flo))
        cv.poly([(0, H * .76), (W, H * .76), (W, H * .77), (0, H * .77)], shade(L(wall), .7))
        if loc in ("interior", "office"):
            window(cv, W * .22, H * .12, W * .78, H * .5, dict(t, night=max(t["night"], .8)) if loc == "interior" else t, seed)
            anchors["lamps"].append((W * .76, H * .17, 380))
            if loc == "interior":
                bookshelf(cv, -10, H * .18, 200, H * .58, seed + 1, 7)
                bookshelf(cv, W - 190, H * .18, 200, H * .58, seed + 2, 7)
            else:
                cv.circle(W * .12, H * .22, 84, L((236, 228, 206)))
                cv.line([(W * .12, H * .22), (W * .12 + 10, H * .22 - 50)], 6, (40, 40, 50))
                cv.line([(W * .12, H * .22), (W * .12 + 40, H * .22 + 8)], 6, (40, 40, 50))
                cv.rrect(W * .86, H * .4, W * .96, H * .76, 8, L((120, 124, 140)), rim=.2)
        elif loc == "library":
            for k in range(3):
                bookshelf(cv, k * (W / 3) - 6, H * .06, W / 3 - 20 + 12, H * .7, seed + k, 9)
            cv.line([(W * .8, H * .06), (W * .86, H * .76)], 10, (140, 96, 66))
            cv.line([(W * .88, H * .06), (W * .94, H * .76)], 10, (140, 96, 66))
        elif loc == "lab":
            for k in range(5):
                x = W * (.08 + .19 * k)
                col = [(90, 220, 150), (240, 120, 150), (110, 170, 250), (250, 210, 90), (170, 120, 230)][k]
                cv.rrect(x - 40, H * .3, x + 40, H * .43, 8, mix(col, (255, 255, 255), .1), rim=.15)
                cv.poly([(x - 12, H * .22), (x + 12, H * .22), (x + 12, H * .3), (x - 12, H * .3)], (220, 230, 236))
            cv.poly([(0, H * .45), (W, H * .45), (W, H * .46), (0, H * .46)], (150, 160, 170))
            cv.rrect(W * .62, H * .52, W * .92, H * .72, 14, (36, 44, 64))
            cv.rrect(W * .64, H * .54, W * .9, H * .7, 8, (60, 200, 160))
            anchors["lamps"].append((W * .77, H * .62, 260))
        else:  # courtroom
            for k in range(4):
                cv.poly([(W * (.1 + .27 * k), 0), (W * (.1 + .27 * k) + 70, 0), (W * (.1 + .27 * k) + 70, H * .76), (W * (.1 + .27 * k), H * .76)], L((150, 108, 80)), rim=.2)
            cv.circle(W * .5, H * .24, 120, L((236, 200, 110)))
            cv.circle(W * .5, H * .24, 90, L((140, 96, 60)))
            cv.rrect(W * .1, H * .62, W * .9, H * .8, 14, L((110, 70, 48)), rim=.25)
            cv.poly([(W * .06 - 8, H * .3), (W * .06 + 8, H * .3), (W * .06 + 8, H * .76), (W * .06 - 8, H * .76)], (200, 190, 170))
            cv.poly([(W * .06 + 8, H * .3), (W * .18, H * .34), (W * .18, H * .44), (W * .06 + 8, H * .4)], (190, 60, 56))
        anchors["ground_y"] = H * .80
    elif loc in ("desert", "mountains", "snow", "forest", "battlefield"):
        sky(cv, t, hz)
        if loc == "desert":
            hills(cv, hz + 20, 90, L((222, 150, 92), .4), seed + 1, freq=.7)
            hills(cv, hz + 120, 140, L((232, 164, 100), .15), seed + 2, freq=.8)
            cv.poly([(0, H * .72), (W, H * .72), (W, H), (0, H)], L((238, 182, 112)))
            for x in (W * .12, W * .86):
                cv.rrect(x - 22, H * .56, x + 22, H * .74, 20, L((70, 140, 90)), rim=.2)
                cv.rrect(x - 66, H * .6, x - 34, H * .66, 14, L((70, 140, 90)))
                cv.rrect(x + 34, H * .58, x + 66, H * .64, 14, L((70, 140, 90)))
        elif loc == "mountains":
            for k, (hh, col) in enumerate(((520, (110, 112, 170)), (400, (92, 96, 150)), (260, (70, 80, 120)))):
                pts, x = [], -60
                rr = Rng(seed + k)
                while x < W + 120:
                    pts += [(x, hz + 60 + k * 60), (x + rr.u(120, 220), hz - hh * rr.u(.6, 1) + k * 60)]
                    x += rr.u(240, 400)
                pts += [(W + 120, H), (-60, H)]
                cv.poly(pts, L(col, .45 - .15 * k), rim=.1)
            cv.poly([(0, H * .72), (W, H * .72), (W, H), (0, H)], L((70, 120, 90)))
            pines(cv, [W * (.08 + .14 * k) for k in range(8)], H * .74, 220, L((40, 96, 80)))
        elif loc == "snow":
            hills(cv, hz + 30, 80, L((190, 200, 230), .3), seed + 1)
            cv.poly([(0, H * .7), (W, H * .7), (W, H), (0, H)], (232, 238, 250))
            hills(cv, H * .72, 40, (216, 224, 244), seed + 2, bot=H)
            pines(cv, [W * (.06 + .17 * k) for k in range(6)], H * .72, 330, L((50, 100, 96)), snow=True)
        elif loc == "forest":
            for k, (a, col) in enumerate(((.5, (62, 120, 100)), (.7, (44, 100, 84)), (.9, (30, 78, 70)))):
                hills(cv, H * (.55 + .06 * k), 120, L(col, .4 - .15 * k), seed + k)
                for j in range(9):
                    x = r.u(0, W)
                    cv.poly([(x - 18 - 6 * k, H * (.6 + .05 * k)), (x + 18 + 6 * k, H * (.6 + .05 * k)), (x + 12, 0), (x - 12, 0)], L((72, 52, 56), .35 - .1 * k))
            cv.poly([(0, H * .74), (W, H * .74), (W, H), (0, H)], L((70, 110, 70)))
            for k in range(9):
                cv.ellipse(W * (k / 8.0), 20, 170, 150, L((34, 92, 70), .1), rim=.2)
            for k in range(5):
                cv.poly([(W * (.2 + .15 * k), 0), (W * (.2 + .15 * k) + 70, 0), (W * (.2 + .15 * k) - 140, H * .8)], (255, 240, 180), a=26)
        else:  # battlefield
            hills(cv, hz + 40, 70, L((96, 86, 100), .35), seed + 1)
            cv.poly([(0, H * .72), (W, H * .72), (W, H), (0, H)], L((112, 92, 76)))
            for x in (W * .18, W * .5, W * .84):
                cv.poly([(x - 8, H * .72), (x + 8, H * .72), (x + 8, H * .42), (x - 8, H * .42)], (70, 52, 44))
                cv.poly([(x + 8, H * .42), (x + 150, H * .45), (x + 150, H * .52), (x + 8, H * .55)], L((190, 62, 56)))
                anchors["flags"].append((x + 8, H * .43, 140))
            cv.poly([(W * .6, H * .72), (W * .78, H * .72), (W * .69, H * .62)], L((200, 180, 140)))
            for k in range(3):
                cv.ellipse(W * (.15 + .3 * k), H * .9, 110, 26, shade(L((112, 92, 76)), .75))
            for k in range(5):
                cv.ellipse(W * (.1 + .2 * k), H * (.3 + .03 * (k % 2)), 160, 54, (80, 76, 90), a=110)
        anchors["ground_y"] = H * .80
    else:
        return make_background("city_street", tod, seed, W, H)
    return cv, anchors


def desk(cv, y, col=(120, 78, 56), W=None):
    W = W or cv.W
    cv.poly([(0, y), (W, y), (W, y + 70), (0, y + 70)], shade(col, 1.1), hi=.1, d=8)
    cv.poly([(0, y + 70), (W, y + 70), (W, cv.H), (0, cv.H)], col)
    for k in range(3):
        x0 = 40 + k * (W - 80) / 3
        cv.rrect(x0, y + 120, x0 + (W - 80) / 3 - 40, y + 330, 10, shade(col, .85), rim=.2, d=6)
        cv.rrect(x0 + (W - 80) / 6 - 60, y + 200, x0 + (W - 80) / 6 + 20 - 20, y + 222, 8, (230, 178, 90))
