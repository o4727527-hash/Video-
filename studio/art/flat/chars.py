"""Flat-vector characters: big expressive heads, clean shapes, per-story designs, lip-sync mouth states."""
import math
from .core import FC, shade, light, mix, chaikin, ellipse_pts, rrect_pts

SKIN = {"fair": (248, 218, 196), "light": (238, 196, 158), "tan": (216, 162, 114), "brown": (170, 114, 78), "dark": (112, 72, 52)}
HAIR = {"black": (30, 26, 34), "brown": (98, 60, 38), "auburn": (140, 64, 38), "blond": (222, 184, 98), "grey": (170, 170, 178), "white": (232, 230, 226), "red": (180, 68, 36)}
CLOTH = {"cobalt": (52, 88, 178), "salmon": (232, 122, 102), "mustard": (232, 178, 52), "teal": (38, 152, 150), "orange": (228, 112, 42),
         "navy": (36, 48, 98), "brick": (164, 62, 52), "olive": (112, 124, 58), "plum": (112, 62, 124), "cream": (234, 224, 198),
         "black": (42, 42, 52), "grey": (124, 130, 142)}
EMO = {  # brow inner/outer dy (in H), lift, eye scale, upper-lid cover, mouth style, pupil scale, blush, one-brow
    "neutral": dict(bi=0, bo=0, lift=0, eye=1.0, lid=0.0, mouth="flat", pup=1.0, blush=0, one=0),
    "angry": dict(bi=.045, bo=-.03, lift=.0, eye=0.95, lid=.38, mouth="frown", pup=1.0, blush=0, one=0),
    "worried": dict(bi=-.05, bo=.02, lift=-.01, eye=1.08, lid=0.0, mouth="wobble", pup=0.95, blush=0, one=0),
    "scared": dict(bi=-.06, bo=.015, lift=-.04, eye=1.3, lid=0.0, mouth="o", pup=0.7, blush=0, one=0),
    "surprised": dict(bi=-.02, bo=-.02, lift=-.07, eye=1.3, lid=0.0, mouth="o", pup=0.75, blush=0, one=0),
    "smug": dict(bi=.0, bo=-.01, lift=0, eye=1.0, lid=.4, mouth="smirk", pup=1.0, blush=0, one=1),
    "happy": dict(bi=-.01, bo=-.02, lift=-.02, eye=1.0, lid=0.0, mouth="smile", pup=1.0, blush=1, one=0),
    "sad": dict(bi=-.05, bo=.03, lift=0, eye=0.95, lid=.2, mouth="frown", pup=1.0, blush=0, one=0),
    "thinking": dict(bi=0, bo=-.01, lift=0, eye=1.0, lid=.1, mouth="side", pup=1.0, blush=0, one=1),
}


class Spec:
    def __init__(self, d=None):
        d = d or {}
        self.id = str(d.get("id", "hero"))
        self.gender = d.get("gender") if d.get("gender") in ("m", "f") else "m"
        self.age = d.get("age") if d.get("age") in ("young", "mid", "old") else "mid"
        self.skin = SKIN.get(d.get("skin"), SKIN["light"])
        self.hair = d.get("hair", "short")
        self.hair_col = HAIR.get(d.get("hair_color"), HAIR["brown"])
        if self.age == "old" and d.get("hair_color") not in ("white", "grey"):
            self.hair_col = mix(self.hair_col, HAIR["grey"], 0.75)
        self.beard = d.get("facial_hair", "none")
        self.hat = d.get("headwear", "none")
        self.outfit = d.get("outfit", "coat")
        oc = d.get("outfit_color", "cobalt")
        self.coat = CLOTH.get(oc, CLOTH["cobalt"])
        self.accent = CLOTH.get(d.get("accent_color", "mustard"), CLOTH["mustard"])
        if self.accent == self.coat:
            self.accent = CLOTH["mustard"]
        self.glasses = bool(d.get("glasses", False))
        self.freckles = bool(d.get("freckles", False))


def P(cx, cy, H, pts):
    return [(cx + x * H, cy + y * H) for x, y in pts]


# ------------------------------------------------------------------ head parts
def _head_shape(cx, cy, H, sp):
    pts = []
    for i in range(48):
        a = 2 * math.pi * i / 48
        x, y = 0.40 * math.cos(a), 0.50 * math.sin(a)
        if y > 0:
            x *= 1 - (0.30 if sp.gender == "f" else 0.20) * (y / 0.5) ** 2.2
        pts.append((cx + x * H, cy + y * H))
    return pts


def _hair_back(cv, sp, cx, cy, H):
    c = sp.hair_col
    if sp.hair == "long" or (sp.gender == "f" and sp.hair not in ("bald", "bun", "short", "slicked")):
        cv.poly(chaikin(P(cx, cy, H, [(-.44, -.1), (-.46, .5), (-.55, 1.3), (-.2, 1.35), (.2, 1.35), (.55, 1.3), (.46, .5), (.44, -.1), (.3, -.52), (-.3, -.52)]), 2), c, rim=.28)
    elif sp.hair == "curly":
        for i in range(11):
            a = math.pi * (1.0 + i / 10.0)
            cv.circle(cx + math.cos(a) * .44 * H, cy + math.sin(a) * .42 * H + .08 * H, .13 * H, c)
    elif sp.hair == "bun":
        cv.circle(cx, cy - .62 * H, .16 * H, c, rim=.3)


def _hair_front(cv, sp, cx, cy, H):
    c = sp.hair_col
    if sp.hair == "bald":
        return
    if sp.hair in ("short", "bun", "long", "slicked", "curly") and sp.hair != "spiky":
        top = chaikin(P(cx, cy, H, [(-.43, -.05), (-.44, -.3), (-.34, -.5), (-.14, -.6), (.14, -.6), (.34, -.5), (.44, -.3), (.43, -.05), (.34, -.2), (.16, -.33), (-.05, -.31), (-.2, -.25), (-.32, -.08)]), 2)
        cv.poly(top, c, rim=.28, hi=.12)
        if sp.hair == "slicked":
            cv.line(P(cx, cy, H, [(-.18, -.57), (-.02, -.4), (.18, -.33)]), .018 * H, shade(c, .7))
        if sp.hair == "curly":
            for i in range(9):
                a = math.pi * (1.02 + i / 8.4)
                cv.circle(cx + math.cos(a) * .36 * H, cy + math.sin(a) * .4 * H - .06 * H, .11 * H, c)
    elif sp.hair == "spiky":
        base = P(cx, cy, H, [(-.43, -.05), (-.44, -.3), (-.38, -.5)])
        pts = base[:]
        for i in range(7):
            x = -.34 + i * .113
            pts += P(cx, cy, H, [(x, -.55), (x + .056, -.82 - (i % 2) * .08)])
        pts += P(cx, cy, H, [(.38, -.5), (.44, -.3), (.43, -.05), (.3, -.22), (-.3, -.22)])
        cv.poly(pts, c, rim=.28)


def _ears(cv, sp, cx, cy, H):
    for sx in (-1, 1):
        cv.ellipse(cx + sx * .41 * H, cy + .02 * H, .06 * H, .09 * H, shade(sp.skin, .92), rim=.1)


def _beard(cv, sp, cx, cy, H):
    c = mix(sp.hair_col, (30, 26, 34), .25)
    if sp.beard == "beard":
        cv.poly(chaikin(P(cx, cy, H, [(-.41, .02), (-.38, .3), (-.2, .52), (0, .58), (.2, .52), (.38, .3), (.41, .02), (.3, .16), (.15, .2), (0, .17), (-.15, .2), (-.3, .16)]), 2), c, rim=.25)
    elif sp.beard == "goatee":
        cv.poly(chaikin(P(cx, cy, H, [(-.12, .3), (-.1, .5), (0, .56), (.1, .5), (.12, .3), (0, .36)]), 2), c, rim=.25)
    elif sp.beard == "sideburns":
        for sx in (-1, 1):
            cv.poly(P(cx, cy, H, [(sx * .4, -.12), (sx * .43, .2), (sx * .34, .22), (sx * .33, -.1)]), c)


def _hat(cv, sp, cx, cy, H):
    h, a, c = sp.hat, sp.accent, sp.coat
    dark = (40, 36, 46)
    if h == "top_hat":
        cv.rrect(cx - .36 * H, cy - 1.0 * H, cx + .36 * H, cy - .5 * H, .03 * H, dark, rim=.3, hi=.15)
        cv.rect = None
        cv.ellipse(cx, cy - .5 * H, .55 * H, .08 * H, dark, rim=.3)
        cv.rrect(cx - .36 * H, cy - .63 * H, cx + .36 * H, cy - .55 * H, 0, a)
    elif h == "bowler":
        cv.poly(chaikin(P(cx, cy, H, [(-.38, -.5), (-.34, -.75), (-.15, -.88), (.15, -.88), (.34, -.75), (.38, -.5)]), 2), dark, rim=.3, hi=.15)
        cv.ellipse(cx, cy - .5 * H, .52 * H, .07 * H, dark, rim=.3)
    elif h in ("cap", "navy_hat"):
        col = (34, 44, 92) if h == "navy_hat" else c
        cv.poly(chaikin(P(cx, cy, H, [(-.42, -.42), (-.36, -.68), (-.14, -.8), (.14, -.8), (.36, -.68), (.42, -.42), (.3, -.5), (-.3, -.5)]), 2), col, rim=.3, hi=.12)
        cv.poly(chaikin(P(cx, cy, H, [(-.4, -.45), (-.1, -.38), (.45, -.4), (.5, -.46), (.45, -.52), (-.3, -.52)]), 2), shade(col, .8), rim=.2)
        if h == "navy_hat":
            cv.circle(cx, cy - .6 * H, .045 * H, (240, 200, 60))
    elif h == "bandana":
        cv.poly(chaikin(P(cx, cy, H, [(-.43, -.2), (-.42, -.4), (-.3, -.55), (0, -.62), (.3, -.55), (.42, -.4), (.43, -.2), (.3, -.28), (-.3, -.28)]), 2), (196, 56, 50), rim=.3)
        cv.poly(P(cx, cy, H, [(.4, -.3), (.62, -.2), (.5, -.1)]), (196, 56, 50))
    elif h == "helmet":
        cv.poly(chaikin(P(cx, cy, H, [(-.45, -.15), (-.44, -.55), (-.2, -.78), (.2, -.78), (.44, -.55), (.45, -.15), (.3, -.28), (-.3, -.28)]), 2), (124, 130, 142), rim=.3, hi=.2)
        cv.rrect(cx - .04 * H, cy - .85 * H, cx + .04 * H, cy - .4 * H, .02 * H, (92, 98, 110))
    elif h == "crown":
        pts = P(cx, cy, H, [(-.3, -.5), (-.34, -.85), (-.17, -.68), (0, -.92), (.17, -.68), (.34, -.85), (.3, -.5)])
        cv.poly(pts, (240, 196, 56), rim=.3, hi=.2)
        for x, col in ((-.17, (200, 50, 60)), (0, (60, 110, 210)), (.17, (200, 50, 60))):
            cv.circle(cx + x * H, cy - .58 * H, .03 * H, col)
    elif h == "bonnet":
        cv.poly(chaikin(P(cx, cy, H, [(-.45, .1), (-.46, -.35), (-.3, -.6), (0, -.68), (.3, -.6), (.46, -.35), (.45, .1), (.36, .08), (.3, -.25), (-.3, -.25), (-.36, .08)]), 2), (240, 232, 212), rim=.2)
        cv.line(P(cx, cy, H, [(-.4, .1), (-.2, .42), (0, .46)]), .03 * H, a_col(sp), 255)
    elif h == "hood":
        cv.poly(chaikin(P(cx, cy, H, [(-.5, .35), (-.52, -.3), (-.32, -.66), (0, -.78), (.32, -.66), (.52, -.3), (.5, .35), (.4, .1), (.36, -.2), (.2, -.38), (-.2, -.38), (-.36, -.2), (-.4, .1)]), 2), shade(c, .8), rim=.3)


def a_col(sp):
    return sp.accent


# ------------------------------------------------------------------ face (deferred so blink / mouth can vary)
def draw_face(cv, sp, cx, cy, H, emotion, blink, mouth, turn=0.0, look=(0.0, 0.0), age_wrinkles=True):
    e = EMO.get(emotion, EMO["neutral"])
    ox = turn * .05 * H
    skin = sp.skin
    dark = (34, 26, 38)
    lid_col = skin
    ex = .165
    ey = -.03 + e["lift"] * .3
    # blush
    if e["blush"] or sp.gender == "f":
        for sx in (-1, 1):
            cv.ellipse(cx + ox + sx * .24 * H, cy + .13 * H, .06 * H, .04 * H, mix(skin, (236, 96, 96), .5), a=150 if e["blush"] else 80)
    if sp.freckles:
        for sx in (-1, 1):
            for dx, dy in ((.2, .1), (.26, .13), (.22, .16), (.16, .14)):
                cv.circle(cx + ox + sx * dx * H, cy + dy * H, .008 * H, shade(skin, .75))
    # eyes
    for k, sx in enumerate((-1, 1)):
        x = cx + ox + sx * ex * H
        y = cy + ey * H
        rx, ry = .078 * H * e["eye"], .066 * H * e["eye"]
        if sp.age == "old":
            ry *= .85
        if blink:
            cv.line(P(x, y, H, [(-.07, .0), (0, .03), (.07, .0)]), .017 * H, dark)
        else:
            cv.ellipse(x, y, rx, ry, (252, 250, 246))
            px = x + (look[0] * .6 + turn * .35) * rx
            py = y + look[1] * .6 * ry
            pr = .038 * H * e["pup"]
            cv.circle(px, py, pr, dark)
            cv.circle(px - pr * .3, py - pr * .35, pr * .3, (255, 255, 255))
            if e["lid"]:
                lid = e["lid"] if not (e["one"] and k == 1) else e["lid"] * .5
                sl = .035 * H if emotion == "angry" else 0.0
                cutm = y - ry + 2 * ry * lid
                xin, xout = x - sx * rx * 1.25, x + sx * rx * 1.25
                cv.poly([(xin, cutm + sl), (xout, cutm - sl), (xout, y - ry * 1.6), (xin, y - ry * 1.6)], lid_col)
                cv.line([(xin, cutm + sl), (xout, cutm - sl)], .013 * H, shade(skin, .55))
    # brows
    bc = mix(sp.hair_col, dark, .35)
    if sp.age == "old":
        bc = mix(bc, (210, 210, 214), .5)
    for k, sx in enumerate((-1, 1)):
        up = -.04 * H if (e["one"] and k == 1) else 0
        bi, bo = e["bi"] * H, e["bo"] * H
        yi = cy + (-.145 + e["lift"]) * H + bi + up
        yo = cy + (-.145 + e["lift"]) * H + bo + up * .6
        xi, xo = cx + ox + sx * .075 * H, cx + ox + sx * .255 * H
        t = (.036 if sp.gender == "m" else .024) * H
        cv.limb((xi, yi), (xo, yo), t, t * .8, bc)
    # nose
    cv.ellipse(cx + ox * 1.3, cy + .075 * H, .04 * H, .05 * H, shade(skin, .93), rim=.12)
    # mouth
    my = cy + .255 * H
    mx = cx + ox * 1.1
    st = e["mouth"]
    lip = (190, 80, 84) if sp.gender == "f" else shade(skin, .62)
    if mouth == 0:
        if st == "flat":
            cv.line([(mx - .07 * H, my), (mx + .07 * H, my)], .02 * H, lip)
        elif st == "smile":
            cv.line(chaikin([(mx - .1 * H, my - .01 * H), (mx, my + .04 * H), (mx + .1 * H, my - .01 * H)], 3, False), .022 * H, lip)
        elif st in ("frown", "wobble"):
            cv.line(chaikin([(mx - .09 * H, my + .025 * H), (mx, my - .01 * H), (mx + .09 * H, my + .025 * H)], 3, False), .022 * H, lip)
        elif st == "smirk":
            cv.line(chaikin([(mx - .08 * H, my + .01 * H), (mx + .02 * H, my + .02 * H), (mx + .11 * H, my - .03 * H)], 3, False), .022 * H, lip)
        elif st == "side":
            cv.line([(mx - .05 * H, my + .01 * H), (mx + .08 * H, my - .005 * H)], .02 * H, lip)
        elif st == "o":
            cv.ellipse(mx, my + .01 * H, .04 * H, .05 * H, (96, 34, 46))
            cv.ellipse(mx, my + .03 * H, .026 * H, .02 * H, (214, 92, 104))
    else:
        w, h = (.075, .045) if mouth == 1 else (.095, .1)
        if st == "o":
            w, h = w * .75, h * 1.2
        top = my - .02 * H
        pts = [(mx - w * H, top)] + ellipse_pts(mx, top, w * H, h * 1.6 * H, 24, 0, 0, math.pi)[::-1][::-1] + [(mx + w * H, top)]
        shape = [(mx - w * H, top), (mx + w * H, top)] + [(mx + w * H * math.cos(a), top + h * 1.5 * H * math.sin(a)) for a in [i * math.pi / 16 for i in range(0, 17)]]
        cv.poly(shape, (88, 30, 42))
        if mouth == 2:
            cv.poly([(mx - w * H * .82, top), (mx + w * H * .82, top), (mx + w * H * .8, top + .028 * H), (mx - w * H * .8, top + .028 * H)], (252, 250, 246))
        cv.ellipse(mx, top + h * 1.3 * H, w * H * .5, h * .26 * H, (216, 92, 106))
    # moustache
    if sp.beard == "mustache" or sp.beard == "beard":
        mc = mix(sp.hair_col, dark, .25)
        cv.poly(chaikin([(mx - .14 * H, my - .045 * H), (mx - .05 * H, my - .08 * H), (mx, my - .055 * H), (mx + .05 * H, my - .08 * H), (mx + .14 * H, my - .045 * H),
                         (mx + .08 * H, my - .015 * H), (mx, my - .035 * H), (mx - .08 * H, my - .015 * H)], 2), mc, rim=.25)
    if sp.age == "old":
        for sx in (-1, 1):
            cv.line([(cx + ox + sx * .3 * H, cy + .04 * H), (cx + ox + sx * .26 * H, cy + .14 * H)], .008 * H, shade(skin, .8))
    if sp.glasses:
        gc = (46, 40, 54)
        for sx in (-1, 1):
            cv.line(ellipse_pts(cx + ox + sx * ex * H, cy + ey * H, .1 * H, .085 * H, 28), .012 * H, gc)
        cv.line([(cx + ox - (ex - .1) * H, cy + ey * H), (cx + ox + (ex - .1) * H, cy + ey * H)], .012 * H, gc)


# ------------------------------------------------------------------ body
def _torso_pts(cx, ny, H, bot):
    pts = [(-.2, -.03), (-.52, .02), (-.80, .16), (-.86, .5), (-.84, bot), (.84, bot), (.86, .5), (.80, .16), (.52, .02), (.2, -.03)]
    return chaikin([(cx + x * H, ny + y * H) for x, y in pts], 2)


def _outfit_details(cv, sp, cx, ny, H, bot_y):
    c, a, o = sp.coat, sp.accent, sp.outfit
    skin = sp.skin
    cream = (240, 234, 216)
    if o == "hoodie":
        cv.ellipse(cx, ny - .02 * H, .5 * H, .22 * H, shade(c, .78), rim=.2)
        cv.poly(chaikin(P(cx, ny, H, [(-.24, -.06), (0, .22), (.24, -.06), (.14, .0), (0, .1), (-.14, .0)]), 1), shade(skin, .85))
        for sx in (-1, 1):
            cv.line([(cx + sx * .1 * H, ny + .12 * H), (cx + sx * .12 * H, ny + .55 * H)], .018 * H, cream)
    elif o == "suit":
        cv.poly(P(cx, ny, H, [(-.22, -.03), (0, .62), (.22, -.03)]), cream, rim=.12)
        cv.poly(P(cx, ny, H, [(-.04, .05), (.04, .05), (.065, .2), (0, .62), (-.065, .2)]), a)
        for sx in (-1, 1):
            cv.poly(P(cx, ny, H, [(sx * .22, -.03), (sx * .5, .05), (sx * .3, .6), (sx * .06, .62), (sx * .14, .2)]), shade(c, .82), rim=.15)
    elif o == "coat":
        for sx in (-1, 1):
            cv.poly(chaikin(P(cx, ny, H, [(sx * .2, -.05), (sx * .55, .0), (sx * .46, .32), (sx * .12, .22)]), 2), shade(c, .8), rim=.2, hi=.1)
        cv.poly(P(cx, ny, H, [(-.14, .02), (.14, .02), (.1, .2), (-.1, .2)]), shade(skin, .86))
        for i in range(4):
            cv.circle(cx + .05 * H, ny + (.4 + i * .28) * H, .028 * H, a)
        cv.line([(cx, ny + .22 * H), (cx, bot_y)], .01 * H, shade(c, .7))
    elif o == "uniform":
        cv.poly(P(cx, ny, H, [(-.2, -.03), (.2, -.03), (.12, .2), (-.12, .2)]), shade(skin, .86))
        for sx in (-1, 1):
            cv.poly(P(cx, ny, H, [(sx * .2, -.05), (sx * .42, .02), (sx * .3, .3), (sx * .08, .2)]), shade(c, .8), rim=.2)
            cv.rrect(cx + sx * .6 * H - .14 * H, ny + .08 * H, cx + sx * .6 * H + .14 * H, ny + .17 * H, .02 * H, a)
            for i in range(4):
                cv.circle(cx + sx * .08 * H, ny + (.4 + i * .25) * H, .026 * H, a)
    elif o == "dress":
        cv.ellipse(cx, ny + .02 * H, .28 * H, .2 * H, skin)
        cv.poly(chaikin(P(cx, ny, H, [(-.3, -.03), (0, .3), (.3, -.03), (.2, .1), (0, .24), (-.2, .1)]), 1), c)
        cv.line(chaikin(P(cx, ny, H, [(-.28, .02), (0, .28), (.28, .02)]), 2, False), .02 * H, a)
    elif o == "apron":
        cv.poly(P(cx, ny, H, [(-.2, -.03), (.2, -.03), (.12, .2), (-.12, .2)]), shade(skin, .86))
        cv.poly(chaikin(P(cx, ny, H, [(-.3, .15), (.3, .15), (.42, 2.5), (-.42, 2.5)]), 1), cream, rim=.15)
        cv.line([(cx - .3 * H, ny + .15 * H), (cx - .12 * H, ny - .02 * H)], .02 * H, cream)
        cv.line([(cx + .3 * H, ny + .15 * H), (cx + .12 * H, ny - .02 * H)], .02 * H, cream)
    elif o == "robe":
        cv.poly(P(cx, ny, H, [(-.2, -.03), (0, .6), (.2, -.03)]), shade(skin, .86))
        for sx in (-1, 1):
            cv.poly(P(cx, ny, H, [(sx * .2, -.03), (sx * .36, .04), (sx * .06, .8), (0, .62)]), a, rim=.15)
        cv.rrect(cx - .6 * H, ny + 1.0 * H, cx + .6 * H, ny + 1.12 * H, .02 * H, a)
    else:  # rags
        cv.poly(P(cx, ny, H, [(-.2, -.03), (.2, -.03), (.14, .16), (0, .12), (-.14, .16)]), shade(skin, .86))
        for (x, y, col) in ((-.4, .6, (150, 110, 70)), (.3, 1.0, (96, 120, 90)), (-.2, 1.4, (170, 150, 110))):
            cv.rrect(cx + x * H, ny + y * H, cx + (x + .26) * H, ny + (y + .26) * H, .02 * H, col)
        for i in range(7):
            x = -.84 + i * .28
            cv.poly(P(cx, bot_y, 1, [(0, 0)]) and [(cx + x * H, bot_y), (cx + (x + .14) * H, bot_y - .12 * H), (cx + (x + .28) * H, bot_y)], shade(c, .6))


def draw_figure(cv, sp, cx, cy, H, mode="bust", emotion="neutral", pose="idle", blink=False, mouth=0, turn=0.0, look=(0.0, 0.0), faces=None, bust_bottom=None):
    """cx,cy = head centre; H = head height. mode 'bust' (torso runs off the bottom) or 'full' (legs + shoes; feet at cy+2.7H)."""
    c = sp.coat
    ny = cy + .52 * H                               # neck base
    skin = sp.skin
    if mode == "full":
        bot = 1.25
        hip_y = ny + bot * H
        feet_y = cy + 2.78 * H
        if sp.outfit in ("dress", "apron", "robe"):
            cv.poly(chaikin([(cx - .6 * H, hip_y - .1 * H), (cx + .6 * H, hip_y - .1 * H), (cx + .78 * H, feet_y - .35 * H), (cx - .78 * H, feet_y - .35 * H)], 1), shade(c, .9), rim=.18)
            for sx in (-1, 1):
                cv.limb((cx + sx * .2 * H, feet_y - .4 * H), (cx + sx * .22 * H, feet_y - .12 * H), .09 * H, .075 * H, skin)
        else:
            trou = shade(c, .5) if sp.outfit in ("coat", "uniform", "suit") else (58, 58, 76)
            sw = .26 if pose != "walk" else .38
            for sx in (-1, 1):
                cv.limb((cx + sx * .22 * H, hip_y), (cx + sx * (.26 if pose != "walk" else .1 + sx * 0) * H + (sx * sw - sx * .26) * H, feet_y - .1 * H), .22 * H, .16 * H, trou, rim=.22)
        for sx in (-1, 1):
            fx = cx + sx * (.26 if pose != "walk" else .38) * H
            cv.ellipse(fx + sx * .06 * H, feet_y - .02 * H, .2 * H, .09 * H, (54, 38, 40), rim=.3)
        bot_pts = bot
    else:
        bot_pts = ((bust_bottom - ny) / H) if bust_bottom else 3.2
    _hair_back(cv, sp, cx, cy, H)
    # arms behind torso (raised poses)
    arm_col = c
    sh = [(cx - .74 * H, ny + .22 * H), (cx + .74 * H, ny + .22 * H)]
    hands = []
    if pose == "point":
        hands = [(sh[1], (cx + 1.5 * H, ny - .15 * H)), (sh[0], (cx - .9 * H, ny + 1.0 * H))]
    elif pose == "hands_up":
        hands = [(sh[0], (cx - 1.0 * H, ny - .55 * H)), (sh[1], (cx + 1.0 * H, ny - .55 * H))]
    elif pose == "hold":
        hands = [(sh[0], (cx - .22 * H, ny + 1.05 * H)), (sh[1], (cx + .22 * H, ny + 1.05 * H))]
    elif pose == "walk":
        hands = [(sh[0], (cx - .8 * H, ny + 1.15 * H)), (sh[1], (cx + .85 * H, ny + .95 * H))]
    elif mode == "full":
        hands = [(sh[0], (cx - .9 * H, ny + 1.2 * H)), (sh[1], (cx + .9 * H, ny + 1.2 * H))]
    arms = []
    for (s, h) in hands:
        mid = ((s[0] + h[0]) / 2 + (0.0 if pose != "hold" else (s[0] - cx) * .35), (s[1] + h[1]) / 2 + .18 * H)
        arms.append((s, mid, h))
    for (s, m, h) in arms:
        cv.limb(s, m, .17 * H, .15 * H, c, rim=.2)
        cv.limb(m, h, .15 * H, .12 * H, c, rim=.2)
        cv.circle(h[0], h[1], .12 * H, skin, rim=.12)
    # neck + torso
    cv.rrect(cx - .15 * H, cy + .36 * H, cx + .15 * H, ny + .1 * H, .06 * H, shade(skin, .9))
    cv.poly(_torso_pts(cx, ny, H, bot_pts), c, rim=.22, hi=.08)
    _outfit_details(cv, sp, cx, ny, H, ny + bot_pts * H)
    cv.ellipse(cx, cy + .48 * H, .2 * H, .07 * H, shade(skin, .78), a=200)
    # head
    _ears(cv, sp, cx, cy, H)
    cv.poly(_head_shape(cx, cy, H, sp), skin, rim=.07, hi=.06, d=int(H * .03))
    _beard(cv, sp, cx, cy, H)
    if sp.age != "young" or sp.gender == "f":
        pass
    _hair_front(cv, sp, cx, cy, H)
    _hat(cv, sp, cx, cy, H)
    if faces is not None:
        faces.append(lambda cvx, blink_, mouth_: draw_face(cvx, sp, cx, cy, H, emotion, blink_, mouth_, turn, look))
    else:
        draw_face(cv, sp, cx, cy, H, emotion, blink, mouth, turn, look)
