"""Verify asset URLs, sizes, and licenses in config/assets.json, optionally populating SHA-256."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engine.assets import ALLOWED_LICENSES


def check_url_head(url: str, timeout: int = 15) -> tuple[bool, int, str]:
    req = urllib.request.Request(
        url,
        method="HEAD",
        headers={"User-Agent": "Stylized3DEngine-Verifier/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            size = int(resp.headers.get("Content-Length", "0") or 0)
            return True, size, f"HTTP {resp.status}"
    except urllib.error.HTTPError as exc:
        return False, 0, f"HTTP {exc.code}"
    except urllib.error.URLError as exc:
        return False, 0, str(exc.reason)


def download_and_hash(url: str, timeout: int = 60) -> tuple[str, int]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Stylized3DEngine-Verifier/1.0"},
    )
    h = hashlib.sha256()
    total = 0
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            h.update(chunk)
            total += len(chunk)
    return h.hexdigest(), total


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify CC0 asset URLs and populate SHA-256.")
    parser.add_argument("--manifest", default="config/assets.json")
    parser.add_argument("--write-hashes", action="store_true")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    data = json.loads(manifest_path.read_text(encoding="utf-8"))

    all_ok = True
    for item in data.get("assets", []):
        aid = item["id"]
        lic = str(item.get("license", "")).upper()
        lic_ok = lic in ALLOWED_LICENSES
        ok, size, status = check_url_head(item["url"])

        if ok and args.write_hashes:
            try:
                sha, dl_size = download_and_hash(item["url"])
                item["sha256"] = sha
                item["url_unverified"] = False
                size = dl_size
            except Exception as exc:
                ok = False
                status = f"Download failed: {exc}"

        if not ok or not lic_ok:
            all_ok = False
        print(f"[{ 'OK' if ok and lic_ok else 'FAIL' }] {aid} | {status} | size={size} | license={lic}")

    if args.write_hashes:
        manifest_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"Updated manifest saved to {manifest_path}")

    if not all_ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
