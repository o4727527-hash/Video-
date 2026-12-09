"""Build a distribution ZIP matching MANIFEST.md exactly."""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path


def build_zip_from_manifest(root: Path, out_zip: Path) -> int:
    manifest_path = root / "MANIFEST.md"
    if not manifest_path.exists():
        raise FileNotFoundError(f"MANIFEST.md not found in {root}")

    entries = [
        line.strip()
        for line in manifest_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    missing = [rel for rel in entries if not (root / rel).is_file()]
    if missing:
        raise FileNotFoundError(f"Manifest files missing on disk: {missing}")

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in entries:
            zf.write(root / rel, arcname=rel)

    # Verify ZIP contents match manifest exactly
    with zipfile.ZipFile(out_zip, "r") as zf:
        zipped = sorted(zf.namelist())
        expected = sorted(entries)
        if zipped != expected:
            raise AssertionError(f"ZIP mismatch: {zipped} != {expected}")

    return len(entries)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build ZIP matching MANIFEST.md exactly.")
    parser.add_argument("--root", default=".")
    parser.add_argument("--out", default="stylized-3d-engine.zip")
    args = parser.parse_args()

    count = build_zip_from_manifest(Path(args.root).resolve(), Path(args.out).resolve())
    print(f"Created {args.out} with {count} files matching MANIFEST.md.")


if __name__ == "__main__":
    main()
