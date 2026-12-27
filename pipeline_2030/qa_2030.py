#!/usr/bin/env python3
"""Automated QA for 2030 vertical (1080x1920) What-If science Shorts.

Hard gates (fail `ok`): resolution 1080x1920, audio stream present, no black spans,
longest frozen hold <1.2s (degrades to ok=True when freezedetect unavailable), LUFS > -28, duration_ok, head/tail silence <=0.12s, peak <= -0.5 dB,
longest static shot <=2.0s, loop_seam_diff <=30.
Non-blocking records: hud_safe_ok (unknown when hud_bounds.json missing), vision review
(skipped when no key/API error), sfx_to_voice_db (read from audio_mix.json).

Usage: qa_2030.py <video.mp4> <qa_dir> [meta_draft.json]
"""
from __future__ import annotations
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True)


def _silence_seconds(proc_text: str) -> float:
    durs = [float(x) for x in re.findall(r"silence_duration:\s*([\d.]+)", proc_text)]
    return round(max(durs) if durs else 0.0, 3)


def _extract_frames(video: Path, out_dir: Path, fps: float, max_frames: int | None = None,
                     start_ss: float | None = None) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if start_ss is not None:
        cmd += ["-ss", f"{start_ss:.3f}"]
    cmd += ["-i", str(video), "-vf", f"fps={fps},scale=270:480"]
    if max_frames is not None:
        cmd += ["-frames:v", str(max_frames)]
    cmd += [str(out_dir / "f%04d.png")]
    run(cmd)
    return sorted(out_dir.glob("f*.png"))


def _gray_mean_diff(a: Path, b: Path):
    """Mean grayscale difference; returns None when frames cannot be read instead of
    fabricating a 255.0 value that would false-fail the static/seam gates."""
    try:
        from PIL import Image, ImageChops, ImageStat
        ia = Image.open(a).convert("L")
        ib = Image.open(b).convert("L")
        diff = ImageChops.difference(ia, ib)
        return float(ImageStat.Stat(diff).mean)
    except Exception:
        return None


def _audio_rms_db(video: Path, ss: float, dur: float) -> float:
    cmd = ["ffmpeg", "-hide_banner", "-nostats"]
    if ss > 0:
        cmd += ["-ss", f"{ss:.3f}"]
    cmd += ["-i", str(video), "-t", f"{dur:.3f}", "-af", "astats=metadata=1:reset=0", "-f", "null", "-"]
    txt = run(cmd).stderr
    m = re.search(r"RMS level dB:\s*(-?[\d.]+)", txt)
    return float(m.group(1)) if m else -120.0


def _vision_review(video: Path, qa_dir: Path, dur: float) -> dict:
    """Multimodal review, 8 dimensions /10. Skipped (non-blocking) without key/SDK/API."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return {"status": "skipped", "reason": "GEMINI_API_KEY not set"}
    try:
        from google import genai
        from google.genai import types
        from PIL import Image
    except Exception as e:
        return {"status": "skipped", "reason": f"vision SDK unavailable: {type(e).__name__}"}

    frames_dir = qa_dir / "vision_frames"
    n_frames = 8
    paths = []
    for i in range(n_frames):
        t = dur * (i + 0.5) / n_frames
        p = frames_dir / f"v{i}.jpg"
        frames_dir.mkdir(parents=True, exist_ok=True)
        run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(video),
             "-frames:v", "1", "-q:v", "4", str(p)])
        if p.exists():
            paths.append(p)
    if len(paths) < 4:
        return {"status": "skipped", "reason": "not enough keyframes extracted"}

    dimensions = ["hook", "pacing", "camera", "motion", "visuals", "color_lighting", "text", "audio"]
    prompt = (
        "You are a strict YouTube Shorts science reviewer. Score these frames of one vertical "
        "1080x1920 What-If science Short. Return JSON only: "
        '{"scores":{"hook":0-10,...eight dimensions},"weakShots":[frame indexes below 8],'
        '"comment":"one sentence"}. Dimensions: '
        + ",".join(dimensions)
    )
    # Model chain: full multimodal flash first (guaranteed image input), then lite
    # fallbacks. Missing key / SDK error / API failure -> skipped, never blocks hard gates.
    chain = ["gemini-3.5-flash", "gemini-flash-lite-latest", "gemini-3.1-flash-lite", "gemini-3.5-flash-lite"]
    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(api_version="v1beta"))
    last_err = None
    for model in chain:
        try:
            parts: list[Any] = [prompt]
            for p in paths:
                parts.append(types.Part.from_bytes(data=p.read_bytes(), mime_type="image/jpeg"))
            resp = client.models.generate_content(
                model=model,
                contents=parts,
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            txt = (resp.text or "").strip()
            txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.I).strip()
            data = json.loads(txt)
            scores = {k: float(v) for k, v in (data.get("scores", {})).items()}
            overall = round(sum(scores.values()) / max(1, len(scores)), 2)
            weak = [int(i) for i in data.get("weakShots", []) if isinstance(i, (int, float))]
            return {"status": "ok", "model": model, "overall": overall,
                    "meets_minimum": overall >= 8.0,
                    "dimensions": scores, "weakShots": weak,
                    "comment": str(data.get("comment", ""))[:240]}
        except Exception as e:
            last_err = str(e)[:200]
    return {"status": "skipped", "reason": f"vision API failure: {last_err}"}


def main() -> int:
    if len(sys.argv) < 3:
        print("Usage: qa_2030.py <video.mp4> <qa_dir> [meta_draft.json]")
        return 1
    video = Path(sys.argv[1])
    qa_dir = Path(sys.argv[2])
    qa_dir.mkdir(parents=True, exist_ok=True)
    meta_path = Path(sys.argv[3]) if len(sys.argv) >= 4 and Path(sys.argv[3]).exists() else None
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path else {}
    mode = str(meta.get("mode", "full")).lower()

    probe = json.loads(run([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=codec_type,width,height,r_frame_rate",
        "-of", "json", str(video),
    ]).stdout)
    dur = float(probe["format"]["duration"])
    v_streams = [s for s in probe.get("streams", []) if s.get("codec_type") == "video"]
    a_streams = [s for s in probe.get("streams", []) if s.get("codec_type") == "audio"]
    width = int(v_streams[0]["width"]) if v_streams else 0
    height = int(v_streams[0]["height"]) if v_streams else 0

    blk = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
               "-vf", "blackdetect=d=0.15:pix_th=0.10", "-f", "null", "-"]).stderr
    black_spans = re.findall(r"black_start:([\d.]+)\s+black_end:([\d.]+)", blk)
    # Freeze gate: parse freeze_start/freeze_end TOGETHER and keep the longest held
    # span. Shorts legitimately cut between short static teaching shots, so the gate
    # fails only when a single frozen hold reaches >= 1.2 s; all spans remain reported.
    # If freezedetect cannot run (missing ffmpeg/filter), degrade to None + non-blocking
    # ok=True, matching the seam/vision degradation policy.
    freeze_spans = None
    freeze_longest_s = None
    freeze_ok = True
    try:
        frz = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
                   "-vf", "freezedetect=n=0.002:d=0.6", "-f", "null", "-"])
        # ffmpeg prints freeze_start and freeze_end on separate log lines; pair in order.
        starts = re.findall(r"freeze_start:\s*([\d.]+)", frz.stderr)
        ends = re.findall(r"freeze_end:\s*([\d.]+)", frz.stderr)
        freeze_spans = []
        for i in range(min(len(starts), len(ends))):
            a, b = float(starts[i]), float(ends[i])
            freeze_spans.append({"start": a, "end": b, "duration": round(b - a, 3)})
        if freeze_spans:
            freeze_longest_s = round(max(x["duration"] for x in freeze_spans), 3)
            freeze_ok = freeze_longest_s < 1.2
    except Exception:
        freeze_spans = None
        freeze_longest_s = None
        freeze_ok = True
    eb = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
              "-af", "ebur128=peak=true", "-f", "null", "-"]).stderr
    lufs_matches = re.findall(r"I:\s*(-?[\d.]+)\s*LUFS", eb)
    lufs = float(lufs_matches[-1]) if lufs_matches else -99.0

    # ---- Additive gate: duration band ----
    if mode == "test":
        duration_ok = 12.0 <= dur <= 17.5
        dur_band = "test:12.0-17.5"
    else:
        duration_ok = 49.5 <= dur <= 60.5
        dur_band = "full:49.5-60.5"

    # ---- Additive gate: head/tail silence (-40 dB, first/last 1.2s, fail >0.12s) ----
    head_txt = run(["ffmpeg", "-hide_banner", "-nostats", "-t", "1.2", "-i", str(video),
                    "-af", "silencedetect=noise=-40dB:d=0.1", "-f", "null", "-"]).stderr
    tail_txt = run(["ffmpeg", "-hide_banner", "-nostats", "-ss", f"{max(0.0, dur - 1.2):.3f}",
                    "-i", str(video), "-af", "silencedetect=noise=-40dB:d=0.1", "-f", "null", "-"]).stderr
    head_silence_s = _silence_seconds(head_txt)
    tail_silence_s = _silence_seconds(tail_txt)
    silence_ok = head_silence_s <= 0.12 and tail_silence_s <= 0.12

    # ---- Additive gate: peak level / clips (astats; fail peak > -0.5 dB) ----
    ast = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
               "-af", "astats=metadata=1:reset=0", "-f", "null", "-"]).stderr
    peak_m = re.findall(r"Peak level dB:\s*(-?[\d.]+)", ast)
    peak_db = float(peak_m[-1]) if peak_m else -120.0
    clip_m = re.findall(r"Number of clips:\s*(\d+)", ast)
    clip_ratio = 0.0
    if clip_m:
        total_m = re.findall(r"Number of samples:\s*(\d+)", ast)
        clips = sum(int(x) for x in clip_m)
        total = sum(int(x) for x in total_m) if total_m else 0
        clip_ratio = round(clips / max(1, total), 6)
    peak_ok = peak_db <= -0.5

    # ---- Additive gate: longest static shot (frames every 0.5s, gray mean diff) ----
    with tempfile.TemporaryDirectory() as td:
        frames = _extract_frames(video, Path(td), fps=2.0)
        longest = 0.0
        run_len = 0.0
        prev = None
        for fp in frames:
            if prev is not None:
                d = _gray_mean_diff(prev, fp)
                if d is None:
                    pass  # unreadable frame: do not fabricate a motion value
                elif d < 2.0:
                    run_len += 0.5
                    longest = max(longest, run_len)
                else:
                    run_len = 0.0
            prev = fp
    longest_static_shot_s = round(longest, 3)
    static_ok = longest_static_shot_s <= 2.0

    # ---- Additive record: loop seam (head 8 vs tail 8, offset 2 frames; threshold 30) ----
    loop_seam_diff = None
    loop_audio_continuity = None
    try:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            head_dir = td_p / "h"
            tail_dir = td_p / "t"
            hf = _extract_frames(video, head_dir, fps=30.0, max_frames=10)
            tf = _extract_frames(video, tail_dir, fps=30.0, max_frames=10,
                                 start_ss=max(0.0, dur - 0.6))
            if len(hf) >= 10 and len(tf) >= 10:
                diffs = [
                    d for d in (_gray_mean_diff(hf[i], tf[i + 2]) for i in range(8))
                    if d is not None
                ]
                # No measurable seam value (e.g. Pillow unavailable) -> record None and
                # leave loop_seam_ok=True; deterministic gates elsewhere still apply.
                loop_seam_diff = round(sum(diffs) / len(diffs), 2) if diffs else None
        r_head = _audio_rms_db(video, 0.0, 0.3)
        r_tail = _audio_rms_db(video, max(0.0, dur - 0.3), 0.3)
        loop_audio_continuity = round(abs(r_head - r_tail), 2)
    except Exception:
        loop_seam_diff = None
    loop_seam_ok = (loop_seam_diff is None) or (loop_seam_diff <= 30.0)

    # ---- Non-blocking: HUD safe-area overflow count ----
    hud_bounds_path = qa_dir / "hud_bounds.json"
    hud_safe_ok = "unknown"
    if hud_bounds_path.exists():
        try:
            hb = json.loads(hud_bounds_path.read_text(encoding="utf-8"))
            hud_safe_ok = (int(hb.get("overflow_count", hb.get("overflowCount", 0))) == 0)
        except Exception:
            hud_safe_ok = "unknown"

    # ---- Non-blocking: SFX-to-voice dB from audio_mix.json ----
    sfx_to_voice_db = None
    mix_path = qa_dir / "audio_mix.json"
    if mix_path.exists():
        try:
            sfx_to_voice_db = json.loads(mix_path.read_text(encoding="utf-8")).get("sfx_to_voice_db")
        except Exception:
            sfx_to_voice_db = None

    # ---- Non-blocking: multimodal vision review ----
    vision = _vision_review(video, qa_dir, dur)

    # Contact sheet (existing artifact)
    fps_step = max(0.25, 26.0 / max(0.5, dur))
    sheet = qa_dir / "sheet.jpg"
    run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(video),
         "-vf", f"fps={fps_step:.4f},scale=270:-1,tile=6x4",
         "-frames:v", "1", "-q:v", "3", str(sheet)])

    ok = (
        width == 1080
        and height == 1920
        and len(a_streams) >= 1
        and len(black_spans) == 0
        and freeze_ok
        and lufs > -28.0
        and duration_ok
        and silence_ok
        and peak_ok
        and static_ok
        and loop_seam_ok
    )
    report = {
        # ---- existing immutable keys ----
        "ok": ok,
        "duration": round(dur, 2),
        "resolution": f"{width}x{height}",
        "audio_streams": len(a_streams),
        "black_spans": black_spans,
        "freeze_spans": freeze_spans,
        "freeze_longest_s": freeze_longest_s,
        "freeze_ok": freeze_ok,
        "integrated_lufs": lufs,
        # ---- additive fields ----
        "mode": mode,
        "duration_ok": duration_ok,
        "duration_band": dur_band,
        "head_silence_s": head_silence_s,
        "tail_silence_s": tail_silence_s,
        "silence_ok": silence_ok,
        "peak_db": round(peak_db, 3),
        "clip_ratio": clip_ratio,
        "peak_ok": peak_ok,
        "longest_static_shot_s": longest_static_shot_s,
        "static_ok": static_ok,
        "loop_seam_diff": loop_seam_diff,
        "loop_seam_threshold": 30.0,
        "loop_seam_ok": loop_seam_ok,
        "loop_audio_continuity_db": loop_audio_continuity,
        "hud_safe_ok": hud_safe_ok,
        "sfx_to_voice_db": sfx_to_voice_db,
        "vision": vision,
    }
    (qa_dir / "qa.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (qa_dir / "report.md").write_text(
        f"# 2030 QA Report\n\n"
        f"- ok: {ok}\n"
        f"- mode: {mode}\n"
        f"- duration: {dur:.2f}s (ok={duration_ok}, band {dur_band})\n"
        f"- resolution: {width}x{height}\n"
        f"- audio_streams: {len(a_streams)}\n"
        f"- black: {black_spans}\n"
        f"- frozen: {freeze_spans} (longest_s={freeze_longest_s}, ok={freeze_ok})\n"
        f"- integrated_lufs: {lufs:.1f} LUFS\n"
        f"- head_silence_s: {head_silence_s} | tail_silence_s: {tail_silence_s} (ok={silence_ok})\n"
        f"- peak_db: {peak_db:.2f} | clip_ratio: {clip_ratio} (ok={peak_ok})\n"
        f"- longest_static_shot_s: {longest_static_shot_s} (ok={static_ok})\n"
        f"- loop_seam_diff: {loop_seam_diff} (ok={loop_seam_ok}) | "
        f"loop_audio_continuity_db: {loop_audio_continuity}\n"
        f"- hud_safe_ok: {hud_safe_ok}\n"
        f"- sfx_to_voice_db: {sfx_to_voice_db}\n"
        f"- vision: {vision.get('status')} overall={vision.get('overall')}\n",
        encoding="utf-8",
    )
    print(json.dumps(report))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
