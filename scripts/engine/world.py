import numpy as np
from .mesh import Mesh, add_box, add_pyramid, add_sphere, add_capsule

PALETTE = {
    "cobalt":       (0.18, 0.29, 0.62),
    "salmon":       (0.98, 0.50, 0.45),
    "mustard":      (0.88, 0.68, 0.01),
    "teal":         (0.12, 0.48, 0.48),
    "burnt_orange": (0.80, 0.33, 0.00),
    "paper":        (0.96, 0.94, 0.88),
    "ink":          (0.10, 0.10, 0.10),
    "night":        (0.05, 0.08, 0.18),
    "water":        (0.04, 0.15, 0.25),
}


def _ground(mesh, color):
    S = 30.0
    a = np.array([-S, 0, -S], np.float32); b = np.array([S, 0, -S], np.float32)
    c = np.array([S, 0, S], np.float32);   d = np.array([-S, 0, S], np.float32)
    mesh.add_tri(a, c, b, color)
    mesh.add_tri(a, d, c, color)


def _tree(mesh, pos, color_foliage):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 1.6, z), 0.10, PALETTE["ink"], 6)
    add_sphere(mesh, (x, y + 2.0, z), 0.75, color_foliage, 8, 6)


def _building(mesh, pos, size, color):
    x, y, z = pos
    w, h, d = size
    add_box(mesh, (x, y + h * 0.5, z), (w, h, d), color)
    for wy in np.linspace(0.25, 0.75, 3):
        for wx in np.linspace(-0.3, 0.3, 3):
            add_box(mesh, (x + wx * w, y + wy * h, z - d * 0.5 - 0.02),
                    (w * 0.16, h * 0.10, 0.04), PALETTE["paper"])


def _ship(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.25, z), (3.2, 0.5, 1.0), PALETTE["cobalt"])
    add_capsule(mesh, (x, y + 0.5, z), (x, y + 3.0, z), 0.06, PALETTE["ink"], 6)
    sail = np.array([[x, y + 2.8, z], [x, y + 1.1, z], [x + 1.2, y + 1.1, z]], np.float32)
    mesh.add_tri(sail[0], sail[2], sail[1], PALETTE["paper"])


def _truck(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.55, z), (1.8, 0.9, 0.9), PALETTE["burnt_orange"])
    add_box(mesh, (x - 0.75, y + 0.55, z), (0.7, 0.7, 0.9), PALETTE["mustard"])
    for dx in (-0.55, 0.55):
        add_sphere(mesh, (x + dx, y + 0.18, z - 0.5), 0.22, PALETTE["ink"], 8, 6)


def _tent(mesh, pos):
    add_pyramid(mesh, (pos[0], 0.0, pos[2]), (1.6, 1.6), 1.1, PALETTE["salmon"])


def _lamp(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 2.6, z), 0.05, PALETTE["ink"], 6)
    add_sphere(mesh, (x, y + 2.7, z), 0.18, PALETTE["mustard"], 8, 6)


def build_world(name, t=0.0):
    m = Mesh()
    if name == "harbor_night":
        _ground(m, PALETTE["water"])
        _ship(m, (-2.0, 0.0, -4.0))
        _ship(m, (3.5, 0.0, -6.0))
        _lamp(m, (1.0, 0.0, 0.5)); _lamp(m, (-2.5, 0.0, 1.0))
        _building(m, (-5.0, 0.0, -8.0), (3.0, 5.0, 2.0), PALETTE["cobalt"])
        _building(m, (5.0, 0.0, -9.0), (4.0, 6.0, 2.0), PALETTE["teal"])
    elif name == "city_day":
        _ground(m, PALETTE["paper"])
        for i, x in enumerate((-4.0, -1.5, 1.5, 4.0)):
            _building(m, (x, 0.0, -7.0 - i * 1.2), (1.8, 3.5 + i * 0.8, 1.8),
                      [PALETTE["cobalt"], PALETTE["salmon"], PALETTE["teal"], PALETTE["mustard"]][i])
        _truck(m, (1.5, 0.0, 1.0))
    elif name == "camp":
        _ground(m, PALETTE["teal"])
        _tent(m, (-2.0, 0.0, -2.0)); _tent(m, (2.0, 0.0, -3.0))
        _tree(m, (-4.0, 0.0, -1.0), PALETTE["mustard"])
        _tree(m, (4.0, 0.0, -2.0), PALETTE["burnt_orange"])
        add_sphere(m, (0.0, 0.2, -1.5), 0.35, PALETTE["salmon"], 8, 6)
    else:
        _ground(m, PALETTE["paper"])
        _tree(m, (-3.0, 0.0, -3.0), PALETTE["teal"])
        _tree(m, (3.0, 0.0, -5.0), PALETTE["mustard"])
    return m
