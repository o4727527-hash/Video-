"""
Part 3: renders frames of the planned film inside Blender.
  blender -b -P render_chunk.py -- plan=plan/plan.json mode=chunk chunk=0 out=frames
  blender -b -P render_chunk.py -- plan=plan/plan.json mode=preview out=previews      (one small frame per scene)
Frames are named frame_00000.png (global frame number) so chunks can be rendered in parallel and joined.
"""
import bpy, sys, os, json, math, time, traceback, bisect, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import char3d as C, world3d as Wd, cam3d as K, fx3d as F

A = {}
for a in sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []:
    if "=" in a:
        k, v = a.split("=", 1)
        A[k] = v
PLAN = json.load(open(A["plan"]))
MODE = A.get("mode", "chunk")
OUT = A["out"]
os.makedirs(OUT, exist_ok=True)
FPS = PLAN["fps"]
if MODE == "preview":
    W, H, SAMPLES = 360, 640, 6
else:
    W, H, SAMPLES = PLAN["W"], PLAN["H"], PLAN["samples"]
SCENES = PLAN["scenes"]
ERR = open(os.path.join(OUT, "errors.txt"), "a")


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def init_render():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = SAMPLES
    try:
        sc.cycles.use_denoising = True
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
    sc.render.image_settings.file_format = "PNG"
    try:
        sc.view_settings.view_transform = "Standard"
        sc.view_settings.exposure = -0.4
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
        ls.linestyle.thickness = max(2.0, W / 300.0)
        ls.linestyle.color = (0, 0, 0)
    except Exception as e:
        ERR.write("freestyle: %s\n" % str(e)[:100])
    return sc


class Stage:
    def __init__(self):
        self.idx = -1

    def build(self, i):
        sc_d = SCENES[i]
        bpy.ops.wm.read_factory_settings(use_empty=True)
        C._MATS.clear()
        sc = init_render()
        loc = PLAN["locations"].get(sc_d["location"], {"kind": "deck", "tod": "day"})
        Wd.build_world(loc.get("kind", "deck"), loc.get("tod", "day"), seed=i + 3)
        self.chars = []
        for k, c in enumerate(sc_d["chars"]):
            x, y = K.to_world(c["x"], c["y"])
            yaw = c.get("yaw")
            end = None
            if c.get("move_to"):
                end = K.to_world(c["move_to"][0], c["move_to"][1])
                if yaw is None:
                    yaw = 60 if end[0] > x else -60
            if yaw is None:
                yaw = 35 * c.get("facing", 1)
            ch = C.build_character(c["look"], loc=(x, y, 0), yaw=yaw, scale=c.get("scale", 1.0) * 1.25, expression=c.get("expression", "neutral"),
                                   prop=c.get("prop", "none"), phase=c.get("phase", 0.0), name=f"c{k}")
            self.chars.append((ch, c, (x, y), end))
        self.fx = []
        for e in sc_d["effects"]:
            ex = (e["x"] - 0.5) * 10.0
            ez = (0.9 - e["y"]) * 4.0 + 0.3
            self.fx.append((F.FX(e["type"], (ex, 0.3, ez), at=e["at"], seed=e.get("seed", 1), size=1.0), e))
        self.cam = K.make_camera()
        self.sc = sc
        self.idx = i

    def update(self, t):
        sc_d = SCENES[self.idx]
        dur = max(sc_d["dur"], 0.05)
        q = ease(t / dur)
        for ch, c, (x, y), end in self.chars:
            C.pose(ch, c.get("action", "idle"), t)
            if end:
                ch["root"].location = (x + (end[0] - x) * q, y + (end[1] - y) * q, 0)
        for fx, e in self.fx:
            fx.update(t)
        shake = 0.0
        for fx, e in self.fx:
            if e["type"] == "explosion" and t >= e["at"]:
                shake = max(shake, 0.14 * max(0.0, 1 - (t - e["at"]) / 0.5))
        K.place_camera(self.cam, sc_d["shot"], sc_d["focus"][0], sc_d["camera"], t / dur, az0=sc_d.get("angle", 18.0),
                       roll_dir=sc_d.get("roll_dir", 1), t=t, shake_amp=shake, seed=self.idx)

    def render(self, path):
        self.sc.render.filepath = path
        bpy.ops.render.render(write_still=True)


stage = Stage()
t_start = time.time()
if MODE == "preview":
    for i, s in enumerate(SCENES):
        try:
            stage.build(i)
            stage.update(s["dur"] * 0.45)
            stage.render(os.path.join(OUT, "prev_%03d.png" % i))
        except Exception:
            ERR.write("preview %d: %s\n" % (i, traceback.format_exc()[-400:]))
            ERR.flush()
else:
    ch_info = PLAN["chunks"][int(A["chunk"])]
    starts = [s["start_frame"] for s in SCENES]
    done = 0
    for f in range(ch_info["start"], ch_info["end"]):
        path = os.path.join(OUT, "frame_%05d.png" % f)
        if os.path.exists(path):
            continue
        try:
            i = max(0, bisect.bisect_right(starts, f) - 1)
            if stage.idx != i:
                stage.build(i)
            stage.update((f - SCENES[i]["start_frame"]) / FPS)
            stage.render(path)
            done += 1
        except Exception:
            ERR.write("frame %d: %s\n" % (f, traceback.format_exc()[-400:]))
            ERR.flush()
            stage.idx = -1                       # force a clean rebuild after an error
    # fill any missing frame with its neighbour so the video never has a gap
    last = None
    for f in range(ch_info["start"], ch_info["end"]):
        p = os.path.join(OUT, "frame_%05d.png" % f)
        if os.path.exists(p):
            last = p
        elif last:
            shutil.copy(last, p)
    for f in range(ch_info["end"] - 1, ch_info["start"] - 1, -1):
        p = os.path.join(OUT, "frame_%05d.png" % f)
        if os.path.exists(p):
            last = p
        elif last:
            shutil.copy(last, p)
    ERR.write("chunk %s: rendered %d frames in %.0fs\n" % (A["chunk"], done, time.time() - t_start))
ERR.close()
