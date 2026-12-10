"""Manim Community (https://github.com/ManimCommunity/manim): timelines, counters and diagrams for oddities / world events / numbers.
Renders a full-frame portrait clip in the house palette. If Manim is not installed (or fails), a PIL renderer draws the same graphic."""
import json
import math
import subprocess
import textwrap
from pathlib import Path
import numpy as np
import cv2
from PIL import Image, ImageDraw
from ..art.scene import font

W, H = 1080, 1920
BG, INK, CREAM = (38, 78, 150), (30, 23, 28), (245, 230, 202)
MUSTARD, SALMON, TEAL = (224, 172, 52), (238, 138, 116), (38, 138, 128)

SCRIPT = '''
from manim import *
config.pixel_width, config.pixel_height, config.frame_rate = 1080, 1920, 30
config.frame_width, config.frame_height = 9, 16
config.background_color = "#264E96"
DATA = {data}
def hx(c): return c
class Card(Scene):
    def construct(self):
        kind = DATA["kind"]
        if kind == "counter":
            num = DecimalNumber(0, num_decimal_places=0, font_size=210, color="#F5E6CA").move_to(UP * 1.0)
            label = Text(DATA["label"], font_size=54, color="#E0AC34", weight=BOLD).next_to(num, DOWN, buff=0.6)
            self.add(num)
            self.play(FadeIn(label, shift=UP * 0.3), ChangeDecimalToValue(num, DATA["value"], rate_func=rush_from), run_time=DATA["seconds"] - 0.5)
            self.play(Indicate(num, color="#EE8A74", scale_factor=1.12), run_time=0.5)
        else:
            pts = DATA["points"]
            line = Line(LEFT * 3.6, RIGHT * 3.6, color="#F5E6CA", stroke_width=8).shift(DOWN * 0.5)
            self.play(Create(line), run_time=0.6)
            n = len(pts)
            per = (DATA["seconds"] - 0.6) / max(1, n)
            for i, (yr, txt) in enumerate(pts):
                x = -3.2 + 6.4 * (i / max(1, n - 1))
                dot = Dot(RIGHT * x + DOWN * 0.5, radius=0.17, color="#E0AC34")
                up = 1 if i % 2 == 0 else -1
                y = Text(str(yr), font_size=60, color="#F5E6CA", weight=BOLD).next_to(dot, UP * up, buff=0.35)
                t = Text(textwrap.fill(txt, 14) if False else txt, font_size=34, color="#EE8A74").next_to(y, UP * up, buff=0.25)
                self.play(GrowFromCenter(dot), FadeIn(y, shift=UP * 0.2 * up), FadeIn(t), run_time=per)
'''


def _fb_counter(p, value, label):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    for k in range(0, H, 48):
        d.line([(0, k), (W, k + 30)], fill=(34, 70, 138), width=2)
    v = int(value * (1 - (1 - p) ** 3))
    s = f"{v:,}"
    f = font(230 if len(s) < 8 else 170)
    tw = d.textlength(s, font=f)
    d.text(((W - tw) / 2, 700), s, font=f, fill=CREAM, stroke_width=6, stroke_fill=INK)
    f2 = font(62)
    tw = d.textlength(label, font=f2)
    d.text(((W - tw) / 2, 1020), label, font=f2, fill=MUSTARD, stroke_width=3, stroke_fill=INK)
    return np.asarray(img)


def _fb_timeline(p, points):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    for k in range(0, H, 48):
        d.line([(0, k), (W, k + 30)], fill=(34, 70, 138), width=2)
    y0 = 1000
    ln = int(900 * min(1, p * 1.4))
    d.line([(90, y0), (90 + ln, y0)], fill=CREAM, width=10)
    n = len(points)
    for i, (yr, txt) in enumerate(points):
        x = 120 + (840 * i / max(1, n - 1))
        show = max(0.0, min(1.0, (p - 0.1 - i / max(1, n) * 0.8) * 5))
        if show <= 0:
            continue
        r = int(22 * show)
        d.ellipse([x - r, y0 - r, x + r, y0 + r], fill=MUSTARD, outline=INK, width=4)
        up = -1 if i % 2 == 0 else 1
        f1, f2 = font(78), font(40)
        t1 = str(yr)
        tw = d.textlength(t1, font=f1)
        yy = y0 + up * (110 + (0 if i % 2 == 0 else 20))
        d.text((x - tw / 2, yy - 40), t1, font=f1, fill=CREAM, stroke_width=4, stroke_fill=INK)
        tw = d.textlength(txt, font=f2)
        d.text((min(max(20, x - tw / 2), W - tw - 20), yy + up * 70 - 20), txt, font=f2, fill=SALMON, stroke_width=3, stroke_fill=INK)
    return np.asarray(img)


def fallback_frames(data, fps=30):
    n = int(data["seconds"] * fps)
    out = []
    for i in range(n):
        p = (i + 1) / n
        out.append(_fb_counter(p, data["value"], data["label"]) if data["kind"] == "counter" else _fb_timeline(p, data["points"]))
    return out


def render(data, work_dir, fps=30):
    """data: {kind: counter|timeline, seconds, value,label | points[[year,text],...]} -> list of RGB frames"""
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    try:
        import manim  # noqa: F401
        script = work / "card.py"
        script.write_text(SCRIPT.replace("{data}", json.dumps(data)).replace("import textwrap", ""), encoding="utf-8")
        subprocess.run(["manim", "render", "-qh", "--fps", str(fps), "--media_dir", str(work / "media"), "-o", "card", str(script), "Card"],
                       check=True, capture_output=True, timeout=300)
        mp4 = next((work / "media").rglob("card.mp4"))
        cap = cv2.VideoCapture(str(mp4))
        frames = []
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            frames.append(cv2.cvtColor(cv2.resize(fr, (W, H)), cv2.COLOR_BGR2RGB))
        if frames:
            return frames, "manim"
    except Exception as e:
        print(f"[manim] falling back to PIL renderer: {e.__class__.__name__}: {str(e)[:160]}")
    return fallback_frames(data, fps), "pil-fallback"
