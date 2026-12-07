#!/usr/bin/env python3
"""
Part 4a: PLAN job. Idea -> script -> fact-check -> voice -> storyboard (3D vocabulary) -> preview renders
-> vision review (rebuild up to 3 times) -> plan/plan.json + chunks for the parallel render jobs.
MODE=test uses a canned storyboard, a fake voice and tiny renders (no LLM) to test the whole pipeline quickly.
"""
import os, sys, json, subprocess, shutil, pathlib, random, re
MODE = os.getenv("MODE", "test")
if MODE == "test":
    os.environ["TEST_MODE"] = "1"
import generate as G
import qa3d

ROOT = pathlib.Path(__file__).parent
PLAN = ROOT / "plan"
PLAN.mkdir(exist_ok=True)
FPS = 24
Q = {"test": dict(W=360, H=640, samples=8, chunk=120), "real": dict(W=1080, H=1920, samples=40, chunk=140)}[MODE]
KINDS = ["deck", "beach", "town", "field", "hall"]
TODS = ["day", "sunset", "dawn", "night"]
MAX_ATTEMPTS = 3


# ------------------------------------------------------------------ storyboard (3D vocabulary)
SCHEMA = (
    '"scenes":[{"location":"deck_day","shot":"wide|medium|closeup","focus":[0.5,0.7],'
    '"camera":"push_in|pull_out|pan_left|pan_right|tilt_up|tilt_down|orbit|shake|drift",'
    '"characters":[{"id":"cap","x":0.4,"y":0.8,"scale":1.0,"action":"idle|walk|run|panic|point|gesture|carry|cheer|shock|laugh|flung|talk",'
    '"expression":"neutral|happy|grin|laugh|angry|scared|shock|smug|sad|worried","prop":"none|cannonball|torch|sword|flag|scroll",'
    '"facing":1,"move_to":[0.6,0.8]}],'
    '"effects":[{"type":"explosion|smoke|sparks|splinters|fire|splash|dust|confetti","x":0.6,"y":0.6,"at":0.3}]}]')
RULES = ("Characters stand on the ground: y between 0.65 and 0.9; x between 0.15 and 0.85. Mix wide, medium and closeup "
         "shots; vary camera moves; every scene has at least one character (at most 2 scenes in the whole film may be "
         "only an object/effect); use effects in about a third of the scenes; facing is 1 (right) or -1 (left); move_to "
         "is optional (use it with walk/run).")
INTRO = ("You are the director of a viral animated history Short in the style of 3D stick-figure story channels: "
         "characters have big round white heads, tiny expressive faces, thin limbs and simple coloured bodies with hats; "
         "the camera is always moving; scenes cut every ~2 seconds; every narrated event is ACTED OUT literally by the "
         "characters with effects (explosions, smoke, fire, splinters, splashes).\n\n")
CHUNK = 12


def get_storyboard(script, texts, feedback=""):
    fb = f"\n\nFix these problems from the previous attempt: {feedback}" if feedback else ""
    n1 = min(CHUNK, len(texts))
    first = G.ask(
        INTRO + "SCRIPT:\n" + script + f"\n\nNARRATION FOR THE FIRST {n1} SCENES (in order):\n" + json.dumps(texts[:n1]) +
        "\n\nReturn ONLY JSON:\n"
        '{"characters":[{"id":"cap","hat":"bandana|tricorn|cap|helmet|top_hat|crown|none","hat_color":"#hex","body_color":"#hex",'
        '"stripe_color":"#hex or null","skin":"#fbf8f4"}],'
        '"locations":[{"id":"deck_day","kind":"deck|beach|town|field|hall","tod":"day|sunset|dawn|night"}],'
        + SCHEMA + "}\n\n"
        f"Rules: exactly {n1} scenes (one per narration chunk). 2 to 4 recurring characters with distinct colours and "
        "historically fitting hats. 4 to 6 locations (kind + time of day) that suit the story, reused across scenes, "
        "ids like deck_day. The first scene must be the most dramatic. " + RULES + fb, as_json=True)
    chars, locs, scenes = first.get("characters", []), first.get("locations", []), list(first.get("scenes", []))
    for start in range(n1, len(texts), CHUNK):
        part = texts[start:start + CHUNK]
        try:
            r = G.ask(INTRO + "SCRIPT:\n" + script + "\n\nCHARACTERS (reuse ids): " + json.dumps(chars) +
                      "\nLOCATIONS (reuse ids): " + json.dumps(locs) +
                      f"\n\nNARRATION FOR SCENES {start + 1} TO {start + len(part)}:\n" + json.dumps(part) +
                      "\n\nReturn ONLY JSON: {" + SCHEMA + "}\n\n" + f"Rules: exactly {len(part)} scenes. Use only the ids above. " + RULES + fb,
                      as_json=True)
            scenes += list(r.get("scenes", []))
        except Exception as e:
            G.log(f"storyboard chunk {start} failed: {str(e)[:150]}")
            scenes += [{}] * len(part)
    return {"characters": chars, "locations": locs, "scenes": scenes}


def clamp(v, a, b):
    return max(a, min(b, v))


def sanitize(sb, cuts):
    chars = {}
    for c in sb.get("characters", [])[:5]:
        cid = str(c.get("id", f"c{len(chars)}"))
        hat = c.get("hat", "none")
        chars[cid] = dict(hat=hat if hat in G.E.HATS else "none", hat_color=c.get("hat_color") or "#cc2222",
                          body_color=c.get("body_color") or "#ffffff", stripe_color=c.get("stripe_color") or None,
                          skin=c.get("skin") or "#fbf8f4")
    if not chars:
        chars["a"] = dict(hat="bandana", hat_color="#d93030", body_color="#ffffff", stripe_color="#d93030", skin="#fbf8f4")
    locs = {}
    for l in sb.get("locations", [])[:7]:
        lid = str(l.get("id", f"l{len(locs)}"))
        locs[lid] = dict(kind=l.get("kind") if l.get("kind") in KINDS else "deck", tod=l.get("tod") if l.get("tod") in TODS else "day")
    if not locs:
        locs["main"] = dict(kind="deck", tod="day")
    raw = sb.get("scenes", [])
    first_c, first_l = list(chars)[0], list(locs)[0]
    angles = [18, -18, 28, -28, 10, -10, 34, -34]
    out = []
    for i, (a, b) in enumerate(cuts):
        r = raw[i] if i < len(raw) else (raw[-1] if raw else {})
        loc = r.get("location") if r.get("location") in locs else first_l
        shot = r.get("shot") if r.get("shot") in G.SHOTS else ["wide", "medium", "closeup"][i % 3]
        try:
            fx = r.get("focus") or [0.5, 0.7]
            focus = [clamp(float(fx[0]), 0.2, 0.8), 0.7]
        except Exception:
            focus = [0.5, 0.7]
        cam = r.get("camera") if r.get("camera") in G.CAMS else ["push_in", "pan_left", "orbit", "pull_out", "pan_right"][i % 5]
        cl = []
        for k, c in enumerate((r.get("characters") or [])[:4]):
            try:
                cid = c.get("id") if c.get("id") in chars else first_c
                mt = c.get("move_to")
                mt = [clamp(float(mt[0]), 0.1, 0.9), clamp(float(mt[1]), 0.62, 0.92)] if mt else None
                cl.append(dict(id=cid, look=chars[cid], x=clamp(float(c.get("x", 0.5)), 0.15, 0.85), y=clamp(float(c.get("y", 0.8)), 0.62, 0.92),
                               scale=clamp(float(c.get("scale", 1.0)), 0.7, 1.5),
                               action=c.get("action") if c.get("action") in G.ACTIONS else "idle",
                               expression=c.get("expression") if c.get("expression") in G.EXPRS else "neutral",
                               prop=c.get("prop") if c.get("prop") in G.PROPS else "none", facing=-1 if c.get("facing") == -1 else 1,
                               phase=round(random.Random(i * 7 + k).uniform(0, 6.28), 2), move_to=mt))
            except Exception:
                continue
        # keep characters from overlapping: spread them along x if two are too close
        for p in range(len(cl)):
            for q in range(p + 1, len(cl)):
                if abs(cl[p]["x"] - cl[q]["x"]) < 0.12:
                    cl[q]["x"] = clamp(cl[q]["x"] + 0.16, 0.15, 0.85)
        ef = []
        for k, e in enumerate((r.get("effects") or [])[:3]):
            try:
                if e.get("type") in G.EFFECTS:
                    ef.append(dict(type=e["type"], x=clamp(float(e.get("x", 0.5)), 0.1, 0.9), y=clamp(float(e.get("y", 0.7)), 0.4, 0.9),
                                   at=clamp(float(e.get("at", 0.2)), 0.0, max(0.0, b - a - 0.4)), seed=i * 10 + k))
            except Exception:
                continue
        out.append(dict(location=loc, shot=shot, focus=focus, camera=cam, dur=round(b - a, 3), chars=cl, effects=ef,
                        angle=angles[i % 8], roll_dir=1 if i % 2 == 0 else -1))
    return chars, locs, out


def canned_storyboard(n):
    cams = ["push_in", "orbit", "pan_left", "pull_out", "pan_right", "shake"]
    acts = ["walk", "panic", "gesture", "shock", "carry", "run", "cheer", "point"]
    kinds = [("deck", "day"), ("town", "sunset"), ("beach", "dawn"), ("hall", "day"), ("field", "day"), ("town", "night")]
    scenes = []
    for i in range(n):
        k, t = kinds[i % 6]
        scenes.append({"location": f"{k}_{t}", "shot": ["wide", "medium", "closeup"][i % 3], "focus": [0.5, 0.7], "camera": cams[i % 6],
                       "characters": [
                           {"id": "red", "x": 0.35, "y": 0.8, "scale": 1.0, "action": acts[i % 8], "expression": ["scared", "happy", "angry", "smug"][i % 4], "prop": "none", "facing": 1, "move_to": [0.5, 0.8] if acts[i % 8] in ("walk", "run") else None},
                           {"id": "cap", "x": 0.68, "y": 0.78, "scale": 1.1, "action": acts[(i + 3) % 8], "expression": "shock", "prop": "cannonball" if i % 4 == 0 else "none", "facing": -1}],
                       "effects": [{"type": ["explosion", "smoke", "splinters", "fire", "splash", "dust"][i % 6], "x": 0.6, "y": 0.7, "at": 0.3}] if i % 2 == 0 else []})
    return {"characters": [{"id": "red", "hat": "bandana", "hat_color": "#d93030", "body_color": "#ffffff", "stripe_color": "#d93030", "skin": "#fbf8f4"},
                           {"id": "cap", "hat": "tricorn", "hat_color": "#3a2a22", "body_color": "#a01818", "stripe_color": None, "skin": "#f6e3dc"}],
            "locations": [{"id": f"{k}_{t}", "kind": k, "tod": t} for k, t in kinds], "scenes": scenes}


# ------------------------------------------------------------------ plan + preview
def write_plan(chars, locs, scenes, words, dur):
    f = 0
    for s in scenes:
        s["frames"] = max(1, round(s["dur"] * FPS))
        s["start_frame"] = f
        f += s["frames"]
    chunks = [{"index": i, "start": a, "end": min(a + Q["chunk"], f)} for i, a in enumerate(range(0, f, Q["chunk"]))]
    plan = dict(fps=FPS, W=Q["W"], H=Q["H"], samples=Q["samples"], locations=locs, scenes=scenes, total_frames=f, chunks=chunks)
    (PLAN / "plan.json").write_text(json.dumps(plan))
    return plan


def run_previews(tmp):
    pdir = tmp / "previews"
    shutil.rmtree(pdir, ignore_errors=True)
    if os.getenv("SKIP_BLENDER") == "1":
        return []
    subprocess.run(["blender", "-b", "-P", str(ROOT / "render_chunk.py"), "--", f"plan={PLAN / 'plan.json'}", "mode=preview", f"out={pdir}"],
                   check=False, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return sorted(str(p) for p in pdir.glob("prev_*.png"))


def set_output(**kw):
    out = os.getenv("GITHUB_OUTPUT")
    lines = "".join(f"{k}={v}\n" for k, v in kw.items())
    if out:
        with open(out, "a") as fh:
            fh.write(lines)
    print("OUTPUT", kw)


def main():
    if MODE == "real":
        try:
            import chain
            why = chain.cap_reason()
        except Exception as e:
            why = None
            G.log(f"cap check failed: {repr(e)[:120]}")
        if why:
            print("SKIP:", why)
            G.log("skipped: " + why)
            G.write_run_log("skipped-daily-cap")
            set_output(ok="false", chunks="[]", skip="true")
            return
    used_file = ROOT / "used_topics.json"
    used = json.loads(used_file.read_text()) if used_file.exists() else []
    tmp = ROOT / "_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    topic, title, script, fc = G.pick_and_write(used)
    if not script:
        G.write_run_log("no-verifiable-story")
        set_output(ok="false", chunks="[]")
        return
    print("TOPIC:", topic)
    voice, words, dur = G.make_voice(script, tmp)
    if not G.TEST_MODE:
        words = G.align_to_script(script, words)
    cuts = G.scene_cuts(words, dur)
    texts = [" ".join(w for w, s, _e in words if a <= s < b) for a, b in cuts]
    best = None
    feedback = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        print(f"=== storyboard attempt {attempt} ===")
        try:
            sb = canned_storyboard(len(cuts)) if G.TEST_MODE else get_storyboard(script, texts, feedback)
            chars, locs, scenes = sanitize(sb, cuts)
        except Exception as e:
            G.log(f"storyboard attempt {attempt} crashed: {repr(e)[:200]}")
            feedback = "previous attempt crashed; keep the JSON simple and valid"
            continue
        probs = G.storyboard_problems(scenes)
        plan = write_plan(chars, locs, scenes, words, dur)
        previews = run_previews(tmp)
        score, problems, ran = qa3d.review(previews, str(tmp)) if previews else (8 if G.TEST_MODE else 0, [], G.TEST_MODE)
        if not ran:
            score = 7 if not probs else 0
        G.log(f"attempt {attempt}: preview score {score} (vision ran: {ran}); rules: {probs}")
        if best is None or score > best[0]:
            best = (score, json.loads((PLAN / "plan.json").read_text()), problems + probs)
        if score >= G.MIN_QA_SCORE and not probs:
            break
        feedback = "; ".join(problems + probs)
    score, plan, problems = best if best else (0, None, [])
    if plan is None:
        G.write_run_log("storyboard-failed")
        set_output(ok="false", chunks="[]")
        return
    (PLAN / "plan.json").write_text(json.dumps(plan))
    shutil.copy(voice, PLAN / "voice.wav")
    (PLAN / "words.json").write_text(json.dumps(words))
    (PLAN / "script.txt").write_text(script)
    (PLAN / "meta_partial.json").write_text(json.dumps(dict(
        topic=topic, title=title, script=script, duration=dur, preview_score=score, preview_problems=problems,
        factcheck=dict(verdict=fc.get("verdict"), method=fc.get("method"), sources=fc.get("sources", []), issues=fc.get("issues", [])),
        mode=MODE)))
    G.write_run_log("planned", topic)
    set_output(ok="true", chunks=json.dumps(list(range(len(plan["chunks"])))))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        G.log(f"PLAN CRASH: {repr(e)[:250]}")
        G.write_run_log("plan-crashed")
        set_output(ok="false", chunks="[]")
        raise
