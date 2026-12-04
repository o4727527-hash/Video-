"""
2D puppet-animation engine in the spirit of the 3D stickman reference Shorts.
- Stickman characters (big round white head, thin limbs, coloured capsule body, hats) drawn as vectors every frame
  with real skeletal animation: idle/breathing, walk, run, panic, point, gesture, cheer, shock, flung, laugh...
- Particle effects: explosion, smoke, sparks, splinters, fire, splash, dust, confetti
- Dynamic camera per scene: push-in, pull-out, pans, tilt, orbit/roll, shake
- Rendered with cairo, piped to ffmpeg as raw frames.
"""
import math, random, subprocess
import numpy as np
import cairocffi as cairo
from PIL import Image

W, H, FPS = 1080, 1920, 30
BGW, BGH = 1620, 2880          # backgrounds are drawn 1.5x bigger than the frame so the camera can move/zoom
CHAR_H = 0.24                  # character height as a fraction of background height at scale 1
U_TOTAL = 0.91                 # total character height in local units


def rgb(h, default=(1, 1, 1)):
    try:
        h = h.lstrip("#")
        return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except Exception:
        return default


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def clamp(v, a, b):
    return max(a, min(b, v))


# ---------------------------------------------------------------- backgrounds
def surface_from_image(img):
    img = img.convert("RGBA").resize((BGW, BGH))
    arr = np.array(img)[..., [2, 1, 0, 3]].copy()
    data = bytearray(arr.tobytes())
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, BGW, BGH, data=data, stride=BGW * 4)
    surf._keep = data
    return surf


def fallback_background(kind="sea", seed=1):
    """Procedural stylised background used when the model's SVG fails."""
    rnd = random.Random(seed)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, BGW, BGH)
    c = cairo.Context(surf)
    palettes = {
        "sea": ((0.35, 0.65, 0.95), (0.95, 0.85, 0.7), (0.1, 0.45, 0.7), (0.6, 0.4, 0.22)),
        "sunset": ((0.25, 0.2, 0.5), (0.98, 0.55, 0.3), (0.2, 0.25, 0.5), (0.45, 0.28, 0.2)),
        "town": ((0.5, 0.75, 0.95), (0.95, 0.9, 0.8), (0.55, 0.6, 0.4), (0.7, 0.55, 0.4)),
        "night": ((0.05, 0.07, 0.2), (0.2, 0.25, 0.5), (0.1, 0.15, 0.35), (0.25, 0.2, 0.2)),
    }
    top, horizon, water, floor = palettes.get(kind, palettes["sea"])
    g = cairo.LinearGradient(0, 0, 0, BGH * 0.5)
    g.add_color_stop_rgb(0, *top)
    g.add_color_stop_rgb(1, *horizon)
    c.set_source(g)
    c.paint()
    c.set_source_rgba(1, 1, 1, 0.8)
    for _ in range(6):                                   # clouds
        x, y = rnd.random() * BGW, rnd.random() * BGH * 0.3
        for k in range(4):
            c.arc(x + k * 70, y + rnd.random() * 20, 60 + rnd.random() * 30, 0, 6.3)
            c.fill()
    c.set_source_rgb(*[v * 0.8 for v in water])           # far hills / pillars
    for i in range(6):
        x = rnd.random() * BGW
        c.rectangle(x, BGH * 0.36, 120, BGH * 0.16)
        c.fill()
    g = cairo.LinearGradient(0, BGH * 0.45, 0, BGH * 0.62)
    g.add_color_stop_rgb(0, *water)
    g.add_color_stop_rgb(1, *[v * 0.7 for v in water])
    c.set_source(g)
    c.rectangle(0, BGH * 0.5, BGW, BGH * 0.14)
    c.fill()
    g = cairo.LinearGradient(0, BGH * 0.6, 0, BGH)         # floor with perspective planks
    g.add_color_stop_rgb(0, *floor)
    g.add_color_stop_rgb(1, *[v * 0.6 for v in floor])
    c.set_source(g)
    c.rectangle(0, BGH * 0.62, BGW, BGH * 0.38)
    c.fill()
    c.set_source_rgba(0, 0, 0, 0.25)
    c.set_line_width(4)
    for i in range(-6, 14):
        c.move_to(BGW / 2 + (i - 4) * 40, BGH * 0.62)
        c.line_to(BGW / 2 + (i - 4) * 190, BGH)
        c.stroke()
    return surf


# ---------------------------------------------------------------- characters
HATS = {"none", "bandana", "tricorn", "cap", "helmet", "top_hat", "crown"}
EXPR = {
    #            brow tilt, mouth, eye
    "neutral": (0.0, "flat", "dot"),
    "happy": (-0.15, "smile", "dot"),
    "grin": (-0.2, "grin", "dot"),
    "laugh": (-0.2, "open", "arc"),
    "angry": (0.45, "grit", "dot"),
    "scared": (-0.5, "open", "wide"),
    "shock": (-0.6, "o", "wide"),
    "smug": (0.2, "smirk", "half"),
    "sad": (-0.4, "frown", "dot"),
    "worried": (-0.35, "frown", "wide"),
}


def pose_for(action, t, ph):
    s = math.sin
    P = dict(aN=(0.14, 0.25), aF=(-0.14, 0.25), lN=(0.07, 0.0), lF=(-0.07, 0.0), lean=0.0, bob=0.0,
             dy=0.0, rot=0.0, jitter=0.0, talk=False, hop=0.0)
    P["bob"] = 0.006 * s(2 * math.pi * 0.9 * t + ph)
    P["aN"] = (0.14 + 0.05 * s(2 * math.pi * 0.7 * t + ph), 0.25)
    P["aF"] = (-0.14 - 0.05 * s(2 * math.pi * 0.7 * t + ph + 1), 0.25)
    if action in ("walk", "run"):
        f = 1.9 if action == "walk" else 3.0
        k = s(2 * math.pi * f * t + ph)
        amp = 0.55 if action == "walk" else 0.95
        P["lN"] = (amp * k, max(0.0, -k) * 0.9)
        P["lF"] = (-amp * k, max(0.0, k) * 0.9)
        P["aN"] = (-amp * 0.9 * k, 0.5)
        P["aF"] = (amp * 0.9 * k, 0.5)
        P["bob"] = abs(math.cos(2 * math.pi * f * t + ph)) * (0.018 if action == "walk" else 0.035)
        P["lean"] = 0.04 if action == "walk" else 0.22
    elif action == "panic":
        j = s(2 * math.pi * 9 * t + ph)
        P["aN"] = (math.pi - 0.35 + 0.35 * j, 0.5)
        P["aF"] = (-math.pi + 0.35 - 0.35 * j, 0.5)
        P["lN"] = (0.25 * j, 0.3)
        P["lF"] = (-0.25 * j, 0.3)
        P["jitter"] = 0.008
        P["bob"] = 0.015 * abs(j)
        P["talk"] = True
    elif action == "point":
        P["aN"] = (1.5 + 0.04 * s(5 * t), 0.05)
        P["lean"] = 0.05
    elif action == "gesture":
        P["aN"] = (1.1 + 0.45 * s(2 * math.pi * 1.4 * t + ph), 1.0 + 0.4 * s(2 * math.pi * 1.4 * t + 1))
        P["aF"] = (-0.3 - 0.2 * s(2 * math.pi * 0.9 * t), 0.4)
        P["talk"] = True
    elif action == "carry":
        P["aN"] = (0.85, 1.4)
        P["lean"] = -0.03
    elif action == "cheer":
        j = s(2 * math.pi * 3 * t + ph)
        P["aN"] = (math.pi - 0.5 + 0.25 * j, 0.3)
        P["aF"] = (-math.pi + 0.5 - 0.25 * j, 0.3)
        P["hop"] = 0.05 * abs(j)
        P["talk"] = True
    elif action == "shock":
        k = ease(t / 0.18)
        P["aN"] = (0.9 * k, 0.4)
        P["aF"] = (-0.9 * k, 0.4)
        P["lean"] = -0.22 * k
        P["lN"] = (0.3 * k, 0.1)
        P["lF"] = (-0.45 * k, 0.1)
        P["hop"] = 0.08 * max(0.0, 1 - t / 0.35)
        P["jitter"] = 0.004
    elif action == "laugh":
        j = s(2 * math.pi * 6 * t + ph)
        P["bob"] = 0.02 * abs(j)
        P["lean"] = -0.08 + 0.04 * j
        P["aN"] = (0.5, 1.2)
        P["aF"] = (-0.3, 0.8)
        P["talk"] = True
    elif action == "flung":
        P["rot"] = 7.0 * t
        P["dy"] = -(1.6 * t - 2.4 * t * t) * 1.0
        P["aN"] = (2.4 + s(14 * t), 0.6)
        P["aF"] = (-2.4 - s(14 * t), 0.6)
        P["lN"] = (0.8 + s(11 * t), 0.8)
        P["lF"] = (-0.8 - s(11 * t), 0.8)
    elif action == "talk":
        P["aN"] = (0.5 + 0.25 * s(2 * math.pi * 1.1 * t + ph), 0.7)
        P["talk"] = True
    return P


def _line_limb(c, p0, a, b, L1, L2, w, sign):
    x1, y1 = p0[0] + L1 * math.sin(a), p0[1] + L1 * math.cos(a)
    a2 = a + sign * b
    x2, y2 = x1 + L2 * math.sin(a2), y1 + L2 * math.cos(a2)
    c.set_line_width(w)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.set_source_rgb(0.05, 0.05, 0.05)
    c.move_to(*p0)
    c.line_to(x1, y1)
    c.line_to(x2, y2)
    c.stroke()
    return (x2, y2), a2


def _draw_hat(c, hat, col, r):
    c.save()
    if hat == "bandana":
        c.arc(0, 0, r, 0, 6.3)
        c.clip()
        c.rectangle(-r, -r, 2 * r, r * 0.78)
        c.set_source_rgb(*col)
        c.fill()
        c.set_source_rgb(1, 1, 1)
        for i in range(-2, 3):
            for j in range(2):
                c.arc(i * r * 0.38 + (j % 2) * 0.12, -r * 0.8 + j * r * 0.32, r * 0.05, 0, 6.3)
                c.fill()
        c.reset_clip()
        c.set_source_rgb(*col)                              # knot tails
        c.move_to(-r * 0.92, -r * 0.42)
        c.line_to(-r * 1.35, -r * 0.62)
        c.line_to(-r * 1.2, -r * 0.2)
        c.close_path()
        c.fill_preserve()
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.set_line_width(r * 0.07)
        c.stroke()
        c.arc(0, 0, r, 3.6, 5.85)                           # edge line under bandana
        c.set_line_width(r * 0.07)
        c.stroke()
    elif hat == "tricorn":
        c.save()
        c.translate(0, -r * 0.86)
        c.scale(1.55, 0.32)
        c.arc(0, 0, r, 0, 6.3)
        c.restore()
        c.set_source_rgb(*col)
        c.fill_preserve()
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.set_line_width(r * 0.07)
        c.stroke()
        c.rectangle(-r * 0.62, -r * 1.42, r * 1.24, r * 0.58)
        c.set_source_rgb(*col)
        c.fill_preserve()
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.stroke()
        c.set_source_rgb(0.95, 0.95, 0.95)
        c.arc(0, -r * 1.12, r * 0.14, 0, 6.3)
        c.fill()
    elif hat == "cap":
        c.arc(0, 0, r, 0, 6.3)
        c.clip()
        c.rectangle(-r, -r, 2 * r, r * 0.62)
        c.set_source_rgb(*col)
        c.fill()
        c.reset_clip()
        c.rectangle(-r * 0.2, -r * 0.42, r * 1.4, r * 0.14)
        c.set_source_rgb(*[v * 0.7 for v in col])
        c.fill()
    elif hat == "helmet":
        c.arc(0, 0, r * 1.06, math.pi, 2 * math.pi)
        c.close_path()
        c.set_source_rgb(*col)
        c.fill_preserve()
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.set_line_width(r * 0.07)
        c.stroke()
    elif hat == "top_hat":
        c.rectangle(-r * 0.62, -r * 1.7, r * 1.24, r * 1.0)
        c.set_source_rgb(*col)
        c.fill_preserve()
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.set_line_width(r * 0.07)
        c.stroke()
        c.rectangle(-r * 1.0, -r * 0.78, r * 2.0, r * 0.16)
        c.set_source_rgb(*col)
        c.fill_preserve()
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.stroke()
    elif hat == "crown":
        pts = [(-r * 0.7, -r * 0.8), (-r * 0.7, -r * 1.5), (-r * 0.35, -r * 1.15), (0, -r * 1.6),
               (r * 0.35, -r * 1.15), (r * 0.7, -r * 1.5), (r * 0.7, -r * 0.8)]
        c.move_to(*pts[0])
        for p in pts[1:]:
            c.line_to(*p)
        c.close_path()
        c.set_source_rgb(*col)
        c.fill_preserve()
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.set_line_width(r * 0.07)
        c.stroke()
    c.restore()


def _draw_face(c, r, expr, t, ph, talk, facing_off):
    brow_tilt, mouth, eye = EXPR.get(expr, EXPR["neutral"])
    c.save()
    c.translate(facing_off, 0)
    blink = (t * 0.33 + ph / 6.3) % 1.0 < 0.04
    ex, ey = r * 0.36, -r * 0.05
    for side in (-1, 1):
        x = side * ex
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.set_line_width(r * 0.06)
        if blink or eye == "arc":
            c.arc(x, ey, r * 0.13, math.pi, 2 * math.pi) if eye == "arc" else (c.move_to(x - r * 0.12, ey), c.line_to(x + r * 0.12, ey))
            c.stroke()
        elif eye == "wide":
            c.arc(x, ey, r * 0.19, 0, 6.3)
            c.set_source_rgb(1, 1, 1)
            c.fill_preserve()
            c.set_source_rgb(0.05, 0.05, 0.05)
            c.stroke()
            c.arc(x + r * 0.03, ey, r * 0.07, 0, 6.3)
            c.fill()
        elif eye == "half":
            c.arc(x, ey, r * 0.15, 0, 6.3)
            c.set_source_rgb(1, 1, 1)
            c.fill_preserve()
            c.set_source_rgb(0.05, 0.05, 0.05)
            c.stroke()
            c.rectangle(x - r * 0.17, ey - r * 0.17, r * 0.34, r * 0.17)
            c.fill()
        else:
            c.arc(x, ey, r * 0.085, 0, 6.3)
            c.fill()
        # brows
        c.set_line_width(r * 0.06)
        by = ey - r * 0.3
        c.move_to(x - side * (-r * 0.14) - r * 0.14 * side * 0 - r * 0.14, by + side * brow_tilt * r * 0.2 * -1) if False else None
        c.move_to(x - r * 0.15, by - side * brow_tilt * r * 0.15)
        c.line_to(x + r * 0.15, by + side * brow_tilt * r * 0.15)
        c.stroke()
    my = r * 0.42
    c.set_source_rgb(0.05, 0.05, 0.05)
    c.set_line_width(r * 0.065)
    open_amt = 0.5 + 0.5 * math.sin(t * 14 + ph) if talk else 0.0
    if talk and mouth in ("flat", "smile", "smirk"):
        mouth = "talk"
    if mouth == "smile":
        c.arc(0, my - r * 0.12, r * 0.28, 0.3, math.pi - 0.3)
        c.stroke()
    elif mouth == "grin":
        c.arc(0, my - r * 0.18, r * 0.34, 0.1, math.pi - 0.1)
        c.close_path()
        c.set_source_rgb(1, 1, 1)
        c.fill_preserve()
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.stroke()
    elif mouth == "smirk":
        c.move_to(-r * 0.2, my)
        c.curve_to(0, my + r * 0.12, r * 0.2, my + r * 0.02, r * 0.3, my - r * 0.12)
        c.stroke()
    elif mouth == "frown":
        c.arc(0, my + r * 0.22, r * 0.25, math.pi + 0.4, 2 * math.pi - 0.4)
        c.stroke()
    elif mouth == "grit":
        c.rectangle(-r * 0.3, my - r * 0.1, r * 0.6, r * 0.2)
        c.set_source_rgb(1, 1, 1)
        c.fill_preserve()
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.stroke()
        c.move_to(0, my - r * 0.1)
        c.line_to(0, my + r * 0.1)
        c.stroke()
    elif mouth in ("open", "o", "talk"):
        k = r * (0.1 + 0.2 * (open_amt if mouth == "talk" else 1.0))
        c.save()
        c.translate(0, my)
        c.scale(1.0 if mouth != "o" else 0.7, 1.0)
        c.arc(0, 0, max(k, r * 0.06), 0, 6.3)
        c.restore()
        c.set_source_rgb(0.25, 0.05, 0.05)
        c.fill_preserve()
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.stroke()
    else:
        c.move_to(-r * 0.2, my)
        c.line_to(r * 0.2, my)
        c.stroke()
    c.restore()


def _draw_prop(c, prop, hand, ang, u):
    x, y = hand
    c.save()
    c.translate(x, y)
    if prop == "cannonball":
        c.arc(0, -u * 0.035, u * 0.075, 0, 6.3)
        c.set_source_rgb(0.1, 0.1, 0.12)
        c.fill()
        c.arc(-u * 0.025, -u * 0.06, u * 0.02, 0, 6.3)
        c.set_source_rgba(1, 1, 1, 0.5)
        c.fill()
    elif prop == "torch":
        c.set_source_rgb(0.4, 0.25, 0.1)
        c.set_line_width(u * 0.03)
        c.move_to(0, u * 0.05)
        c.line_to(0, -u * 0.18)
        c.stroke()
    elif prop == "sword":
        c.rotate(-0.6)
        c.set_source_rgb(0.8, 0.82, 0.88)
        c.rectangle(-u * 0.012, -u * 0.5, u * 0.024, u * 0.45)
        c.fill()
        c.set_source_rgb(0.5, 0.35, 0.1)
        c.rectangle(-u * 0.06, -u * 0.05, u * 0.12, u * 0.025)
        c.fill()
    elif prop == "flag":
        c.set_source_rgb(0.3, 0.2, 0.1)
        c.set_line_width(u * 0.02)
        c.move_to(0, u * 0.1)
        c.line_to(0, -u * 0.55)
        c.stroke()
        c.set_source_rgb(0.85, 0.15, 0.15)
        c.rectangle(0, -u * 0.55, u * 0.3, u * 0.2)
        c.fill()
    elif prop == "scroll":
        c.set_source_rgb(0.95, 0.9, 0.7)
        c.rectangle(-u * 0.07, -u * 0.12, u * 0.14, u * 0.2)
        c.fill_preserve()
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.set_line_width(u * 0.012)
        c.stroke()
    c.restore()


def draw_character(c, ch, t):
    """ch: dict(look, x, y (px), height_px, facing, action, expression, prop, phase)"""
    look = ch["look"]
    u = ch["height_px"] / U_TOTAL
    ph = ch["phase"]
    P = pose_for(ch["action"], t, ph)
    rng = random.Random(int(t * 30) + int(ph * 100))
    c.save()
    c.translate(ch["x"], ch["y"])
    # ground shadow
    c.save()
    c.scale(1, 0.22)
    c.arc(0, 0, u * 0.28, 0, 6.3)
    c.restore()
    c.set_source_rgba(0, 0, 0, 0.28)
    c.fill()
    c.scale(ch["facing"] * u, u)
    c.rotate(0)
    if P["rot"]:
        c.translate(0, -0.45)
        c.rotate(P["rot"])
        c.translate(0, 0.45)
    c.translate(rng.uniform(-1, 1) * P["jitter"], P["dy"] - P["hop"])
    LW = 0.016
    hip = (0.0, -0.34 + P["bob"])
    # legs (far, near)
    for key, hx in (("lF", -0.04), ("lN", 0.04)):
        a, b = P[key]
        end, a2 = _line_limb(c, (hx, hip[1]), a, b, 0.17, 0.17, LW, -1)
        c.save()
        c.translate(end[0] + 0.012, end[1])
        c.scale(1, 0.45)
        c.arc(0, 0, 0.042, 0, 6.3)
        c.restore()
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.fill()
    # torso + head in leaning frame
    c.save()
    c.translate(hip[0], hip[1])
    c.rotate(P["lean"])
    tw, th = 0.085, 0.25

    def torso_path():
        c.new_path()
        c.arc(0, -th + tw, tw, math.pi, 2 * math.pi)
        c.arc(0, -tw, tw, 0, math.pi)
        c.close_path()

    torso_path()
    c.set_source_rgb(*rgb(look.get("body_color", "#ffffff")))
    c.fill()
    if look.get("stripe_color"):
        c.save()
        torso_path()
        c.clip()
        c.new_path()
        c.set_source_rgb(*rgb(look["stripe_color"]))
        for i in range(1, 6, 2):
            c.rectangle(-tw, -th + i * 0.045, 2 * tw, 0.045)
        c.fill()
        c.restore()
    torso_path()
    c.set_source_rgb(0.05, 0.05, 0.05)
    c.set_line_width(0.014)
    c.stroke()
    # arms from shoulders
    sh = (0.0, -th + 0.04)
    hand = None
    for key, sx in (("aF", -0.02), ("aN", 0.02)):
        a, b = P[key]
        end, a2 = _line_limb(c, (sx, sh[1]), a, b, 0.155, 0.155, LW, 1)
        c.set_source_rgb(0.05, 0.05, 0.05)
        c.arc(end[0], end[1], 0.026, 0, 6.3)
        c.fill()
        if key == "aN":
            hand = (end, a2)
    if ch.get("prop") and ch["prop"] != "none" and hand:
        _draw_prop(c, ch["prop"], hand[0], hand[1], 1.0)
    # head
    r = 0.15
    hc = (0.0, -th - 0.15 + 0.03)
    c.save()
    c.translate(*hc)
    c.rotate(-P["lean"] * 0.5 + 0.03 * math.sin(t * 2 + ph))
    g = cairo.RadialGradient(-r * 0.3, -r * 0.35, r * 0.1, 0, 0, r * 1.1)
    skin = rgb(look.get("skin", "#ffffff"))
    g.add_color_stop_rgb(0, *skin)
    g.add_color_stop_rgb(1, *[v * 0.86 for v in skin])
    c.arc(0, 0, r, 0, 6.3)
    c.set_source(g)
    c.fill_preserve()
    c.set_source_rgb(0.05, 0.05, 0.05)
    c.set_line_width(0.015)
    c.stroke()
    _draw_face(c, r, ch["expression"], t, ph, P["talk"], r * 0.18)
    hat = look.get("hat", "none")
    if hat in HATS and hat != "none":
        _draw_hat(c, hat, rgb(look.get("hat_color", "#cc2222")), r)
    c.restore()
    c.restore()
    c.restore()


# ---------------------------------------------------------------- effects
def _blob(c, x, y, r, col, a):
    c.set_source_rgba(col[0], col[1], col[2], a)
    c.arc(x, y, max(r, 0.1), 0, 6.3)
    c.fill()


def draw_effect(c, eff, t, S):
    """eff: type, x, y (px), at, S = size reference in px"""
    e = t - eff["at"]
    if e < 0:
        return
    rnd = random.Random(eff.get("seed", 7))
    x, y, k = eff["x"], eff["y"], eff["type"]
    c.save()
    if k == "explosion":
        d = 1.1
        if e > d:
            c.restore()
            return
        p = e / d
        for i in range(10):                                   # smoke
            ang = rnd.uniform(0, 6.3)
            dist = S * (0.15 + 0.5 * ease(p)) * rnd.uniform(0.4, 1.0)
            _blob(c, x + math.cos(ang) * dist, y + math.sin(ang) * dist - S * 0.25 * p,
                  S * (0.12 + 0.16 * ease(p)) * rnd.uniform(0.7, 1.2), (0.18, 0.16, 0.16), 0.75 * (1 - p))
        r = S * (0.15 + 0.35 * ease(min(1, p * 2.2)))
        _blob(c, x, y, r, (1.0, 0.35, 0.05), 0.95 * (1 - p ** 2))
        _blob(c, x, y, r * 0.7, (1.0, 0.7, 0.1), 0.95 * (1 - p ** 1.5))
        _blob(c, x, y, r * 0.38, (1.0, 0.97, 0.7), 1.0 * (1 - p))
        c.set_source_rgba(1, 0.9, 0.5, 0.7 * (1 - p))        # shock ring
        c.set_line_width(S * 0.03)
        c.arc(x, y, S * 0.9 * ease(p), 0, 6.3)
        c.stroke()
        for i in range(14):                                   # sparks
            ang = rnd.uniform(0, 6.3)
            v = S * rnd.uniform(0.9, 2.2)
            px = x + math.cos(ang) * v * p
            py = y + math.sin(ang) * v * p + 0.8 * S * p * p
            c.set_source_rgba(1, 0.85, 0.2, 1 - p)
            c.arc(px, py, S * 0.018, 0, 6.3)
            c.fill()
    elif k == "smoke":
        for i in range(9):
            q = ((e * 0.5 + i / 9.0) % 1.0)
            _blob(c, x + math.sin(q * 6 + i) * S * 0.12, y - q * S * 0.9, S * (0.08 + 0.2 * q), (0.5, 0.5, 0.52), 0.55 * (1 - q))
    elif k == "sparks":
        for i in range(22):
            ang = rnd.uniform(-math.pi, 0)
            v = S * rnd.uniform(0.6, 1.8)
            q = min(1.0, e / 0.7)
            px = x + math.cos(ang) * v * q
            py = y + math.sin(ang) * v * q + S * 1.2 * q * q
            c.set_source_rgba(1, 0.8, 0.2, max(0, 1 - q))
            c.arc(px, py, S * 0.014, 0, 6.3)
            c.fill()
    elif k == "splinters":
        for i in range(34):
            ang = rnd.uniform(-math.pi, 0.4)
            v = S * rnd.uniform(0.7, 2.4)
            q = min(1.0, e / 1.0)
            px = x + math.cos(ang) * v * q
            py = y + math.sin(ang) * v * q + S * 1.4 * q * q
            c.save()
            c.translate(px, py)
            c.rotate(rnd.uniform(0, 6.3) + e * rnd.uniform(-12, 12))
            c.set_source_rgba(0.62, 0.4, 0.18, max(0, 1.2 - q))
            c.rectangle(-S * 0.05, -S * 0.008, S * 0.1, S * 0.016)
            c.fill()
            c.restore()
    elif k == "fire":
        for i in range(7):
            ph = i * 1.7
            fx = x + (i - 3) * S * 0.06
            hgt = S * (0.35 + 0.15 * math.sin(e * 11 + ph)) * (1 - abs(i - 3) * 0.12)
            c.move_to(fx - S * 0.05, y)
            c.curve_to(fx - S * 0.06, y - hgt * 0.6, fx + S * 0.02, y - hgt * 0.7, fx, y - hgt)
            c.curve_to(fx + S * 0.08, y - hgt * 0.6, fx + S * 0.07, y - hgt * 0.2, fx + S * 0.05, y)
            c.close_path()
            c.set_source_rgba(1, 0.4, 0.05, 0.95)
            c.fill()
            c.move_to(fx - S * 0.025, y)
            c.curve_to(fx - S * 0.03, y - hgt * 0.4, fx, y - hgt * 0.45, fx, y - hgt * 0.62)
            c.curve_to(fx + S * 0.04, y - hgt * 0.4, fx + S * 0.03, y - hgt * 0.15, fx + S * 0.025, y)
            c.close_path()
            c.set_source_rgba(1, 0.85, 0.25, 0.95)
            c.fill()
    elif k == "splash":
        for i in range(24):
            ang = rnd.uniform(-math.pi * 0.95, -math.pi * 0.05)
            v = S * rnd.uniform(0.6, 1.6)
            q = min(1.0, e / 0.9)
            px = x + math.cos(ang) * v * q
            py = y + math.sin(ang) * v * q + S * 1.7 * q * q
            c.set_source_rgba(0.85, 0.95, 1, max(0, 1 - q * 0.8))
            c.arc(px, py, S * 0.02, 0, 6.3)
            c.fill()
        c.set_source_rgba(1, 1, 1, max(0, 0.8 - e))
        c.set_line_width(S * 0.02)
        c.save()
        c.translate(x, y)
        c.scale(1, 0.3)
        c.arc(0, 0, S * 0.5 * min(1, e / 0.5), 0, 6.3)
        c.restore()
        c.stroke()
    elif k == "dust":
        for i in range(8):
            q = min(1.0, e / 1.0)
            _blob(c, x + (i - 4) * S * 0.18 * q, y - S * 0.05 - q * S * 0.1, S * (0.1 + 0.15 * q), (0.8, 0.7, 0.55), 0.6 * (1 - q))
    elif k == "confetti":
        cols = [(1, 0.3, 0.3), (0.3, 0.8, 1), (1, 0.85, 0.2), (0.5, 1, 0.5), (0.9, 0.5, 1)]
        for i in range(40):
            px = x + rnd.uniform(-1.2, 1.2) * S
            py = y - S * 1.2 + ((e * 0.8 + rnd.random()) % 1.0) * S * 2.4
            c.save()
            c.translate(px, py)
            c.rotate(e * rnd.uniform(-8, 8))
            c.set_source_rgb(*cols[i % 5])
            c.rectangle(-S * 0.02, -S * 0.012, S * 0.04, S * 0.024)
            c.fill()
            c.restore()
    c.restore()


# ---------------------------------------------------------------- camera + scene rendering
def camera_state(sc, t):
    p = clamp(t / max(sc["dur"], 0.01), 0, 1)
    e = ease(p)
    fx, fy = sc["focus"]
    z0 = sc["zoom"]
    cx, cy, z, roll = fx, fy, z0, 0.0
    mv = sc["camera"]
    if mv == "push_in":
        z = z0 * (1 + 0.32 * e)
    elif mv == "pull_out":
        z = z0 * (1.32 - 0.32 * e)
    elif mv == "pan_left":
        cx = fx + 0.07 - 0.14 * e
        z = z0 * 1.08
    elif mv == "pan_right":
        cx = fx - 0.07 + 0.14 * e
        z = z0 * 1.08
    elif mv == "tilt_up":
        cy = fy + 0.06 - 0.12 * e
        z = z0 * 1.08
    elif mv == "tilt_down":
        cy = fy - 0.06 + 0.12 * e
        z = z0 * 1.08
    elif mv == "orbit":
        cx = fx + 0.05 * (e - 0.5) * 2
        z = z0 * (1.12 + 0.2 * e)
        roll = 0.06 * math.sin(math.pi * e) * sc.get("roll_dir", 1)
    else:
        cx = fx + 0.02 * (e - 0.5)
        z = z0 * (1 + 0.06 * e)
    shake = 0.0
    for eff in sc["effects"]:
        if eff["type"] == "explosion" and t >= eff["at"]:
            shake = max(shake, 0.014 * max(0.0, 1 - (t - eff["at"]) / 0.55))
    if mv == "shake":
        shake = max(shake, 0.008)
    if shake:
        r = random.Random(int(t * 60))
        cx += r.uniform(-1, 1) * shake
        cy += r.uniform(-1, 1) * shake
    if roll:
        z = max(z, 1.1)
    z = max(z, 1.0)
    hw, hh = BGW / (2 * z), BGH / (2 * z)
    cxp = clamp(cx * BGW, hw, BGW - hw)
    cyp = clamp(cy * BGH, hh, BGH - hh)
    return cxp, cyp, z, roll, shake


def render_scene(sc, ctx_surface, ctx, write_frame):
    n = max(1, int(round(sc["dur"] * FPS)))
    bg = sc["bg"]
    for i in range(n):
        t = i / FPS
        cxp, cyp, z, roll, shake = camera_state(sc, t)
        s = (W / BGW) * z
        ctx.save()
        ctx.set_source_rgb(0, 0, 0)
        ctx.paint()
        ctx.translate(W / 2, H / 2)
        if roll:
            ctx.rotate(roll)
        ctx.scale(s, s)
        ctx.translate(-cxp, -cyp)
        pat = cairo.SurfacePattern(bg)
        pat.set_filter(cairo.FILTER_BILINEAR)
        ctx.set_source(pat)
        ctx.paint()
        items = []
        for ch in sc["chars"]:
            x0, y0 = ch["x"], ch["y"]
            if ch.get("move_to"):
                q = ease(t / sc["dur"])
                x0 = x0 + (ch["move_to"][0] - x0) * q
                y0 = y0 + (ch["move_to"][1] - y0) * q
            d = dict(ch)
            d["x"], d["y"] = x0 * BGW, y0 * BGH
            d["height_px"] = CHAR_H * BGH * ch.get("scale", 1.0)
            items.append(d)
        items.sort(key=lambda d: d["y"])
        for d in items:
            draw_character(ctx, d, t)
        S = CHAR_H * BGH
        for eff in sc["effects"]:
            e2 = dict(eff)
            e2["x"], e2["y"] = eff["x"] * BGW, eff["y"] * BGH
            draw_effect(ctx, e2, t, S)
        ctx.restore()
        for eff in sc["effects"]:                              # white flash on explosions
            if eff["type"] == "explosion" and 0 <= t - eff["at"] < 0.09:
                ctx.set_source_rgba(1, 1, 0.9, 0.55 * (1 - (t - eff["at"]) / 0.09))
                ctx.paint()
        ctx_surface.flush()
        write_frame(bytes(ctx_surface.get_data()))
    return n


def open_encoder(path, crf=22):
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p", str(path)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def render_video(scenes, out_path, crf=22):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    ctx = cairo.Context(surf)
    enc = open_encoder(out_path, crf)
    total = 0
    for sc in scenes:
        total += render_scene(sc, surf, ctx, enc.stdin.write)
    enc.stdin.close()
    enc.wait()
    return total
