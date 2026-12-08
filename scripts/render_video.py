import os, sys, json, tempfile, subprocess, shutil
import numpy as np
from multiprocessing import Pool, cpu_count

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine.validation import validate_script
from engine.compose import render_scene_clip
from engine.rasterizer import warmup
from engine.qa import check_video


def _probe_duration(path):
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration",
           "-of", "default=noprint_wrappers=1:nokey=1", path]
    return float(subprocess.check_output(cmd).decode().strip())


def _xfade_name(t):
    return {"shape_wipe": "circleopen", "fade": "fade",
            "slide_left": "slideleft", "wipe": "wipeleft"}.get(t, "fade")


def _compose(scene_paths, scenes, out_path, fps):
    if len(scene_paths) == 1:
        shutil.copy(scene_paths[0], out_path)
        return
    durations = [_probe_duration(p) for p in scene_paths]
    T = 0.30
    inputs = []
    for p in scene_paths:
        inputs += ["-i", p]
    filters = []
    prev = "[0:v]"
    total = durations[0]
    for i in range(1, len(scene_paths)):
        offset = total - T
        tr = _xfade_name(scenes[i].get("transition", "fade"))
        out = f"[v{i}]"
        filters.append(f"{prev}[{i}:v]xfade=transition={tr}:duration={T}:offset={offset:.3f}{out}")
        prev = out
        total = total + durations[i] - T
    fc = ";".join(filters)
    cmd = ["ffmpeg", "-y", "-loglevel", "error"] + inputs + [
        "-filter_complex", fc, "-map", prev,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_path,
    ]
    subprocess.check_call(cmd)


def _mux_audio(video, voice, music, out):
    if not voice and not music:
        shutil.copy(video, out)
        return
    inputs = ["-i", video]
    if voice:
        inputs += ["-i", voice]
    if music:
        inputs += ["-i", music]
    if voice and music:
        fc = "[1:a]volume=1.0[a1];[2:a]volume=0.15[a2];[a1][a2]amix=inputs=2:duration=first[a]"
        cmd = ["ffmpeg", "-y", "-loglevel", "error"] + inputs + [
            "-filter_complex", fc, "-map", "0:v", "-map", "[a]",
            "-c:v", "copy", "-c:a", "aac", "-shortest", "-movflags", "+faststart", out,
        ]
    elif voice:
        cmd = ["ffmpeg", "-y", "-loglevel", "error"] + inputs + [
            "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
            "-shortest", "-movflags", "+faststart", out,
        ]
    else:
        cmd = ["ffmpeg", "-y", "-loglevel", "error"] + inputs + [
            "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
            "-shortest", "-movflags", "+faststart", out,
        ]
    subprocess.check_call(cmd)


def _upscale(src, dst, W, H, crf=25, maxrate="3500k"):
    # Bounded bitrate: the film grain makes crf 18 explode (257 MB for ~90 s).
    subprocess.check_call([
        "ffmpeg", "-y", "-loglevel", "error", "-i", src,
        "-vf", f"scale={W}:{H}:flags=lanczos",
        "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
        "-maxrate", maxrate, "-bufsize", "7000k",
        "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", dst,
    ])


def render_video(script_json, voice_path=None, music_path=None, out_path="out.mp4"):
    script = json.loads(script_json) if isinstance(script_json, str) else script_json
    scenes, errors = validate_script(script)
    for e in errors:
        print("[validation]", e)
    if not scenes:
        raise ValueError("No valid scenes after validation")

    W, H = 720, 1280
    fps = 30
    work = tempfile.mkdtemp(prefix="stick3d_")
    try:
        warmup()
        scene_paths = [os.path.join(work, f"scene_{i:03d}.mp4") for i in range(len(scenes))]
        tasks = [(scenes[i], W, H, fps, scene_paths[i]) for i in range(len(scenes))]
        with Pool(min(4, max(1, len(scenes)))) as pool:
            pool.starmap(render_scene_clip, tasks)

        combined = os.path.join(work, "combined.mp4")
        _compose(scene_paths, scenes, combined, fps)

        muxed = os.path.join(work, "muxed.mp4")
        _mux_audio(combined, voice_path, music_path, muxed)

        final = os.path.join(work, "final_720.mp4")
        shutil.copy(muxed, final)

        qa = check_video(final, scenes, fps, voice_path)
        print(f"[QA] score={qa['score']:.1f} failed_scenes={qa['failed_scenes']}")
        # Rendering is deterministic: re-rendering a failed scene gives the same frames,
        # so failed scenes are only reported (the caller's quality gate decides what to do).

        if W != 1080 or H != 1920:
            _upscale(final, out_path, 1080, 1920)
        else:
            shutil.copy(final, out_path)
        return qa
    finally:
        shutil.rmtree(work, ignore_errors=True)
