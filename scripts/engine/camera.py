import numpy as np
from dataclasses import dataclass
from .math3d import ease_in_out


@dataclass
class Camera:
    pos: np.ndarray
    target: np.ndarray
    up: np.ndarray = None
    fov: float = 0.95

    def __post_init__(self):
        if self.up is None:
            self.up = np.array([0, 1, 0], np.float32)


def sample_camera(move, subject, t, duration, base_dist=6.5):
    subject = np.asarray(subject, np.float32)
    target = subject + np.array([0, 1.0, 0], np.float32)
    p = float(np.clip(t / max(duration, 1e-3), 0, 1))
    e = ease_in_out(p)

    if move == "push_in":
        dist = base_dist * (1.0 - 0.32 * e)
        pos = target + np.array([0, 2.6 - 0.8 * e, dist], np.float32)
    elif move == "pull_out":
        dist = base_dist * (0.68 + 0.32 * e)
        pos = target + np.array([0, 1.8 + 0.8 * e, dist], np.float32)
    elif move == "orbit":
        ang = -0.55 + 1.1 * e
        pos = target + np.array([np.sin(ang) * base_dist, 2.6, np.cos(ang) * base_dist], np.float32)
    elif move == "pan":
        target = target + np.array([-1.5 + 3.0 * e, 0, 0], np.float32)
        pos = target + np.array([0, 2.6, base_dist], np.float32)
    elif move == "tilt":
        target = target + np.array([0, -1.0 + 2.0 * e, 0], np.float32)
        pos = target + np.array([0, 2.6, base_dist], np.float32)
    elif move == "tracking":
        pos = subject + np.array([1.2, 2.4, 4.5], np.float32)
        target = subject + np.array([0, 1.0, 0], np.float32)
    elif move == "whip_pan":
        ang = -1.1 + 2.0 * ease_in_out(p ** 0.55)
        pos = target + np.array([np.sin(ang) * base_dist, 2.6, np.cos(ang) * base_dist], np.float32)
    elif move == "handheld":
        pos = target + np.array([0.10 * np.sin(17 * p), 2.6 + 0.06 * np.sin(23 * p), base_dist], np.float32)
        target = target + np.array([0.04 * np.sin(13 * p), 0.03 * np.sin(19 * p), 0], np.float32)
    else:
        pos = target + np.array([0, 2.6, base_dist], np.float32)

    return Camera(pos=np.asarray(pos, np.float32), target=np.asarray(target, np.float32))
