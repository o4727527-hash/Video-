"""Scene QA, frame rendering, captions, audio mix and MP4 assembly."""
import bisect
import math
import subprocess
from pathlib import Path
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFilter

from .art.scene import render_scene, OUT_W, OUT_H, font
from .art.chars import Spec
from .motion import Look, Particles, render_frame, ease
from .libs import shotcraft, pixelfx_fx, manim_scene, rapier_scene, blender_special
from .art.flat import icons as ICO
from . import music as M, sfx

FPS = 30
CAPTION_Y = 0.78
YELLOW = (247, 210, 30)
PARTICLE_FX = {"rain": "rain", "snow": "snow", "embers": "embers", "dust": "dust", "smoke": "smoke", "fire": "embers", "cannon": "smoke", "explosion": "smoke"}
PIXELFX = {"explosion": "explosion", "impact": "impact", "fire": "fire", "lightning": "lightning", "cannon": "cannon"}


# ---------- planning ----------
def plan(script, tok_times, total, beats):
    """Scene start/end times from word timings, cuts snapped to beats (±0.25 s)."""
    starts, idx = [], 0
    for sc in script["scenes"]:
        n = len(sc["text"].split())
        starts.append(tok_times[idx][0] if idx < len(tok_times) else total)
        idx += n
    starts[0] = 0.0
    bt = list(beats)
    for i in range(1, len(starts)):
        if bt:
            j = bisect.bisect_left(bt, starts[i])
            near = min([b for b in bt[max(0, j - 1):j + 1]], key=lambda b: abs(b - starts[i]), default=None)
            if near is not None and abs(near - starts[i]) <= 0.25:
                starts[i] = near
        starts[i] = max(starts[i], starts[i - 1] + 1.2)
    ends = starts[1:] + [total]
    return list(zip(starts, ends))


def cast_map(script):
    return {c["id"]: c for c in script["cast"]}


def scene_spec(sc, cast):
    chars = []
    for c in sc.get("characters", []):
        base = cast.get(c.get("id"))
        if base:
            chars.append({"spec": base, "emotion": c.get("emotion", "neutral"), "pose": c.get("pose", "idle")})
    return {"location": sc["location"], "tod": sc["tod"], "shot": sc["shot"], "characters": chars, "props": sc["props"], "plate": sc.get("plate"),
            "view": sc.get("view", "world"), "hero": sc.get("hero"), "terrain": sc.get("terrain"), "fx3d": sc.get("fx3d") or []}


# ---------- QA of stills ----------
def metrics(rgb, has_chars, fg_alpha):
    g = cv2.cvtColor(cv2.resize(rgb, (270, 480)), cv2.COLOR_RGB2GRAY)
    std = float(g.std())
    edges = float((cv2.Canny(g, 60, 140) > 0).mean())
    cover = float((cv2.resize(fg_alpha, (270, 480)) > 20).mean())
    flags = []
    if std < 26 or edges < 0.012:
        flags.append("flat")
    if has_chars and cover < 0.06:
        flags.append("empty")
    if has_chars and cover > 0.97:
        flags.append("cluttered")
    return {"std": round(std, 1), "edges": round(edges, 4), "cover": round(cover, 3), "flags": flags}


def qa_and_fix(script, log, max_tries=3):
    """Render every scene once, check the still, redraw (new seed / shot / lighting) when it looks empty, flat or unclear."""
    cast = cast_map(script)
    look = Look()
    plans, report, stills = [], [], []
    shots = ["wide", "medium", "closeup"]
    tods = ["sunset", "dusk", "night", "dawn", "day"]
    for i, sc in enumerate(script["scenes"]):
        seed = 1000 + i * 17
        spec = scene_spec(sc, cast)
        if not spec["characters"] and cast:
            spec["characters"] = [{"spec": list(cast.values())[0], "emotion": "neutral", "pose": "idle"}]
        tries = 0
        while True:
            r = render_scene(spec, seed)
            still = render_frame(r, 1.0, 2.5, "push_in", seed, 0.3, look, 0, [])
            m = metrics(still, bool(spec["characters"]), r["fg_open"][..., 3])
            if not m["flags"] or tries >= max_tries:
                break
            tries += 1
            seed += 101
            spec = dict(spec)
            if "flat" in m["flags"]:
                spec["tod"] = tods[(tods.index(spec["tod"]) + 2) % len(tods)] if spec["tod"] in tods else "sunset"
                spec["plate"] = spec.get("plate") or None
            if "empty" in m["flags"]:
                spec["shot"] = "closeup" if spec["shot"] == "wide" else "medium"
            if "cluttered" in m["flags"]:
                spec["shot"] = "wide"
            log(f"[qa] scene {i} redrawn ({m['flags']}) try {tries}")
        plans.append({"seed": seed, "spec": spec})
        report.append({"scene": i, "tries": tries, **m})
        stills.append(cv2.resize(still, (216, 384)))
    ok = sum(1 for r in report if not r["flags"])
    return plans, {"scenes": report, "score": round(ok / max(1, len(report)), 3), "redrawn": sum(1 for r in report if r["tries"])}, stills


def qa3d(script, plans, stage, heroes, sets, work, log):
    """3D still check: render each scene at u=0.5; scenes that come out blank/flat or error are marked force2d (drawn by the flat engine)."""
    look = Look()
    report, stills = [], []
    cast = cast_map(script)
    for i, (sc, pl) in enumerate(zip(script["scenes"], plans)):
        sp = dict(pl["spec"])
        sp["glb"] = (heroes or {}).get(sp.get("hero")) if sp.get("view") == "hero" else (sets or {}).get(i)
        if sp.get("view") == "hero" and not sp["glb"]:
            sp["view"], sp["glb"] = "world", (sets or {}).get(i)
        sp["heroPhase"] = i * 1.3
        flags, m = [], {"std": 0, "edges": 0}
        still = np.zeros((OUT_H, OUT_W, 3), np.uint8)
        try:
            stage.load(sp)
            still = np.array(stage.frame(0.5, 1, False, 0.3, 1.0 + i, "push_in"))
            g = cv2.cvtColor(cv2.resize(still, (270, 480)), cv2.COLOR_RGB2GRAY)
            m = {"std": round(float(g.std()), 1), "edges": round(float((cv2.Canny(g, 50, 130) > 0).mean()), 4)}
            if m["std"] < 14 or m["edges"] < 0.004:
                flags.append("flat")
            if float(g.mean()) < 8 or float(g.mean()) > 248:
                flags.append("blank")
        except Exception as e:
            flags.append("error:" + e.__class__.__name__)
        if flags:
            pl["force2d"] = True
            if not pl["spec"].get("characters") and cast:
                pl["spec"]["characters"] = [{"spec": list(cast.values())[0], "emotion": "neutral", "pose": "idle"}]
            log(f"[qa3d] scene {i} ({sp.get('view')}) -> 2D fallback {flags}")
        report.append({"scene": i, "view": sp.get("view"), "force2d": bool(flags), "flags": flags, **m})
        stills.append(cv2.resize(still, (216, 384)))
    bad = sum(1 for r in report if r["force2d"])
    score = 1.0 if bad <= len(report) * 0.35 else round(1 - bad / max(1, len(report)), 3)
    return {"scenes": report, "score": score, "redrawn": bad, "mode": "3d"}, contact_sheets(stills, Path(work) / "qa")


def contact_sheets(stills, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for k in range(0, len(stills), 10):
        row = stills[k:k + 10]
        sheet = np.zeros((384 * 2, 216 * 5, 3), np.uint8)
        for j, im in enumerate(row):
            sheet[(j // 5) * 384:(j // 5 + 1) * 384, (j % 5) * 216:(j % 5 + 1) * 216] = im
        p = out_dir / f"stills_{k // 10 + 1}.jpg"
        cv2.imwrite(str(p), cv2.cvtColor(sheet, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 82])
        paths.append(str(p))
    return paths


# ---------- captions ----------
def chunks(tokens, tok_times, per=3):
    out, cur = [], []
    for i, t in enumerate(tokens):
        cur.append(i)
        end_punct = t[-1] in ".,!?;:"
        if len(cur) >= per or (end_punct and len(cur) >= 2) or (end_punct and t[-1] in ".!?"):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    res = []
    for k, idxs in enumerate(out):
        start = tok_times[idxs[0]][0]
        res.append({"text": " ".join(tokens[i] for i in idxs), "start": start})
    for k in range(len(res)):
        res[k]["end"] = res[k + 1]["start"] if k + 1 < len(res) else res[k]["start"] + 1.2
    return res


def caption_sprite(text, max_w=960, fill=None):
    size = 112
    while size > 56:
        f = font(size)
        w = ImageDraw.Draw(Image.new("RGB", (4, 4))).textlength(text, font=f)
        if w <= max_w:
            break
        size -= 6
    pad = 40
    W, H = int(w) + pad * 2, int(size * 1.5) + pad * 2
    base = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((pad + 4, pad + 8), text, font=f, fill=(20, 12, 10, 190), stroke_width=7, stroke_fill=(20, 12, 10, 190))
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)))
    d = ImageDraw.Draw(base)
    d.text((pad, pad), text, font=f, fill=(fill or YELLOW) + (255,), stroke_width=5, stroke_fill=(43, 26, 18, 255))
    return np.asarray(base)


def draw_caption(frame, sprite, t_in):
    s = 0.84 + 0.16 * ease(t_in / 0.09)
    sp = sprite if s > 0.995 else cv2.resize(sprite, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    h, w = sp.shape[:2]
    x0, y0 = (OUT_W - w) // 2, int(OUT_H * CAPTION_Y - h / 2)
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(OUT_W, x0 + w), min(OUT_H, y0 + h)
    part = sp[ya - y0:yb - y0, xa - x0:xb - x0]
    a = part[..., 3:4].astype(np.uint16)
    frame[ya:yb, xa:xb] = ((frame[ya:yb, xa:xb].astype(np.uint16) * (255 - a) + part[..., :3].astype(np.uint16) * a) // 255).astype(np.uint8)
    return frame


# ---------- main render ----------
def build_audio(voice, bed, cut_times, total, out_wav, duck=0.20):
    n = int(total * M.SR)
    mix = np.zeros(n, np.float32)
    bed = bed[:n] if len(bed) >= n else np.pad(bed, (0, n - len(bed)))
    mix += bed * duck
    v = voice[:n]
    mix[:len(v)] += v / (np.max(np.abs(v)) + 1e-9) * 0.95
    sfx.place(mix, cut_times[1:], gain=0.30)
    mix = np.tanh(mix * 0.9) / np.tanh(0.9)
    mix = mix / max(1.0, float(np.max(np.abs(mix)))) * 0.97
    import soundfile as sf
    sf.write(out_wav, mix, M.SR)


def render_video(script, plans, scene_times, tokens, tok_times, beats, audio_wav, out_mp4, grade, libs, work, log):
    total = scene_times[-1][1]
    nframes = int(math.ceil(total * FPS))
    look = Look(grade=grade)
    cast = cast_map(script)
    caps = chunks(tokens, tok_times)
    sprites = [caption_sprite(c["text"], fill=(YELLOW if k % 2 else (255, 255, 255))) for k, c in enumerate(caps)]
    tstarts = [a for a, b in tok_times]
    MOUTH = (1, 2, 1, 2, 2, 1, 2, 1)
    cap_starts = [c["start"] for c in caps]
    pfx_cache = {}
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{OUT_W}x{OUT_H}", "-r", str(FPS), "-i", "-",
           "-i", str(audio_wav), "-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-maxrate", "5M", "-bufsize", "10M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", "-shortest", str(out_mp4)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    scene_idx, cur, cur_parts, special = -1, None, [], None
    bt = list(beats)
    log(f"[render] {nframes} frames, {len(script['scenes'])} scenes")
    first_frame = None
    for fi in range(nframes):
        t = fi / FPS
        while scene_idx + 1 < len(scene_times) and t >= scene_times[scene_idx + 1][0] - 1e-6:
            scene_idx += 1
            sc = script["scenes"][scene_idx]
            s0, s1 = scene_times[scene_idx]
            special, cur = None, None
            if sc.get("special") in ("timeline", "counter") and libs.get("manim"):
                data = dict(sc.get("special_data") or {})
                data["kind"] = sc["special"]
                data["seconds"] = max(1.6, min(4.0, s1 - s0))
                data.setdefault("value", 100)
                data.setdefault("label", "")
                data.setdefault("points", [["", ""]])
                try:
                    special = manim_scene.render(data, Path(work) / f"manim_{scene_idx}")
                    log(f"[render] scene {scene_idx}: {sc['special']} via {special[1]}")
                except Exception as e:
                    log(f"[render] scene {scene_idx}: special failed {e}")
            if special is None and not libs.get("stage") and sc.get("special") in ("physics", "blender3d"):
                dur_s = max(1.6, min(3.5, s1 - s0))
                kind = (sc.get("special_data") or {}).get("scene", "collapse")
                fr = rapier_scene.render(kind if kind in ("collapse", "explosion", "fall") else "collapse", dur_s) if sc["special"] == "physics" else \
                    blender_special.render(kind, dur_s, Path(work) / f"blender_{scene_idx}")
                if fr:
                    special = (fr, sc["special"])
                    log(f"[render] scene {scene_idx}: {sc['special']} 3D clip, {len(fr)} frames")
                else:
                    log(f"[render] scene {scene_idx}: {sc['special']} unavailable, using the 2D scene")
            if special is None and libs.get("stage") and not plans[scene_idx].get("force2d"):
                sp3 = dict(plans[scene_idx]["spec"])
                sp3["glb"] = (libs.get("heroes") or {}).get(sp3.get("hero")) if sp3.get("view") == "hero" else (libs.get("sets") or {}).get(scene_idx)
                if sp3.get("view") == "hero" and not sp3["glb"]:
                    sp3["view"] = "world"; sp3["glb"] = (libs.get("sets") or {}).get(scene_idx)
                sp3["heroPhase"] = scene_idx * 1.3
                sp3["characters"] = [{"spec": c["spec"], "emotion": c.get("emotion", "neutral"), "pose": c.get("pose", "idle")} for c in sp3.get("characters", [])]
                libs["stage"].load(sp3)
                cur = {"stage": True}
            elif special is None:
                cur = render_scene(plans[scene_idx]["spec"], plans[scene_idx]["seed"])
            cur_parts = [Particles(PARTICLE_FX[sc["fx"]], scene_idx)] if sc["fx"] in PARTICLE_FX else []
            if sc["fx"] in PIXELFX and libs.get("pixelfx_root"):
                if sc["fx"] not in pfx_cache:
                    pfx_cache[sc["fx"]] = pixelfx_fx.load(libs["pixelfx_root"], PIXELFX[sc["fx"]], Path(work) / "pixelfx")
        s0, s1 = scene_times[scene_idx]
        sc = script["scenes"][scene_idx]
        j = bisect.bisect_right(bt, t) - 1
        phase = t - bt[j] if j >= 0 else 1.0
        cam = shotcraft.to_camera(sc.get("shot_card"))
        frame = None
        if special is not None:
            frames, _ = special
            fr = frames[min(len(frames) - 1, int((t - s0) * FPS))].copy()
            frame = look.apply(fr, fi)
        elif cur.get("stage"):
            u = (t - s0) / max(s1 - s0, 1e-3)
            q = bisect.bisect_right(tstarts, t) - 1
            talk = 0
            if q >= 0 and t < tok_times[q][1] - 0.04:
                talk = MOUTH[int((t - tok_times[q][0]) * 11) % len(MOUTH)]
            blink = ((t - s0) + scene_idx * 0.37) % 3.1 < 0.13
            try:
                fr = np.array(libs["stage"].frame(u, talk, blink, phase, t, cam))
            except Exception as e:  # browser hiccup: redraw this scene with the 2D engine and carry on
                log(f"[render] 3D stage failed in scene {scene_idx} ({e.__class__.__name__}: {str(e)[:100]}); using 2D for the rest of it")
                cur = render_scene(plans[scene_idx]["spec"], plans[scene_idx]["seed"])
                fr = None
            if fr is not None:
                for pp in cur_parts:
                    fr = pp.draw(fr, t - s0 + scene_idx)
                frame = look.apply(fr, fi)
                fx = pfx_cache.get(sc["fx"])
                if fx:
                    frame = pixelfx_fx.overlay(frame, fx, t - s0 - 0.1, OUT_W // 2, int(OUT_H * 0.40), scale=3, loop=(sc["fx"] == "fire"))
        if frame is None:
            flash = 0.18 * math.exp(-(t - s0) / 0.05) if cam == "crash_zoom" and fi > 0 else 0.0
            q = bisect.bisect_right(tstarts, t) - 1
            talk = 0
            if q >= 0 and t < tok_times[q][1] - 0.04:
                talk = MOUTH[int((t - tok_times[q][0]) * 11) % len(MOUTH)]
            frame = render_frame(cur, t - s0, s1 - s0, cam, scene_idx, phase, look, fi, cur_parts, flash, talk)
            fx = pfx_cache.get(sc["fx"])
            if fx:
                frame = pixelfx_fx.overlay(frame, fx, t - s0 - 0.1, OUT_W // 2, int(OUT_H * 0.40), scale=3, loop=(sc["fx"] == "fire"))
        if sc.get("icons") or sc.get("level"):
            try:
                frame = ICO.apply(np.ascontiguousarray(frame), sc, t - s0, OUT_W, OUT_H)
            except Exception as e:
                log(f"[render] overlay failed in scene {scene_idx}: {str(e)[:80]}")
        k = bisect.bisect_right(cap_starts, t) - 1
        if k >= 0 and t < caps[k]["end"] + 0.25:
            frame = draw_caption(frame, sprites[k], t - caps[k]["start"])
        if fi == 0:
            first_frame = frame.copy()
        proc.stdin.write(np.ascontiguousarray(frame).tobytes())
        if fi % 300 == 0:
            log(f"[render] frame {fi}/{nframes}")
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError("ffmpeg failed")
    return first_frame
