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


# ---------------------------------------------------------------- hero objects (single detailed object shown on a podium)
HERO = {
"can": """x_body = box(0.34,0.16,0.46, z0=0) | bevel(vertical,0.02,2) | bevel(top_rim,0.015,2) | bevel(bottom_rim,0.015,2) | mat("can", color=(0.30,0.36,0.22), metallic=0.35, roughness=0.55)
x_panel = box(0.24,0.012,0.32, at=(0,-0.082,0.23)) | bevel(all,0.004,1) | mat("panel", color=(0.26,0.32,0.19), metallic=0.35, roughness=0.6)
x_xa = box(0.30,0.012,0.012, at=(0,-0.09,0.23), rot=(0,35,0)) | mat("emb", color=(0.24,0.30,0.18), metallic=0.35, roughness=0.6)
x_xb = box(0.30,0.012,0.012, at=(0,-0.09,0.23), rot=(0,-35,0)) | mat("emb2", color=(0.24,0.30,0.18), metallic=0.35, roughness=0.6)
x_hand = torus(0.07,0.012, at=(0,0,0.5), rot=(90,0,0)) | mat("handle", color=(0.28,0.33,0.2), metallic=0.4, roughness=0.5)
x_cap = cyl(0.03,0.04, at=(0.11,0,0.49)) | mat("cap", color=(0.55,0.55,0.58), metallic=0.9, roughness=0.3)""",
"cannon": """x_tube = cyl(0.11,1.1, axis=y, at=(0,0,0.32)) | mat("iron", color=(0.12,0.12,0.14), metallic=0.85, roughness=0.4)
x_muzzle = torus(0.115,0.025, at=(0,0.52,0.32), rot=(90,0,0)) | mat("iron2", color=(0.16,0.16,0.18), metallic=0.85, roughness=0.4)
x_knob = sphere(0.07, at=(0,-0.6,0.32)) | mat("iron3", color=(0.14,0.14,0.16), metallic=0.85, roughness=0.4)
x_carr = box(0.5,0.9,0.12, at=(0,-0.05,0.18)) | bevel(all,0.01,1) | mat("wood", color=(0.45,0.28,0.16), roughness=0.8)
x_w1 = cyl(0.2,0.08, axis=x, at=(-0.3,-0.05,0.2)) | mat("wheel", color=(0.4,0.25,0.14), roughness=0.8)
x_w2 = cyl(0.2,0.08, axis=x, at=(0.3,-0.05,0.2)) | mat("wheel2", color=(0.4,0.25,0.14), roughness=0.8)""",
"ball": """x_ball = sphere(0.3, at=(0,0,0.3)) | mat("iron", color=(0.1,0.1,0.12), metallic=0.9, roughness=0.35)
x_fuse = cyl(0.015,0.14, at=(0,0,0.66), rot=(0,0,0)) | mat("fuse", color=(0.7,0.55,0.3), roughness=0.9)
x_spark = sphere(0.03, at=(0,0,0.74)) | mat("spark", color=(1,0.7,0.2), emissive=(1,0.6,0.1))""",
"barrel": """x_b = revolve([(0.0,0.0),(0.2,0.0),(0.27,0.18),(0.3,0.38),(0.27,0.58),(0.2,0.76),(0.0,0.76)]) | mat("wood", color=(0.5,0.32,0.18), roughness=0.8)
x_r1 = torus(0.265,0.014, at=(0,0,0.14)) | mat("band", color=(0.2,0.2,0.22), metallic=0.8, roughness=0.4)
x_r2 = torus(0.298,0.014, at=(0,0,0.38)) | mat("band2", color=(0.2,0.2,0.22), metallic=0.8, roughness=0.4)
x_r3 = torus(0.265,0.014, at=(0,0,0.62)) | mat("band3", color=(0.2,0.2,0.22), metallic=0.8, roughness=0.4)""",
"ship": """x_hull = loft([(0.0,[(-0.3,-0.9),(0.3,-0.9),(0.3,0.9),(-0.3,0.9)]),(0.25,[(-0.5,-1.2),(0.5,-1.2),(0.5,1.3),(-0.5,1.3)])]) | mat("hull", color=(0.35,0.2,0.12), roughness=0.8)
x_m1 = cyl(0.03,1.4, at=(0,0.5,0.95)) | mat("mast", color=(0.3,0.2,0.12), roughness=0.9)
x_m2 = cyl(0.03,1.2, at=(0,-0.4,0.85)) | mat("mast2", color=(0.3,0.2,0.12), roughness=0.9)
x_s1 = box(0.7,0.02,0.7, at=(0,0.55,1.0)) | mat("sail", color=(0.93,0.9,0.8), roughness=0.9)
x_s2 = box(0.6,0.02,0.6, at=(0,-0.35,0.95)) | mat("sail2", color=(0.93,0.9,0.8), roughness=0.9)""",
"tower": """x_t = cyl(0.25,1.2, at=(0,0,0.6)) | mat("stone", color=(0.78,0.74,0.68), roughness=0.85)
x_r = cone(0.32,0.0,0.4, at=(0,0,1.4)) | mat("roof", color=(0.6,0.2,0.18), roughness=0.7)
x_w = box(0.08,0.06,0.18, at=(0,-0.25,0.95)) | mat("window", color=(0.15,0.1,0.1), emissive=(1,0.8,0.4))""",
"tripod": """x_a = tube([(-0.5,0,0),(0,0,1.0)], r=0.025) | mat("w1", color=(0.5,0.34,0.2), roughness=0.9)
x_b = tube([(0.5,0,0),(0,0,1.0)], r=0.025) | mat("w2", color=(0.5,0.34,0.2), roughness=0.9)
x_c = tube([(-0.25,0,0.5),(0.25,0,0.5)], r=0.02) | mat("w3", color=(0.5,0.34,0.2), roughness=0.9)
x_p = tube([(0,0,1.0),(0,0,0.3)], r=0.006) | mat("string", color=(0.9,0.9,0.85), roughness=0.9)
x_wt = sphere(0.04, at=(0,0,0.28)) | mat("weight", color=(0.25,0.3,0.35), metallic=0.7, roughness=0.4)""",
"device": """x_base = box(0.6,0.4,0.12, z0=0) | bevel(all,0.02,2) | mat("base", color=(0.2,0.22,0.28), metallic=0.7, roughness=0.4)
x_body = cyl(0.17,0.4, at=(0,0,0.32)) | mat("body", color=(0.75,0.77,0.82), metallic=0.85, roughness=0.3)
x_ring = torus(0.18,0.02, at=(0,0,0.4)) | mat("ring", color=(0.9,0.7,0.2), metallic=0.9, roughness=0.3)
x_core = sphere(0.09, at=(0,0,0.62)) | mat("core", color=(0.3,0.9,1.0), emissive=(0.2,0.8,1.0))""",
}
HERO_KEYS = (("cannon", ("cannon", "cannons", "gun", "artillery", "mortar")), ("can", ("can", "canister", "jerrycan", "jerry", "fuel", "tank", "bottle")), ("ball", ("ball", "bomb", "shell", "grenade", "shot")),
             ("barrel", ("barrel", "keg", "cask")), ("ship", ("ship", "boat", "galleon", "vessel")), ("tower", ("tower", "lighthouse", "castle", "building")),
             ("tripod", ("level", "tripod", "frame", "a-frame", "tool")))


def hero_template(name=""):
    n = (name or "").lower()
    import re
    toks = set(re.findall(r"[a-z]+", n))
    if n.strip().rstrip("s").endswith("ball") or ("ball" in n and "cannon" not in toks):
        return HERO["ball"]
    for key, words in HERO_KEYS:          # whole words first (so "cannon" is not a "can")
        if any(w in toks for w in words):
            return HERO[key]
    for key, words in HERO_KEYS:
        if any(w in n for w in words if len(w) > 3):
            return HERO[key]
    return HERO["device"]


def make_heroes(script, work, log, repair=None):
    """script['heroes'] = [{'id','name','code'}] -> {id: 'sets/<hash>.glb'}. LLM code -> one repair attempt -> template fallback."""
    out, d = {}, Path(work) / "sets"
    d.mkdir(parents=True, exist_ok=True)
    for h in (script.get("heroes") or [])[:4]:
        code, hid = (h.get("code") or "").strip(), h.get("id")
        cands = [("llm", code)] if code else []
        built = None
        for attempt in range(2):
            for label, src in cands:
                key = hashlib.md5(src.encode()).hexdigest()[:10]
                glb = d / f"hero_{key}.glb"
                try:
                    ok, msg = build(src, glb)
                except Exception as e:
                    ok, msg = False, str(e)[:200]
                if ok:
                    built = f"sets/hero_{key}.glb"
                    log(f"[sculta] hero {hid} ({h.get('name')}): {label} model built ({glb.stat().st_size // 1024} KB)")
                    break
                log(f"[sculta] hero {hid}: {label} failed: {msg.strip()[-140:]}")
                if repair and attempt == 0:
                    try:
                        fixed = repair(h.get("name", ""), src, msg)
                        if fixed:
                            cands = [("llm-repaired", fixed)]
                            continue
                    except Exception as e:
                        log(f"[sculta] repair failed: {str(e)[:100]}")
                cands = []
            if built or not cands:
                break
        if not built:
            src = hero_template(h.get("name", ""))
            key = hashlib.md5(src.encode()).hexdigest()[:10]
            glb = d / f"hero_{key}.glb"
            ok, msg = build(src, glb)
            built = f"sets/hero_{key}.glb" if ok else None
            log(f"[sculta] hero {hid}: template '{h.get('name')}' {'built' if ok else 'FAILED ' + msg[-80:]}")
        out[hid] = built
    return out
