import cairosvg
import random

W, H = 1080, 1920

PALETTE = {
    "cobalt": "#0047AB",
    "salmon": "#FA8072",
    "mustard": "#FFDB58",
    "teal": "#008080",
    "burnt": "#CC5500",
    "ink": "#111111",
    "paper": "#F5F0E6",
    "skin1": "#E8B48C",
    "skin2": "#C68642",
    "skin3": "#8D5524",
}


def _person(cx, cy, scale, rng, skin):
    s = scale
    parts = []
    parts.append(
        f'<rect x="{cx-30*s}" y="{cy+90*s}" width="{60*s}" height="{80*s}" '
        f'fill="{skin}" stroke="{PALETTE["ink"]}" stroke-width="4"/>'
    )
    parts.append(
        f'<ellipse cx="{cx}" cy="{cy}" rx="{80*s}" ry="{120*s}" '
        f'fill="{skin}" stroke="{PALETTE["ink"]}" stroke-width="5"/>'
    )
    parts.append(
        f'<rect x="{cx-60*s}" y="{cy-50*s}" width="{45*s}" height="{10*s}" '
        f'fill="{PALETTE["ink"]}"/>'
    )
    parts.append(
        f'<rect x="{cx+15*s}" y="{cy-50*s}" width="{45*s}" height="{10*s}" '
        f'fill="{PALETTE["ink"]}"/>'
    )
    parts.append(f'<circle cx="{cx-35*s}" cy="{cy-20*s}" r="{9*s}" fill="{PALETTE["ink"]}"/>')
    parts.append(f'<circle cx="{cx+35*s}" cy="{cy-20*s}" r="{9*s}" fill="{PALETTE["ink"]}"/>')
    parts.append(
        f'<path d="M {cx} {cy-5*s} L {cx-8*s} {cy+50*s} L {cx+12*s} {cy+52*s} Z" '
        f'fill="{skin}" stroke="{PALETTE["ink"]}" stroke-width="4"/>'
    )
    parts.append(
        f'<path d="M {cx-30*s} {cy+80*s} Q {cx} {cy+95*s} {cx+30*s} {cy+80*s}" '
        f'stroke="{PALETTE["ink"]}" stroke-width="4" fill="none"/>'
    )
    parts.append(
        f'<circle cx="{cx-55*s}" cy="{cy+15*s}" r="{18*s}" fill="{PALETTE["salmon"]}" opacity="0.45"/>'
    )
    parts.append(
        f'<circle cx="{cx+55*s}" cy="{cy+15*s}" r="{18*s}" fill="{PALETTE["salmon"]}" opacity="0.45"/>'
    )
    parts.append(
        f'<circle cx="{cx-140*s}" cy="{cy+260*s}" r="{45*s}" '
        f'fill="{skin}" stroke="{PALETTE["ink"]}" stroke-width="4"/>'
    )
    parts.append(
        f'<circle cx="{cx+140*s}" cy="{cy+260*s}" r="{45*s}" '
        f'fill="{skin}" stroke="{PALETTE["ink"]}" stroke-width="4"/>'
    )
    return "".join(parts)


def _hatching(rng, n=120):
    lines = []
    for _ in range(n):
        x1 = rng.randint(0, W)
        y1 = rng.randint(0, H)
        length = rng.randint(15, 40)
        angle = rng.choice([-1, 1])
        x2 = x1 + length * angle
        y2 = y1 + rng.randint(-5, 5)
        opacity = rng.uniform(0.05, 0.22)
        lines.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
            f'stroke="{PALETTE["ink"]}" stroke-width="1" opacity="{opacity:.2f}"/>'
        )
    return "".join(lines)


def _background(rng, scene_index):
    c1, c2, c3, c4 = rng.sample(
        [PALETTE["cobalt"], PALETTE["salmon"], PALETTE["mustard"],
         PALETTE["teal"], PALETTE["burnt"]], 4
    )
    horizon = rng.randint(int(H * 0.55), int(H * 0.72))

    parts = []
    parts.append(f"""
    <defs>
      <linearGradient id="bg{scene_index}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="{c1}"/>
        <stop offset="100%" stop-color="{c2}"/>
      </linearGradient>
    </defs>
    <rect width="{W}" height="{H}" fill="url(#bg{scene_index})"/>
    """)

    parts.append(
        f'<rect x="0" y="{horizon}" width="{W}" height="{H-horizon}" '
        f'fill="{c3}" stroke="{PALETTE["ink"]}" stroke-width="3"/>'
    )

    for _ in range(rng.randint(3, 6)):
        bw = rng.randint(120, 320)
        bh = rng.randint(200, 620)
        bx = rng.randint(-50, W - bw + 50)
        by = horizon - bh
        parts.append(
            f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" '
            f'fill="{c4}" stroke="{PALETTE["ink"]}" stroke-width="4" opacity="0.92"/>'
        )
        for row in range(rng.randint(2, 5)):
            for col in range(rng.randint(1, 3)):
                wx = bx + 20 + col * (bw // 3)
                wy = by + 20 + row * 60
                opacity = rng.uniform(0.4, 0.95)
                parts.append(
                    f'<rect x="{wx}" y="{wy}" width="22" height="32" '
                    f'fill="{PALETTE["mustard"]}" opacity="{opacity:.2f}"/>'
                )

    if rng.random() > 0.5:
        mx = rng.randint(100, W - 100)
        my = rng.randint(150, 500)
        parts.append(f'<circle cx="{mx}" cy="{my}" r="90" fill="#FFF8DC" opacity="0.85"/>')
        parts.append(f'<circle cx="{mx}" cy="{my}" r="90" fill="none" stroke="{PALETTE["ink"]}" stroke-width="3"/>')

    return "".join(parts)


def build_svg_scene(visual_text: str, scene_index: int, character_refs: dict) -> str:
    rng = random.Random(scene_index * 7919 + len(visual_text))
    bg = _background(rng, scene_index)

    cx = rng.randint(int(W * 0.3), int(W * 0.7))
    cy = rng.randint(int(H * 0.35), int(H * 0.55))
    skin = rng.choice([PALETTE["skin1"], PALETTE["skin2"], PALETTE["skin3"]])
    scale = rng.uniform(0.9, 1.4)

    if "main" not in character_refs:
        character_refs["main"] = {"skin": skin, "scale": scale}
    else:
        skin = character_refs["main"]["skin"]
        scale = character_refs["main"]["scale"]

    person = _person(cx, cy, scale, rng, skin)
    hatch = _hatching(rng, 150)

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
{bg}
{person}
{hatch}
</svg>"""
    return svg


def render_svg_to_png(svg: str, path: str):
    cairosvg.svg2png(
        bytestring=svg.encode("utf-8"),
        write_to=path,
        output_width=W,
        output_height=H,
    )
