import numpy as np
from dataclasses import dataclass, field
from .math3d import ease_in_out


@dataclass
class AnimState:
    root_offset: np.ndarray = field(default_factory=lambda: np.zeros(3, np.float32))
    pelvis_height: float = 1.0
    torso_lean: float = 0.0
    torso_twist: float = 0.0
    head_pitch: float = 0.0
    head_yaw: float = 0.0
    hip_width: float = 0.17
    shoulder_width: float = 0.30
    hand_l: np.ndarray = field(default_factory=lambda: np.array([-0.35, 1.18, 0.05], np.float32))
    hand_r: np.ndarray = field(default_factory=lambda: np.array([ 0.35, 1.18, 0.05], np.float32))
    foot_l: np.ndarray = field(default_factory=lambda: np.array([-0.17, 0.05, 0.05], np.float32))
    foot_r: np.ndarray = field(default_factory=lambda: np.array([ 0.17, 0.05, 0.05], np.float32))


def blend(a, b, alpha):
    alpha = float(np.clip(alpha, 0.0, 1.0))
    out = AnimState()
    for name in a.__dataclass_fields__:
        va, vb = getattr(a, name), getattr(b, name)
        if isinstance(va, np.ndarray):
            setattr(out, name, va * (1 - alpha) + vb * alpha)
        else:
            setattr(out, name, va * (1 - alpha) + vb * alpha)
    return out


def _idle(t, d):
    s = AnimState()
    s.pelvis_height = 1.0 + 0.012 * np.sin(2 * np.pi * t / 2.2)
    s.torso_lean = 0.03
    s.head_yaw = 0.05 * np.sin(2 * np.pi * t / 3.1)
    s.hand_l[1] += 0.03 * np.sin(2 * np.pi * t / 1.8)
    s.hand_r[1] += 0.03 * np.sin(2 * np.pi * t / 1.8 + 0.6)
    return s


def _walk(t, d):
    s = AnimState()
    ph = 2 * np.pi * t / 0.80
    s.pelvis_height = 0.94 + 0.025 * np.sin(2 * ph)
    s.torso_lean = 0.06
    s.foot_l = np.array([-0.17, 0.05 + max(0, 0.10 * np.sin(ph)), 0.32 * np.sin(ph)], np.float32)
    s.foot_r = np.array([ 0.17, 0.05 + max(0, 0.10 * np.sin(ph + np.pi)), 0.32 * np.sin(ph + np.pi)], np.float32)
    s.hand_l = np.array([-0.34, 1.15, -0.20 * np.sin(ph)], np.float32)
    s.hand_r = np.array([ 0.34, 1.15,  0.20 * np.sin(ph)], np.float32)
    return s


def _run(t, d):
    s = AnimState()
    ph = 2 * np.pi * t / 0.55
    s.pelvis_height = 0.90 + 0.04 * np.sin(2 * ph)
    s.torso_lean = 0.22
    s.foot_l = np.array([-0.17, 0.05 + max(0, 0.16 * np.sin(ph)), 0.50 * np.sin(ph)], np.float32)
    s.foot_r = np.array([ 0.17, 0.05 + max(0, 0.16 * np.sin(ph + np.pi)), 0.50 * np.sin(ph + np.pi)], np.float32)
    s.hand_l = np.array([-0.38, 1.30, -0.35 * np.sin(ph)], np.float32)
    s.hand_r = np.array([ 0.38, 1.30,  0.35 * np.sin(ph)], np.float32)
    return s


def _sneak(t, d):
    s = AnimState()
    ph = 2 * np.pi * t / 1.1
    s.pelvis_height = 0.72
    s.torso_lean = 0.55
    s.head_pitch = -0.15
    s.foot_l = np.array([-0.17, 0.05, 0.10 + 0.18 * np.sin(ph)], np.float32)
    s.foot_r = np.array([ 0.17, 0.05, 0.10 + 0.18 * np.sin(ph + np.pi)], np.float32)
    s.hand_l = np.array([-0.40, 1.02, 0.30], np.float32)
    s.hand_r = np.array([ 0.40, 1.02, 0.30], np.float32)
    return s


def _wave(t, d):
    s = _idle(t, d)
    s.hand_r = np.array([0.45 + 0.08 * np.sin(2 * np.pi * t / 0.45), 1.80, 0.10], np.float32)
    s.head_yaw = 0.1
    return s


def _point(t, d):
    s = _idle(t, d)
    s.hand_r = np.array([0.15, 1.55, 0.85], np.float32)
    s.torso_twist = -0.15
    return s


def _talk(t, d):
    s = _idle(t, d)
    s.hand_l = np.array([-0.28 + 0.05 * np.sin(2 * np.pi * t / 1.1), 1.35, 0.25], np.float32)
    s.hand_r = np.array([ 0.28 + 0.05 * np.sin(2 * np.pi * t / 1.1 + 1.0), 1.40, 0.25], np.float32)
    s.head_pitch = 0.05 * np.sin(2 * np.pi * t / 0.7)
    return s


def _look_around(t, d):
    s = _idle(t, d)
    s.head_yaw = 0.55 * np.sin(2 * np.pi * t / 2.4)
    return s


def _sit(t, d):
    s = AnimState()
    s.pelvis_height = 0.55
    s.torso_lean = 0.15
    s.foot_l = np.array([-0.17, 0.05, 0.55], np.float32)
    s.foot_r = np.array([ 0.17, 0.05, 0.55], np.float32)
    s.hand_l = np.array([-0.30, 0.75, 0.30], np.float32)
    s.hand_r = np.array([ 0.30, 0.75, 0.30], np.float32)
    return s


def _kneel(t, d):
    s = AnimState()
    s.pelvis_height = 0.62
    s.torso_lean = 0.30
    s.foot_l = np.array([-0.17, 0.05, 0.45], np.float32)
    s.foot_r = np.array([ 0.17, 0.05, -0.45], np.float32)
    s.hand_l = np.array([-0.30, 0.90, 0.20], np.float32)
    s.hand_r = np.array([ 0.30, 0.90, 0.20], np.float32)
    return s


def _fall(t, d):
    s = AnimState()
    p = np.clip(t / max(d, 0.01), 0, 1)
    s.pelvis_height = 1.0 - 0.62 * ease_in_out(p)
    s.torso_lean = 0.15 + 1.1 * ease_in_out(p)
    s.hand_l = np.array([-0.45, 0.9, 0.2], np.float32)
    s.hand_r = np.array([ 0.45, 0.9, 0.2], np.float32)
    return s


def _jump(t, d):
    s = AnimState()
    p = np.clip(t / max(d, 0.01), 0, 1)
    s.root_offset = np.array([0, 0.55 * np.sin(np.pi * p), 0], np.float32)
    s.pelvis_height = 0.98
    s.foot_l = np.array([-0.17, 0.15 + 0.25 * np.sin(np.pi * p), 0.10], np.float32)
    s.foot_r = np.array([ 0.17, 0.15 + 0.25 * np.sin(np.pi * p), 0.10], np.float32)
    s.hand_l = np.array([-0.40, 1.50, 0.10], np.float32)
    s.hand_r = np.array([ 0.40, 1.50, 0.10], np.float32)
    return s


def _carry(t, d):
    s = _idle(t, d)
    s.torso_lean = 0.12
    s.hand_l = np.array([-0.26, 1.10, 0.42], np.float32)
    s.hand_r = np.array([ 0.26, 1.10, 0.42], np.float32)
    return s


def _steer(t, d):
    s = _sit(t, d)
    s.hand_l = np.array([-0.24, 1.05, 0.55], np.float32)
    s.hand_r = np.array([ 0.24, 1.05, 0.55], np.float32)
    s.torso_twist = 0.10 * np.sin(2 * np.pi * t / 3.0)
    return s


def _salute(t, d):
    s = _idle(t, d)
    s.hand_r = np.array([0.16, 1.78, 0.12], np.float32)
    s.torso_lean = 0.02
    return s


def _celebrate(t, d):
    s = _jump(t, d)
    s.hand_l = np.array([-0.48, 1.95, 0.0], np.float32)
    s.hand_r = np.array([ 0.48, 1.95, 0.0], np.float32)
    return s


def _shocked(t, d):
    s = AnimState()
    s.pelvis_height = 0.96
    s.torso_lean = -0.25
    s.head_pitch = -0.25
    s.hand_l = np.array([-0.48, 1.62, 0.10], np.float32)
    s.hand_r = np.array([ 0.48, 1.62, 0.10], np.float32)
    s.foot_l = np.array([-0.20, 0.05, 0.10], np.float32)
    s.foot_r = np.array([ 0.20, 0.05, 0.10], np.float32)
    return s


_ACTIONS = {
    "idle": _idle, "walk": _walk, "run": _run, "sneak": _sneak,
    "wave": _wave, "point": _point, "talk": _talk, "look_around": _look_around,
    "sit": _sit, "kneel": _kneel, "fall": _fall, "jump": _jump,
    "carry": _carry, "steer": _steer, "salute": _salute,
    "celebrate": _celebrate, "shocked": _shocked,
}


def sample_action(name, t, duration):
    fn = _ACTIONS.get(name, _idle)
    return fn(t, duration)
