#!/usr/bin/env python3
"""Motion Studio: idea -> script (Gemini) -> voice (Kokoro am_adam) -> motion engine -> beat-synced MP4 -> repo folder (+ release by workflow).

  python -m studio.run                 production run (needs GEMINI_API_KEY or GITHUB_TOKEN, Kokoro, faster-whisper)
  python -m studio.run --stub          offline smoke test: stub script, silent voice, NEVER marked publishable
"""
import argparse
import datetime
import json
import os
import sys
import time
import traceback
from pathlib import Path

import numpy as np

from . import rotation, script as S, voice as V, music as M, render as R, publish as P
from .libs import opuscar, shotcraft, sculta, stage3d


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stub", action="store_true")
    ap.add_argument("--out", default=".")
    ap.add_argument("--external", default="external")
    ap.add_argument("--work", default="_studio_work")
    ap.add_argument("--type", choices=rotation.TYPES)
    ap.add_argument("--mode", choices=("2d", "3d"), default=os.getenv("STUDIO_MODE", "3d"), help="2d = flat-vector scenes, 3d = Sculta scenery + three.js stage")
    ap.add_argument("--max-scenes", type=int, default=0, help="test only: render the first N scenes")
    a = ap.parse_args()
    t0 = time.time()
    out, ext, work = Path(a.out), Path(a.external), Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    today = datetime.date.today()

    state = rotation.load(out / "studio_state.json")
    ctype = a.type or rotation.next_type(state, today)
    log(f"content type today: {ctype} (last: {state.get('last_type')})")

    # --- libraries
    opus_root, shot_root, pfx_root = ext / "lemo-opuscar", ext / "video-shotcraft", ext / "pixelfx"
    style = opuscar.pick(opus_root, ctype, today.toordinal())
    vocab = shotcraft.vocabulary(shot_root)
    director = opuscar.director_notes(opus_root)
    libs_used = {"lemo-opuscar": style["source"] == "lemo-opuscar", "video-shotcraft": bool(shotcraft.cards(shot_root)),
                 "pixelfx": (pfx_root / "tools" / "render.mjs").exists(), "librosa": True, "manim": False, "blender": False, "react-three-rapier": False, "sculta": False}
    try:
        import manim  # noqa: F401
        libs_used["manim"] = True
    except Exception:
        pass
    log(f"style variant: {style['slug']} ({style['source']}); shot cards: {len(vocab)}; libs: {libs_used}")

    mode3d = "3d" if (a.mode == "3d" and sculta.available() and stage3d.available()) else "2d"
    if a.mode == "3d" and mode3d != "3d":
        log("[mode] 3D requested but Sculta (npx) or the stage bundle is missing - falling back to 2D")
    libs_used["sculta"] = mode3d == "3d"
    log(f"render mode: {mode3d}")

    # --- script + fact check
    notes = []
    if a.stub:
        sc = S.stub(ctype)
        fact = {"verdict": "STUB", "issues": [], "by": None}
    else:
        sc = S.generate(ctype, style, director, vocab, state.get("used_titles", []), log, mode=mode3d, sculta_spec=sculta.spec_text() if mode3d else "")
        fact = S.fact_check(sc, log)
        log(f"[factcheck] {fact['verdict']} {fact.get('issues')}")
        sc = S.normalize(sc)
        if S.problems(sc):
            notes.append("script problems after fact-check fixes: " + "; ".join(S.problems(sc)))
    if a.max_scenes:
        sc["scenes"] = sc["scenes"][:a.max_scenes]
        sc["voiceover"] = " ".join(x["text"] for x in sc["scenes"])
    tokens = sc["voiceover"].split()
    log(f"script: '{sc['title']}' {len(tokens)} words, {len(sc['scenes'])} scenes")

    # --- voice (Kokoro am_adam); adjust speed once so the video lands in 55-60 s
    wav = work / "voice.wav"
    speed = 1.0
    dur, engine = V.synth(sc["voiceover"], str(wav), speed=speed, stub=a.stub)
    if not a.stub and not (55.5 <= dur + 0.7 <= 59.5):
        speed = float(np.clip(dur / 57.0, 0.8, 1.3))
        dur, engine = V.synth(sc["voiceover"], str(wav), speed=speed)
    log(f"voice: {engine} speed={speed:.2f} duration={dur:.1f}s")
    tok_times, align_engine = V.timings(str(wav), tokens, dur, stub=a.stub)
    log(f"word timings: {align_engine}")
    total = dur + 0.7

    # --- music bed composed in code, beat-analysed with librosa
    bed = M.compose(total + 1.0, bpm=96, seed=today.toordinal())
    ana = M.analyse(bed)
    log(f"librosa: {ana['bpm']:.2f} BPM, {len(ana['beats'])} beats (grid fit), librosa tempo {ana['librosa_tempo']:.1f}")

    # --- plan, QA stills (redraw bad scenes)
    times = R.plan(sc, tok_times, total, ana["beats"])
    stage, sets, heroes = None, {}, {}
    if mode3d == "3d":
        try:
            sets = sculta.make_sets(sc, work, log)
            heroes = sculta.make_heroes(sc, work, log, repair=lambda n, c, e: S.repair_hero(n, c, e, log)) if sc.get("heroes") else {}
            stage = stage3d.Stage(work / "sets")
        except Exception as e:
            log(f"[mode] 3D stage unavailable ({e.__class__.__name__}: {str(e)[:120]}) - falling back to 2D")
            stage, mode3d = None, "2d"
            libs_used["sculta"] = False
    if mode3d == "3d":
        cast_ = R.cast_map(sc)
        plans = [{"seed": 1000 + i * 17, "spec": R.scene_spec(x, cast_)} for i, x in enumerate(sc["scenes"])]
        qa, sheets = R.qa3d(sc, plans, stage, heroes, sets, work, log)
    else:
        plans, qa, stills = R.qa_and_fix(sc, log)
        sheets = R.contact_sheets(stills, work / "qa")
    log(f"[qa] score {qa['score']} redrawn {qa['redrawn']} sheets {sheets}")

    # --- audio mix + render
    cut_times = [t[0] for t in times]
    mix_wav = work / "mix.wav"
    R.build_audio(V.read_wav(str(wav), M.SR), bed, cut_times, total, str(mix_wav))
    mp4 = work / "video.mp4"
    libs = {"manim": libs_used["manim"] or True, "pixelfx_root": str(pfx_root) if libs_used["pixelfx"] else None}
    libs["stage"], libs["sets"], libs["heroes"] = stage, sets, heroes
    try:
        first = R.render_video(sc, plans, times, tokens, tok_times, ana["beats"], mix_wav, mp4, style["grade"], libs, work, log)
    finally:
        if stage:
            stage.close()

    # --- verdict + files
    dur_ok = 55 <= total <= 60
    fact_ok = fact["verdict"] in ("VERIFIED", "FIXED")
    ok = (not a.stub) and engine.startswith("kokoro") and fact_ok and qa["score"] >= 0.85 and dur_ok and not notes
    if not dur_ok:
        notes.append(f"duration {total:.1f}s outside 55-60 s")
    if a.stub:
        notes.append("STUB RUN: never publish")
    folder, meta = P.write(out, sc, ctype, style, qa, fact, engine, total, first, mp4, ok, notes, libs_used, today)
    (folder / "qa.json").write_text(json.dumps(qa, indent=2), encoding="utf-8")
    for s in sheets:
        (folder / Path(s).name).write_bytes(Path(s).read_bytes())
    (folder / "beats.json").write_text(json.dumps({"bpm": ana["bpm"], "cuts": cut_times, "beats": ana["beats"][:400]}), encoding="utf-8")
    if not a.stub:
        rotation.record(state, ctype, sc["title"], out / "studio_state.json", today)
    # hand-off for the workflow
    Path(work / "result.json").write_text(json.dumps({"folder": str(folder), "mp4": str(mp4), "publish_ok": ok, "title": meta["title"]}))
    log(f"DONE in {time.time() - t0:.0f}s | publish_ok={ok} | {folder}")
    return 0 if ok or a.stub else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(1)
