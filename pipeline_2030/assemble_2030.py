#!/usr/bin/env python3
"""Concatenate parallel Three.js 2030 chunks + mix.wav -> out_2030/video.mp4, run QA, and stage metadata."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN_DIR = Path(os.getenv("PLAN_DIR", ROOT / "plan_2030"))
CHUNKS_DIR = Path(os.getenv("CHUNKS_DIR", ROOT / "chunks_2030"))
OUT_DIR = Path(os.getenv("OUT_DIR", ROOT / "out_2030"))
OUT_DIR.mkdir(parents=True, exist_ok=True)


def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    print("[assemble_2030] $", " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=check, text=True, capture_output=True)


def main() -> int:
    spec = json.loads((PLAN_DIR / "story_spec.json").read_text(encoding="utf-8"))
    meta_draft = json.loads((PLAN_DIR / "meta_draft.json").read_text(encoding="utf-8"))

    chunk_files = sorted(
        CHUNKS_DIR.glob("chunk_*.mp4"),
        key=lambda p: int(re.search(r"chunk_(\d+)", p.name).group(1)),
    )
    if not chunk_files:
        raise RuntimeError(f"No chunk_*.mp4 files found in {CHUNKS_DIR}")

    concat_list = OUT_DIR / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.resolve()}'" for p in chunk_files) + "\n",
        encoding="utf-8",
    )
    silent_mp4 = OUT_DIR / "video_silent.mp4"
    run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", str(concat_list), "-c", "copy", str(silent_mp4),
    ])

    final_mp4 = OUT_DIR / "video.mp4"
    mix_wav = PLAN_DIR / "mix.wav"
    run([
        "ffmpeg", "-y",
        "-i", str(silent_mp4),
        "-i", str(mix_wav),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-shortest", "-movflags", "+faststart",
        str(final_mp4),
    ])

    thumb = OUT_DIR / "thumbnail.jpg"
    run(["ffmpeg", "-y", "-ss", "2.5", "-i", str(final_mp4), "-vframes", "1", "-q:v", "2", str(thumb)])

    qa_dir = OUT_DIR / "qa"
    qa_proc = subprocess.run(
        [sys.executable, str(ROOT / "pipeline_2030/qa_2030.py"), str(final_mp4), str(qa_dir)],
        text=True, capture_output=True,
    )
    print(qa_proc.stdout)
    if qa_proc.stderr:
        print(qa_proc.stderr)

    qa_data = json.loads((qa_dir / "qa.json").read_text(encoding="utf-8")) if (qa_dir / "qa.json").exists() else {}
    dur = float(qa_data.get("duration", 0.0))
    mode = str(meta_draft.get("mode", "full")).lower()

    if mode == "test":
        dur_ok = 12.0 <= dur <= 17.5
    else:
        dur_ok = 49.5 <= dur <= 60.5

    qa_ok = bool(qa_data.get("ok", False)) and dur_ok
    publish_ok = bool(meta_draft.get("publish_ok", False)) and qa_ok and (mode != "test")

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M")
    tag = f"short2030-{stamp}"
    repo = os.getenv("GITHUB_REPOSITORY", "o4727527-hash/Video-")
    video_url = f"https://github.com/{repo}/releases/download/{tag}/video.mp4" if publish_ok else None
    thumb_url = f"https://github.com/{repo}/releases/download/{tag}/thumbnail.jpg" if publish_ok else None

    meta = {
        "title": meta_draft["title"],
        "description": meta_draft["description"],
        "hashtags": meta_draft["hashtags"],
        "topic": meta_draft["topic"],
        "mode": mode,
        "scene_mode": spec.get("sceneMode", "builtin"),
        "publish_ok": publish_ok,
        "qa_ok": qa_ok,
        "qa": qa_data,
        "factcheck": meta_draft.get("factcheck", {}),
        "duration_seconds": round(dur, 2),
        "video_url": video_url,
        "thumbnail_url": thumb_url,
        "release_tag": tag if publish_ok else None,
        "source": "2030-3d-engineering-short",
    }

    folder_rel = ""
    if mode != "test" and publish_ok:
        folder = ROOT / "videos_2030" / stamp
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        shutil.copy2(thumb, folder / "thumbnail.jpg")
        if (qa_dir / "sheet.jpg").exists():
            shutil.copy2(qa_dir / "sheet.jpg", folder / "sheet.jpg")
        folder_rel = str(folder.relative_to(ROOT))

        tp = ROOT / "pipeline_2030/used_topics_2030.json"
        arr = []
        if tp.exists():
            try:
                arr = json.loads(tp.read_text(encoding="utf-8"))
            except Exception:
                arr = []
        if meta_draft["topic"] not in arr:
            arr.append(meta_draft["topic"])
        tp.write_text(json.dumps(arr, indent=2, ensure_ascii=False), encoding="utf-8")

    (OUT_DIR / "publish_info.json").write_text(json.dumps({
        "publish_ok": publish_ok,
        "qa_ok": qa_ok,
        "mode": mode,
        "tag": tag,
        "title": meta["title"],
        "description": meta["description"],
        "hashtags": meta["hashtags"],
        "video_url": video_url,
        "thumbnail_url": thumb_url,
        "folder": folder_rel,
        "duration_seconds": round(dur, 2),
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"[assemble_2030] Done! mode={mode} dur={dur:.2f}s qa_ok={qa_ok} publish_ok={publish_ok}")
    if not qa_ok:
        raise RuntimeError(f"QA failed: dur={dur:.2f}s qa={qa_data}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
