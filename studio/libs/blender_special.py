"""Blender (via the Blender MCP project, https://github.com/ahujasid/blender-mcp) for SPECIAL 3D scenes only. Not used for the daily Shorts by default.

Two ways to build a 3D scene with it:
  * interactive: install blender-mcp's addon.py in Blender, run `uvx blender-mcp`, and let an MCP client (Claude) build the scene inside Blender.
  * automated (this module): CI has no interactive Blender, so the same bpy API is driven headless with a generated script.
Enabled only when STUDIO_BLENDER=1 and a `blender` binary exists; otherwise returns None and the 2D engine draws the scene.
"""
import os
import shutil
import subprocess
from pathlib import Path
import cv2

SCRIPT = r'''
import bpy, math, sys
kind, secs, out = sys.argv[-3], float(sys.argv[-2]), sys.argv[-1]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.render.resolution_x, sc.render.resolution_y, sc.render.fps = 1080, 1920, 30
sc.frame_start, sc.frame_end = 1, int(secs * 30)
sc.display.shading.light, sc.display.shading.color_type = "STUDIO", "MATERIAL"
sc.display.shading.show_object_outline = True
sc.display.shading.object_outline_color = (0.12, 0.09, 0.11)
sc.render.image_settings.file_format = "PNG"
sc.render.filepath = out + "/f_"
sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.15, 0.31, 0.59)
def mat(c):
    m = bpy.data.materials.new("m"); m.diffuse_color = c; return m
def box(x, y, z, sx, sy, sz, c):
    bpy.ops.mesh.primitive_cube_add(location=(x, y, z)); o = bpy.context.object; o.scale = (sx, sy, sz); o.data.materials.append(mat(c)); return o
box(0, 0, -0.5, 30, 30, 0.5, (0.78, 0.36, 0.16, 1))
if kind == "ship_orbit":
    box(0, 0, 0.6, 3.2, 1.0, 0.6, (0.3, 0.2, 0.15, 1))
    for i, x in enumerate((-1.6, 0, 1.6)):
        box(x, 0, 3.0, 0.08, 0.08, 2.4, (0.2, 0.15, 0.12, 1)); box(x, 0, 3.4, 0.05, 0.9, 1.3, (0.96, 0.9, 0.8, 1))
else:
    import random; random.seed(4)
    for i in range(-5, 6):
        for j in range(-5, 6):
            h = random.uniform(0.6, 3.5); box(i * 2.1, j * 2.1, h, 0.8, 0.8, h, random.choice([(0.7, 0.35, 0.3, 1), (0.9, 0.7, 0.3, 1), (0.2, 0.5, 0.55, 1)]))
bpy.ops.object.light_add(type="SUN", location=(6, -6, 12)); bpy.context.object.rotation_euler = (math.radians(50), 0, math.radians(35))
cam_data = bpy.data.cameras.new("c"); cam = bpy.data.objects.new("c", cam_data); sc.collection.objects.link(cam); sc.camera = cam
for f in range(1, sc.frame_end + 1):
    a = (f / sc.frame_end) * math.radians(70) - math.radians(35)
    r = 13 if kind == "ship_orbit" else 20
    cam.location = (math.sin(a) * r, -math.cos(a) * r, 5 if kind == "ship_orbit" else 11)
    cam.rotation_euler = (math.radians(74 if kind == "ship_orbit" else 62), 0, a)
    cam.keyframe_insert("location", frame=f); cam.keyframe_insert("rotation_euler", frame=f)
bpy.ops.render.render(animation=True)
'''


def render(kind, seconds, work):
    exe = shutil.which("blender")
    if os.environ.get("STUDIO_BLENDER") != "1" or not exe:
        return None
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    py = work / "scene.py"
    py.write_text(SCRIPT)
    kind = kind if kind in ("ship_orbit", "city_flyover") else "ship_orbit"
    try:
        cmd = [exe, "-b", "-P", str(py), "--", kind, str(seconds), str(work)]
        if shutil.which("xvfb-run"):
            cmd = ["xvfb-run", "-a"] + cmd
        subprocess.run(cmd, check=True, capture_output=True, timeout=900)
        frames = [cv2.cvtColor(cv2.imread(str(p)), cv2.COLOR_BGR2RGB) for p in sorted(work.glob("f_*.png"))]
        return frames or None
    except Exception as e:
        print(f"[blender] failed: {e.__class__.__name__}: {str(e)[:160]}")
        return None
