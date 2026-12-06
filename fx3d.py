"""Part 2c: 3D effects (explosion, smoke, fire, sparks, splinters, splash, dust, confetti). Procedural, per-frame."""
import bpy, math, random
from mathutils import Vector
import char3d as C

KINDS = ["explosion", "smoke", "fire", "sparks", "splinters", "splash", "dust", "confetti"]


def _emit(name, hexcol, strength):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*C.lin(hexcol), 1)
    b.inputs["Emission Color"].default_value = (*C.lin(hexcol), 1)
    b.inputs["Emission Strength"].default_value = strength
    return m


def _solid(name, hexcol, rough=0.9):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*C.lin(hexcol), 1)
    b.inputs["Roughness"].default_value = rough
    return m


def _ball(m, r=1.0, seg=16):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=seg // 2, radius=r)
    o = bpy.context.object
    o.data.materials.append(m)
    C._smooth(o)
    return o


def _box(m):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = bpy.context.object
    o.data.materials.append(m)
    return o


class FX:
    def __init__(self, kind, pos, at=0.0, seed=1, size=1.0):
        self.kind, self.pos, self.at, self.size = kind, Vector(pos), at, size
        self.rng = random.Random(seed)
        self.objs, self.light = [], None
        r = self.rng
        k = kind
        if k == "explosion":
            self.dur = 1.3
            self.core = _ball(_emit("fx_core", "#ff6a10", 14))
            self.mid = _ball(_emit("fx_mid", "#ffc830", 20))
            self.hot = _ball(_emit("fx_hot", "#fff6c0", 30))
            smoke_m = _solid("fx_smoke", "#2b2a2a", 1.0)
            self.smoke = [(_ball(smoke_m), r.uniform(0, 6.28), r.uniform(0.4, 1.0), r.uniform(0.7, 1.3)) for _ in range(10)]
            sp = _emit("fx_spark", "#ffd24a", 25)
            self.sparks = [(_ball(sp, 0.05, 8), r.uniform(0, 6.28), r.uniform(0.2, 1.0), r.uniform(2.5, 6.0)) for _ in range(18)]
            bpy.ops.object.light_add(type="POINT")
            self.light = bpy.context.object
            self.light.data.color = (1.0, 0.55, 0.2)
            self.objs = [self.core, self.mid, self.hot] + [o for o, *_ in self.smoke] + [o for o, *_ in self.sparks] + [self.light]
        elif k == "smoke":
            self.dur = 99
            m = _solid("fx_smk", "#8a8a90", 1.0)
            self.puffs = [(_ball(m), i / 9.0, r.uniform(-0.3, 0.3)) for i in range(10)]
            self.objs = [o for o, *_ in self.puffs]
        elif k == "fire":
            self.dur = 99
            outer, inner = _emit("fx_fo", "#ff5a0a", 9), _emit("fx_fi", "#ffd54a", 14)
            self.flames = []
            for i in range(7):
                bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=0.2, radius2=0.0, depth=1.0)
                o = bpy.context.object
                o.data.materials.append(outer if i % 2 == 0 else inner)
                self.flames.append((o, (i - 3) * 0.14, r.uniform(0, 6.28)))
            bpy.ops.object.light_add(type="POINT")
            self.light = bpy.context.object
            self.light.data.color = (1.0, 0.5, 0.15)
            self.objs = [o for o, *_ in self.flames] + [self.light]
        elif k == "sparks":
            self.dur = 1.0
            sp = _emit("fx_sparks", "#ffc83a", 22)
            self.parts = [(_ball(sp, 0.04, 8), r.uniform(-3.14, 0), r.uniform(1.5, 4.0), r.uniform(0, 6.28)) for _ in range(24)]
            self.objs = [o for o, *_ in self.parts]
        elif k == "splinters":
            self.dur = 1.4
            m = _solid("fx_wood", "#a8743a", 0.8)
            self.parts = []
            for _ in range(34):
                o = _box(m)
                o.scale = (r.uniform(0.15, 0.4), 0.03, 0.04)
                self.parts.append((o, r.uniform(-3.14, 0.3), r.uniform(2.0, 6.0), r.uniform(-12, 12), r.uniform(0, 6.28)))
            self.objs = [o for o, *_ in self.parts]
        elif k == "splash":
            self.dur = 1.2
            m = _solid("fx_water", "#bfe6ff", 0.2)
            self.parts = [(_ball(m, 0.06, 8), r.uniform(-2.6, -0.5), r.uniform(1.5, 3.6), r.uniform(0, 6.28)) for _ in range(30)]
            self.ring = _ball(_solid("fx_ring", "#e8f6ff", 0.4), 1.0, 16)
            self.objs = [o for o, *_ in self.parts] + [self.ring]
        elif k == "dust":
            self.dur = 1.4
            m = _solid("fx_dust", "#cdb48a", 1.0)
            self.puffs = [(_ball(m), r.uniform(0, 6.28), r.uniform(0.3, 1.0)) for _ in range(9)]
            self.objs = [o for o, *_ in self.puffs]
        elif k == "confetti":
            self.dur = 99
            cols = ["#ff4d4d", "#4dc3ff", "#ffd83a", "#6cff7a", "#d36bff"]
            self.parts = []
            for i in range(44):
                o = _box(_solid(f"fx_conf{i % 5}", cols[i % 5], 0.7))
                o.scale = (0.08, 0.005, 0.05)
                self.parts.append((o, r.uniform(-1.6, 1.6), r.uniform(0, 1), r.uniform(-9, 9), r.uniform(-0.8, 0.8)))
            self.objs = [o for o, *_ in self.parts]
        self.update(-1.0)

    def _show(self, on):
        for o in self.objs:
            o.hide_render = not on
            o.hide_viewport = not on

    def update(self, t):
        e = t - self.at
        if e < 0 or e > self.dur:
            self._show(False)
            return
        self._show(True)
        P, S, k = self.pos, self.size, self.kind
        p = min(1.0, e / self.dur)
        if k == "explosion":
            r = S * (0.4 + 1.5 * C_ease(min(1, p * 2.2)))
            fade = 1 - p * p
            for o, f in ((self.core, 1.0), (self.mid, 0.68), (self.hot, 0.36)):
                o.location = P
                s = r * f * (fade if f > 0.5 else (1 - p))
                o.scale = (max(s, 0.001),) * 3
            for o, ang, d, sz in self.smoke:
                dist = S * (0.6 + 2.0 * C_ease(p)) * d
                o.location = P + Vector((math.cos(ang) * dist, math.sin(ang) * dist * 0.5, 0.3 + 1.6 * p * d))
                s = S * (0.35 + 0.7 * C_ease(p)) * sz
                o.scale = (max(s, 0.001),) * 3
            for o, ang, d, sp in self.sparks:
                o.location = P + Vector((math.cos(ang) * sp * e * d * S, math.sin(ang) * sp * e * d * S * 0.5, sp * e * 0.6 - 4.0 * e * e))
            self.light.location = P + Vector((0, -1.5, 0.5))
            self.light.data.energy = 9000 * S * max(0.0, 1 - e / 0.45)
        elif k == "smoke":
            for o, q0, dx in self.puffs:
                q = (e * 0.35 + q0) % 1.0
                o.location = P + Vector((dx + math.sin(q * 6 + q0 * 9) * 0.3, 0, q * 3.2 * S))
                o.scale = ((0.18 + 0.6 * q) * S,) * 3
        elif k == "fire":
            for o, dx, ph in self.flames:
                hgt = S * (0.9 + 0.35 * math.sin(e * 12 + ph))
                o.scale = (S, S, hgt)
                o.location = P + Vector((dx * S, 0, hgt / 2))
            self.light.location = P + Vector((0, -0.8, 0.8))
            self.light.data.energy = 900 * S * (0.8 + 0.3 * math.sin(e * 17))
        elif k in ("sparks", "splinters", "splash"):
            for item in self.parts:
                o, ang, sp = item[0], item[1], item[2]
                vx, vz = math.cos(ang) * sp, -math.sin(ang) * sp          # ang in [-pi, 0] -> flies upward
                x = vx * e * S
                z = 0.3 + vz * e * S - 4.9 * e * e
                o.location = P + Vector((x, math.sin(item[-1]) * 0.4 * e, max(z, 0.02)))
                if k == "splinters":
                    o.rotation_euler = (item[3] * e, item[3] * 0.5 * e, item[4] + item[3] * e)
            if k == "splash":
                s_ = S * 2.0 * min(1.0, e / 0.5)
                self.ring.scale = (s_, s_, 0.04)
                self.ring.location = P + Vector((0, 0, 0.03))
        elif k == "dust":
            self.dur = 1.4
            m = _solid("fx_dust", "#cdb48a", 1.0)
            self.puffs = [(_ball(m), r.uniform(0, 6.28), r.uniform(0.3, 1.0)) for _ in range(9)]
            self.objs = [o for o, *_ in self.puffs]
        elif k == "confetti":
            self.dur = 99
            cols = ["#ff4d4d", "#4dc3ff", "#ffd83a", "#6cff7a", "#d36bff"]
            self.parts = []
            for i in range(44):
                o = _box(_solid(f"fx_conf{i % 5}", cols[i % 5], 0.7))
                o.scale = (0.08, 0.005, 0.05)
                self.parts.append((o, r.uniform(-1.6, 1.6), r.uniform(0, 1), r.uniform(-9, 9), r.uniform(-0.8, 0.8)))
            self.objs = [o for o, *_ in self.parts]
        self.update(-1.0)

    def _show(self, on):
        for o in self.objs:
            o.hide_render = not on
            o.hide_viewport = not on

    def update(self, t):
        e = t - self.at
        if e < 0 or e > self.dur:
            self._show(False)
            return
        self._show(True)
        P, S, k = self.pos, self.size, self.kind
        p = min(1.0, e / self.dur)
        if k == "explosion":
            r = S * (0.4 + 1.5 * C_ease(min(1, p * 2.2)))
            fade = 1 - p * p
            for o, f in ((self.core, 1.0), (self.mid, 0.68), (self.hot, 0.36)):
                o.location = P
                s = r * f * (fade if f > 0.5 else (1 - p))
                o.scale = (max(s, 0.001),) * 3
            for o, ang, d, sz in self.smoke:
                dist = S * (0.6 + 2.0 * C_ease(p)) * d
                o.location = P + Vector((math.cos(ang) * dist, math.sin(ang) * dist * 0.5, 0.3 + 1.6 * p * d))
                s = S * (0.35 + 0.7 * C_ease(p)) * sz
                o.scale = (max(s, 0.001),) * 3
            for o, ang, d, sp in self.sparks:
                o.location = P + Vector((math.cos(ang) * sp * e * d * S, math.sin(ang) * sp * e * d * S * 0.5, sp * e * 0.6 - 4.0 * e * e))
            self.light.location = P + Vector((0, -1.5, 0.5))
            self.light.data.energy = 9000 * S * max(0.0, 1 - e / 0.45)
        elif k == "smoke":
            for o, q0, dx in self.puffs:
                q = (e * 0.35 + q0) % 1.0
                o.location = P + Vector((dx + math.sin(q * 6 + q0 * 9) * 0.3, 0, q * 3.2 * S))
                o.scale = ((0.18 + 0.6 * q) * S,) * 3
        elif k == "fire":
            for o, dx, ph in self.flames:
                hgt = S * (0.9 + 0.35 * math.sin(e * 12 + ph))
                o.scale = (S, S, hgt)
                o.location = P + Vector((dx * S, 0, hgt / 2))
            self.light.location = P + Vector((0, -0.8, 0.8))
            self.light.data.energy = 900 * S * (0.8 + 0.3 * math.sin(e * 17))
        elif k in ("sparks", "splinters", "splash"):
            for item in self.parts:
                o, ang, sp = item[0], item[1], item[2]
                px = math.cos(ang) * sp * e * S
                pz = math.sin(ang) * sp * e * S + 0.8 * S - 6.0 * e * e * 0.5 * S + (0 if ang < 0 else 0)
                pz = math.sin(ang) * -sp * e * 0.7 + 0.4 + sp * 0.5 * e - 4.2 * e * e
                o.location = P + Vector((px, item[3] * 0.0 if False else math.sin(item[-1]) * 0.4 * e, max(pz, 0.02)))
                if k == "splinters":
                    o.rotation_euler = (item[3] * e, item[3] * 0.5 * e, item[4] + item[3] * e)
            if k == "splash":
                s = S * 2.0 * min(1.0, e / 0.5)
                self.ring.scale = (s, s, 0.04)
                self.ring.location = P + Vector((0, 0, 0.03))
        elif k == "dust":
            for o, ang, d in self.puffs:
                o.location = P + Vector((math.cos(ang) * d * 1.8 * p * S, math.sin(ang) * d * 0.8 * p * S, 0.2 + 0.4 * p))
                o.scale = ((0.3 + 0.6 * p) * S,) * 3
        elif k == "confetti":
            for o, x0, ph, spin, drift in self.parts:
                q = ((e * 0.5 + ph) % 1.0)
                o.location = P + Vector((x0 * 3 + drift * e, 0.5 * math.sin(q * 6 + ph * 7), 3.5 - q * 4.0))
                o.rotation_euler = (spin * e, spin * 0.6 * e, spin * 0.3 * e)


def C_ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)
