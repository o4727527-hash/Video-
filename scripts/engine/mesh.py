import numpy as np


class Mesh:
    def __init__(self):
        self.verts = []
        self.faces = []
        self.colors = []

    def add_tri(self, p0, p1, p2, color):
        i = len(self.verts)
        self.verts.extend([p0, p1, p2])
        self.faces.append((i, i + 1, i + 2))
        self.colors.append(color)

    def arrays(self):
        return (np.asarray(self.verts, np.float32),
                np.asarray(self.faces, np.int32),
                np.asarray(self.colors, np.float32))


def _outward_tri(mesh, a, b, c, center, color):
    # manual cross/dot on plain floats: np.cross was the main bottleneck (62k calls/frame)
    abx, aby, abz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    acx, acy, acz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx = aby * acz - abz * acy
    ny = abz * acx - abx * acz
    nz = abx * acy - aby * acx
    mx = (a[0] + b[0] + c[0]) / 3.0 - center[0]
    my = (a[1] + b[1] + c[1]) / 3.0 - center[1]
    mz = (a[2] + b[2] + c[2]) / 3.0 - center[2]
    if nx * mx + ny * my + nz * mz < 0:
        b, c = c, b
    mesh.add_tri(a, b, c, color)


def add_sphere(mesh, center, radius, color, seg=10, rings=8):
    center = np.asarray(center, np.float32)
    pts = []
    for i in range(rings + 1):
        phi = np.pi * i / rings
        for j in range(seg):
            theta = 2.0 * np.pi * j / seg
            pts.append(center + radius * np.array([
                np.sin(phi) * np.cos(theta),
                np.cos(phi),
                np.sin(phi) * np.sin(theta)
            ], np.float32))
    for i in range(rings):
        for j in range(seg):
            a = pts[i * seg + j]
            b = pts[i * seg + (j + 1) % seg]
            c = pts[(i + 1) * seg + j]
            d = pts[(i + 1) * seg + (j + 1) % seg]
            _outward_tri(mesh, a, b, c, center, color)
            _outward_tri(mesh, b, d, c, center, color)


def add_capsule(mesh, p0, p1, radius, color, seg=8):
    p0 = np.asarray(p0, np.float32)
    p1 = np.asarray(p1, np.float32)
    axis = p1 - p0
    L = np.linalg.norm(axis)
    if L < 1e-6:
        add_sphere(mesh, p0, radius, color, seg, 6)
        return
    axis /= L
    up = np.array([0, 1, 0], np.float32)
    if abs(np.dot(axis, up)) > 0.95:
        up = np.array([1, 0, 0], np.float32)
    u = np.cross(axis, up)
    u /= np.linalg.norm(u)
    v = np.cross(axis, u)
    center = (p0 + p1) * 0.5
    ring0, ring1 = [], []
    for j in range(seg):
        theta = 2.0 * np.pi * j / seg
        off = radius * (np.cos(theta) * u + np.sin(theta) * v)
        ring0.append(p0 + off)
        ring1.append(p1 + off)
    for j in range(seg):
        a = ring0[j]
        b = ring0[(j + 1) % seg]
        c = ring1[j]
        d = ring1[(j + 1) % seg]
        _outward_tri(mesh, a, b, c, center, color)
        _outward_tri(mesh, b, d, c, center, color)
    add_sphere(mesh, p0, radius, color, seg, 6)
    add_sphere(mesh, p1, radius, color, seg, 6)


def add_box(mesh, center, size, color, rot_y=0.0):
    center = np.asarray(center, np.float32)
    sx, sy, sz = np.asarray(size, np.float32) * 0.5
    corners = []
    for dx in (-sx, sx):
        for dy in (-sy, sy):
            for dz in (-sz, sz):
                p = np.array([dx, dy, dz], np.float32)
                if rot_y:
                    c, s = np.cos(rot_y), np.sin(rot_y)
                    p = np.array([p[0] * c + p[2] * s, p[1], -p[0] * s + p[2] * c], np.float32)
                corners.append(center + p)
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
             (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    for f in faces:
        a, b, c, d = [corners[i] for i in f]
        _outward_tri(mesh, a, b, c, center, color)
        _outward_tri(mesh, a, c, d, center, color)


def add_pyramid(mesh, base_center, base_size, height, color):
    base_center = np.asarray(base_center, np.float32)
    sx, sz = np.broadcast_to(np.asarray(base_size, np.float32), (2,)) * 0.5
    apex = base_center + np.array([0, height, 0], np.float32)
    b0 = base_center + np.array([-sx, 0, -sz], np.float32)
    b1 = base_center + np.array([sx, 0, -sz], np.float32)
    b2 = base_center + np.array([sx, 0, sz], np.float32)
    b3 = base_center + np.array([-sx, 0, sz], np.float32)
    center = base_center + np.array([0, height * 0.35, 0], np.float32)
    for a, b in ((b0, b1), (b1, b2), (b2, b3), (b3, b0)):
        _outward_tri(mesh, a, b, apex, center, color)
    _outward_tri(mesh, b0, b2, b1, center, color)
    _outward_tri(mesh, b0, b3, b2, center, color)
