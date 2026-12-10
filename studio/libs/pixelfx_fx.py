"""PixelFX (https://github.com/patch-gg/pixelfx): pixel-art effects for crime scenes and battles.
Effects are rendered by its own tool (node tools/render.mjs --sheet) to a sprite sheet, then composited, pixel-perfect, over the scene."""
import json
import subprocess
from pathlib import Path
import numpy as np
from PIL import Image

FX = {
    "explosion": "explosions/big-explosion", "grenade": "explosions/grenade", "smoke": "explosions/smoke-bomb",
    "impact": "impacts/crit-hit", "slam": "impacts/ground-slam", "fire": "fire/campfire",
    "lightning": "lightning/lightning-strike", "cannon": "explosions/barrel-explosion",
}


def load(root, kind, cache_dir):
    """Returns (frames[list of RGBA arrays], fps) or None if node/pixelfx is not available."""
    fid = FX.get(kind)
    if not fid:
        return None
    name = fid.split("/")[1]
    out = Path(cache_dir)
    sheet = out / fid / f"{name}.png"
    meta = out / fid / f"{name}.json"
    if not sheet.exists():
        try:
            subprocess.run(["node", "tools/render.mjs", fid, "--sheet", "--no-actor", "--out", str(out.resolve())],
                           cwd=str(root), check=True, capture_output=True, timeout=120)
        except Exception as e:
            print(f"[pixelfx] unavailable ({e.__class__.__name__}): {str(e)[:120]}")
            return None
    j = json.loads(meta.read_text())
    img = Image.open(sheet).convert("RGBA")
    frames = []
    for fr in j["frames"]:
        r = fr["frame"]
        frames.append(np.asarray(img.crop((r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"]))))
    fps = j.get("meta", {}).get("pixelfx", {}).get("fps") or (1000.0 / max(1, j["frames"][0].get("duration", 33)))
    return frames, float(fps)


def overlay(frame, fx, t, cx, cy, scale=3, loop=False):
    """Alpha-composite effect frame at time t (seconds since trigger), centred on (cx,cy) in output px, nearest-neighbour scaled."""
    frames, fps = fx
    i = int(t * fps)
    if i >= len(frames):
        if not loop:
            return frame
        i %= len(frames)
    sp = frames[i]
    h, w = sp.shape[:2]
    big = np.repeat(np.repeat(sp, scale, axis=0), scale, axis=1)
    H, W = frame.shape[:2]
    x0, y0 = int(cx - big.shape[1] / 2), int(cy - big.shape[0] / 2)
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(W, x0 + big.shape[1]), min(H, y0 + big.shape[0])
    if xb <= xa or yb <= ya:
        return frame
    part = big[ya - y0:yb - y0, xa - x0:xb - x0]
    a = part[..., 3:4].astype(np.uint16)
    frame[ya:yb, xa:xb] = ((frame[ya:yb, xa:xb].astype(np.uint16) * (255 - a) + part[..., :3].astype(np.uint16) * a) // 255).astype(np.uint8)
    return frame
