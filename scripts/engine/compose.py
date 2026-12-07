import os, subprocess
import numpy as np
from .world import build_world, PALETTE
from .rig import build_pose, build_character_mesh
from .animations import sample_action, blend
from .camera import sample_camera
from .rasterizer import render_mesh
from .graphics import draw_overlays, draw_shadow
from .math3d import ease_in_out, look_at, perspective


def _hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _char_color(c):
    try:
        return _hex_rgb(c.get("color", "#FA8072"))
    except Exception:
        return (0.98, 0.50, 0.45)


_WORLD_CACHE = {}


def _world(name):
    if name not in _WORLD_CACHE:
        _WORLD_CACHE[name] = build_world(name)
    return _WORLD_CACHE[name]


def render_scene_frame(scene, t, W, H):
    duration = max(scene["end"] - scene["start"], 0.05)
    world = _world(scene["world"])

    hero_pos = np.array([0, 0, 0], np.float32)
    chars_data = []
    for ci, c in enumerate(scene["characters"]):
        start = np.asarray(c["from"], np.float32)
        end = np.asarray(c["to"], np.float32)
        p = ease_in_out(t / duration)
        pos = start * (1 - p) + end * p
        if ci == 0:
            hero_pos = pos
        delta = end - start
        if np.linalg.norm(delta) > 0.01:
            facing = np.arctan2(delta[0], delta[2])
        else:
            facing = c.get("facing", 0.0)

        action = c["action"]
        prev_action = c.get("_prev_action", "idle")
        cur = sample_action(action, t, duration)
        if t < 0.2 and prev_action != action:
            prev = sample_action(prev_action, t, duration)
            cur = blend(prev, cur, t / 0.2)

        pose = build_pose(cur, pos, facing)
        color = _char_color(c)
        chars_data.append((pose, color, c.get("prop"), c.get("hat"), pos))

    camera = sample_camera(scene["camera"].get("move", "push_in"),
                           hero_pos, t, duration)

    layers = []
    for pose, color, prop, hat, pos in chars_data:
        out_m = build_character_mesh(pose, (0.02, 0.02, 0.02), hat, prop, outline=True)
        fill_m = build_character_mesh(pose, color, hat, prop, outline=False)
        layers.append((out_m, 0.012))
        layers.append((fill_m, 0.0))
    layers.append((world, 0.0))

    is_night = scene["world"] == "harbor_night"
    sky_top = (0.02, 0.03, 0.08) if is_night else (0.36, 0.62, 0.86)
    sky_bot = (0.10, 0.15, 0.28) if is_night else (0.86, 0.91, 0.94)
    fog = (0.08, 0.11, 0.22) if is_night else (0.84, 0.88, 0.90)

    frame = render_mesh(layers, camera, W, H, sky_top, sky_bot, fog,
                        0.035 if is_night else 0.022)

    char_screens = []
    view = look_at(camera.pos, camera.target, camera.up)
    proj = perspective(camera.fov, W / float(H), 0.1, 120.0)
    MVP = proj @ view
    for pose, color, prop, hat, pos in chars_data:
        head = pose["head"]
        clip = MVP @ np.array([head[0], head[1], head[2], 1.0], np.float32)
        if clip[3] > 1e-5:
            sx = (clip[0] / clip[3] * 0.5 + 0.5) * W
            sy = (1.0 - (clip[1] / clip[3] * 0.5 + 0.5)) * H
            foot = pose["foot_l"]
            clip2 = MVP @ np.array([foot[0], 0.0, foot[2], 1.0], np.float32)
            if clip2[3] > 1e-5:
                fy = (1.0 - (clip2[1] / clip2[3] * 0.5 + 0.5)) * H
                char_screens.append((sx, fy, max(10, abs(sy - fy) * 0.18)))
    frame = draw_shadow(frame, char_screens, W, H)
    frame = draw_overlays(frame, scene, t, duration, W, H, char_screens)
    return frame


def render_scene_clip(scene, W, H, fps, out_path):
    duration = max(scene["end"] - scene["start"], 0.05)
    n = max(1, int(round(duration * fps)))
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(n):
        t = i / fps
        frame = render_scene_frame(scene, t, W, H)
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    proc.wait()
    return out_path
