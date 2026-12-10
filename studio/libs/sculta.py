"""Sculta (https://github.com/wrong-nebula/sculta): pure-Rust headless 3D modelling engine (Sculta-Pipe language -> watertight GLB).
Used by the 3D mode: every location gets a set of 3D scenery (buildings, ships, shelves, trees...) modelled as Sculta-Pipe code and exported to GLB;
the three.js stage (studio/physics/stage.html) renders it with toon lighting + the cartoon cast. Falls back to built-in templates when the LLM code fails."""
import hashlib
import shutil
import subprocess
from pathlib import Path


def cli():
    if shutil.which("sculta"):
        return ["sculta"]
    if shutil.which("npx"):
        return ["npx", "-y", "sculta-3d"]
    return None


def available():
    return cli() is not None


def spec_text():
    c = cli()
    if not c:
        return ""
    try:
        return subprocess.run(c + ["spec"], capture_output=True, text=True, timeout=120).stdout[:3500]
    except Exception:
        return ""


def build(code, out_glb, timeout=120):
    c = cli()
    if not c:
        return False, "no sculta cli"
    r = subprocess.run(c + ["eval", "--strict", "--scene", "--out", str(out_glb)], input=code, capture_output=True, text=True, timeout=timeout)
    ok = r.returncode == 0 and Path(out_glb).exists() and Path(out_glb).stat().st_size > 200
    return ok, (r.stderr or r.stdout)[-300:]


def _c(r, g, b):
    return f"({r:.2f},{g:.2f},{b:.2f})"


def _rnd(i, k):
    return ((i * 7919 + k * 104729) % 1000) / 1000.0


def template(loc, tod="sunset"):
    """Built-in scenery per location. Sculta coords: Z up, characters stand at the origin, the camera looks toward +y, scenery lives at y >= 3."""
    L = []
    add = L.append
    night = tod in ("night", "dusk")
    glow = "emissive=(1.0,0.78,0.4), emissive_strength=2.0"

    def box(n, sx, sy, sz, x, y, z, col, extra=""):
        add(f'{n} = box({sx:.2f},{sy:.2f},{sz:.2f}, at=({x:.2f},{y:.2f},{z:.2f})) | mat("{n}", color={_c(*col)}, roughness=0.8{extra})')

    def cyl(n, r, h, x, y, z, col):
        add(f'{n} = cyl({r:.2f},{h:.2f}, at=({x:.2f},{y:.2f},{z:.2f})) | mat("{n}", color={_c(*col)}, roughness=0.8)')

    def cone(n, r, h, x, y, z, col):
        add(f'{n} = cone({r:.2f},0.02,{h:.2f}, at=({x:.2f},{y:.2f},{z:.2f})) | mat("{n}", color={_c(*col)}, roughness=0.8)')

    if loc in ("city_street", "old_town"):
        old = loc == "old_town"
        for i in range(9):
            x = -16 + i * 4.0 + _rnd(i, 1) * 1.0
            h = 4 + _rnd(i, 2) * (4 if old else 14)
            col = (0.82, 0.58, 0.42) if old else (0.36 + _rnd(i, 3) * .2, 0.34 + _rnd(i, 4) * .1, 0.5 + _rnd(i, 5) * .2)
            box(f"b{i}", 3.4, 3.4, h, x, 8 + _rnd(i, 6) * 3, h / 2, col)
            if old:
                cone(f"r{i}", 2.4, 1.8, x, 8 + _rnd(i, 6) * 3, h + .9, (0.6, 0.2, 0.18))
            for j in range(int(h // 2.2)):
                box(f"w{i}_{j}", .8, .1, .9, x - .7, 6.25 + _rnd(i, 6) * 3, 1.2 + j * 2.2, (1.0, .84, .45) if night else (.5, .6, .75), ", " + glow if night else "")
        for i, x in enumerate((-4, 4)):
            cyl(f"lp{i}", .07, 3.4, x, 3.2, 1.7, (.2, .2, .26))
            add(f'lb{i} = sphere(0.28, at=({x},3.2,3.5)) | mat("lb{i}", color=(1,.85,.5), {glow})')
        box("road", 40, 14, .1, 0, 6, -.05, (.3, .3, .36))
    elif loc in ("sea", "harbor", "ship_deck"):
        box("water", 80, 70, .1, 0, 30, -.3, (.12, .36, .62), ", alpha=1.0")
        box("dock", 14, 6, .3, 0, 3, -.12, (.52, .36, .22))
        add('hull = box(9,3,2.2, at=(10,16,0.6)) | mat("hull", color=(0.35,0.22,0.18), roughness=0.8)')
        cyl("mast", .2, 11, 10, 16, 6, (.4, .3, .25))
        box("sail", 5, .15, 6.5, 10, 16.3, 6.5, (.93, .9, .8))
        if loc != "sea":
            for i in range(4):
                box(f"crate{i}", 1.2, 1.2, 1.2, -4 + i * 1.5, 4.5 + (i % 2) * .8, .45, (.6, .42, .26))
            for i, x in enumerate((-6, 6)):
                cyl(f"post{i}", .12, 3.2, x, 3.2, 1.5, (.25, .2, .2))
                add(f'pl{i} = sphere(0.3, at=({x},3.2,3.2)) | mat("pl{i}", color=(1,.85,.5), {glow})')
    elif loc in ("interior", "office", "library", "lab", "courtroom"):
        wall = {"interior": (.45, .34, .62), "office": (.33, .36, .6), "library": (.36, .27, .5), "lab": (.42, .62, .66), "courtroom": (.48, .34, .25)}[loc]
        box("wall", 22, .4, 10, 0, 7, 5, wall)
        box("floor", 22, 14, .2, 0, 3, -.1, (.44, .28, .54) if loc != "lab" else (.75, .78, .8))
        for i in range(5 if loc == "library" else 2):
            x = -8 + i * 4 if loc == "library" else (-7 if i == 0 else 7)
            box(f"shelf{i}", 3.4, .9, 7, x, 6.4, 3.5, (.42, .27, .19))
            for j in range(5):
                for k in range(5):
                    box(f"bk{i}_{j}_{k}", .5, .7, .9 if k % 2 else 1.1, x - 1.4 + k * .65, 5.9, .9 + j * 1.25, (.3 + _rnd(j * 5 + k, i) * .6, .25 + _rnd(k, j + i) * .5, .3 + _rnd(i, j * k) * .5))
        if loc in ("interior", "office"):
            box("window", 5, .2, 3.8, 0, 6.7, 5, (.1, .12, .3) if night else (.6, .8, .95), ", " + glow.replace("1.0,0.78,0.4", "0.3,0.4,0.9") if night else "")
        if loc == "courtroom":
            box("bench", 8, 2, 2.2, 0, 5.2, 1.1, (.35, .2, .13))
        if loc == "lab":
            for i in range(4):
                add(f'fl{i} = cyl(0.35,1.0, at=({-5 + i * 3.4},5.0,3.4)) | mat("fl{i}", color=({.2 + i * .2:.2f},{.9 - i * .2:.2f},.7), {glow.replace("1.0,0.78,0.4", "0.2,1.0,0.6")})')
    elif loc in ("forest",):
        box("grass", 70, 60, .1, 0, 22, -.05, (.25, .5, .27))
        for i in range(22):
            x, y = -18 + _rnd(i, 1) * 36, 5 + _rnd(i, 2) * 22
            cyl(f"t{i}", .35, 4, x, y, 2, (.36, .24, .2))
            add(f'f{i} = sphere({1.8 + _rnd(i, 3):.2f}, at=({x:.2f},{y:.2f},{4.6 + _rnd(i, 3):.2f})) | mat("f{i}", color=({.15 + _rnd(i, 4) * .1:.2f},{.42 + _rnd(i, 5) * .2:.2f},.28), roughness=0.9)')
    elif loc in ("mountains", "snow"):
        snow = loc == "snow"
        box("land", 80, 60, .1, 0, 22, -.05, (.9, .93, .98) if snow else (.3, .5, .35))
        for i in range(9):
            x, y, h = -26 + i * 6.4, 16 + _rnd(i, 1) * 16, 9 + _rnd(i, 2) * 12
            cone(f"m{i}", 6 + _rnd(i, 3) * 3, h, x, y, h / 2, (.42, .44, .6))
            cone(f"c{i}", 2.4, h * .3, x, y, h * .87, (.95, .96, 1.0))
        for i in range(10):
            x, y = -12 + _rnd(i, 4) * 24, 4 + _rnd(i, 5) * 8
            cone(f"p{i}", 1.1, 3.4, x, y, 1.7, (.16, .4, .32))
    elif loc == "desert":
        box("sand", 80, 60, .1, 0, 22, -.05, (.93, .72, .44))
        for i in range(6):
            add(f'd{i} = sphere({5 + _rnd(i, 1) * 4:.1f}, at=({-20 + i * 8},{14 + _rnd(i, 2) * 10:.1f},-1.5)) | scale(1.8,1,0.5) | mat("d{i}", color=(.9,.64,.38), roughness=1)')
        for i, x in enumerate((-6, 5)):
            cyl(f"cac{i}", .35, 3.2, x, 5 + i * 2, 1.6, (.27, .55, .35))
            cyl(f"arm{i}", .22, 1.2, x + .7, 5 + i * 2, 2.2, (.27, .55, .35))
    else:  # battlefield and anything unknown
        box("field", 80, 60, .1, 0, 22, -.05, (.44, .36, .3))
        for i in range(3):
            cone(f"tent{i}", 2.4, 2.6, -8 + i * 8, 8 + (i % 2) * 3, 1.3, (.82, .72, .55))
            cyl(f"pole{i}", .08, 5, -6 + i * 8, 6, 2.5, (.3, .22, .2))
            box(f"flag{i}", 1.6, .06, 1.0, -5.2 + i * 8, 6, 4.4, (.75, .22, .2))
    return "\n".join(L)


def make_sets(script, work, log):
    """Returns {scene_index: relative glb path or None}. Uses scene['set3d'] code when it builds, else the built-in template of the location."""
    out, cache, d = {}, {}, Path(work) / "sets"
    d.mkdir(parents=True, exist_ok=True)
    for i, sc in enumerate(script["scenes"]):
        code = (sc.get("set3d") or "").strip()
        tod = sc.get("tod", "sunset")
        base = template(sc["location"], tod)
        for label, src in (("llm+template", (base + "\n" + code) if code else ""), ("template", base)):
            if not src:
                continue
            key = hashlib.md5(src.encode()).hexdigest()[:10]
            if key in cache:
                out[i] = cache[key]
                break
            glb = d / f"{key}.glb"
            try:
                ok, msg = build(src, glb)
            except Exception as e:
                ok, msg = False, str(e)[:200]
            if ok:
                cache[key] = out[i] = f"sets/{key}.glb"
                log(f"[sculta] scene {i}: {label} set built ({glb.stat().st_size // 1024} KB)")
                break
            log(f"[sculta] scene {i}: {label} set failed: {msg.strip()[-160:]}")
        else:
            out[i] = None
    return out
