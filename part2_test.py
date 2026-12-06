"""
Part 2 test: worlds x time of day, camera shots, effects. Usage: blender -b -P part2_test.py -- OUTDIR
"""
import bpy, sys, os, math, json, time, traceback
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import char3d as C, world3d as W, cam3d as K, fx3d as F

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else "logs/part2"
os.makedirs(OUT, exist_ok=True)
log = {"renders": [], "errors": []}
LOOKS = {
    "red": dict(hat="bandana", hat_color="#d93030", body_color="#ffffff", stripe_color="#d93030", skin="#fbf8f4"),
    "blue": dict(hat="bandana", hat_color="#2a5bd7", body_color="#ffffff", stripe_color="#2a5bd7", skin="#fbf8f4"),
    "captain": dict(hat="tricorn", hat_color="#3a2a22", body_color="#a01818", stripe_color=None, skin="#f6e3dc"),
}


def base_scene(samples=24):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    C._MATS.clear()
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    try:
        sc.cycles.use_denoising = False
    except Exception:
        pass
    sc.render.image_settings.file_format = "PNG"
    try:
        sc.view_settings.view_transform = "Standard"
    except Exception:
        pass
    try:
        sc.render.use_freestyle = True
        vl = bpy.context.view_layer
        vl.use_freestyle = True
        ls = vl.freestyle_settings.linesets[0] if vl.freestyle_settings.linesets else vl.freestyle_settings.linesets.new("ink")
        ls.select_silhouette = ls.select_border = ls.select_crease = True
        if ls.linestyle is None:
            ls.linestyle = bpy.data.linestyles.new("ink")
        ls.linestyle.thickness = 3.0
        ls.linestyle.color = (0, 0, 0)
    except Exception as e:
        log["errors"].append("freestyle: " + str(e)[:100])
    return sc


def render(sc, name, w=1080, h=1920):
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = w, h, 100
    sc.render.filepath = os.path.join(OUT, name + ".png")
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    log["renders"].append({"name": name, "seconds": round(time.time() - t0, 1), "ok": os.path.exists(sc.render.filepath)})


def scene(kind, tod, shot="medium", move="drift", p=0.5, name=None, effect=None, effect_t=0.4, w=1080, h=1920):
    name = name or f"{kind}_{tod}_{shot}"
    try:
        sc = base_scene()
        W.build_world(kind, tod, seed=3)
        a = C.build_character(LOOKS["red"], loc=(-1.1, 0.0, 0), yaw=-25, expression="scared", phase=0.3, name="a")
        C.pose(a, "panic", 0.3)
        b = C.build_character(LOOKS["captain"], loc=(1.2, 0.4, 0), yaw=25, expression="smug", prop="cannonball", phase=1.1, name="b")
        C.pose(b, "carry", 0.3)
        if effect:
            fx = F.FX(effect, (0.2, 0.1, 0.6), at=0.0, seed=5, size=1.0)
            fx.update(effect_t)
        cam = K.make_camera()
        K.place_camera(cam, shot, 0.5, move, p, az0=18)
        render(sc, name, w, h)
    except Exception:
        log["errors"].append(name + ": " + traceback.format_exc()[-600:])


# 1) all worlds in daylight/sunset/night (medium shot), small size for speed
for kind, tod in (("deck", "day"), ("deck", "sunset"), ("beach", "day"), ("town", "sunset"), ("town", "night"),
                  ("field", "day"), ("hall", "day"), ("beach", "dawn")):
    scene(kind, tod, "wide", "drift", 0.5, w=720, h=1280)
# 2) camera shots on the deck
for shot in ("wide", "medium", "closeup"):
    scene("deck", "sunset", shot, "push_in", 0.5, name=f"shot_{shot}", w=720, h=1280)
# 3) effects
for ef, t in (("explosion", 0.25), ("explosion", 0.7), ("fire", 0.5), ("splinters", 0.5), ("splash", 0.5), ("confetti", 1.0)):
    scene("deck", "day", "medium", "drift", 0.5, name=f"fx_{ef}_{t}", effect=ef, effect_t=t, w=720, h=1280)

json.dump(log, open(os.path.join(OUT, "part2_log.json"), "w"), indent=2)
print(log)
