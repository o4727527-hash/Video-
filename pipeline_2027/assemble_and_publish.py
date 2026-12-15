#!/usr/bin/env python3
"""
Assemble parallel Remotion chunks + mix.wav -> final MP4, run QA,
create GitHub Release & videos/ commit for Zapier auto-publishing,
and optionally notify ZAPIER_WEBHOOK_URL if set.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN_DIR = Path(os.getenv("PLAN_DIR", ROOT / "plan"))
CHUNKS_DIR = Path(os.getenv("CHUNKS_DIR", ROOT / "chunks"))
OUT_DIR = Path(os.getenv("OUT_DIR", ROOT / "out_2027"))
OUT_DIR.mkdir(parents=True, exist_ok=True)


def log(msg: str) -> None:
    print(f"[assemble_2027] {msg}", flush=True)


def run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    log("$ " + " ".join(cmd))
    return subprocess.run(cmd, check=check, text=True, capture_output=True)


def main() -> int:
    spec = json.loads((PLAN_DIR / "story_spec.json").read_text(encoding="utf-8"))
    meta_draft = json.loads((PLAN_DIR / "meta_draft.json").read_text(encoding="utf-8"))
    script_data = json.loads((PLAN_DIR / "script.json").read_text(encoding="utf-8"))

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
        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        str(final_mp4),
    ])

    thumb = OUT_DIR / "thumbnail.jpg"
    run([
        "ffmpeg", "-y", "-ss", "2.0", "-i", str(final_mp4),
        "-vframes", "1", "-q:v", "2", str(thumb),
    ])

    shots_meta = {
        "shots": [{"id": s["id"], "a": s["a"], "b": s["b"]} for s in spec["shots"]],
        "flash": [spec["flashAt"], spec["flashAt"] + 4],
        "xfade": [
            [s["a"] - s["xfade"] // 2, s["a"] + s["xfade"] // 2]
            for s in spec["shots"] if s.get("xfade", 0) > 0
        ],
    }
    shots_json = OUT_DIR / "shots_qa.json"
    shots_json.write_text(json.dumps(shots_meta), encoding="utf-8")

    qa_dir = OUT_DIR / "qa"
    qa_proc = subprocess.run(
        [sys.executable, str(ROOT / "pipeline_2027/qa_2027.py"), str(final_mp4), str(qa_dir), str(shots_json)],
        text=True, capture_output=True,
    )
    print(qa_proc.stdout)
    if qa_proc.stderr:
        print(qa_proc.stderr)

    probe = json.loads(
        run([
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "json", str(final_mp4),
        ]).stdout
    )
    dur = float(probe["format"]["duration"])
    qa_report = (qa_dir / "report.md").read_text(encoding="utf-8") if (qa_dir / "report.md").exists() else ""
    qa_ok = (54.5 <= dur <= 60.5) and ("black []" in qa_report) and ("frozen spans >=12f []" in qa_report)

    mode = str(meta_draft.get("mode", "real")).lower()
    publish_ok = bool(meta_draft.get("publish_ok", False)) and qa_ok and (mode != "smoke")
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d_%H%M")
    tag = f"short2027-{stamp}"
    repo = os.getenv("GITHUB_REPOSITORY", "o4727527-hash/Video-")
    video_url = f"https://github.com/{repo}/releases/download/{tag}/video.mp4" if publish_ok else None
    thumb_url = f"https://github.com/{repo}/releases/download/{tag}/thumbnail.jpg" if publish_ok else None

    meta = {
        "title": meta_draft["title"],
        "description": meta_draft["description"],
        "hashtags": meta_draft["hashtags"],
        "topic": meta_draft["topic"],
        "publish_ok": publish_ok,
        "qa_score": 100.0 if qa_ok else 70.0,
        "factcheck": meta_draft.get("factcheck", {}),
        "duration_seconds": round(dur, 2),
        "video_url": video_url,
        "thumbnail_url": thumb_url,
        "release_tag": tag if publish_ok else None,
        "source": "2027-cartoon-3d-short",
    }

    folder_rel = ""
    if mode != "smoke":
        folder = ROOT / "videos" / stamp
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        (folder / "script.json").write_text(json.dumps(script_data, indent=2, ensure_ascii=False), encoding="utf-8")
        if (PLAN_DIR / "cues.md").exists():
            shutil.copy2(PLAN_DIR / "cues.md", folder / "cues.md")
        shutil.copy2(thumb, folder / "thumbnail.jpg")
        folder_rel = str(folder.relative_to(ROOT))

        for rel in ["used_topics.json", "pipeline_2027/used_topics_2027.json"]:
            tp = ROOT / rel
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

    log(f"Done! mode={mode} duration={dur:.2f}s | qa_ok={qa_ok} | publish_ok={publish_ok}")
    return 0


def notify_zapier() -> int:
    info_path = OUT_DIR / "publish_info.json"
    if not info_path.exists():
        return 0
    info = json.loads(info_path.read_text(encoding="utf-8"))
    webhook = os.getenv("ZAPIER_WEBHOOK_URL", "").strip()
    if not info.get("publish_ok") or not webhook:
        log("Skipping direct Zapier webhook (publish_ok=false or ZAPIER_WEBHOOK_URL not set).")
        return 0
    payload = json.dumps({
        "title": info["title"],
        "description": f"{info['description']}\n\n{' '.join(info.get('hashtags', []))}",
        "hashtags": info.get("hashtags", []),
        "video_url": info["video_url"],
        "thumbnail_url": info["thumbnail_url"],
        "privacy": "public",
        "duration_seconds": info["duration_seconds"],
        "source": "2027",
    }).encode("utf-8")
    req = urllib.request.Request(
        webhook,
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "Video2027-Zapier/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            log(f"Zapier webhook triggered after release: HTTP {resp.status}")
    except Exception as e:
        log(f"WARNING: Zapier webhook failed (GitHub commit trigger still active): {e}")
    return 0


if __name__ == "__main__":
    if "--notify-zapier" in sys.argv:
        sys.exit(notify_zapier())
    sys.exit(main())
