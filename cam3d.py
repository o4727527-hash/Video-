"""Part 2b: camera moves for the 3D engine (same vocabulary as the storyboard)."""
import bpy, math, random
from mathutils import Vector, Quaternion

SHOTS = {"wide": (11.0, 1.9, 28), "medium": (6.6, 1.5, 35), "closeup": (3.5, 1.65, 50)}
MOVES = ["push_in", "pull_out", "pan_left", "pan_right", "tilt_up", "tilt_down", "orbit", "shake", "drift"]


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def to_world(nx, ny):
    """Storyboard coordinates (0..1) -> world x,y. ny is the 2D 'ground' row: bigger = closer to the camera."""
    return (nx - 0.5) * 10.0, -(ny - 0.72) * 8.0


def make_camera():
    bpy.ops.object.camera_add()
    cam = bpy.context.object
    bpy.context.scene.camera = cam
    return cam


def place_camera(cam, shot, focus_nx, move, p, az0=18.0, roll_dir=1, t=0.0, shake_amp=0.0, seed=0):
    dist, h, lens = SHOTS.get(shot, SHOTS["medium"])
    e = ease(p)
    fx = (focus_nx - 0.5) * 10.0
    tz = 1.55 if shot == "closeup" else 1.05
    target = Vector((fx, 0.0, tz))
    az, roll = az0, 0.0
    if move == "push_in":
        dist *= 1 - 0.3 * e
    elif move == "pull_out":
        dist *= 0.72 + 0.3 * e
    elif move == "pan_left":
        target.x += 1.4 - 2.8 * e
    elif move == "pan_right":
        target.x += -1.4 + 2.8 * e
    elif move == "tilt_up":
        target.z += -0.5 + 1.1 * e
        h += -0.3 + 0.6 * e
    elif move == "tilt_down":
        target.z += 0.6 - 1.1 * e
        h += 0.6 - 1.0 * e
    elif move == "orbit":
        az += roll_dir * 32 * (e - 0.5) * 2
        dist *= 1 - 0.12 * e
        roll = 0.05 * math.sin(math.pi * e) * roll_dir
    elif move == "shake":
        shake_amp = max(shake_amp, 0.05)
    else:
        az += 4 * (e - 0.5)
    loc = target + Vector((math.sin(math.radians(az)) * dist, -math.cos(math.radians(az)) * dist, h - tz))
    if shake_amp:
        r = random.Random(int(t * 60) + seed)
        loc += Vector((r.uniform(-1, 1), r.uniform(-1, 1), r.uniform(-1, 1))) * shake_amp
    q = (target - loc).to_track_quat("-Z", "Y")
    if roll:
        q = q @ Quaternion((0, 0, 1), roll)
    cam.location = loc
    cam.rotation_euler = q.to_euler()
    cam.data.lens = lens
