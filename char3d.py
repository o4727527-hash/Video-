"""
Part 1 of the 3D engine: stickman characters with a joint hierarchy and procedural animation (Blender / bpy).
Characters face -Y (towards the default camera). Forward swing of a limb = positive 'fwd' in pose() below.
No armature: every limb is a cylinder parented to a joint Empty, so rotating the Empty bends the limb. Robust, fast.
"""
import bpy, math
from mathutils import Vector

_MATS = {}
HATS = {"none", "bandana", "tricorn", "cap", "helmet", "top_hat", "crown"}
ACTIONS = ["idle", "walk", "run", "panic", "point", "gesture", "carry", "cheer", "shock", "laugh", "flung", "talk"]
EXPRESSIONS = ["neutral", "happy", "grin", "laugh", "angry", "scared", "shock", "smug", "sad", "worried"]
# expression -> (brow tilt, mouth kind, eye kind)
EXPR = {
    "neutral": (0.0, "flat", "dot"), "happy": (0.15, "smile", "dot"), "grin": (0.2, "grin", "dot"),
    "laugh": (0.2, "open", "arc"), "angry": (-0.5, "grit", "dot"), "scared": (0.5, "open", "wide"),
    "shock": (0.6, "o", "wide"), "smug": (-0.2, "smirk", "half"), "sad": (0.4, "frown", "dot"),
    "worried": (0.35, "frown", "wide"),
}


def lin(hexcol, default=(1, 1, 1)):
    try:
        h = hexcol.lstrip("#")
        return tuple(((int(h[i:i + 2], 16) / 255) ** 2.2) for i in (0, 2, 4))
    except Exception:
        return default


def material(key, color, rough=0.55, stripe=None):
    k = (key, tuple(round(c, 3) for c in color), stripe and tuple(round(c, 3) for c in stripe))
    if k in _MATS:
        return _MATS[k]
    m = bpy.data.materials.new(str(key))
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = rough
    b.inputs["Base Color"].default_value = (*color, 1)
    if stripe:                                                       # horizontal bands (striped shirt)
        tc = nt.nodes.new("ShaderNodeTexCoord")
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.wave_type = "BANDS"
        wv.bands_direction = "Z"
        wv.inputs["Scale"].default_value = 5.0
        wv.inputs["Distortion"].default_value = 0.0
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.interpolation = "CONSTANT"
        ramp.color_ramp.elements[0].color = (*color, 1)
        ramp.color_ramp.elements[1].position = 0.5
        ramp.color_ramp.elements[1].color = (*stripe, 1)
        nt.links.new(tc.outputs["Generated"], wv.inputs["Vector"])
        nt.links.new(wv.outputs["Color"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], b.inputs["Base Color"])
    _MATS[k] = m
    return m


def _smooth(o):
    for p in o.data.polygons:
        p.use_smooth = True


def empty(name, parent, loc=(0, 0, 0)):
    o = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(o)
    o.parent = parent
    o.location = loc
    return o


def sphere(name, parent, loc, r, m, scale=(1, 1, 1), seg=32):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, radius=r, location=(0, 0, 0))
    o = bpy.context.object
    o.name = name
    o.scale = scale
    o.data.materials.append(m)
    _smooth(o)
    o.parent = parent
    o.location = loc
    return o


def cyl(name, parent, loc, r, depth, m, rot=(0, 0, 0), verts=16):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=(0, 0, 0))
    o = bpy.context.object
    o.name = name
    o.data.materials.append(m)
    _smooth(o)
    o.parent = parent
    o.location = loc
    o.rotation_euler = rot
    return o


def limb(name, parent, length, r, m):
    return cyl(name, parent, (0, 0, -length / 2), r, length, m)


def _mouth_curve(name, parent, loc, kind, w, mat_black):
    pts = 9
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 0.012
    sp = cu.splines.new("POLY")
    sp.points.add(pts - 1)
    k = {"smile": 0.07, "frown": -0.07, "flat": 0.0, "smirk": 0.04}.get(kind, 0.0)
    for i in range(pts):
        x = -w + 2 * w * i / (pts - 1)
        u = x / w
        z = k * (u * u) + (0.03 * u if kind == "smirk" else 0.0)
        sp.points[i].co = (x, 0, z, 1)
    o = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(o)
    o.data.materials.append(mat_black)
    o.parent = parent
    o.location = loc
    return o


def _hat(parent, kind, col, r):
    """Positions are relative to the head pivot (skull centre is at z = r)."""
    m = material("hat", col, 0.6)
    o = []
    if kind == "bandana":
        o.append(sphere("hat", parent, (0, 0, r * 1.58), r * 1.04, m, (1, 1, 0.5)))
        o.append(sphere("knot", parent, (r * 0.98, r * 0.25, r * 1.3), r * 0.2, m, (1, 1, 0.8)))
    elif kind == "tricorn":
        o.append(cyl("brim", parent, (0, 0, r * 1.72), r * 1.7, r * 0.1, m))
        o.append(cyl("crown", parent, (0, 0, r * 2.0), r * 0.8, r * 0.7, m))
        o.append(sphere("skull_emblem", parent, (0, -r * 0.82, r * 2.0), r * 0.14, material("white", (0.95, 0.95, 0.95)), (1, 0.3, 1)))
    elif kind == "cap":
        o.append(sphere("hat", parent, (0, 0, r * 1.56), r * 1.04, m, (1, 1, 0.5)))
        o.append(cyl("peak", parent, (0, -r * 0.98, r * 1.5), r * 0.55, r * 0.07, m))
    elif kind == "helmet":
        o.append(sphere("hat", parent, (0, 0, r * 1.4), r * 1.08, m, (1, 1, 0.75)))
    elif kind == "top_hat":
        o.append(cyl("brim", parent, (0, 0, r * 1.8), r * 1.35, r * 0.08, m))
        o.append(cyl("crown", parent, (0, 0, r * 2.45), r * 0.75, r * 1.3, m))
    elif kind == "crown":
        bpy.ops.mesh.primitive_cone_add(vertices=5, radius1=r * 0.8, radius2=r * 0.55, depth=r * 0.7, location=(0, 0, 0))
        c = bpy.context.object
        c.data.materials.append(material("gold", (1.0, 0.7, 0.1), 0.3))
        c.parent = parent
        c.location = (0, 0, r * 2.1)
        o.append(c)
    return o


def build_character(look, loc=(0, 0, 0), yaw=0.0, scale=1.0, expression="neutral", prop="none", phase=0.0, name="c"):
    """look: dict(hat, hat_color, body_color, stripe_color, skin)"""
    white = material("skin_" + look.get("skin", "#ffffff"), lin(look.get("skin", "#fbf8f4")), 0.55)
    black = material("ink", (0.02, 0.02, 0.02), 0.5)
    body_m = material("body", lin(look.get("body_color", "#ffffff")), 0.6,
                      lin(look["stripe_color"]) if look.get("stripe_color") else None)
    root = empty(name + "_root", None, loc)
    root.rotation_euler = (0, 0, math.radians(yaw))
    root.scale = (scale, scale, scale)
    LEG, TORSO, HR = 0.34, 0.5, 0.32
    hip = empty(name + "_hip", root, (0, 0, LEG * 2))
    sphere(name + "_torso", hip, (0, 0, TORSO * 0.52), 0.5, body_m, (0.34, 0.28, TORSO * 1.12))
    chest = empty(name + "_chest", hip, (0, 0, TORSO - 0.04))
    head = empty(name + "_head", chest, (0, 0, 0.04))
    sphere(name + "_skull", head, (0, 0, HR), HR, white)
    # face
    brows, eyes, pupils = [], [], []
    bt, mk, ek = EXPR.get(expression, EXPR["neutral"])
    for s in (-1, 1):
        ex, ez = s * HR * 0.38, HR * 1.06
        ey = -math.sqrt(max(HR * HR - ex * ex - (ez - HR) ** 2, 0.001)) + 0.005
        rad = HR * {"wide": 0.21, "dot": 0.16, "half": 0.16, "arc": 0.16}.get(ek, 0.16)
        if ek == "arc":                                                   # eyes squeezed shut (laughing)
            e = sphere(name + "_eye", head, (ex, ey, ez), rad, black, (1.0, 0.3, 0.14))
            eyes.append(e)
        else:
            e = sphere(name + "_eye", head, (ex, ey, ez), rad, material("eyewhite", (1, 1, 1), 0.3), (1, 0.4, 1))
            eyes.append(e)
            p = sphere(name + "_pupil", head, (ex + s * rad * 0.1, ey - rad * 0.33, ez), rad * (0.62 if ek == "wide" else 0.5), black, (1, 0.5, 1))
            pupils.append(p)
        br = cyl(name + "_brow", head, (ex, ey - 0.005, ez + HR * 0.24), 0.012, HR * 0.42, black)
        br.rotation_euler = (0, math.pi / 2 + s * bt, 0)
        brows.append(br)
        if ek == "half":
            sphere(name + "_lid", head, (ex, ey - 0.004, ez + rad * 0.5), rad * 1.05, white, (1, 0.45, 0.55))
    mouth_loc = (0, -math.sqrt(max(HR * HR - (HR * 0.35) ** 2, 0.001)) + 0.004, HR * 0.55)
    mouth = None
    if mk in ("smile", "frown", "flat", "smirk"):
        mouth = _mouth_curve(name + "_mouth", head, mouth_loc, mk, HR * 0.28, black)
    else:
        dark = material("mouthdark", (0.25, 0.03, 0.03), 0.5)
        sz = {"open": (0.2, 0.14), "o": (0.1, 0.12), "grin": (0.24, 0.1), "grit": (0.22, 0.07)}.get(mk, (0.15, 0.1))
        mouth = sphere(name + "_mouth", head, (mouth_loc[0], mouth_loc[1], mouth_loc[2]), HR, dark, (sz[0], 0.12, sz[1]), seg=16)
        if mk in ("grin", "grit"):
            mouth.data.materials[0] = material("teeth", (0.96, 0.96, 0.96), 0.4)
    hat_parts = []
    hk = look.get("hat", "none")
    if hk in HATS and hk != "none":
        hat_parts = _hat(head, hk, lin(look.get("hat_color", "#cc2222")), HR)
    # arms
    J = {}
    for side, sx in (("R", 1), ("L", -1)):
        sh = empty(f"{name}_sh{side}", chest, (sx * 0.2, 0, -0.05))
        limb(f"{name}_upper{side}", sh, 0.28, 0.026, black)
        el = empty(f"{name}_el{side}", sh, (0, 0, -0.28))
        limb(f"{name}_fore{side}", el, 0.28, 0.026, black)
        hand = empty(f"{name}_hand{side}", el, (0, 0, -0.28))
        sphere(f"{name}_palm{side}", hand, (0, 0, 0), 0.05, black)
        J["sh" + side], J["el" + side], J["hand" + side] = sh, el, hand
    for side, sx in (("R", 1), ("L", -1)):
        hp = empty(f"{name}_hp{side}", hip, (sx * 0.09, 0, 0))
        limb(f"{name}_thigh{side}", hp, LEG, 0.03, black)
        kn = empty(f"{name}_kn{side}", hp, (0, 0, -LEG))
        limb(f"{name}_shin{side}", kn, LEG, 0.03, black)
        sphere(f"{name}_foot{side}", kn, (0, -0.05, -LEG + 0.03), 0.06, black, (0.9, 1.7, 0.6))
        J["hp" + side], J["kn" + side] = hp, kn
    eye_z = [e.scale.z for e in eyes]
    mouth_base_z = mouth.scale.z if mouth is not None else 1.0
    ch = dict(name=name, eye_z=eye_z, mouth_base_z=mouth_base_z, root=root, hip=hip, chest=chest, head=head, j=J, mouth=mouth, mouth_kind=mk, eyes=eyes,
              phase=phase, leg=LEG, base_hip_z=LEG * 2, scale=scale, loc=Vector(loc))
    if prop and prop != "none":
        _prop(ch, prop)
    return ch


def _prop(ch, kind):
    hand = ch["j"]["handR"]
    black = material("prop_black", (0.05, 0.05, 0.06), 0.35)
    wood = material("prop_wood", lin("#7a4a1d"), 0.7)
    if kind == "cannonball":
        sphere("cball", hand, (0, 0, -0.07), 0.09, black)
    elif kind == "torch":
        cyl("torch", hand, (0, 0, 0.1), 0.02, 0.4, wood)
        fl = sphere("flame", hand, (0, 0, 0.36), 0.08, material("fire", (1, 0.45, 0.05), 0.3), (1, 1, 1.5))
        fl.data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Emission Color"].default_value = (1, 0.45, 0.05, 1)
        fl.data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 6.0
    elif kind == "sword":
        cyl("blade", hand, (0, 0, 0.32), 0.012, 0.6, material("steel", (0.75, 0.78, 0.85), 0.25), verts=8)
        cyl("guard", hand, (0, 0, 0.02), 0.012, 0.18, wood, rot=(0, math.pi / 2, 0), verts=8)
    elif kind == "flag":
        cyl("pole", hand, (0, 0, 0.3), 0.015, 0.9, wood)
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, 0))
        f = bpy.context.object
        f.scale = (0.01, 0.34, 0.22)
        f.data.materials.append(material("flag", lin("#d93030"), 0.6))
        f.parent = hand
        f.location = (0, 0.17, 0.6)
    elif kind == "scroll":
        cyl("scroll", hand, (0, 0, 0), 0.05, 0.22, material("paper", lin("#f2e6c0"), 0.8), rot=(0, math.pi / 2, 0))


def _set(j, fwd=0.0, side=0.0, twist=0.0):
    j.rotation_euler = (-fwd, -side, twist)


def pose(ch, action, t, extra_phase=0.0):
    """Sets every joint for 'action' at time t (seconds). Positive fwd = swing forward (toward -Y)."""
    J, ph = ch["j"], ch["phase"] + extra_phase
    s, pi = math.sin, math.pi
    hipz, lean, spin, jit = ch["base_hip_z"], 0.0, 0.0, 0.0
    bob = 0.008 * s(2 * pi * 0.9 * t + ph)
    aR = [0.12 + 0.05 * s(2 * pi * 0.7 * t + ph), 0.25, 0.15]       # fwd, bend, side
    aL = [-0.12 - 0.05 * s(2 * pi * 0.7 * t + ph + 1), 0.25, -0.15]
    lR = [0.05, 0.0]
    lL = [-0.05, 0.0]
    headtilt, talk, hop, dz = 0.0, False, 0.0, 0.0
    if action in ("walk", "run"):
        f = 1.9 if action == "walk" else 3.0
        amp = 0.55 if action == "walk" else 0.95
        k = s(2 * pi * f * t + ph)
        lR = [amp * k, max(0.0, -k) * 0.9 * (1 if action == "walk" else 1.3)]
        lL = [-amp * k, max(0.0, k) * 0.9 * (1 if action == "walk" else 1.3)]
        aR = [-amp * 0.9 * k, 0.5, 0.12]
        aL = [amp * 0.9 * k, 0.5, -0.12]
        bob = abs(math.cos(2 * pi * f * t + ph)) * (0.03 if action == "walk" else 0.07)
        lean = 0.05 if action == "walk" else 0.25
    elif action == "panic":
        j = s(2 * pi * 9 * t + ph)
        aR = [pi - 0.35 + 0.35 * j, 0.4, 0.3]
        aL = [pi - 0.35 - 0.35 * j, 0.4, -0.3]
        lR = [0.25 * j, 0.3]
        lL = [-0.25 * j, 0.3]
        jit, bob, talk = 0.012, 0.03 * abs(j), True
        lean = 0.1 * j
    elif action == "point":
        aR = [1.5 + 0.04 * s(5 * t), 0.05, 0.1]
        lean, headtilt = 0.05, -0.15
    elif action == "gesture":
        aR = [1.1 + 0.45 * s(2 * pi * 1.4 * t + ph), 1.0 + 0.4 * s(2 * pi * 1.4 * t + 1), 0.2]
        aL = [-0.3 - 0.2 * s(2 * pi * 0.9 * t), 0.4, -0.2]
        talk = True
    elif action == "carry":
        aR = [0.85, 1.4, 0.1]
        lean = -0.03
    elif action == "cheer":
        j = s(2 * pi * 3 * t + ph)
        aR = [pi - 0.5 + 0.25 * j, 0.3, 0.35]
        aL = [pi - 0.5 - 0.25 * j, 0.3, -0.35]
        hop, talk = 0.14 * abs(j), True
    elif action == "shock":
        k = min(1.0, t / 0.18)
        k = k * k * (3 - 2 * k)
        aR = [0.3 * k, 0.4, 0.9 * k]
        aL = [0.3 * k, 0.4, -0.9 * k]
        lean = -0.22 * k
        lR = [0.3 * k, 0.1]
        lL = [-0.45 * k, 0.1]
        hop, jit = 0.18 * max(0.0, 1 - t / 0.35), 0.006
    elif action == "laugh":
        j = s(2 * pi * 6 * t + ph)
        bob, lean, headtilt = 0.04 * abs(j), -0.08 + 0.04 * j, -0.25
        aR = [0.5, 1.2, 0.3]
        aL = [-0.3, 0.8, -0.3]
        talk = True
    elif action == "flung":
        spin = 7.0 * t
        dz = max(0.0, 2.2 * t - 3.0 * t * t)
        aR = [2.4 + s(14 * t), 0.6, 0.5]
        aL = [2.4 - s(14 * t), 0.6, -0.5]
        lR = [0.8 + s(11 * t), 0.8]
        lL = [-0.8 - s(11 * t), 0.8]
    elif action == "talk":
        aR = [0.5 + 0.25 * s(2 * pi * 1.1 * t + ph), 0.7, 0.2]
        talk = True
    # apply
    ch["hip"].location = (jit * s(t * 97), jit * s(t * 71), hipz + bob + hop + dz)
    ch["hip"].rotation_euler = (-lean + spin, 0, 0)
    _set(J["shR"], aR[0], aR[2])
    _set(J["elR"], aR[1])
    _set(J["shL"], aL[0], aL[2])
    _set(J["elL"], aL[1])
    _set(J["hpR"], lR[0])
    _set(J["knR"], -lR[1])
    _set(J["hpL"], lL[0])
    _set(J["knL"], -lL[1])
    ch["head"].rotation_euler = (-headtilt + 0.03 * s(t * 2 + ph), 0, 0.04 * s(t * 1.3 + ph))
    # blink + talking mouth
    blink = ((t * 0.33 + ph / 6.28) % 1.0) < 0.04
    for e, z0 in zip(ch["eyes"], ch["eye_z"]):
        e.scale.z = 0.05 if blink else z0
    if ch["mouth"] is not None and talk and ch["mouth_kind"] in ("smile", "flat", "smirk", "open", "grin", "o"):
        if ch["mouth_kind"] in ("open", "o", "grin"):
            ch["mouth"].scale.z = ch["mouth_base_z"] * (0.55 + 0.9 * abs(s(t * 14 + ph)))
