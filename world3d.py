"""
Part 2a of the 3D engine: procedural 3D worlds (kind x time of day), lighting and sky.
Kinds: deck, beach, town, field, hall.   Time of day: day, sunset, dawn, night.
Characters stand around the origin; the backdrop is behind them (+Y), the camera looks along +Y.
"""
import bpy, math, random
from mathutils import Vector
import char3d as C

KINDS = ["deck", "beach", "town", "field", "hall"]
TODS = ["day", "sunset", "dawn", "night"]


def _mat(name, hexcol, rough=0.8, emission=0.0, metallic=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*C.lin(hexcol), 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    if emission:
        b.inputs["Emission Color"].default_value = (*C.lin(hexcol), 1)
        b.inputs["Emission Strength"].default_value = emission
    return m


def _obj(o, m, loc, scale=(1, 1, 1), rot=(0, 0, 0)):
    o.location, o.scale, o.rotation_euler = loc, scale, rot
    if m:
        o.data.materials.append(m)
    return o


def box(m, loc, size, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1)
    return _obj(bpy.context.object, m, loc, size, rot)


def cylinder(m, loc, r, h, rot=(0, 0, 0), verts=24):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=h)
    o = bpy.context.object
    o.location, o.rotation_euler = loc, rot
    o.data.materials.append(m)
    C._smooth(o)
    return o


def ball(m, loc, r, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=r)
    o = bpy.context.object
    o.location, o.scale = loc, scale
    o.data.materials.append(m)
    C._smooth(o)
    return o


def cone(m, loc, r1, r2, h, verts=24, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=h)
    o = bpy.context.object
    o.location, o.rotation_euler = loc, rot
    o.data.materials.append(m)
    return o


def plane(m, loc, size, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_plane_add(size=1)
    return _obj(bpy.context.object, m, loc, (size[0], size[1], 1), rot)


# ------------------------------------------------------------------ sky + lights
TOD = {   # sun elevation, azimuth, sun colour, sun energy, sky strength, fill colour, fill energy
    "day": (52, 35, "#fff4e0", 3.4, 1.0, "#bcd8ff", 120),
    "sunset": (7, 70, "#ff9a4a", 4.0, 0.9, "#ffb0a0", 160),
    "dawn": (5, -60, "#ffb8a8", 3.0, 0.85, "#c8b0ff", 140),
    "night": (-25, 40, "#9db8ff", 1.0, 0.12, "#6a7cff", 260),
}


def sky_and_lights(tod):
    sc = bpy.context.scene
    el, az, scol, sen, sky, fcol, fen = TOD.get(tod, TOD["day"])
    w = bpy.data.worlds.new("sky")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sk = nt.nodes.new("ShaderNodeTexSky")
    try:
        sk.sky_type = "NISHITA"
        sk.sun_elevation = math.radians(max(el, -5) if tod != "night" else -8)
        sk.sun_rotation = math.radians(az)
        sk.air_density = 1.6
        sk.dust_density = 1.2
    except Exception:
        pass
    hs = nt.nodes.new("ShaderNodeHueSaturation")
    hs.inputs["Saturation"].default_value = 1.35
    nt.links.new(sk.outputs["Color"], hs.inputs["Color"])
    nt.links.new(hs.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = sky
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    bpy.ops.object.light_add(type="SUN")
    sun = bpy.context.object
    sun.rotation_euler = (math.radians(90 - max(el, 12)), 0, math.radians(az + 180))
    sun.data.color = C.lin(scol)
    sun.data.energy = sen
    sun.data.angle = math.radians(4)
    bpy.ops.object.light_add(type="AREA", location=(-3, -7, 5))      # soft fill from the camera side
    f = bpy.context.object
    f.data.color = C.lin(fcol)
    f.data.energy = fen
    f.data.size = 8
    f.rotation_euler = (math.radians(70), 0, math.radians(-20))
    return sun


# ------------------------------------------------------------------ ground helpers
def planks(rng, x0, x1, y0, y1, colors, width=0.42, gap=0.012):
    mats = [_mat(f"plank{i}", c, 0.85) for i, c in enumerate(colors)]
    x = x0
    i = 0
    while x < x1:
        o = box(mats[rng.randrange(len(mats))], (x + width / 2, (y0 + y1) / 2, -0.03), (width - gap, y1 - y0, 0.06))
        x += width
        i += 1


def tiles(rng, x0, x1, y0, y1, c1, c2, size=1.0):
    m1, m2 = _mat("tile1", c1, 0.8), _mat("tile2", c2, 0.8)
    x, ix = x0, 0
    while x < x1:
        y, iy = y0, 0
        while y < y1:
            box(m1 if (ix + iy) % 2 == 0 else m2, (x + size / 2, y + size / 2, -0.03), (size - 0.02, size - 0.02, 0.06))
            y += size
            iy += 1
        x += size
        ix += 1


def sea(y0=7, y1=60, z=-0.4, col="#1f8fbf"):
    m = _mat("sea", col, 0.12)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.0
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.15
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    plane(m, (0, (y0 + y1) / 2, z), (200, y1 - y0))


def clouds(rng, n=7, y=40, tod="day"):
    col = {"day": "#ffffff", "sunset": "#ffb59a", "dawn": "#ffcfd0", "night": "#6c7aa0"}[tod]
    m = _mat("cloud", col, 1.0)
    for _ in range(n):
        cx, cz = rng.uniform(-30, 30), rng.uniform(9, 17)
        for k in range(rng.randint(4, 6)):
            ball(m, (cx + k * 2.2, y + rng.uniform(-2, 2), cz + rng.uniform(-0.6, 0.6)), rng.uniform(1.8, 3.0), (1.3, 0.8, 0.7))


def rock_pillars(rng, y=34, tod="day"):
    """Floating-island style rock pillars with green tops far away (like the reference world)."""
    rock = _mat("rock", "#c9a37a" if tod != "night" else "#5b5a78", 0.9)
    grass = _mat("topgrass", "#4fae4a" if tod != "night" else "#2b5a50", 0.9)
    for i in range(7):
        x = -36 + i * 12 + rng.uniform(-3, 3)
        h = rng.uniform(5, 12)
        cylinder(rock, (x, y + rng.uniform(-5, 6), h / 2 - 0.4), rng.uniform(1.6, 3.0), h)
        ball(grass, (x, y, h - 0.2), 2.4, (1.1, 1.1, 0.5))


def windows(m_glow, items):
    for (x, y, z, w, h, rot) in items:
        plane(m_glow, (x, y, z), (w, h), rot)


# ------------------------------------------------------------------ worlds
def build_world(kind="deck", tod="day", seed=1):
    rng = random.Random(seed)
    sun = sky_and_lights(tod)
    night = tod == "night"
    if kind == "deck":
        planks(rng, -14, 14, -9, 9, ["#9c6b3c", "#a8743f", "#8f5f33", "#b27d48"])
        # rails, masts, sails, ropes
        wood = _mat("woodd", "#5e3a1c", 0.8)
        for x in range(-12, 13, 3):
            box(wood, (x, 9.2, 0.55), (0.18, 0.18, 1.1))
        box(wood, (0, 9.2, 1.12), (26, 0.2, 0.14))
        box(_mat("hull", "#7d3b1d", 0.8), (0, 9.2, 0.35), (26, 0.12, 0.6))
        sail = _mat("sail", "#f3e6c6" if not night else "#8f93b8", 0.95)
        for mx in (-7, 6):
            cylinder(wood, (mx, 6.0, 5.5), 0.22, 11)
            box(sail, (mx, 5.7, 6.2), (5.0, 0.05, 6.0), rot=(0.05, 0, 0.1))
            box(wood, (mx, 6.0, 9.0), (5.4, 0.12, 0.12))
        barrel = _mat("barrel", "#8a5a2b", 0.8)
        band = _mat("band", "#d8b04a", 0.4, metallic=0.6)
        for (bx, by) in ((-6.5, 2.2), (-5.8, 3.0), (6.2, 1.6)):
            cylinder(barrel, (bx, by, 0.5), 0.45, 1.0)
            cylinder(band, (bx, by, 0.3), 0.47, 0.08)
            cylinder(band, (bx, by, 0.7), 0.47, 0.08)
        iron = _mat("iron", "#2b2d33", 0.4, metallic=0.5)
        for cx in (-3.2, 3.8):                                           # cannons on wheels
            cylinder(iron, (cx, 6.4, 0.9), 0.32, 2.2, rot=(math.pi / 2, 0, 0.12))
            for s in (-1, 1):
                cylinder(wood, (cx + s * 0.5, 6.2, 0.5), 0.5, 0.15, rot=(0, math.pi / 2, 0))
        sea(10, 70)
        rock_pillars(rng, 34, tod)
        clouds(rng, 6, 45, tod)
    elif kind == "beach":
        m = _mat("sand", "#e9c98f", 1.0)
        plane(m, (0, 0, -0.02), (120, 40))
        sea(8, 70, z=-0.3, col="#2aa3c9")
        foam = _mat("foam", "#ffffff", 0.9)
        plane(foam, (0, 8.2, -0.01), (120, 1.2))
        trunk = _mat("trunk", "#7a5230", 0.9)
        leaf = _mat("leaf", "#3f9d45", 0.8)
        for (px, py, h) in ((-8, 5, 6.5), (7, 4, 7), (11, 8, 6)):
            cylinder(trunk, (px, py, h / 2), 0.28, h, rot=(0.12, 0, 0))
            for k in range(6):
                a = k * math.pi / 3
                ball(leaf, (px + math.cos(a) * 1.6, py + math.sin(a) * 1.6, h + 0.2), 1.0, (2.0, 0.4, 0.3)).rotation_euler = (0, 0.35, a)
        for (rx, ry) in ((-5, 7), (4, 7.5), (9, 6)):
            ball(_mat("rockb", "#8b8f98", 0.9), (rx, ry, 0.4), 0.9, (1.4, 1, 0.7))
        rock_pillars(rng, 38, tod)
        clouds(rng, 5, 45, tod)
    elif kind == "town":
        tiles(rng, -14, 14, -9, 12, "#a6a29a", "#9a968e", 1.2)
        wall_cols = ["#e8c9a0", "#d9a07a", "#c98f8f", "#a9c2d9", "#e3d48f"]
        roof = _mat("roofm", "#8e3a2b", 0.8)
        glow = _mat("windowglow", "#ffd47a", 0.4, emission=(6 if night else 0.6))
        dark = _mat("windowdark", "#2c3d58", 0.3)
        for side in (-1, 1):
            for i in range(4):
                x = side * (6.5 + rng.uniform(0, 1.0))
                y = 3 + i * 5.2
                h = rng.uniform(5, 8)
                box(_mat(f"wall{side}{i}", wall_cols[rng.randrange(5)], 0.9), (x, y, h / 2), (4.5, 4.6, h))
                cone(roof, (x, y, h + 1.0), 3.6, 0.2, 2.0, verts=4, rot=(0, 0, math.pi / 4))
                for wz in (1.8, 4.0):
                    for wy in (-1.3, 1.3):
                        plane(glow if rng.random() < (0.75 if night else 0.3) else dark, (x - side * 2.27, y + wy, wz), (0.8, 1.1),
                              rot=(math.pi / 2, 0, math.pi / 2))
        box(_mat("backwall", "#d6b98f", 0.9), (0, 19, 5), (30, 1, 10))
        post = _mat("lamp", "#2a2a30", 0.5, metallic=0.5)
        for lx in (-4.2, 4.2):
            cylinder(post, (lx, 3, 1.6), 0.07, 3.2)
            ball(_mat("lampglow", "#fff0b0", 0.3, emission=(10 if night else 1.5)), (lx, 3, 3.3), 0.22)
        clouds(rng, 5, 50, tod)
    elif kind == "field":
        plane(_mat("grassg", "#5fb04c", 1.0), (0, 10, -0.02), (200, 80))
        hill = _mat("hill", "#4a9a45", 1.0)
        for i in range(6):
            ball(hill, (-40 + i * 16 + rng.uniform(-4, 4), 36, -2), rng.uniform(8, 14), (1.8, 1, 0.8))
        trunk = _mat("trunkf", "#6d4727", 0.9)
        leaf = _mat("leaff", "#2f8a3d", 0.9)
        for (tx, ty) in ((-9, 6), (8, 9), (-12, 14), (13, 4), (3, 16)):
            cylinder(trunk, (tx, ty, 1.6), 0.35, 3.2)
            for k in range(3):
                ball(leaf, (tx + rng.uniform(-0.5, 0.5), ty + rng.uniform(-0.5, 0.5), 3.8 + k * 0.7), 1.7 - k * 0.3)
        clouds(rng, 6, 45, tod)
    elif kind == "hall":
        tiles(rng, -10, 10, -9, 14, "#cfc7b8", "#8f8878", 1.5)
        wall = _mat("hallwall", "#b8a58a", 0.9)
        box(wall, (0, 14, 5), (22, 0.6, 10))
        box(wall, (-10, 3, 5), (0.6, 24, 10))
        box(wall, (10, 3, 5), (0.6, 24, 10))
        glow = _mat("hallglow", "#ffe2a8", 0.3, emission=(4 if night else 9))
        for wx in (-5, 0, 5):
            plane(glow, (wx, 13.65, 4.5), (2.0, 5), rot=(math.pi / 2, 0, 0))
        stone = _mat("column", "#d8d0c2", 0.8)
        for cx in (-7, 7):
            for cy in (2, 8):
                cylinder(stone, (cx, cy, 4), 0.55, 8)
        banner = _mat("banner", "#b01c2b", 0.8)
        for bx in (-2.5, 2.5):
            box(banner, (bx, 13.6, 6.5), (1.2, 0.05, 3.2))
    return sun
