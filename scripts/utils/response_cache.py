"""JSON response cache keyed by SHA256(system prompt + user prompt)[:20]."""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path


class ResponseCache:
    def __init__(self, directory: str | Path = ".cache"):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def key_for(system_prompt: str, user_prompt: str) -> str:
        material = f"{system_prompt}\n---\n{user_prompt}"
        return hashlib.sha256(material.encode("utf-8")).hexdigest()[:20]

    def get(self, key: str):
        f = self.dir / f"{key}.json"
        if not f.exists():
            return None
        try:
            return json.loads(f.read_text(encoding="utf-8"))
        except Exception as exc:
            logging.warning("Cache file unreadable %s: %s", f, exc)
            return None

    def put(self, key: str, obj) -> None:
        try:
            target = self.dir / f"{key}.json"
            target.write_text(
                json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except Exception as exc:
            logging.warning("Cache write failed for %s: %s", key, exc)
