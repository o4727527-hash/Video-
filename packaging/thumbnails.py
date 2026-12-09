"""High-contrast 3-word hook thumbnail generator using the 3D world & rig renderer."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Dict, Any

from engine.renderer import _FastCanvas, hex_to_rgb, shade_rgb, lerp_rgb
from engine.rig import CharacterSpec, compute_character_primitives
from engine.world import load_world


def _pick_three_word_hook(topic: str, script: Dict[str, Any]) -> str:
    hook = str(script.get("thumbnail_hook", "")).strip()
    words = [w for w in hook.split() if w]
    if len(words) == 3:
        return " ".join(words).upper()
    topic_words = [w.strip(",.?!:") for w in topic.split() if len(w.strip(",.?!:")) > 2]
    if len(topic_words) >= 2:
        return f"HOW {topic_words[0]} SURVIVED".upper()
    return "IMPOSSIBLE LAST STAND"


def generate_thumbnail(
    topic: str,
    script: Dict[str, Any],
    out_png: str | Path,
    width: int = 720,
    height: int = 1280,
    seed: int = 42,
) -> Dict[str, str]:
    """Render a high-contrast thumbnail with bold 3-word hook text and hero stickman."""
    scenes = script.get("scenes", [])
    hero_scene = scenes[0] if scenes else {}
    world_name = str(hero_scene.get("world", "battlefield"))
    world = load_world(world_name, seed=seed)

    canvas = _FastCanvas(width, height)
    sky_top = (15, 23, 42)
    sky_bot = hex_to_rgb(str(world.flat_palette[0] if world.flat_palette else "#c0392b"))
    horizon_y = int(height * 0.54)
    canvas.fill_gradient_v(sky_top, shade_rgb(sky_bot, 0.7), 0, horizon_y)
    canvas.fill_gradient_v((38, 28, 22), (18, 14, 12), horizon_y, height)

    # Bold high-contrast crimson & gold diagonal accent banner
    canvas.fill_polygon(
        [(0, int(height * 0.08)), (width, int(height * 0.04)), (width, int(height * 0.25)), (0, int(height * 0.29))],
        (185, 28, 28),
        outline=(250, 204, 21),
    )

    # Large hero stickman silhouette closeup in center-lower frame
    ch_cfg = (hero_scene.get("characters") or [{}])[0]
    hero = CharacterSpec(
        name=str(ch_cfg.get("name", "Commander")),
        height=1.18,
        build=str(ch_cfg.get("build", "broad")),
        outfit=str(ch_cfg.get("outfit", "armor")),
        hair_style=str(ch_cfg.get("hair_style", "short")),
        emotion="angry" if ch_cfg.get("emotion", "neutral") == "neutral" else str(ch_cfg.get("emotion")),
        pos=(0.0, 0.0, 3.2),
        action=str(ch_cfg.get("action", "sword_fight")),
        primary_color="#f5ecd7",
        accent_color="#facc15",
    )
    prims = compute_character_primitives(hero, t=0.4, seed=seed)
    # Project hero big and centered
    cx_base = width // 2
    cy_base = int(height * 0.88)
    scale_px = 310.0

    def map_pt(p: tuple[float, float, float]) -> tuple[int, int]:
        return (int(cx_base + p[0] * scale_px), int(cy_base - p[1] * scale_px))

    for p0, p1, rad, _ in prims.segments:
        q0 = map_pt(p0)
        q1 = map_pt(p1)
        canvas.draw_line(q0[0], q0[1], q1[0], q1[1], (250, 250, 245), width=max(12, int(rad * scale_px * 2.0)))

    hx, hy = map_pt(prims.head_center)
    hr = max(48, int(prims.head_radius * scale_px))
    canvas.fill_circle(hx, hy, hr, (254, 243, 199), outline=(15, 15, 15))
    # Expressive thumbnail eyes & mouth
    canvas.fill_circle(hx - hr // 3, hy - hr // 8, max(5, hr // 7), (20, 18, 16))
    canvas.fill_circle(hx + hr // 3, hy - hr // 8, max(5, hr // 7), (20, 18, 16))
    canvas.draw_line(hx - hr // 2, hy - hr // 3, hx - hr // 7, hy - hr // 5, (185, 28, 28), width=7)
    canvas.draw_line(hx + hr // 2, hy - hr // 3, hx + hr // 7, hy - hr // 5, (185, 28, 28), width=7)
    canvas.draw_line(hx - hr // 3, hy + hr // 3, hx + hr // 3, hy + hr // 3, (20, 18, 16), width=6)

    # 3-word high-contrast hook text
    hook_text = _pick_three_word_hook(topic, script)
    words = hook_text.split()[:3]
    for idx, w in enumerate(words):
        canvas.draw_text(w, width // 2, int(height * 0.12) + idx * 62, scale=6, fg=(254, 240, 138), outline=(12, 10, 9))

    out_path = Path(out_png)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rgb = canvas.to_rgb_bytes()

    try:
        from PIL import Image  # type: ignore
        img = Image.frombytes("RGB", (width, height), rgb)
        img.save(str(out_path), format="PNG")
    except ImportError:
        # Encode PNG via FFmpeg from raw RGB24
        cmd = [
            "ffmpeg", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-i", "-",
            "-frames:v", "1", str(out_path),
        ]
        subprocess.run(cmd, input=rgb, capture_output=True, check=True)

    _ = lerp_rgb
    return {"path": str(out_path), "hook_text": hook_text}
