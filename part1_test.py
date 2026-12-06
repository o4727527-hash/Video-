"""
Part 1 test: renders contact images of the 3D characters (poses, faces, hats, props, a walk cycle).
Usage: blender -b -P part1_test.py -- OUTDIR
"""
import bpy, sys, os, math, json, time, traceback
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import char3d as C

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else "logs/part1"
os.makedirs(OUT, exist_ok=True)
log = {"renders": [], "errors": []}

LOOKS = {
    "red": dict(hat="bandana", hat_color="#d93030", body_color="#ffffff", stripe_color="#d93030", skin="#fbf8f4"),
    "blue": dict(hat="bandana", hat_color="#2a5bd7", body_color="#ffffff", stripe_color="#2a5bd7", skin="#fbf8f4"),
    "captain": dict(hat="tricorn", hat_color="#3a2a22", body_color="#a01818", stripe_color=None, skin="#f6e3dc"),
    "navy": dict(hat="cap", hat_color="#1f3a6b", body_color="#2d4a7a", stripe_color=None, skin="#fbf8f4"),
    "knight": dict(hat="helmet", hat_color="#9aa3ad", body_color="#6b7480", stripe_color=None, skin="#fbf8f4"),
    "king": dict(hat="crown", hat_color="#f0b21a", body_color="#6a2a8a", stripe_color=None, skin="#f6e3dc"),
    "gent": dict(hat="top_hat", hat_color="#1b1b1f", body_color="#2b2b30", stripe_color="#ffffff", skin="#fbf8f4"),
}


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    C._MATS.clear()
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 24
    try:
        sc.cycles.use_denoising = False
    except Exception:
        pass
    sc.render.image_settings.file_format = "PNG"
    try:
        sc.view_settings.view_transform = "Standard"
    except Exception:
        pass
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.55, 0.78, 1.0, 1)
    bg.inputs["Strength"].default_value = 0.9
    bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, 0))
    bpy.context.object.data.materials.append(C.material("floor", C.lin("#b98a5a"), 0.9))
    bpy.ops.object.light_add(type="SUN", location=(4, -6, 9))
    sun = bpy.context.object
    sun.rotation_euler = (math.radians(48), math.radians(8), math.radians(25))
    sun.data.energy = 2.6
    try:
        sc.render.use_freestyle = True
        vl = bpy.context.view_layer
        vl.use_freestyle = True
        ls = vl.freestyle_settings.linesets[0] if vl.freestyle_settings.linesets else vl.freestyle_settings.linesets.new("ink")
        ls.select_silhouette = ls.select_border = ls.select_crease = True
        if ls.linestyle is None:
            ls.linestyle = bpy.data.linestyles.new("ink")
        ls.linestyle.thickness = 3.5
        ls.linestyle.color = (0, 0, 0)
    except Exception as e:
        log["errors"].append("freestyle: " + str(e)[:120])
    return sc


def camera(sc, loc, target, lens=35):
    bpy.ops.object.camera_add(location=loc)
    cam = bpy.context.object
    cam.data.lens = lens
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam


def render(sc, name, w, h):
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = w, h, 100
    sc.render.filepath = os.path.join(OUT, name + ".png")
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    log["renders"].append({"name": name, "seconds": round(time.time() - t0, 1), "ok": os.path.exists(sc.render.filepath)})


def lineup(name, items, spacing=1.35, t=0.45, w=1920, h=1080, cam_y=-9.5, cam_z=1.3):
    try:
        sc = reset()
        n = len(items)
        for i, it in enumerate(items):
            x = (i - (n - 1) / 2) * spacing
            ch = C.build_character(LOOKS[it["look"]], loc=(x, 0, 0), yaw=it.get("yaw", 0), expression=it.get("expr", "neutral"),
                                   prop=it.get("prop", "none"), phase=i * 0.7, name=f"c{i}")
            C.pose(ch, it["action"], it.get("t", t))
        camera(sc, (0, cam_y, cam_z), (0, 0, 0.95))
        render(sc, name, w, h)
    except Exception:
        log["errors"].append(name + ": " + traceback.format_exc()[-500:])


# 1) poses A, 2) poses B, 3) faces, 4) walk cycle phases
lineup("poses_a", [dict(look="red", action="idle", expr="happy"), dict(look="blue", action="walk", expr="smug"),
                   dict(look="captain", action="point", expr="angry"), dict(look="navy", action="panic", expr="scared"),
                   dict(look="king", action="cheer", expr="grin"), dict(look="knight", action="shock", expr="shock")])
lineup("poses_b", [dict(look="gent", action="run", expr="worried", t=0.3), dict(look="red", action="gesture", expr="smug"),
                   dict(look="captain", action="carry", expr="grin", prop="cannonball"), dict(look="blue", action="laugh", expr="laugh"),
                   dict(look="navy", action="flung", expr="shock", t=0.35), dict(look="king", action="talk", expr="sad", prop="scroll")])
lineup("props_and_turns", [dict(look="red", action="carry", expr="happy", prop="torch", yaw=35), dict(look="captain", action="point", expr="smug", prop="sword", yaw=-35),
                           dict(look="blue", action="cheer", expr="grin", prop="flag", yaw=20), dict(look="knight", action="idle", expr="neutral", yaw=60),
                           dict(look="gent", action="gesture", expr="happy", yaw=-60)], spacing=1.6)
try:
    sc = reset()
    exprs = C.EXPRESSIONS[:8]
    for i, ex in enumerate(exprs):
        x = (i - 3.5) * 0.95
        ch = C.build_character(LOOKS["red"] if i % 2 == 0 else LOOKS["captain"], loc=(x, 0, 0), expression=ex, phase=i, name=f"f{i}")
        C.pose(ch, "talk" if ex in ("laugh", "scared") else "idle", 0.3)
    camera(sc, (0, -4.2, 1.9), (0, 0, 1.55), lens=40)
    render(sc, "faces", 1920, 700)
except Exception:
    log["errors"].append("faces: " + traceback.format_exc()[-500:])
try:
    sc = reset()
    period = 1 / 1.9
    for i in range(8):
        ch = C.build_character(LOOKS["blue"], loc=((i - 3.5) * 1.15, 0, 0), yaw=90 if False else 0, name=f"w{i}", phase=0)
        C.pose(ch, "walk", i * period / 8)
    camera(sc, (0, -9.0, 1.2), (0, 0, 0.95))
    render(sc, "walk_cycle", 1920, 1080)
except Exception:
    log["errors"].append("walk: " + traceback.format_exc()[-500:])

json.dump(log, open(os.path.join(OUT, "part1_log.json"), "w"), indent=2)
print(log)
