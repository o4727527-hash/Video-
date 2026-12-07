import numpy as np
from .math3d import rotate_y
from .mesh import Mesh, add_sphere, add_capsule, add_box


JOINTS = [
    "pelvis", "spine", "chest", "neck", "head",
    "shoulder_l", "elbow_l", "hand_l",
    "shoulder_r", "elbow_r", "hand_r",
    "hip_l", "knee_l", "foot_l",
    "hip_r", "knee_r", "foot_r",
]


def two_bone_ik(root, target, l1, l2, bend_dir):
    root = np.asarray(root, np.float32)
    target = np.asarray(target, np.float32)
    d = target - root
    dist = np.linalg.norm(d)
    if dist < 1e-5:
        return root + np.array([0, -l1, 0], np.float32)
    dist = np.clip(dist, 1e-4, l1 + l2 - 1e-3)
    d_unit = d / np.linalg.norm(d)
    a = (l1 * l1 - l2 * l2 + dist * dist) / (2.0 * dist)
    h = np.sqrt(max(0.0, l1 * l1 - a * a))
    base = root + d_unit * a
    perp = np.cross(d_unit, np.asarray(bend_dir, np.float32))
    if np.linalg.norm(perp) < 1e-5:
        perp = np.array([0, 0, 1], np.float32)
    perp /= np.linalg.norm(perp)
    return base + perp * h


def build_pose(state, base, facing):
    lean = float(state.torso_lean)
    twist = float(state.torso_twist)
    local = {}
    local["pelvis"] = np.array([0, state.pelvis_height, 0], np.float32) + np.asarray(state.root_offset, np.float32)
    local["spine"] = local["pelvis"] + np.array([0, 0.42 * np.cos(lean), 0.42 * np.sin(lean)], np.float32)
    local["chest"] = local["spine"] + np.array([0, 0.32 * np.cos(lean), 0.32 * np.sin(lean)], np.float32)
    local["neck"] = local["chest"] + np.array([0, 0.12, 0], np.float32)
    head_off = np.array([0.05 * np.sin(state.head_yaw), 0.18, 0.05 * np.sin(state.head_pitch)], np.float32)
    local["head"] = local["neck"] + head_off

    sl = local["chest"] + rotate_y(np.array([-state.shoulder_width * 0.5, 0, 0], np.float32), twist)
    sr = local["chest"] + rotate_y(np.array([ state.shoulder_width * 0.5, 0, 0], np.float32), twist)
    local["shoulder_l"], local["shoulder_r"] = sl, sr

    hl = local["pelvis"] + np.array([-state.hip_width * 0.5, 0, 0], np.float32)
    hr = local["pelvis"] + np.array([ state.hip_width * 0.5, 0, 0], np.float32)
    local["hip_l"], local["hip_r"] = hl, hr

    local["elbow_l"] = two_bone_ik(sl, state.hand_l, 0.32, 0.32, np.array([0, 0, -1], np.float32))
    local["elbow_r"] = two_bone_ik(sr, state.hand_r, 0.32, 0.32, np.array([0, 0, -1], np.float32))
    local["hand_l"], local["hand_r"] = np.asarray(state.hand_l, np.float32), np.asarray(state.hand_r, np.float32)

    local["knee_l"] = two_bone_ik(hl, state.foot_l, 0.50, 0.50, np.array([0, 0, 1], np.float32))
    local["knee_r"] = two_bone_ik(hr, state.foot_r, 0.50, 0.50, np.array([0, 0, 1], np.float32))
    local["foot_l"], local["foot_r"] = np.asarray(state.foot_l, np.float32), np.asarray(state.foot_r, np.float32)

    out = {}
    base = np.asarray(base, np.float32)
    for k, p in local.items():
        out[k] = base + rotate_y(p, facing)
    return out


def _hat(mesh, head, hat, outline, color_black):
    if not hat:
        return
    c = color_black if outline else (0.12, 0.12, 0.12)
    r = 1.06 if outline else 1.0
    if hat == "cap":
        add_capsule(mesh, head + np.array([0, 0.14, 0], np.float32),
                    head + np.array([0, 0.22, 0], np.float32), 0.12 * r, c, 8)
        add_box(mesh, head + np.array([0, 0.16, 0.12], np.float32),
                (0.30 * r, 0.04, 0.16), c)
    elif hat == "beanie":
        add_sphere(mesh, head + np.array([0, 0.12, 0], np.float32), 0.19 * r, c, 8, 6)
    elif hat == "helmet":
        add_sphere(mesh, head + np.array([0, 0.08, 0], np.float32), 0.22 * r, c, 8, 6)
    elif hat == "tophat":
        add_capsule(mesh, head + np.array([0, 0.16, 0], np.float32),
                    head + np.array([0, 0.38, 0], np.float32), 0.12 * r, c, 8)
        add_box(mesh, head + np.array([0, 0.18, 0], np.float32), (0.34 * r, 0.03, 0.30), c)


def _prop(mesh, hand_r, prop, outline, color_black):
    if not prop:
        return
    c = color_black if outline else (0.80, 0.33, 0.00)
    r = 1.06 if outline else 1.0
    if prop == "box":
        add_box(mesh, hand_r + np.array([0, 0.10, 0.10], np.float32), (0.28 * r, 0.28 * r, 0.28 * r), c)
    elif prop == "wheel":
        add_capsule(mesh, hand_r + np.array([-0.18, 0, 0], np.float32),
                    hand_r + np.array([0.18, 0, 0], np.float32), 0.06 * r, c, 8)
    elif prop == "flag":
        add_capsule(mesh, hand_r, hand_r + np.array([0, 0.6, 0], np.float32), 0.025 * r, c, 6)
        add_box(mesh, hand_r + np.array([0.12, 0.55, 0], np.float32), (0.24, 0.16, 0.02), c)
    elif prop == "baton":
        add_capsule(mesh, hand_r, hand_r + np.array([0, 0.45, 0], np.float32), 0.03 * r, c, 6)


def build_character_mesh(pose, color, hat=None, prop=None, outline=False):
    m = Mesh()
    r = 1.055 if outline else 1.0
    c = (0.02, 0.02, 0.02) if outline else color
    add_sphere(m, pose["head"], 0.19 * r, c, 10, 8)
    add_capsule(m, pose["pelvis"], pose["chest"], 0.14 * r, c, 8)
    add_capsule(m, pose["chest"], pose["neck"], 0.08 * r, c, 6)
    add_sphere(m, pose["pelvis"], 0.15 * r, c, 8, 6)
    for side in ("l", "r"):
        sh, el, ha = pose[f"shoulder_{side}"], pose[f"elbow_{side}"], pose[f"hand_{side}"]
        add_capsule(m, sh, el, 0.07 * r, c, 6)
        add_capsule(m, el, ha, 0.065 * r, c, 6)
        add_sphere(m, el, 0.075 * r, c, 8, 6)
        add_sphere(m, ha, 0.08 * r, c, 8, 6)
        hp, kn, ft = pose[f"hip_{side}"], pose[f"knee_{side}"], pose[f"foot_{side}"]
        add_capsule(m, hp, kn, 0.09 * r, c, 6)
        add_capsule(m, kn, ft, 0.08 * r, c, 6)
        add_sphere(m, kn, 0.09 * r, c, 8, 6)
        toe = ft + np.array([0, 0, 0.18], np.float32)
        add_capsule(m, ft, toe, 0.075 * r, c, 6)

    _hat(m, pose["head"], hat, outline, c)
    _prop(m, pose["hand_r"], prop, outline, c)
    return m
