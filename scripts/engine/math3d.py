import numpy as np


def normalize(v):
    n = np.linalg.norm(v)
    if n < 1e-9:
        return np.array([0.0, 0.0, 1.0], np.float32)
    return (v / n).astype(np.float32)


def look_at(eye, target, up=(0, 1, 0)):
    eye = np.asarray(eye, np.float32)
    target = np.asarray(target, np.float32)
    f = normalize(target - eye)
    s = normalize(np.cross(f, np.asarray(up, np.float32)))
    u = np.cross(s, f)
    M = np.eye(4, dtype=np.float32)
    M[0, :3] = s; M[1, :3] = u; M[2, :3] = -f
    M[0, 3] = -np.dot(s, eye)
    M[1, 3] = -np.dot(u, eye)
    M[2, 3] = np.dot(f, eye)
    return M


def perspective(fov_y, aspect, near=0.1, far=120.0):
    f = 1.0 / np.tan(fov_y * 0.5)
    M = np.zeros((4, 4), np.float32)
    M[0, 0] = f / aspect
    M[1, 1] = f
    M[2, 2] = (far + near) / (near - far)
    M[2, 3] = (2.0 * far * near) / (near - far)
    M[3, 2] = -1.0
    return M


def rotate_y(p, angle):
    c, s = np.cos(angle), np.sin(angle)
    x, y, z = p
    return np.array([x * c + z * s, y, -x * s + z * c], np.float32)


def ease_in_out(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def back_out(x):
    c1 = 1.70158
    c3 = c1 + 1.0
    x = np.clip(x, 0.0, 1.0)
    return 1.0 + c3 * (x - 1.0) ** 3 + c1 * (x - 1.0) ** 2
