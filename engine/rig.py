"""Deterministic 3D articulated stickman rig, outfits, facial expressions, and 0.2s pose blending."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"

BUILD_PROFILES: Dict[str, Dict[str, float]] = {
    "slim": {"shoulder_w": 0.22, "hip_w": 0.14, "limb_r": 0.045, "torso_w": 0.16, "head_r": 0.17},
    "average": {"shoulder_w": 0.26, "hip_w": 0.16, "limb_r": 0.055, "torso_w": 0.21, "head_r": 0.18},
    "broad": {"shoulder_w": 0.33, "hip_w": 0.19, "limb_r": 0.068, "torso_w": 0.28, "head_r": 0.19},
    "stocky": {"shoulder_w": 0.31, "hip_w": 0.21, "limb_r": 0.072, "torso_w": 0.30, "head_r": 0.195},
}

OUTFITS = ("coat", "dress", "uniform", "armor", "robe")
HAIR_STYLES = ("short", "long", "spiky", "bun", "bald", "beard")
EMOTIONS = ("neutral", "angry", "scared", "happy", "sad")

_ANIM_CACHE: Optional[dict] = None


def _load_animations_cfg() -> dict:
    global _ANIM_CACHE
    if _ANIM_CACHE is None:
        with open(CONFIG_DIR / "animations.json", "r", encoding="utf-8") as f:
            _ANIM_CACHE = json.load(f)
    return _ANIM_CACHE


def list_animations() -> List[str]:
    return sorted(_load_animations_cfg().get("animations", {}).keys())


def list_outfits() -> Tuple[str, ...]:
    return OUTFITS


def list_emotions() -> Tuple[str, ...]:
    return EMOTIONS


def list_builds() -> Tuple[str, ...]:
    return tuple(BUILD_PROFILES.keys())


def list_hair_styles() -> Tuple[str, ...]:
    return HAIR_STYLES


def get_blend_duration() -> float:
    return float(_load_animations_cfg().get("blend_duration_sec", 0.2))


@dataclass
class CharacterSpec:
    name: str
    height: float = 1.0
    build: str = "average"
    outfit: str = "coat"
    hair_style: str = "short"
    emotion: str = "neutral"
    pos: Tuple[float, float, float] = (0.0, 0.0, 5.5)
    yaw_deg: float = 0.0
    action: str = "idle"
    prev_action: Optional[str] = None
    blend_elapsed: Optional[float] = None
    primary_color: str = "#c0392b"
    accent_color: str = "#1f4e5a"
    skin_color: str = "#f5ecd7"
    hair_color: str = "#2b2118"
    prop_in_hand: Optional[str] = None


@dataclass
class Pose:
    root_offset: Tuple[float, float, float]
    joints: Dict[str, Tuple[float, float, float]]


@dataclass
class RenderPrimitives:
    """3D primitives emitted by solving a CharacterSpec at time t."""
    segments: List[Tuple[Tuple[float, float, float], Tuple[float, float, float], float, str]]
    boxes: List[Tuple[Tuple[float, float, float], Tuple[float, float, float], float, str]]
    head_center: Tuple[float, float, float]
    head_radius: float
    head_color: str
    hair_style: str
    hair_color: str
    emotion: str
    yaw_deg: float
    facing_sign: float


def _lerp(a: float, b: float, alpha: float) -> float:
    return a + (b - a) * alpha


def _lerp3(v0: Tuple[float, float, float], v1: Tuple[float, float, float], alpha: float) -> Tuple[float, float, float]:
    return (
        _lerp(v0[0], v1[0], alpha),
        _lerp(v0[1], v1[1], alpha),
        _lerp(v0[2], v1[2], alpha),
    )


def _sample_single_action(action: str, t: float) -> Pose:
    cfg = _load_animations_cfg()
    anims = cfg["animations"]
    if action not in anims:
        raise ValueError(f"Unknown animation '{action}'. Available: {sorted(anims.keys())}")
    anim = anims[action]
    dur = max(0.001, float(anim["duration"]))
    kfs = anim["keyframes"]
    local_t = (t % dur) if anim.get("loop", True) else min(t, dur)

    kf0 = kfs[0]
    kf1 = kfs[-1]
    for i in range(len(kfs) - 1):
        if kfs[i]["t"] <= local_t <= kfs[i + 1]["t"]:
            kf0 = kfs[i]
            kf1 = kfs[i + 1]
            break

    span = max(1e-6, float(kf1["t"]) - float(kf0["t"]))
    alpha = max(0.0, min(1.0, (local_t - float(kf0["t"])) / span))
    # Smoothstep for organic motion
    alpha = alpha * alpha * (3.0 - 2.0 * alpha)

    ro0 = tuple(float(x) for x in kf0["root_offset"])
    ro1 = tuple(float(x) for x in kf1["root_offset"])
    root_offset = _lerp3(ro0, ro1, alpha)  # type: ignore[arg-type]

    joint_names = cfg["joints"]
    joints: Dict[str, Tuple[float, float, float]] = {}
    for j in joint_names:
        j0 = tuple(float(x) for x in kf0[j])
        j1 = tuple(float(x) for x in kf1[j])
        joints[j] = _lerp3(j0, j1, alpha)  # type: ignore[arg-type]
    return Pose(root_offset=root_offset, joints=joints)


def blend_poses(pose_a: Pose, pose_b: Pose, alpha: float) -> Pose:
    """Blend two poses smoothly using clamped smoothstep alpha in [0, 1]."""
    a = max(0.0, min(1.0, alpha))
    a = a * a * (3.0 - 2.0 * a)
    root_offset = _lerp3(pose_a.root_offset, pose_b.root_offset, a)
    joints: Dict[str, Tuple[float, float, float]] = {}
    for j in pose_b.joints:
        va = pose_a.joints.get(j, (0.0, 0.0, 0.0))
        vb = pose_b.joints[j]
        joints[j] = _lerp3(va, vb, a)
    return Pose(root_offset=root_offset, joints=joints)


def sample_pose(
    action: str,
    t: float,
    prev_action: Optional[str] = None,
    blend_elapsed: Optional[float] = None,
    seed: int = 0,
) -> Pose:
    """Deterministically sample a pose, blending over 0.2s if transitioning from prev_action."""
    phase = ((seed % 97) / 97.0) * 0.25
    target = _sample_single_action(action, t + phase)
    blend_dur = get_blend_duration()
    if prev_action and prev_action != action and blend_elapsed is not None and 0.0 <= blend_elapsed < blend_dur:
        prev = _sample_single_action(prev_action, t + phase)
        return blend_poses(prev, target, blend_elapsed / blend_dur)
    return target


def _rot_vec(v: Tuple[float, float, float], rx_deg: float, ry_deg: float, rz_deg: float) -> Tuple[float, float, float]:
    x, y, z = v
    rx = math.radians(rx_deg)
    ry = math.radians(ry_deg)
    rz = math.radians(rz_deg)

    # Rotate around X
    cx, sx = math.cos(rx), math.sin(rx)
    y, z = y * cx - z * sx, y * sx + z * cx
    # Rotate around Y
    cy, sy = math.cos(ry), math.sin(ry)
    x, z = x * cy + z * sy, -x * sy + z * cy
    # Rotate around Z
    cz, sz = math.cos(rz), math.sin(rz)
    x, y = x * cz - y * sz, x * sz + y * cz
    return (x, y, z)


def _add(a: Tuple[float, float, float], b: Tuple[float, float, float]) -> Tuple[float, float, float]:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def compute_character_primitives(spec: CharacterSpec, t: float, seed: int = 42) -> RenderPrimitives:
    """Solve 3D skeleton, outfit meshes, hair, and emotion state for rendering."""
    profile = BUILD_PROFILES.get(spec.build, BUILD_PROFILES["average"])
    h = float(spec.height)
    pose = sample_pose(
        action=spec.action,
        t=t,
        prev_action=spec.prev_action,
        blend_elapsed=spec.blend_elapsed,
        seed=seed,
    )

    yaw = spec.yaw_deg
    facing_sign = 1.0 if math.cos(math.radians(yaw)) >= 0 else -1.0

    def to_world(local_p: Tuple[float, float, float]) -> Tuple[float, float, float]:
        rx, ry, rz = _rot_vec(local_p, 0.0, yaw, 0.0)
        return (
            spec.pos[0] + rx + pose.root_offset[0] * h,
            spec.pos[1] + ry + pose.root_offset[1] * h,
            spec.pos[2] + rz + pose.root_offset[2] * h,
        )

    pelvis = (0.0, 0.92 * h, 0.0)
    t_rot = pose.joints["torso"]
    torso_vec = _rot_vec((0.0, 0.56 * h, 0.0), t_rot[0], t_rot[1], t_rot[2])
    chest = _add(pelvis, torso_vec)
    neck = _add(chest, _rot_vec((0.0, 0.10 * h, 0.0), t_rot[0], t_rot[1], t_rot[2]))

    h_rot = pose.joints["head"]
    head_offset = _rot_vec((0.0, profile["head_r"] * 1.15 * h, 0.0), t_rot[0] + h_rot[0], t_rot[1] + h_rot[1], t_rot[2] + h_rot[2])
    head_center = _add(neck, head_offset)

    sw = profile["shoulder_w"] * h
    hw = profile["hip_w"] * h
    lr = profile["limb_r"] * h

    l_sh = _add(chest, _rot_vec((-sw, -0.02 * h, 0.0), t_rot[0], t_rot[1], t_rot[2]))
    r_sh = _add(chest, _rot_vec((sw, -0.02 * h, 0.0), t_rot[0], t_rot[1], t_rot[2]))
    l_hip = _add(pelvis, _rot_vec((-hw, 0.0, 0.0), 0.0, t_rot[1] * 0.4, 0.0))
    r_hip = _add(pelvis, _rot_vec((hw, 0.0, 0.0), 0.0, t_rot[1] * 0.4, 0.0))

    # Arms FK
    ls_rot = pose.joints["l_shoulder"]
    le_rot = pose.joints["l_elbow"]
    l_elb = _add(l_sh, _rot_vec((0.0, -0.32 * h, 0.0), ls_rot[0] + t_rot[0], ls_rot[1] + t_rot[1], ls_rot[2]))
    l_hand = _add(l_elb, _rot_vec((0.0, -0.30 * h, 0.0), ls_rot[0] + le_rot[0] + t_rot[0], ls_rot[1] + le_rot[1] + t_rot[1], ls_rot[2]))

    rs_rot = pose.joints["r_shoulder"]
    re_rot = pose.joints["r_elbow"]
    r_elb = _add(r_sh, _rot_vec((0.0, -0.32 * h, 0.0), rs_rot[0] + t_rot[0], rs_rot[1] + t_rot[1], rs_rot[2]))
    r_hand = _add(r_elb, _rot_vec((0.0, -0.30 * h, 0.0), rs_rot[0] + re_rot[0] + t_rot[0], rs_rot[1] + re_rot[1] + t_rot[1], rs_rot[2]))

    # Legs FK
    lh_rot = pose.joints["l_hip"]
    lk_rot = pose.joints["l_knee"]
    l_knee = _add(l_hip, _rot_vec((0.0, -0.44 * h, 0.0), lh_rot[0], lh_rot[1], lh_rot[2]))
    l_foot = _add(l_knee, _rot_vec((0.0, -0.44 * h, 0.0), lh_rot[0] + lk_rot[0], lh_rot[1], lh_rot[2]))

    rh_rot = pose.joints["r_hip"]
    rk_rot = pose.joints["r_knee"]
    r_knee = _add(r_hip, _rot_vec((0.0, -0.44 * h, 0.0), rh_rot[0], rh_rot[1], rh_rot[2]))
    r_foot = _add(r_knee, _rot_vec((0.0, -0.44 * h, 0.0), rh_rot[0] + rk_rot[0], rh_rot[1], rh_rot[2]))

    ink = "#2b2118"
    segments: List[Tuple[Tuple[float, float, float], Tuple[float, float, float], float, str]] = [
        (to_world(pelvis), to_world(chest), lr * 1.35, spec.primary_color),
        (to_world(chest), to_world(neck), lr * 0.9, ink),
        (to_world(l_sh), to_world(r_sh), lr * 1.1, spec.primary_color),
        (to_world(l_sh), to_world(l_elb), lr, spec.primary_color),
        (to_world(l_elb), to_world(l_hand), lr * 0.88, ink),
        (to_world(r_sh), to_world(r_elb), lr, spec.primary_color),
        (to_world(r_elb), to_world(r_hand), lr * 0.88, ink),
        (to_world(l_hip), to_world(l_knee), lr * 1.05, ink),
        (to_world(l_knee), to_world(l_foot), lr * 0.95, ink),
        (to_world(r_hip), to_world(r_knee), lr * 1.05, ink),
        (to_world(r_knee), to_world(r_foot), lr * 0.95, ink),
    ]

    # Simple low-poly outfit meshes
    boxes: List[Tuple[Tuple[float, float, float], Tuple[float, float, float], float, str]] = []
    tw = profile["torso_w"] * h
    mid_torso = _lerp3(pelvis, chest, 0.55)
    lower_torso = _lerp3(pelvis, chest, 0.15)

    if spec.outfit == "coat":
        boxes.append((to_world(mid_torso), (tw * 1.55, 0.52 * h, 0.22 * h), yaw, spec.primary_color))
        boxes.append((to_world(_add(pelvis, (0.0, -0.14 * h, 0.0))), (tw * 1.75, 0.34 * h, 0.24 * h), yaw, spec.accent_color))
    elif spec.outfit == "dress":
        boxes.append((to_world(mid_torso), (tw * 1.3, 0.44 * h, 0.2 * h), yaw, spec.primary_color))
        boxes.append((to_world(_add(pelvis, (0.0, -0.22 * h, 0.0))), (tw * 2.25, 0.52 * h, 0.34 * h), yaw, spec.accent_color))
    elif spec.outfit == "uniform":
        boxes.append((to_world(mid_torso), (tw * 1.5, 0.50 * h, 0.22 * h), yaw, spec.primary_color))
        boxes.append((to_world(_add(chest, (0.0, -0.05 * h, 0.02 * h))), (tw * 1.7, 0.12 * h, 0.24 * h), yaw, spec.accent_color))
    elif spec.outfit == "armor":
        boxes.append((to_world(mid_torso), (tw * 1.75, 0.50 * h, 0.28 * h), yaw, "#94a3b8"))
        boxes.append((to_world(l_sh), (0.16 * h, 0.14 * h, 0.18 * h), yaw, "#cbd5e1"))
        boxes.append((to_world(r_sh), (0.16 * h, 0.14 * h, 0.18 * h), yaw, "#cbd5e1"))
        boxes.append((to_world(lower_torso), (tw * 1.65, 0.16 * h, 0.26 * h), yaw, "#64748b"))
    elif spec.outfit == "robe":
        boxes.append((to_world(mid_torso), (tw * 1.65, 0.54 * h, 0.24 * h), yaw, spec.primary_color))
        boxes.append((to_world(_add(pelvis, (0.0, -0.28 * h, 0.0))), (tw * 1.95, 0.62 * h, 0.30 * h), yaw, spec.accent_color))

    # Action prop in hand (e.g. sword during sword_fight, book during read)
    if spec.action == "sword_fight" or spec.prop_in_hand == "sword":
        sword_tip = _add(r_hand, _rot_vec((0.0, 0.62 * h, 0.22 * h), rs_rot[0] + re_rot[0], rs_rot[1], rs_rot[2]))
        segments.append((to_world(r_hand), to_world(sword_tip), 0.028 * h, "#cbd5e1"))
    elif spec.action in ("read", "write"):
        boxes.append((to_world(r_hand), (0.24 * h, 0.06 * h, 0.18 * h), yaw, "#f5ecd7"))

    return RenderPrimitives(
        segments=segments,
        boxes=boxes,
        head_center=to_world(head_center),
        head_radius=profile["head_r"] * h,
        head_color=spec.skin_color,
        hair_style=spec.hair_style,
        hair_color=spec.hair_color,
        emotion=spec.emotion,
        yaw_deg=yaw,
        facing_sign=facing_sign,
    )
