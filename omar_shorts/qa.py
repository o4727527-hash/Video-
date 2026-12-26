"""Quality gate: duration, audio, black / frozen frames, file size, captions and visual consistency. Returns a list of problems (empty = pass)."""
import json, re, subprocess
import numpy as np


def _run(args):
    return subprocess.run(args, capture_output=True, text=True)


def _frame(video, t, w=108, h=192):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video), "-frames:v", "1", "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    if len(r.stdout) != w * h * 3:
        return None
    return np.frombuffer(r.stdout, np.uint8).reshape(h, w, 3).astype(float)


def check(video, story, quick=False, size=(1080, 1920), expect=(55.0, 60.0)):
    issues, info = [], {}
    pr = json.loads(_run(["ffprobe", "-v", "error", "-show_entries", "format=duration,size:stream=codec_type,width,height,r_frame_rate,duration", "-of", "json", str(video)]).stdout)
    streams = {x["codec_type"]: x for x in pr.get("streams", [])}
    dur, nbytes = float(pr["format"]["duration"]), int(pr["format"]["size"])
    info.update(duration=round(dur, 2), size_mb=round(nbytes / 1e6, 2))
    if not expect[0] <= dur <= expect[1]:
        issues.append(f"duration {dur:.1f}s is outside {expect[0]:g}-{expect[1]:g} s")
    if "video" not in streams or "audio" not in streams:
        issues.append("missing video or audio stream"); return issues, info
    adur = float(streams["audio"].get("duration") or dur)
    if abs(adur - dur) > 0.35:
        issues.append(f"audio {adur:.2f}s and video {dur:.2f}s differ")
    v = streams["video"]
    if not quick:
        if (int(v["width"]), int(v["height"])) != size:
            issues.append(f"resolution {v['width']}x{v['height']} is not {size[0]}x{size[1]}")
        num, den = v["r_frame_rate"].split("/")
        if abs(float(num) / float(den) - 30) > 0.01:
            issues.append(f"frame rate {v['r_frame_rate']} is not 30")
        if not 1.5e6 <= nbytes <= 120e6:
            issues.append(f"file size {nbytes / 1e6:.1f} MB looks wrong")
    # black and frozen frames
    log = _run(["ffmpeg", "-i", str(video), "-vf", "blackdetect=d=0.4:pix_th=0.10,freezedetect=n=-55dB:d=1.5", "-an", "-f", "null", "-"]).stderr
    if "black_start" in log:
        issues.append("black frames found")
    if "freeze_start" in log:
        issues.append("a frozen picture lasts more than 1.5 s")
    # audio level, silence, clipping
    log = _run(["ffmpeg", "-i", str(video), "-af", "volumedetect,silencedetect=noise=-48dB:d=1.2", "-vn", "-f", "null", "-"]).stderr
    mean = re.search(r"mean_volume: (-?[\d.]+) dB", log); mx = re.search(r"max_volume: (-?[\d.]+) dB", log)
    if not mean or float(mean.group(1)) < -26 or float(mean.group(1)) > -8:
        issues.append(f"audio level off ({mean.group(1) if mean else 'none'} dB mean)")
    if mx and float(mx.group(1)) > -0.1:
        issues.append("audio clips")
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)]
    if [t for t in starts if 0.5 < t < dur - 1.5]:
        issues.append("silence longer than 1.2 s inside the video")
    info["audio_mean_db"] = float(mean.group(1)) if mean else None
    # pictures: one frame per shot, taken while a word is on screen
    shots = story["scenes"]
    frames = []
    for sh in shots:
        t = min(dur - 0.05, max(0.0, sh.get("mid", (sh["start"] + sh["end"]) / 2)))
        frames.append(_frame(video, t))
    bad = [i for i, f in enumerate(frames) if f is None]
    if bad:
        issues.append(f"could not read frames of shots {bad[:5]}")
    ok = [(i, f) for i, f in enumerate(frames) if f is not None]
    lum = {i: f @ np.array([0.299, 0.587, 0.114]) for i, f in ok}
    blank = [i for i, y in lum.items() if y.std() < 14 or y.mean() < 18 or y.mean() > 238]
    if blank:
        issues.append(f"blank or burnt-out shots: {blank[:6]}")
    if ok:
        med = float(np.median([y.mean() for y in lum.values()]))
        odd = [i for i, y in lum.items() if abs(y.mean() - med) > 95]
        if odd:
            issues.append(f"brightness jumps away from the rest in shots {odd[:6]}")
        sat = [float((f.max(2) - f.min(2)).mean()) for _, f in ok]
        if np.mean(sat) < 18:
            issues.append("picture is washed out (low colour)")
    same = [i for (i, a), (_, b) in zip(ok, ok[1:]) if np.abs(a - b).mean() < 2.5]
    if len(same) > 1:
        issues.append(f"consecutive shots look identical: {same[:6]}")
    # captions: for every shot look at the moment its longest caption is on screen, in a larger frame (short words like "a" leave few white pixels)
    caps = story.get("caps") or []
    with_caps, checked = 0, 0
    for sh in shots:
        inside = [c for c in caps if c["t0"] >= sh["start"] - 0.01 and c["t1"] <= sh["end"] + 0.01 and c["t1"] - c["t0"] >= 0.25]
        if not inside:
            continue
        c = max(inside, key=lambda k: len(k["text"]))
        f = _frame(video, min(dur - 0.05, (c["t0"] + c["t1"]) / 2 + 0.03), 270, 480)
        if f is None:
            continue
        checked += 1
        band = f[int(480 * 0.62):int(480 * 0.78)]
        with_caps += int((band.min(2) > 225).mean() > 0.0015)
    info["caption_frames"] = f"{with_caps}/{checked}"
    if checked and with_caps < 0.75 * checked:
        issues.append(f"captions missing in too many shots ({with_caps}/{checked})")
    if story.get("director_fallback"):
        issues.append("the AI director failed, so the generic visuals were used (not good enough to publish)")
    info["shots"] = len(shots)
    return issues, info
