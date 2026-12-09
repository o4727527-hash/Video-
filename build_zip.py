"""Build stickman_engine_v2.zip with exact root folder stickman_engine_v2/ matching MANIFEST.md."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import List

PROJECT_DIR = Path(__file__).resolve().parent
ZIP_OUT = PROJECT_DIR.parent / "stickman_engine_v2.zip"

EXPECTED_FILES: List[str] = [
    "README.md",
    "MANIFEST.md",
    "requirements.txt",
    "build_zip.py",
    "config/worlds.json",
    "config/props.json",
    "config/animations.json",
    "config/voices.json",
    "engine/__init__.py",
    "engine/world.py",
    "engine/rig.py",
    "engine/validation.py",
    "engine/renderer.py",
    "audio/__init__.py",
    "audio/tts.py",
    "audio/sfx.py",
    "audio/mixer.py",
    "research/__init__.py",
    "research/fetcher.py",
    "research/sources.py",
    "review/__init__.py",
    "review/frame_extract.py",
    "review/vision_review.py",
    "packaging/__init__.py",
    "packaging/thumbnails.py",
    "packaging/titles.py",
    "scripts/__init__.py",
    "scripts/main.py",
    "scripts/generate_script.py",
    "scripts/render_scenes.py",
    "tests/__init__.py",
    "tests/test_worlds.py",
    "tests/test_rig.py",
    "tests/test_validation.py",
    "tests/test_perf.py",
    ".github/workflows/weekly_analytics.yml",
    "data/used_topics.json",
    "data/style_notes.json",
    "data/meta.json",
]


def build_zip(out_path: Path = ZIP_OUT) -> Path:
    missing = [rel for rel in EXPECTED_FILES if not (PROJECT_DIR / rel).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing expected files before packaging ZIP: {missing}")

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in EXPECTED_FILES:
            arcname = f"stickman_engine_v2/{rel}"
            zf.write(PROJECT_DIR / rel, arcname=arcname)
    return out_path


if __name__ == "__main__":
    zip_file = build_zip()
    print(f"Built {zip_file} ({zip_file.stat().st_size} bytes, {len(EXPECTED_FILES)} files)")
