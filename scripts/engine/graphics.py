import numpy as np
from PIL import Image, ImageDraw, ImageFont
from .math3d import back_out

FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
_font_cache = {}


def font(size):
    if size not in _font_cache:
        try:
            _font_cache[size] = ImageFont.truetype(FONT_PATH, size)
        except OSError:
            _font_cache[size] = ImageFont.load_default()
    return _font_cache[size]


def _text_layer(text, fnt, fill, stroke=4):
    tmp = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    bbox = d.textbbox((0, 0), text, font=fnt, stroke_width=stroke)
    w, h = bbox[2] - bbox[0] + 8, bbox[3] - bbox[1] + 8
    tmp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    d.text((4 - bbox[0], 4 - bbox[1]), text, font=fnt, fill=fill,
           stroke_width=stroke, stroke_fill=(10, 10, 10, 220))
    return tmp


def _paste_center(base, layer, cx, cy, alpha=255, scale=1.0):
    if scale != 1.0:
        layer = layer.resize((max(1, int(layer.width * scale)), max(1, int(layer.height * scale))), Image.LANCZOS)
    if alpha < 255:
        a = layer.getchannel("A").point(lambda v: int(v * alpha / 255))
        layer.putalpha(a)
    base.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)))


def draw_overlays(frame, scene, t, duration, W, H, char_screens):
    im = Image.fromarray(frame).convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    text = scene.get("text", "")
    if text:
        words = text.split()
        chunks = [words[i:i + 3] for i in range(0, len(words), 3)]
        if chunks:
            cd = max(duration / len(chunks), 1e-3)
            idx = min(int(t / cd), len(chunks) - 1)
            local = t - idx * cd
            p = float(np.clip(local / 0.18, 0, 1))
            scale = back_out(p)
            alpha = int(255 * np.clip(p * 2.5, 0, 1))
            fnt = font(int(H * 0.050))
            layer = _text_layer(" ".join(chunks[idx]), fnt, (245, 240, 230, 255))
            _paste_center(overlay, layer, W * 0.5, H * 0.78, alpha, scale)

    for g in scene.get("graphics", []):
        typ = g.get("type")
        if typ == "date_stamp":
            fnt = font(int(H * 0.022))
            layer = _text_layer(g.get("text", ""), fnt, (245, 240, 230, 255), 3)
            pad = 10
            box = Image.new("RGBA", (layer.width + 2 * pad, layer.height + 2 * pad), (10, 10, 10, 150))
            box.alpha_composite(layer, (pad, pad))
            overlay.alpha_composite(box, (int(W * 0.5 - box.width / 2), int(H * 0.06)))
        elif typ == "lower_third":
            fnt = font(int(H * 0.030))
            layer = _text_layer(g.get("text", ""), fnt, (245, 240, 230, 255), 3)
            x, y = int(W * 0.08), int(H * 0.84)
            draw.rectangle([x - 8, y - 8, x + layer.width + 8, y + layer.height + 8],
                           fill=(10, 10, 10, 170))
            overlay.alpha_composite(layer, (x, y))
            draw.rectangle([x - 8, y - 8, x - 2, y + layer.height + 8], fill=(250, 128, 114, 255))
        elif typ == "counter":
            val = g.get("value", 100)
            n = int(val * np.clip(t / max(duration, 1e-3), 0, 1))
            fnt = font(int(H * 0.060))
            layer = _text_layer(str(n), fnt, (225, 173, 1, 255))
            _paste_center(overlay, layer, W * 0.82, H * 0.22)
        elif typ == "arrow":
            x0, y0 = W * 0.12, H * 0.70
            x1, y1 = W * 0.28, H * 0.66
            draw.line([(x0, y0), (x1, y1)], fill=(250, 128, 114, 255), width=6)
            draw.polygon([(x1, y1), (x1 - 18, y1 - 10), (x1 - 18, y1 + 10)],
                         fill=(250, 128, 114, 255))
        elif typ == "timeline":
            x0, x1, y = W * 0.12, W * 0.88, H * 0.90
            draw.line([(x0, y), (x1, y)], fill=(245, 240, 230, 180), width=5)
            px = x0 + (x1 - x0) * np.clip(t / max(duration, 1e-3), 0, 1)
            draw.ellipse([px - 9, y - 9, px + 9, y + 9], fill=(225, 173, 1, 255))

    im.alpha_composite(overlay)
    out = np.array(im.convert("RGB"))

    rng = np.random.default_rng(int(t * 1000) + 17)
    out = np.clip(out.astype(np.int16) + rng.normal(0, 3.2, (H, W, 1)).astype(np.int16), 0, 255).astype(np.uint8)

    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
    vig = np.clip(1.0 - 0.35 * np.clip(d - 0.35, 0, 1) ** 2, 0.55, 1.0)
    out = (out * vig[:, :, None]).astype(np.uint8)
    return out


def draw_shadow(frame, char_screens, W, H):
    im = Image.fromarray(frame).convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    for cx, cy, size in char_screens:
        if not (0 <= cx < W and 0 <= cy < H):
            continue
        rw = max(8, size)
        rh = max(4, size * 0.35)
        d.ellipse([cx - rw, cy - rh, cx + rw, cy + rh], fill=(10, 10, 10, 90))
    im.alpha_composite(overlay)
    return np.array(im.convert("RGB"))
