"""
Feasibility test: can GitHub Actions render a 3D cartoon stickman scene (Blender, CPU, Cycles + Freestyle ink lines)?
Usage: blender -b -P blender_test.py -- WIDTH HEIGHT SAMPLES OUT.png
Appends timing/result to logs/blender_test.json
"""
import bpy, sys, time, json, os, math, traceback
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
W = int(argv[0]) if len(argv) > 0 else 540
H = int(argv[1]) if len(argv) > 1 else 960
SAMPLES = int(argv[2]) if len(argv) > 2 else 16
OUT = argv[3] if len(argv) > 3 else "logs/b_test.png"
ENGINE = argv[4] if len(argv) > 4 else "CYCLES"      # CYCLES or EEVEE
result = {"engine": ENGINE, "width": W, "height": H, "samples": SAMPLES, "blender": bpy.app.version_string, "ok": False}


def mat(name, color, rough=0.7):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    return m


def smooth(o):
    for p in o.data.polygons:
        p.use_smooth = True


def sphere(loc, r, m, scale=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=r, location=loc)
    o = bpy.context.object
    o.scale = scale
    o.data.materials.append(m)
    smooth(o)
    return o


def limb(p0, p1, r, m):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=r, depth=d.length, location=(p0 + p1) / 2)
    o = bpy.context.object
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d)
    o.data.materials.append(m)
    smooth(o)
    return o


def stickman(x, y, body_col, hat_col, facing=1, pose=0.0):
    white, black = mat("white", (0.97, 0.97, 0.97)), mat("black", (0.02, 0.02, 0.02), 0.5)
    body, hat = mat("body", body_col), mat("hat", hat_col)
    hip = (x, y, 0.95)
    sphere((x, y, 1.12), 0.2, body, (0.95, 0.8, 1.55))                     # torso capsule-ish
    head = sphere((x, y, 1.78), 0.46, white)                                 # big round head
    sphere((x, y, 1.97), 0.47, hat, (1, 1, 0.55))                            # bandana / cap on top
    for s in (-1, 1):                                                        # eyes
        sphere((x + s * 0.17 * facing, y - 0.42, 1.8), 0.07, black)
    sw = math.sin(pose)
    for s in (-1, 1):                                                        # legs
        limb(hip, (x + 0.12 * s, y + 0.25 * sw * s, 0.06), 0.035, black)
        sphere((x + 0.12 * s, y + 0.25 * sw * s - 0.05, 0.05), 0.07, black, (1, 1.6, 0.6))
    for s in (-1, 1):                                                        # arms
        sh = (x + 0.2 * s, y, 1.3)
        hand = (x + 0.65 * s, y - 0.35 * (1 if s > 0 else -sw), 1.15 + 0.5 * (s > 0) * abs(sw))
        limb(sh, hand, 0.03, black)
        sphere(hand, 0.06, black)
    return head


try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    if ENGINE == "EEVEE":
        sc.render.engine = "BLENDER_EEVEE"
        try:
            sc.eevee.taa_render_samples = SAMPLES
        except Exception as e:
            result["eevee_error"] = str(e)[:100]
    else:
        sc.render.engine = "CYCLES"
        sc.cycles.device = "CPU"
        sc.cycles.samples = SAMPLES
        try:
            sc.cycles.use_denoising = True
            sc.cycles.denoiser = "OPENIMAGEDENOISE"
        except Exception as e:
            result["denoise_error"] = str(e)[:100]
            try:
                sc.cycles.use_denoising = False
            except Exception:
                pass
    try:
        sc.view_settings.view_transform = "Standard"     # punchy cartoon colours (the default AgX looks washed out)
        sc.view_settings.look = "None"
    except Exception as e:
        result["view_error"] = str(e)[:100]
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = OUT

    # world: sky colour
    sc.world = bpy.data.worlds.new("w")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.45, 0.7, 0.95, 1)
    bg.inputs["Strength"].default_value = 1.0

    # ground (wooden deck colour)
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
    bpy.context.object.data.materials.append(mat("deck", (0.62, 0.4, 0.2), 0.9))
    # a barrel and a cannon-ish cylinder as props
    bpy.ops.mesh.primitive_cylinder_add(radius=0.5, depth=1.0, location=(-1.8, 1.5, 0.5))
    bpy.context.object.data.materials.append(mat("barrel", (0.5, 0.3, 0.12)))
    smooth(bpy.context.object)

    stickman(-0.6, 0, (0.85, 0.15, 0.15), (0.85, 0.15, 0.15), facing=1, pose=0.8)
    stickman(0.9, 0.6, (0.15, 0.35, 0.8), (0.15, 0.35, 0.8), facing=-1, pose=-0.5)

    # lights
    bpy.ops.object.light_add(type="SUN", location=(4, -4, 8))
    sun = bpy.context.object
    sun.rotation_euler = (math.radians(50), math.radians(10), math.radians(30))
    sun.data.energy = 4.0
    bpy.ops.object.light_add(type="AREA", location=(-3, -3, 3))
    bpy.context.object.data.energy = 300

    # camera (vertical frame, slightly low angle like the reference)
    bpy.ops.object.camera_add(location=(2.6, -6.2, 1.5))
    cam = bpy.context.object
    cam.data.lens = 28
    cam.rotation_euler = (Vector((0, 0, 1.25)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.camera = cam

    # ink outlines with Freestyle
    try:
        sc.render.use_freestyle = True
        vl = bpy.context.view_layer
        vl.use_freestyle = True
        ls = vl.freestyle_settings.linesets[0] if vl.freestyle_settings.linesets else vl.freestyle_settings.linesets.new("ink")
        ls.select_silhouette = ls.select_border = ls.select_crease = True
        if ls.linestyle is None:
            ls.linestyle = bpy.data.linestyles.new("ink")
        ls.linestyle.thickness = max(2.0, W / 200)
        ls.linestyle.color = (0, 0, 0)
        result["freestyle"] = True
    except Exception as e:
        result["freestyle_error"] = str(e)[:150]

    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    result["render_seconds"] = round(time.time() - t0, 1)
    result["ok"] = os.path.exists(OUT)
except Exception:
    result["error"] = traceback.format_exc()[-600:]

os.makedirs("logs", exist_ok=True)
path = "logs/blender_test.json"
data = json.load(open(path)) if os.path.exists(path) else []
data.append(result)
json.dump(data, open(path, "w"), indent=2)
print(result)
