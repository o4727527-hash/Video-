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
    "sand":         (0.86, 0.76, 0.50),
    "sand_dark":    (0.72, 0.60, 0.38),
    "rock":         (0.55, 0.52, 0.48),
    "rock_dark":    (0.35, 0.33, 0.30),
    "grass":        (0.38, 0.55, 0.28),
    "grass_dark":   (0.22, 0.38, 0.18),
    "jungle":       (0.10, 0.35, 0.15),
    "jungle_dark":  (0.05, 0.20, 0.10),
    "snow":         (0.94, 0.96, 0.98),
    "snow_shadow":  (0.75, 0.82, 0.90),
    "wood":         (0.55, 0.35, 0.20),
    "wood_dark":    (0.32, 0.20, 0.10),
    "steel":        (0.55, 0.58, 0.62),
    "steel_dark":   (0.30, 0.32, 0.36),
    "rust":         (0.55, 0.28, 0.15),
    "khaki":        (0.65, 0.58, 0.38),
    "khaki_dark":   (0.42, 0.36, 0.22),
    "mud":          (0.30, 0.22, 0.14),
    "brick":        (0.65, 0.30, 0.22),
    "stone":        (0.60, 0.58, 0.52),
    "stone_dark":   (0.38, 0.36, 0.32),
    "marble":       (0.90, 0.88, 0.82),
    "gold":         (0.85, 0.68, 0.12),
    "purple":       (0.42, 0.22, 0.55),
    "crimson":      (0.65, 0.12, 0.18),
    "olive":        (0.42, 0.44, 0.22),
    "white":        (0.98, 0.98, 0.98),
    "black":        (0.05, 0.05, 0.05),
    "orange_flame": (0.98, 0.45, 0.10),
    "neon_blue":    (0.20, 0.55, 0.95),
    "neon_pink":    (0.95, 0.30, 0.65),
}


def _ground(mesh, color):
    S = 30.0
    a = np.array([-S, 0, -S], np.float32); b = np.array([S, 0, -S], np.float32)
    c = np.array([S, 0, S], np.float32);   d = np.array([-S, 0, S], np.float32)
    mesh.add_tri(a, c, b, color)
    mesh.add_tri(a, d, c, color)


def _prop_tree(mesh, pos, foliage=None):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 1.6, z), 0.10, PALETTE["wood_dark"], 6)
    add_sphere(mesh, (x, y + 2.0, z), 0.75, foliage or PALETTE["grass"], 8, 6)

def _prop_pine(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 0.6, z), 0.10, PALETTE["wood_dark"], 6)
    add_pyramid(mesh, (x, y + 0.5, z), 1.8, 1.4, PALETTE["jungle_dark"])
    add_pyramid(mesh, (x, y + 1.4, z), 1.4, 1.2, PALETTE["jungle"])
    add_pyramid(mesh, (x, y + 2.2, z), 1.0, 1.0, PALETTE["jungle"])

def _prop_palm(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 2.4, z), 0.12, PALETTE["wood"], 6)
    for i in range(5):
        a = i * 2 * np.pi / 5
        add_capsule(mesh, (x, y + 2.4, z),
                    (x + np.cos(a) * 0.7, y + 2.6, z + np.sin(a) * 0.7),
                    0.06, PALETTE["jungle"], 5)

def _prop_cactus(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 1.4, z), 0.16, PALETTE["grass_dark"], 6)
    add_capsule(mesh, (x, y + 0.6, z), (x + 0.4, y + 0.9, z), 0.08, PALETTE["grass_dark"], 5)
    add_capsule(mesh, (x, y + 0.8, z), (x - 0.35, y + 1.1, z), 0.07, PALETTE["grass_dark"], 5)

def _prop_garden_tree(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 1.4, z), 0.08, PALETTE["wood_dark"], 6)
    add_sphere(mesh, (x, y + 1.8, z), 0.55, PALETTE["grass"], 8, 6)

def _prop_rock(mesh, pos, size=0.5):
    add_sphere(mesh, pos, size, PALETTE["rock"], 6, 4)

def _prop_tent(mesh, pos):
    add_pyramid(mesh, (pos[0], 0.0, pos[2]), 1.6, 1.1, PALETTE["salmon"])

def _prop_campfire(mesh, pos):
    add_sphere(mesh, (pos[0], 0.15, pos[2]), 0.25, PALETTE["ink"], 6, 4)
    add_sphere(mesh, (pos[0], 0.35, pos[2]), 0.18, PALETTE["orange_flame"], 6, 4)

def _prop_flagpole(mesh, pos, color=None):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 3.0, z), 0.04, PALETTE["steel"], 5)
    add_box(mesh, (x + 0.4, y + 2.6, z), (0.8, 0.5, 0.02), color or PALETTE["crimson"])

def _prop_barrel(mesh, pos):
    add_capsule(mesh, (pos[0], 0.05, pos[2]), (pos[0], 0.85, pos[2]), 0.30, PALETTE["wood"], 8)

def _prop_crate(mesh, pos, size=0.6):
    add_box(mesh, (pos[0], size * 0.5, pos[2]), (size, size, size), PALETTE["wood"])

def _prop_crate_stack(mesh, pos):
    x, y, z = pos
    _prop_crate(mesh, (x, 0, z))
    _prop_crate(mesh, (x + 0.65, 0, z))
    _prop_crate(mesh, (x + 0.33, 0.6, z))

def _prop_crate_pile(mesh, pos):
    x, y, z = pos
    _prop_crate(mesh, (x, 0, z))
    _prop_crate(mesh, (x + 0.65, 0, z))
    _prop_crate(mesh, (x, 0, z + 0.65))
    _prop_crate(mesh, (x + 0.33, 0.6, z + 0.33))

def _prop_sandbag(mesh, pos):
    x, y, z = pos
    add_sphere(mesh, (x, y + 0.25, z), 0.35, PALETTE["khaki"], 8, 5)
    add_sphere(mesh, (x + 0.7, y + 0.25, z), 0.35, PALETTE["khaki"], 8, 5)
    add_sphere(mesh, (x + 0.35, y + 0.6, z), 0.35, PALETTE["khaki_dark"], 8, 5)

def _prop_barbed_wire(mesh, pos, length=4.0):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x + length, y, z), 0.02, PALETTE["ink"], 4)
    for i in range(int(length) + 1):
        add_capsule(mesh, (x + i, y - 0.4, z), (x + i, y + 0.4, z), 0.03, PALETTE["ink"], 4)

def _prop_fence(mesh, pos, length=3.0):
    x, y, z = pos
    for i in range(int(length) + 1):
        add_capsule(mesh, (x + i, y, z), (x + i, y + 0.8, z), 0.05, PALETTE["wood"], 5)
    add_box(mesh, (x + length * 0.5, y + 0.5, z), (length, 0.08, 0.05), PALETTE["wood"])

def _prop_building(mesh, pos, size, color):
    x, y, z = pos
    w, h, d = size
    add_box(mesh, (x, y + h * 0.5, z), (w, h, d), color)
    for wy in np.linspace(0.25, 0.75, 3):
        for wx in np.linspace(-0.3, 0.3, 3):
            add_box(mesh, (x + wx * w, y + wy * h, z - d * 0.5 - 0.02),
                    (w * 0.16, h * 0.10, 0.04), PALETTE["paper"])

def _prop_pillar(mesh, pos, height=3.0, color=None):
    x, y, z = pos
    c = color or PALETTE["stone"]
    add_capsule(mesh, (x, y, z), (x, y + height, z), 0.30, c, 8)
    add_box(mesh, (x, y + height + 0.1, z), (0.9, 0.2, 0.9), c)
    add_box(mesh, (x, y - 0.1, z), (0.9, 0.2, 0.9), c)

def _prop_obelisk(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 1.2, z), (0.6, 2.4, 0.6), PALETTE["stone"])
    add_pyramid(mesh, (x, y + 2.4, z), 0.6, 0.6, PALETTE["gold"])

def _prop_pyramid_small(mesh, pos, size=4.0):
    add_pyramid(mesh, pos, size, size * 0.75, PALETTE["sand_dark"])

def _prop_sphinx(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.6, z), (2.5, 1.2, 1.2), PALETTE["sand_dark"])
    add_sphere(mesh, (x - 1.0, y + 1.4, z), 0.55, PALETTE["sand_dark"], 8, 6)

def _prop_well(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 0.9, z), 0.55, PALETTE["stone_dark"], 8)
    add_capsule(mesh, (x, y + 0.9, z), (x, y + 2.1, z), 0.05, PALETTE["wood_dark"], 5)
    add_box(mesh, (x, y + 2.1, z), (1.1, 0.1, 1.1), PALETTE["wood"])

def _prop_fountain(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 0.5, z), 0.9, PALETTE["stone"], 10)
    add_capsule(mesh, (x, y + 0.5, z), (x, y + 1.2, z), 0.15, PALETTE["stone"], 6)
    add_sphere(mesh, (x, y + 1.35, z), 0.25, PALETTE["neon_blue"], 8, 6)

def _prop_marble_statue(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.4, z), (0.7, 0.8, 0.7), PALETTE["marble"])
    add_capsule(mesh, (x, y + 0.8, z), (x, y + 1.9, z), 0.15, PALETTE["marble"], 8)
    add_sphere(mesh, (x, y + 2.1, z), 0.22, PALETTE["marble"], 8, 6)

def _prop_shipping_container(mesh, pos, color=None):
    x, y, z = pos
    add_box(mesh, (x, y + 0.8, z), (2.4, 1.6, 1.0), color or PALETTE["rust"])
    for dx in (-0.8, 0, 0.8):
        add_box(mesh, (x + dx, y + 0.8, z + 0.51), (0.05, 1.5, 0.02), PALETTE["wood_dark"])

def _prop_container_stack(mesh, pos):
    x, y, z = pos
    _prop_shipping_container(mesh, (x, 0, z), PALETTE["rust"])
    _prop_shipping_container(mesh, (x, 1.6, z), PALETTE["cobalt"])

def _prop_airlock(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 2.2, z), 0.6, PALETTE["steel"], 10)
    add_box(mesh, (x, y + 1.1, z + 0.5), (0.7, 1.1, 0.1), PALETTE["steel_dark"])

def _prop_antenna(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 4.0, z), 0.04, PALETTE["steel"], 5)
    add_capsule(mesh, (x - 0.4, y + 3.0, z), (x + 0.4, y + 3.0, z), 0.03, PALETTE["steel"], 4)
    add_capsule(mesh, (x - 0.25, y + 3.5, z), (x + 0.25, y + 3.5, z), 0.03, PALETTE["steel"], 4)

def _prop_dome(mesh, pos, radius=1.5):
    add_sphere(mesh, pos, radius, PALETTE["paper"], 10, 6)

def _prop_bench(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.45, z), (1.4, 0.08, 0.4), PALETTE["wood"])
    add_box(mesh, (x - 0.6, y + 0.22, z), (0.08, 0.4, 0.4), PALETTE["wood_dark"])
    add_box(mesh, (x + 0.6, y + 0.22, z), (0.08, 0.4, 0.4), PALETTE["wood_dark"])

def _prop_pew(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.55, z), (1.8, 0.10, 0.45), PALETTE["wood"])
    add_box(mesh, (x, y + 0.85, z - 0.18), (1.8, 0.55, 0.06), PALETTE["wood"])
    add_box(mesh, (x - 0.8, y + 0.27, z), (0.06, 0.55, 0.45), PALETTE["wood_dark"])
    add_box(mesh, (x + 0.8, y + 0.27, z), (0.06, 0.55, 0.45), PALETTE["wood_dark"])

def _prop_chair(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.45, z), (0.5, 0.06, 0.5), PALETTE["wood"])
    add_box(mesh, (x, y + 0.85, z - 0.2), (0.5, 0.7, 0.06), PALETTE["wood"])
    for dx in (-0.2, 0.2):
        for dz in (-0.2, 0.2):
            add_capsule(mesh, (x + dx, y + 0.45, z + dz), (x + dx, y, z + dz), 0.03, PALETTE["wood_dark"], 4)

def _prop_desk(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.75, z), (1.6, 0.08, 0.8), PALETTE["wood"])
    for dx in (-0.7, 0.7):
        for dz in (-0.3, 0.3):
            add_capsule(mesh, (x + dx, y + 0.75, z + dz), (x + dx, y, z + dz), 0.05, PALETTE["wood_dark"], 5)

def _prop_shelf(mesh, pos):
    x, y, z = pos
    for dy in (0.5, 1.0, 1.5, 2.0):
        add_box(mesh, (x, y + dy, z), (1.8, 0.06, 0.4), PALETTE["wood_dark"])
    add_box(mesh, (x - 0.9, y + 1.25, z), (0.06, 2.5, 0.4), PALETTE["wood"])
    add_box(mesh, (x + 0.9, y + 1.25, z), (0.06, 2.5, 0.4), PALETTE["wood"])

def _prop_bunk(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.55, z), (1.8, 0.15, 0.8), PALETTE["steel_dark"])
    add_box(mesh, (x, y + 1.15, z), (1.8, 0.15, 0.8), PALETTE["steel_dark"])
    for dx in (-0.85, 0.85):
        for dz in (-0.35, 0.35):
            add_capsule(mesh, (x + dx, y + 1.15, z + dz), (x + dx, y, z + dz), 0.04, PALETTE["steel"], 5)

def _prop_cell_door(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 1.2, z), (1.1, 2.4, 0.1), PALETTE["steel_dark"])
    for dy in (0.6, 1.2, 1.8):
        add_box(mesh, (x, y + dy, z + 0.06), (0.9, 0.05, 0.02), PALETTE["steel"])

def _prop_throne(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.5, z), (1.2, 1.0, 0.9), PALETTE["gold"])
    add_box(mesh, (x, y + 1.4, z - 0.4), (1.2, 1.8, 0.2), PALETTE["crimson"])
    add_sphere(mesh, (x - 0.55, y + 2.4, z - 0.4), 0.15, PALETTE["gold"], 6, 5)
    add_sphere(mesh, (x + 0.55, y + 2.4, z - 0.4), 0.15, PALETTE["gold"], 6, 5)

def _prop_witness_stand(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.5, z), (1.0, 1.0, 1.0), PALETTE["wood"])
    add_box(mesh, (x, y + 1.05, z), (1.1, 0.05, 1.1), PALETTE["wood_dark"])

def _prop_gavel(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.05, z), (0.5, 0.05, 0.3), PALETTE["wood_dark"])
    add_capsule(mesh, (x + 0.3, y + 0.15, z), (x + 0.3, y + 0.45, z), 0.04, PALETTE["wood"], 5)
    add_box(mesh, (x + 0.3, y + 0.5, z), (0.25, 0.15, 0.15), PALETTE["wood"])

def _prop_book(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.05, z), (0.4, 0.10, 0.3), PALETTE["crimson"])
    add_box(mesh, (x, y + 0.11, z), (0.36, 0.02, 0.26), PALETTE["paper"])

def _prop_map_table(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.85, z), (1.6, 0.08, 1.0), PALETTE["wood"])
    for dx in (-0.7, 0.7):
        for dz in (-0.4, 0.4):
            add_capsule(mesh, (x + dx, y + 0.85, z + dz), (x + dx, y, z + dz), 0.05, PALETTE["wood_dark"], 5)
    add_box(mesh, (x, y + 0.92, z), (1.3, 0.02, 0.8), PALETTE["paper"])

def _prop_console(mesh, pos, color=None):
    x, y, z = pos
    c = color or PALETTE["steel"]
    add_box(mesh, (x, y + 0.5, z), (1.4, 1.0, 0.6), c)
    add_box(mesh, (x, y + 1.02, z + 0.05), (1.2, 0.04, 0.4), PALETTE["neon_blue"])

def _prop_screen(mesh, pos, w=2.0, h=1.2):
    x, y, z = pos
    add_box(mesh, (x, y + h / 2 + 0.5, z), (w, h, 0.05), PALETTE["ink"])
    add_box(mesh, (x, y + h / 2 + 0.5, z + 0.06), (w * 0.9, h * 0.85, 0.02), PALETTE["neon_blue"])

def _prop_lab_bench(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.85, z), (2.0, 0.1, 0.8), PALETTE["paper"])
    for dx in (-0.9, 0.9):
        for dz in (-0.3, 0.3):
            add_capsule(mesh, (x + dx, y + 0.85, z + dz), (x + dx, y, z + dz), 0.04, PALETTE["steel"], 5)

def _prop_flask(mesh, pos, color=None):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 0.2, z), 0.08, PALETTE["paper"], 6)
    add_sphere(mesh, (x, y + 0.28, z), 0.12, color or PALETTE["neon_blue"], 8, 5)

def _prop_lamp(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 2.6, z), 0.05, PALETTE["ink"], 6)
    add_sphere(mesh, (x, y + 2.7, z), 0.18, PALETTE["mustard"], 8, 6)

def _prop_street_lamp(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 3.0, z), 0.06, PALETTE["ink"], 6)
    add_capsule(mesh, (x, y + 3.0, z), (x + 0.5, y + 3.0, z), 0.05, PALETTE["ink"], 5)
    add_sphere(mesh, (x + 0.5, y + 2.9, z), 0.18, PALETTE["mustard"], 8, 6)

def _prop_lamp_post(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 2.5, z), 0.05, PALETTE["ink"], 5)
    add_sphere(mesh, (x, y + 2.6, z), 0.15, PALETTE["mustard"], 6, 4)

def _prop_sign(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 2.0, z), 0.05, PALETTE["wood_dark"], 5)
    add_box(mesh, (x, y + 1.8, z), (0.8, 0.4, 0.05), PALETTE["paper"])

def _prop_car(mesh, pos, rot_y=0.0):
    x, y, z = pos
    c, s = np.cos(rot_y), np.sin(rot_y)
    add_box(mesh, (x, y + 0.5, z), (2.0, 0.7, 1.0), PALETTE["cobalt"], rot_y)
    add_box(mesh, (x + 0.1 * c, y + 0.95, z - 0.1 * s), (1.0, 0.5, 0.9), PALETTE["cobalt"], rot_y)
    for dd in (-0.65, 0.65):
        for dp in (-0.55, 0.55):
            add_sphere(mesh, (x + dd * c + dp * s, y + 0.25, z - dd * s + dp * c),
                       0.22, PALETTE["ink"], 8, 6)

def _prop_truck(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.55, z), (1.8, 0.9, 0.9), PALETTE["burnt_orange"])
    add_box(mesh, (x - 0.75, y + 0.55, z), (0.7, 0.7, 0.9), PALETTE["mustard"])
    for dx in (-0.55, 0.55):
        add_sphere(mesh, (x + dx, y + 0.18, z - 0.5), 0.22, PALETTE["ink"], 8, 6)

def _prop_bus(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 1.1, z), (3.5, 1.8, 1.2), PALETTE["mustard"])
    for dx in (-1.4, -0.5, 0.5, 1.4):
        add_box(mesh, (x + dx, y + 1.3, z + 0.61), (0.55, 0.55, 0.02), PALETTE["paper"])
    for dx in (-1.2, 1.2):
        add_sphere(mesh, (x + dx, y + 0.35, z + 0.55), 0.24, PALETTE["ink"], 8, 6)
        add_sphere(mesh, (x + dx, y + 0.35, z - 0.55), 0.24, PALETTE["ink"], 8, 6)

def _prop_train_car(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 1.3, z), (5.0, 2.0, 2.2), PALETTE["teal"])
    for dx in (-1.8, -0.6, 0.6, 1.8):
        add_box(mesh, (x + dx, y + 1.5, z + 1.11), (0.7, 0.7, 0.02), PALETTE["paper"])
    for dx in (-1.8, 1.8):
        add_sphere(mesh, (x + dx, y + 0.4, z + 0.9), 0.35, PALETTE["ink"], 8, 6)
        add_sphere(mesh, (x + dx, y + 0.4, z - 0.9), 0.35, PALETTE["ink"], 8, 6)

def _prop_wagon(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.6, z), (1.8, 0.6, 1.0), PALETTE["wood"])
    for dx in (-0.6, 0.6):
        add_sphere(mesh, (x + dx, y + 0.35, z + 0.5), 0.35, PALETTE["wood_dark"], 8, 6)
        add_sphere(mesh, (x + dx, y + 0.35, z - 0.5), 0.35, PALETTE["wood_dark"], 8, 6)

def _prop_tank(mesh, pos, rot_y=0.0):
    x, y, z = pos
    c, s = np.cos(rot_y), np.sin(rot_y)
    add_box(mesh, (x, y + 0.7, z), (2.8, 0.8, 1.4), PALETTE["olive"], rot_y)
    add_sphere(mesh, (x, y + 1.2, z), 0.55, PALETTE["olive"], 8, 6)
    add_capsule(mesh, (x + 0.3 * c, y + 1.2, z - 0.3 * s),
                (x + 1.6 * c, y + 1.2, z - 1.6 * s), 0.10, PALETTE["olive"], 6)
    for dd in (-0.7, 0.7):
        add_box(mesh, (x + dd * s, y + 0.35, z + dd * c), (3.0, 0.5, 0.3), PALETTE["ink"], rot_y)

def _prop_plane(mesh, pos, rot_y=0.0):
    x, y, z = pos
    add_box(mesh, (x, y + 1.4, z), (4.0, 0.5, 0.7), PALETTE["steel"], rot_y)
    add_box(mesh, (x - 1.6, y + 1.4, z), (0.8, 0.9, 0.6), PALETTE["steel"], rot_y)
    add_box(mesh, (x, y + 1.4, z), (1.0, 0.1, 4.0), PALETTE["steel_dark"], rot_y)
    add_box(mesh, (x + 1.8, y + 1.6, z), (0.5, 0.7, 0.1), PALETTE["steel_dark"], rot_y)
    for dx in (-1.5, 1.0):
        add_capsule(mesh, (x + dx, y + 1.1, z), (x + dx, y + 0.8, z), 0.06, PALETTE["ink"], 4)

def _prop_horse(mesh, pos, rot_y=0.0):
    x, y, z = pos
    c, s = np.cos(rot_y), np.sin(rot_y)
    def r(dx, dy, dz):
        return (x + dx * c + dz * s, y + dy, z - dx * s + dz * c)
    add_capsule(mesh, r(-0.6, 1.0, 0), r(0.6, 1.0, 0), 0.20, PALETTE["wood"], 6)
    add_capsule(mesh, r(0.6, 1.05, 0), r(1.1, 1.4, 0), 0.13, PALETTE["wood"], 6)
    add_sphere(mesh, r(1.25, 1.55, 0), 0.15, PALETTE["wood_dark"], 6, 5)
    for dx in (-0.5, 0.5):
        add_capsule(mesh, r(dx, 0.9, 0.15), r(dx, 0.05, 0.15), 0.05, PALETTE["wood_dark"], 5)
        add_capsule(mesh, r(dx, 0.9, -0.15), r(dx, 0.05, -0.15), 0.05, PALETTE["wood_dark"], 5)
    add_capsule(mesh, r(-0.6, 1.1, 0), r(-0.9, 0.7, 0), 0.06, PALETTE["wood_dark"], 5)

def _prop_cannon(mesh, pos, rot_y=0.0):
    x, y, z = pos
    c, s = np.cos(rot_y), np.sin(rot_y)
    add_capsule(mesh, (x - 0.6 * c, y + 0.55, z + 0.6 * s),
                (x + 0.9 * c, y + 0.55, z - 0.9 * s), 0.20, PALETTE["steel_dark"], 8)
    for dd in (-0.4, 0.4):
        add_sphere(mesh, (x + dd * s, y + 0.30, z + dd * c), 0.28, PALETTE["wood"], 8, 6)

def _prop_boat(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.3, z), (2.6, 0.5, 0.9), PALETTE["wood"])
    add_capsule(mesh, (x, y + 0.5, z), (x, y + 2.4, z), 0.05, PALETTE["ink"], 5)
    tri = np.array([[x, y + 2.2, z], [x, y + 0.9, z], [x + 0.9, y + 0.9, z]], np.float32)
    mesh.add_tri(tri[0], tri[2], tri[1], PALETTE["paper"])

def _prop_ship(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.25, z), (3.2, 0.5, 1.0), PALETTE["cobalt"])
    add_capsule(mesh, (x, y + 0.5, z), (x, y + 3.0, z), 0.06, PALETTE["ink"], 6)
    sail = np.array([[x, y + 2.8, z], [x, y + 1.1, z], [x + 1.2, y + 1.1, z]], np.float32)
    mesh.add_tri(sail[0], sail[2], sail[1], PALETTE["paper"])

def _prop_mine_cart(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.55, z), (1.2, 0.6, 0.7), PALETTE["rust"])
    for dx in (-0.4, 0.4):
        add_sphere(mesh, (x + dx, y + 0.25, z + 0.35), 0.22, PALETTE["steel_dark"], 8, 6)
        add_sphere(mesh, (x + dx, y + 0.25, z - 0.35), 0.22, PALETTE["steel_dark"], 8, 6)

def _prop_mine_rail(mesh, pos, length=4.0):
    x, y, z = pos
    for dx in (-0.3, 0.3):
        add_capsule(mesh, (x, y + 0.06, z + dx), (x + length, y + 0.06, z + dx), 0.04, PALETTE["steel"], 4)
    for i in range(int(length) + 1):
        add_box(mesh, (x + i, y + 0.03, z), (0.1, 0.05, 0.8), PALETTE["wood_dark"])

def _prop_mine_support(mesh, pos):
    x, y, z = pos
    for dx in (-0.6, 0.6):
        add_capsule(mesh, (x + dx, y, z), (x + dx, y + 2.2, z), 0.10, PALETTE["wood_dark"], 6)
    add_box(mesh, (x, y + 2.2, z), (1.6, 0.15, 0.2), PALETTE["wood_dark"])

def _prop_runway_lights(mesh, pos, count=6):
    x, y, z = pos
    for i in range(count):
        add_sphere(mesh, (x + i * 1.5, y + 0.1, z), 0.10, PALETTE["neon_blue"], 6, 4)

def _prop_windmill(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 3.5, z), 0.5, PALETTE["paper"], 8)
    add_pyramid(mesh, (x, y + 3.5, z), 1.6, 1.0, PALETTE["salmon"])
    for a in (0, np.pi / 2, np.pi, 3 * np.pi / 2):
        add_box(mesh, (x + np.cos(a) * 1.2, y + 3.2, z + np.sin(a) * 1.2),
                (0.5, 0.9, 0.05), PALETTE["wood"])

def _prop_haystack(mesh, pos):
    add_sphere(mesh, (pos[0], 0.5, pos[2]), 0.7, PALETTE["mustard"], 8, 6)
    add_sphere(mesh, (pos[0], 1.0, pos[2]), 0.5, PALETTE["mustard"], 8, 6)

def _prop_hay_bale(mesh, pos):
    add_box(mesh, (pos[0], 0.4, pos[2]), (1.2, 0.8, 0.8), PALETTE["mustard"])

def _prop_altar(mesh, pos):
    x, y, z = pos
    add_box(mesh, (x, y + 0.5, z), (1.6, 1.0, 1.0), PALETTE["marble"])
    add_box(mesh, (x, y + 1.1, z), (1.8, 0.2, 1.2), PALETTE["gold"])

def _prop_telescope(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 1.0, z), 0.08, PALETTE["steel"], 6)
    add_capsule(mesh, (x, y + 1.0, z), (x + 0.8, y + 1.4, z), 0.12, PALETTE["steel_dark"], 8)

def _prop_barbed_fence(mesh, pos, length=3.0):
    x, y, z = pos
    for i in range(int(length) + 1):
        add_capsule(mesh, (x + i, y, z), (x + i, y + 1.5, z), 0.05, PALETTE["steel_dark"], 5)
    add_capsule(mesh, (x, y + 1.4, z), (x + length, y + 1.4, z), 0.03, PALETTE["ink"], 4)

def _prop_palm_pot(mesh, pos):
    x, y, z = pos
    add_capsule(mesh, (x, y, z), (x, y + 0.4, z), 0.2, PALETTE["rust"], 6)
    add_capsule(mesh, (x, y + 0.4, z), (x, y + 1.2, z), 0.05, PALETTE["wood_dark"], 5)
    add_sphere(mesh, (x, y + 1.3, z), 0.3, PALETTE["jungle"], 6, 4)


def _w_harbor_night(m, t):
    _ground(m, PALETTE["water"])
    _prop_ship(m, (-2.0, 0.0, -4.0)); _prop_ship(m, (3.5, 0.0, -6.0))
    _prop_lamp(m, (1.0, 0.0, 0.5));  _prop_lamp(m, (-2.5, 0.0, 1.0))
    _prop_building(m, (-5.0, 0.0, -8.0), (3.0, 5.0, 2.0), PALETTE["cobalt"])
    _prop_building(m, (5.0, 0.0, -9.0), (4.0, 6.0, 2.0), PALETTE["teal"])

def _w_city_day(m, t):
    _ground(m, PALETTE["paper"])
    for i, x in enumerate((-4.0, -1.5, 1.5, 4.0)):
        _prop_building(m, (x, 0.0, -7.0 - i * 1.2), (1.8, 3.5 + i * 0.8, 1.8),
                       [PALETTE["cobalt"], PALETTE["salmon"], PALETTE["teal"], PALETTE["mustard"]][i])
    _prop_truck(m, (1.5, 0.0, 1.0))
    _prop_street_lamp(m, (-2.5, 0.0, 1.0)); _prop_street_lamp(m, (3.0, 0.0, 0.0))
    _prop_car(m, (-3.0, 0.0, 2.0)); _prop_bench(m, (2.0, 0.0, 2.5))

def _w_camp(m, t):
    _ground(m, PALETTE["grass"])
    _prop_tent(m, (-2.0, 0.0, -2.0)); _prop_tent(m, (2.0, 0.0, -3.0))
    _prop_tree(m, (-4.0, 0.0, -1.0), PALETTE["mustard"])
    _prop_tree(m, (4.0, 0.0, -2.0), PALETTE["burnt_orange"])
    _prop_campfire(m, (0.0, 0.0, -1.5))
    _prop_barrel(m, (-1.5, 0.0, 0.5)); _prop_crate(m, (1.5, 0.0, 0.5))

def _w_desert(m, t):
    _ground(m, PALETTE["sand"])
    _prop_cactus(m, (-2.5, 0.0, -1.5)); _prop_cactus(m, (3.0, 0.0, -2.5))
    _prop_rock(m, (0.0, 0.25, -3.0), 0.4); _prop_rock(m, (1.5, 0.35, -1.0), 0.55)
    _prop_rock(m, (-4.0, 0.20, -4.0), 0.35)
    _prop_pyramid_small(m, (-6.0, 0.0, -12.0), 4.0)
    _prop_pyramid_small(m, (5.0, 0.0, -14.0), 5.0)
    _prop_palm(m, (2.0, 0.0, -5.0)); _prop_palm(m, (-3.5, 0.0, -6.0))
    _prop_barrel(m, (1.0, 0.0, 1.0)); _prop_crate(m, (-1.5, 0.0, 1.5))

def _w_battlefield(m, t):
    _ground(m, PALETTE["mud"])
    _prop_tank(m, (-2.5, 0.0, -3.0), rot_y=0.3)
    _prop_tank(m, (4.0, 0.0, -5.0), rot_y=-0.6)
    _prop_cannon(m, (0.0, 0.0, 1.0), rot_y=0.4)
    _prop_cannon(m, (2.0, 0.0, 2.0), rot_y=-0.2)
    for x in (-3.0, -1.0, 1.5, 3.5):
        _prop_sandbag(m, (x, 0.0, 3.0)); _prop_sandbag(m, (x + 0.4, 0.0, 3.2))
    _prop_barbed_wire(m, (-4.0, 0.4, 1.0), 4.0)
    _prop_barbed_wire(m, (2.0, 0.4, -1.0), 3.0)
    _prop_flagpole(m, (-4.0, 0.0, -2.0), PALETTE["crimson"])
    _prop_flagpole(m, (5.0, 0.0, -2.0), PALETTE["cobalt"])
    _prop_crate_stack(m, (-1.5, 0.0, -1.0))

def _w_ocean_ship_deck(m, t):
    _ground(m, PALETTE["water"])
    add_box(m, (0.0, 0.10, 0.0), (5.0, 0.2, 4.0), PALETTE["wood"])
    for dx in (-2.2, 2.2):
        add_capsule(m, (dx, 0.2, -1.8), (dx, 1.2, -1.8), 0.05, PALETTE["wood_dark"], 5)
        add_capsule(m, (dx, 0.2, 1.8), (dx, 1.2, 1.8), 0.05, PALETTE["wood_dark"], 5)
    add_capsule(m, (0, 2.5, 0), (0, 5.0, 0), 0.08, PALETTE["wood_dark"], 6)
    sail = np.array([[0, 4.5, 0], [0, 2.6, 0], [1.5, 2.6, 0]], np.float32)
    m.add_tri(sail[0], sail[2], sail[1], PALETTE["paper"])
    for dx in (-2.3, 2.3):
        for dz in np.linspace(-1.9, 1.9, 5):
            add_capsule(m, (dx, 0.2, dz), (dx, 0.6, dz), 0.03, PALETTE["wood_dark"], 4)
        add_capsule(m, (dx, 0.6, -1.9), (dx, 0.6, 1.9), 0.04, PALETTE["wood_dark"], 4)
    _prop_barrel(m, (-1.5, 0.2, 0.5)); _prop_barrel(m, (-1.5, 0.2, -0.5))
    _prop_crate(m, (1.5, 0.2, 0.8))
    _prop_cannon(m, (-1.8, 0.2, -1.5), rot_y=1.2)
    _prop_cannon(m, (1.8, 0.2, -1.5), rot_y=-1.2)

def _w_castle(m, t):
    _ground(m, PALETTE["grass_dark"])
    _prop_building(m, (0, 0, -7), (4, 6, 3), PALETTE["stone"])
    for dx in (-5, 5):
        add_capsule(m, (dx, 0, -7), (dx, 6, -7), 1.0, PALETTE["stone"], 10)
        add_pyramid(m, (dx, 6, -7), 1.8, 1.5, PALETTE["crimson"])
    add_box(m, (0, 1.5, -7), (8, 3, 0.6), PALETTE["stone_dark"])
    _prop_flagpole(m, (0, 6, -7), PALETTE["crimson"])
    _prop_well(m, (2.0, 0.0, 1.5)); _prop_bench(m, (-2.0, 0.0, 1.5))
    _prop_garden_tree(m, (-3.5, 0.0, 0.5)); _prop_garden_tree(m, (3.5, 0.0, 0.5))
    _prop_barrel(m, (4.0, 0.0, -2.0))
    _prop_pillar(m, (-1.5, 0.0, -3.0), 2.0); _prop_pillar(m, (1.5, 0.0, -3.0), 2.0)

def _w_pyramid_site(m, t):
    _ground(m, PALETTE["sand"])
    _prop_pyramid_small(m, (0.0, 0.0, -12.0), 8.0)
    _prop_pyramid_small(m, (-7.0, 0.0, -14.0), 5.0)
    _prop_sphinx(m, (3.0, 0.0, -5.0))
    _prop_obelisk(m, (-3.0, 0.0, -2.0)); _prop_obelisk(m, (3.0, 0.0, -2.0))
    _prop_pillar(m, (-1.5, 0.0, -3.0), 3.0, PALETTE["sand_dark"])
    _prop_pillar(m, (1.5, 0.0, -3.0), 3.0, PALETTE["sand_dark"])
    _prop_crate(m, (-1.0, 0.0, 1.5)); _prop_crate(m, (0.5, 0.0, 1.5))
    _prop_barrel(m, (2.5, 0.0, 1.5)); _prop_palm(m, (5.0, 0.0, 0.0))

def _w_medieval_village(m, t):
    _ground(m, PALETTE["grass"])
    _prop_building(m, (-4.0, 0.0, -5.0), (2.5, 3.5, 2.5), PALETTE["paper"])
    _prop_building(m, (4.0, 0.0, -6.0), (3.0, 4.0, 2.5), PALETTE["wood"])
    _prop_building(m, (-1.0, 0.0, -7.0), (2.0, 3.0, 2.0), PALETTE["salmon"])
    _prop_well(m, (0.5, 0.0, 0.5))
    _prop_barrel(m, (-2.0, 0.0, 1.5)); _prop_crate(m, (2.5, 0.0, 1.5))
    _prop_bench(m, (3.5, 0.0, 0.5)); _prop_lamp(m, (-3.5, 0.0, 0.5))
    _prop_garden_tree(m, (-5.5, 0.0, 0.0))
    _prop_fence(m, (1.5, 0.0, 2.5), 2.0); _prop_haystack(m, (-3.0, 0.0, 2.5))

def _w_wwii_trench(m, t):
    _ground(m, PALETTE["mud"])
    add_box(m, (0.0, 0.5, 2.5), (8.0, 1.0, 0.5), PALETTE["mud"])
    add_box(m, (0.0, -0.5, -2.5), (8.0, 1.0, 0.5), PALETTE["mud"])
    _prop_sandbag(m, (-3.0, 0.0, 1.5)); _prop_sandbag(m, (-2.2, 0.0, 1.5))
    _prop_sandbag(m, (-2.6, 0.35, 1.5))
    _prop_sandbag(m, (1.0, 0.0, 1.5)); _prop_sandbag(m, (1.8, 0.0, 1.5))
    _prop_barbed_wire(m, (-4.0, 0.5, -3.5), 5.0)
    _prop_barbed_wire(m, (2.0, 0.5, -4.0), 4.0)
    _prop_cannon(m, (-2.0, 0.0, -1.0))
    _prop_crate_stack(m, (3.0, 0.0, -1.0))
    _prop_flagpole(m, (-4.5, 0.0, -2.0), PALETTE["cobalt"])
    _prop_flagpole(m, (4.5, 0.0, -2.0), PALETTE["crimson"])
    _prop_lamp(m, (0.0, 0.0, -1.5))

def _w_prison(m, t):
    _ground(m, PALETTE["stone_dark"])
    _prop_building(m, (0.0, 0.0, -6.0), (8.0, 4.0, 3.0), PALETTE["stone_dark"])
    _prop_cell_door(m, (-2.0, 0.0, -4.4))
    _prop_cell_door(m, (0.0, 0.0, -4.4))
    _prop_cell_door(m, (2.0, 0.0, -4.4))
    _prop_bunk(m, (-3.0, 0.0, 1.0)); _prop_bunk(m, (3.0, 0.0, 1.0))
    _prop_bench(m, (-1.0, 0.0, 1.5)); _prop_bench(m, (1.0, 0.0, 1.5))
    _prop_barbed_fence(m, (-4.0, 0.0, 3.0), 8.0)
    _prop_street_lamp(m, (-3.5, 0.0, 0.0)); _prop_street_lamp(m, (3.5, 0.0, 0.0))

def _w_airport(m, t):
    _ground(m, PALETTE["stone_dark"])
    _prop_building(m, (0.0, 0.0, -8.0), (10.0, 4.0, 3.0), PALETTE["paper"])
    _prop_plane(m, (-3.0, 0.0, -4.0), rot_y=0.3)
    _prop_plane(m, (4.0, 0.0, -6.0), rot_y=-0.2)
    _prop_runway_lights(m, (-4.0, 0.0, -1.0), 6)
    _prop_runway_lights(m, (-4.0, 0.0, 1.0), 6)
    _prop_bus(m, (2.0, 0.0, 1.5))
    _prop_container_stack(m, (-4.0, 0.0, -2.0))
    _prop_sign(m, (4.5, 0.0, 2.0))
    _prop_street_lamp(m, (-2.0, 0.0, 2.0)); _prop_street_lamp(m, (3.0, 0.0, 2.0))

def _w_mountain(m, t):
    _ground(m, PALETTE["grass_dark"])
    for x, z, h, r in [(-6.0, -15.0, 6.0, 4.0), (2.0, -18.0, 8.0, 5.0), (8.0, -14.0, 5.5, 3.5)]:
        add_pyramid(m, (x, 0.0, z), r, h, PALETTE["stone_dark"])
        add_pyramid(m, (x, h * 0.7, z), r * 0.6, h * 0.3, PALETTE["snow"])
    _prop_pine(m, (-3.0, 0.0, -3.0)); _prop_pine(m, (3.0, 0.0, -4.0))
    _prop_pine(m, (-1.5, 0.0, -5.0))
    _prop_rock(m, (0.5, 0.3, 1.0), 0.4); _prop_rock(m, (-2.0, 0.25, 2.0), 0.35)
    _prop_campfire(m, (0.0, 0.0, 1.5)); _prop_tent(m, (2.5, 0.0, 1.5))
    _prop_crate(m, (-2.5, 0.0, 1.5))

def _w_snow(m, t):
    _ground(m, PALETTE["snow"])
    for x, z, h, r in [(-4.0, -10.0, 5.0, 3.0), (3.0, -12.0, 6.0, 3.5), (8.0, -8.0, 4.0, 2.5)]:
        add_pyramid(m, (x, 0.0, z), r, h, PALETTE["snow_shadow"])
    _prop_pine(m, (-2.5, 0.0, -3.0)); _prop_pine(m, (3.0, 0.0, -2.5))
    _prop_pine(m, (0.5, 0.0, -4.0))
    _prop_rock(m, (-1.0, 0.25, 1.5), 0.4)
    _prop_tent(m, (2.0, 0.0, 1.0)); _prop_campfire(m, (0.0, 0.0, 1.0))
    _prop_flagpole(m, (-3.0, 0.0, 1.0), PALETTE["cobalt"])

def _w_jungle(m, t):
    _ground(m, PALETTE["jungle_dark"])
    _prop_palm(m, (-3.0, 0.0, -2.0)); _prop_palm(m, (2.5, 0.0, -3.0))
    _prop_palm(m, (-1.5, 0.0, -4.5)); _prop_palm(m, (4.0, 0.0, -1.0))
    _prop_pine(m, (0.5, 0.0, -5.0))
    _prop_rock(m, (-1.0, 0.3, 1.0), 0.4)
    _prop_crate(m, (2.0, 0.0, 1.5)); _prop_tent(m, (-2.0, 0.0, 1.5))
    _prop_campfire(m, (0.5, 0.0, 1.5))

def _w_courtroom(m, t):
    _ground(m, PALETTE["wood_dark"])
    add_box(m, (0.0, 2.0, -5.0), (10.0, 4.0, 0.4), PALETTE["wood"])
    add_box(m, (0.0, 0.8, -4.0), (3.0, 1.6, 1.0), PALETTE["wood"])
    add_box(m, (0.0, 1.65, -4.0), (3.2, 0.1, 1.1), PALETTE["wood_dark"])
    _prop_chair(m, (0.0, 1.1, -4.0)); _prop_gavel(m, (0.5, 1.65, -4.0))
    _prop_desk(m, (-3.0, 0.0, -1.0)); _prop_desk(m, (3.0, 0.0, -1.0))
    _prop_witness_stand(m, (0.0, 0.0, -1.0))
    _prop_pew(m, (-2.0, 0.0, 1.5)); _prop_pew(m, (2.0, 0.0, 1.5))
    _prop_pillar(m, (-4.5, 0.0, -2.5), 3.5, PALETTE["marble"])
    _prop_pillar(m, (4.5, 0.0, -2.5), 3.5, PALETTE["marble"])

def _w_lab(m, t):
    _ground(m, PALETTE["paper"])
    add_box(m, (0.0, 1.5, -4.0), (8.0, 3.0, 0.3), PALETTE["paper"])
    add_box(m, (0.0, 1.5, 4.0), (8.0, 3.0, 0.3), PALETTE["paper"])
    _prop_lab_bench(m, (-2.0, 0.0, -2.0)); _prop_lab_bench(m, (2.0, 0.0, -2.0))
    _prop_flask(m, (-2.5, 0.95, -2.0), PALETTE["neon_blue"])
    _prop_flask(m, (-2.0, 0.95, -2.0), PALETTE["neon_pink"])
    _prop_flask(m, (2.0, 0.95, -2.0), PALETTE["neon_blue"])
    _prop_console(m, (0.0, 0.0, 1.5))
    _prop_screen(m, (0.0, 1.0, -3.5), 3.0, 1.5)
    _prop_shelf(m, (-3.5, 0.0, 1.0)); _prop_chair(m, (0.0, 0.0, 0.5))

def _w_space_station(m, t):
    _ground(m, PALETTE["steel_dark"])
    add_box(m, (0.0, 2.0, -6.0), (10.0, 4.0, 0.3), PALETTE["steel"])
    add_box(m, (0.0, 2.0, 5.0), (10.0, 4.0, 0.3), PALETTE["steel"])
    _prop_console(m, (-3.0, 0.0, -3.0)); _prop_console(m, (0.0, 0.0, -3.0))
    _prop_console(m, (3.0, 0.0, -3.0))
    _prop_screen(m, (-3.0, 1.5, -5.5), 2.0, 1.2)
    _prop_screen(m, (0.0, 1.5, -5.5), 2.0, 1.2)
    _prop_screen(m, (3.0, 1.5, -5.5), 2.0, 1.2)
    _prop_airlock(m, (4.0, 0.0, 2.0)); _prop_antenna(m, (-4.5, 0.0, 0.0))
    _prop_crate(m, (-3.0, 0.0, 2.0)); _prop_crate(m, (-2.3, 0.0, 2.0))
    _prop_crate(m, (-2.65, 0.6, 2.0))

def _w_train_station(m, t):
    _ground(m, PALETTE["stone_dark"])
    add_box(m, (0.0, 4.0, -4.0), (14.0, 0.3, 6.0), PALETTE["steel_dark"])
    for dx in (-5.0, -2.0, 2.0, 5.0):
        add_capsule(m, (dx, 0.0, -4.0), (dx, 3.9, -4.0), 0.15, PALETTE["steel"], 6)
    _prop_train_car(m, (0.0, 0.0, -1.0)); _prop_train_car(m, (5.0, 0.0, -1.0))
    _prop_bench(m, (-3.0, 0.0, 0.5)); _prop_bench(m, (-1.0, 0.0, 0.5))
    _prop_bench(m, (1.0, 0.0, 0.5))
    _prop_lamp(m, (3.5, 0.0, 0.5)); _prop_lamp(m, (-3.5, 0.0, 0.5))
    _prop_crate(m, (4.0, 0.0, 2.0)); _prop_sign(m, (0.0, 0.0, 2.5))
    _prop_marble_statue(m, (-4.5, 0.0, 2.0))

def _w_farm(m, t):
    _ground(m, PALETTE["grass"])
    _prop_building(m, (0.0, 0.0, -7.0), (4.0, 3.0, 3.0), PALETTE["crimson"])
    add_pyramid(m, (0.0, 3.0, -7.0), 4.2, 1.5, PALETTE["wood_dark"])
    _prop_windmill(m, (-4.0, 0.0, -4.0))
    _prop_haystack(m, (3.0, 0.0, 0.5)); _prop_haystack(m, (4.0, 0.0, 1.0))
    _prop_hay_bale(m, (-2.0, 0.0, 1.0)); _prop_hay_bale(m, (-3.2, 0.0, 1.2))
    _prop_fence(m, (-4.0, 0.0, 2.5), 3.0); _prop_fence(m, (0.0, 0.0, 2.5), 3.0)
    _prop_horse(m, (2.0, 0.0, -2.0), rot_y=0.4); _prop_well(m, (-1.5, 0.0, -2.0))

def _w_city_night(m, t):
    _ground(m, PALETTE["ink"])
    for i, x in enumerate((-4.0, -1.5, 1.5, 4.0)):
        _prop_building(m, (x, 0.0, -7.0 - i * 1.2), (1.8, 4.0 + i * 0.8, 1.8),
                       [PALETTE["steel_dark"], PALETTE["steel"], PALETTE["steel_dark"], PALETTE["steel"]][i])
    _prop_street_lamp(m, (-2.5, 0.0, 0.0)); _prop_street_lamp(m, (2.5, 0.0, 0.0))
    _prop_car(m, (-3.0, 0.0, 1.5), rot_y=0.2)
    _prop_car(m, (2.0, 0.0, 2.0), rot_y=-0.3)
    _prop_street_lamp(m, (0.0, 0.0, -2.0)); _prop_bench(m, (-4.0, 0.0, 2.5))
    _prop_sign(m, (3.5, 0.0, 0.5))
    _prop_container_stack(m, (-5.0, 0.0, -3.0))

def _w_palace(m, t):
    _ground(m, PALETTE["marble"])
    _prop_building(m, (0.0, 0.0, -8.0), (8.0, 6.0, 3.0), PALETTE["marble"])
    add_sphere(m, (0.0, 6.0, -8.0), 1.5, PALETTE["gold"], 10, 6)
    add_sphere(m, (-3.0, 6.0, -8.0), 0.9, PALETTE["gold"], 8, 6)
    add_sphere(m, (3.0, 6.0, -8.0), 0.9, PALETTE["gold"], 8, 6)
    for dx in (-3.0, -1.0, 1.0, 3.0):
        _prop_pillar(m, (dx, 0.0, -4.0), 3.5, PALETTE["marble"])
    for i, dz in enumerate((0.0, 0.3, 0.6)):
        add_box(m, (0.0, 0.15 + i * 0.15, -3.5 + dz), (6.0 - i * 0.4, 0.3, 0.4), PALETTE["marble"])
    _prop_fountain(m, (0.0, 0.0, 1.5)); _prop_throne(m, (0.0, 0.0, -5.0))
    _prop_garden_tree(m, (-4.5, 0.0, 1.0)); _prop_garden_tree(m, (4.5, 0.0, 1.0))
    _prop_marble_statue(m, (-2.0, 0.0, 3.0)); _prop_marble_statue(m, (2.0, 0.0, 3.0))
    _prop_bench(m, (-3.5, 0.0, 3.5))

def _w_mine(m, t):
    _ground(m, PALETTE["rock_dark"])
    add_box(m, (0.0, 0.0, -7.0), (5.0, 3.5, 0.5), PALETTE["rock_dark"])
    _prop_mine_support(m, (-1.5, 0.0, -6.4)); _prop_mine_support(m, (0.0, 0.0, -6.4))
    _prop_mine_support(m, (1.5, 0.0, -6.4))
    _prop_mine_rail(m, (-1.0, 0.0, -4.0), 4.0)
    _prop_mine_cart(m, (1.5, 0.0, -4.0))
    _prop_rock(m, (-3.0, 0.3, 0.5), 0.5); _prop_rock(m, (3.0, 0.4, -1.0), 0.6)
    _prop_rock(m, (-2.0, 0.25, 2.0), 0.4)
    _prop_crate_stack(m, (3.0, 0.0, 1.5))
    _prop_lamp_post(m, (-1.0, 0.0, -3.0)); _prop_lamp_post(m, (2.5, 0.0, 0.5))

def _w_default(m, t):
    _ground(m, PALETTE["paper"])
    _prop_tree(m, (-3.0, 0.0, -3.0), PALETTE["teal"])
    _prop_tree(m, (3.0, 0.0, -5.0), PALETTE["mustard"])


WORLD_DEFS = {
    "harbor_night": dict(builder=_w_harbor_night,
        sky_top=(0.02, 0.03, 0.08), sky_bot=(0.10, 0.15, 0.28),
        fog=(0.08, 0.11, 0.22), fog_density=0.035, ground="water"),
    "city_day": dict(builder=_w_city_day,
        sky_top=(0.36, 0.62, 0.86), sky_bot=(0.86, 0.91, 0.94),
        fog=(0.84, 0.88, 0.90), fog_density=0.022, ground="paper"),
    "camp": dict(builder=_w_camp,
        sky_top=(0.42, 0.62, 0.85), sky_bot=(0.88, 0.92, 0.90),
        fog=(0.80, 0.86, 0.85), fog_density=0.020, ground="grass"),
    "default": dict(builder=_w_default,
        sky_top=(0.36, 0.62, 0.86), sky_bot=(0.86, 0.91, 0.94),
        fog=(0.84, 0.88, 0.90), fog_density=0.022, ground="paper"),
    "desert": dict(builder=_w_desert,
        sky_top=(0.55, 0.78, 0.95), sky_bot=(0.98, 0.92, 0.78),
        fog=(0.90, 0.82, 0.62), fog_density=0.015, ground="sand"),
    "battlefield": dict(builder=_w_battlefield,
        sky_top=(0.45, 0.55, 0.65), sky_bot=(0.75, 0.72, 0.68),
        fog=(0.55, 0.52, 0.48), fog_density=0.030, ground="mud"),
    "ocean_ship_deck": dict(builder=_w_ocean_ship_deck,
        sky_top=(0.30, 0.55, 0.85), sky_bot=(0.65, 0.82, 0.95),
        fog=(0.55, 0.70, 0.85), fog_density=0.020, ground="water"),
    "castle": dict(builder=_w_castle,
        sky_top=(0.35, 0.55, 0.80), sky_bot=(0.80, 0.88, 0.92),
        fog=(0.72, 0.80, 0.88), fog_density=0.018, ground="grass_dark"),
    "pyramid_site": dict(builder=_w_pyramid_site,
        sky_top=(0.50, 0.72, 0.92), sky_bot=(0.98, 0.88, 0.68),
        fog=(0.92, 0.82, 0.60), fog_density=0.015, ground="sand"),
    "medieval_village": dict(builder=_w_medieval_village,
        sky_top=(0.42, 0.62, 0.85), sky_bot=(0.85, 0.88, 0.85),
        fog=(0.78, 0.82, 0.80), fog_density=0.020, ground="grass"),
    "wwii_trench": dict(builder=_w_wwii_trench,
        sky_top=(0.42, 0.50, 0.55), sky_bot=(0.72, 0.68, 0.60),
        fog=(0.55, 0.52, 0.45), fog_density=0.040, ground="mud"),
    "prison": dict(builder=_w_prison,
        sky_top=(0.20, 0.22, 0.28), sky_bot=(0.45, 0.42, 0.40),
        fog=(0.35, 0.33, 0.32), fog_density=0.035, ground="stone_dark"),
    "airport": dict(builder=_w_airport,
        sky_top=(0.45, 0.65, 0.88), sky_bot=(0.88, 0.90, 0.92),
        fog=(0.82, 0.86, 0.88), fog_density=0.015, ground="stone_dark"),
    "mountain": dict(builder=_w_mountain,
        sky_top=(0.42, 0.60, 0.85), sky_bot=(0.82, 0.86, 0.88),
        fog=(0.75, 0.80, 0.85), fog_density=0.025, ground="grass_dark"),
    "snow": dict(builder=_w_snow,
        sky_top=(0.70, 0.78, 0.88), sky_bot=(0.94, 0.95, 0.96),
        fog=(0.92, 0.94, 0.96), fog_density=0.030, ground="snow"),
    "jungle": dict(builder=_w_jungle,
        sky_top=(0.35, 0.55, 0.50), sky_bot=(0.55, 0.70, 0.55),
        fog=(0.40, 0.55, 0.40), fog_density=0.045, ground="jungle_dark"),
    "courtroom": dict(builder=_w_courtroom,
        sky_top=(0.30, 0.20, 0.15), sky_bot=(0.55, 0.40, 0.28),
        fog=(0.45, 0.32, 0.22), fog_density=0.025, ground="wood_dark"),
    "lab": dict(builder=_w_lab,
        sky_top=(0.90, 0.92, 0.94), sky_bot=(0.96, 0.96, 0.98),
        fog=(0.92, 0.94, 0.96), fog_density=0.010, ground="paper"),
    "space_station": dict(builder=_w_space_station,
        sky_top=(0.02, 0.02, 0.05), sky_bot=(0.10, 0.12, 0.20),
        fog=(0.05, 0.06, 0.10), fog_density=0.020, ground="steel_dark"),
    "train_station": dict(builder=_w_train_station,
        sky_top=(0.35, 0.40, 0.50), sky_bot=(0.60, 0.62, 0.65),
        fog=(0.50, 0.50, 0.55), fog_density=0.025, ground="stone_dark"),
    "farm": dict(builder=_w_farm,
        sky_top=(0.42, 0.62, 0.85), sky_bot=(0.88, 0.92, 0.90),
        fog=(0.80, 0.86, 0.85), fog_density=0.015, ground="grass"),
    "city_night": dict(builder=_w_city_night,
        sky_top=(0.02, 0.03, 0.10), sky_bot=(0.15, 0.18, 0.30),
        fog=(0.10, 0.12, 0.22), fog_density=0.030, ground="ink"),
    "palace": dict(builder=_w_palace,
        sky_top=(0.55, 0.72, 0.95), sky_bot=(0.95, 0.90, 0.78),
        fog=(0.90, 0.88, 0.78), fog_density=0.015, ground="marble"),
    "mine": dict(builder=_w_mine,
        sky_top=(0.15, 0.18, 0.20), sky_bot=(0.35, 0.35, 0.32),
        fog=(0.22, 0.22, 0.20), fog_density=0.050, ground="rock_dark"),
}

PROP_LIB = {
    "ship": _prop_ship, "boat": _prop_boat,
    "lamp": _prop_lamp, "street_lamp": _prop_street_lamp, "lamp_post": _prop_lamp_post,
    "truck": _prop_truck, "car": _prop_car, "bus": _prop_bus,
    "train_car": _prop_train_car, "wagon": _prop_wagon,
    "tank": _prop_tank, "plane": _prop_plane, "cannon": _prop_cannon,
    "horse": _prop_horse, "mine_cart": _prop_mine_cart,
    "tree": _prop_tree, "pine": _prop_pine, "palm": _prop_palm,
    "cactus": _prop_cactus, "garden_tree": _prop_garden_tree,
    "rock": _prop_rock, "tent": _prop_tent, "campfire": _prop_campfire,
    "flagpole": _prop_flagpole, "barrel": _prop_barrel,
    "crate": _prop_crate, "crate_stack": _prop_crate_stack,
    "crate_pile": _prop_crate_pile, "sandbag": _prop_sandbag,
    "barbed_wire": _prop_barbed_wire, "barbed_fence": _prop_barbed_fence,
    "fence": _prop_fence,
    "pillar": _prop_pillar, "obelisk": _prop_obelisk,
    "pyramid": _prop_pyramid_small, "sphinx": _prop_sphinx,
    "altar": _prop_altar, "throne": _prop_throne,
    "fountain": _prop_fountain, "marble_statue": _prop_marble_statue,
    "bench": _prop_bench, "pew": _prop_pew, "chair": _prop_chair,
    "desk": _prop_desk, "shelf": _prop_shelf, "bunk": _prop_bunk,
    "cell_door": _prop_cell_door,
    "witness_stand": _prop_witness_stand, "gavel": _prop_gavel,
    "well": _prop_well, "haystack": _prop_haystack,
    "hay_bale": _prop_hay_bale, "windmill": _prop_windmill,
    "console": _prop_console, "screen": _prop_screen,
    "lab_bench": _prop_lab_bench, "flask": _prop_flask,
    "airlock": _prop_airlock, "antenna": _prop_antenna,
    "dome": _prop_dome, "sign": _prop_sign,
    "mine_rail": _prop_mine_rail, "mine_support": _prop_mine_support,
    "container": _prop_shipping_container, "container_stack": _prop_container_stack,
    "runway_lights": _prop_runway_lights, "book": _prop_book,
    "map_table": _prop_map_table, "telescope": _prop_telescope,
    "palm_pot": _prop_palm_pot,
    "building": lambda m, p: _prop_building(m, p, (2.0, 3.0, 2.0), PALETTE["paper"]),
    "wheel": lambda m, p: _prop_cannon(m, p),
    "box": lambda m, p: _prop_crate(m, p),
}

_world_cache = {}

def _get_cached_world(name, t):
    if name not in _world_cache:
        meta = WORLD_DEFS.get(name) or WORLD_DEFS["default"]
        m = Mesh()
        meta["builder"](m, t)
        _world_cache[name] = m
    return _world_cache[name]

def build_world(name, t=0.0, extra_props=None):
    base = _get_cached_world(name, t)
    if not extra_props:
        return base
    m = Mesh()
    m.verts = list(base.verts)
    m.faces = list(base.faces)
    m.colors = list(base.colors)
    for i, prop_name in enumerate(extra_props):
        fn = PROP_LIB.get(prop_name)
        if fn:
            fn(m, (4.5 + (i % 4) * 1.5, 0.0, 2.5 + (i // 4) * 1.0))
    return m

def world_meta(name):
    return WORLD_DEFS.get(name) or WORLD_DEFS["default"]

def list_worlds():
    return sorted(WORLD_DEFS.keys())

def list_props():
    return sorted(PROP_LIB.keys())

def clear_world_cache():
    _world_cache.clear()
