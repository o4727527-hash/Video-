"""Central configuration loader, repo paths, JSON helpers and logging.

All scripts import this module instead of hard-coding paths or duplicating
YAML reading. Defaults are conservative and every missing value falls back
silently so the pipeline never crashes on one bad key.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

import yaml

# scripts/utils/config_loader.py -> parents[2] == repository root
ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "config" / "config.yml"

try:  # optional local .env loading; harmless when file/package absent
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except Exception:
    pass


def load_config(path: str | Path | None = None) -> dict:
    p = Path(path) if path else CONFIG_PATH
    try:
        with open(p, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
        if not isinstance(data, dict):
            logging.warning("Config root is not a mapping; using empty dict")
            return {}
        return data
    except Exception as exc:  # defensive: pipeline must keep running
        logging.warning("Cannot load config %s: %s", p, exc)
        return {}


CFG: dict = load_config()


def get(section: str, key=None, default=None):
    node = CFG.get(section, {})
    if not isinstance(node, dict):
        return default
    if key is None:
        return node
    if not isinstance(key, str):  # caller passed the default as the 2nd positional arg
        return node if node else default
    return node.get(key, default)


def path(relative: str) -> Path:
    """Resolve a repo-relative path and ensure its parent directory exists."""
    p = ROOT / relative
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def env(name: str, default=None):
    value = os.getenv(name)
    return value if value not in (None, "") else default


def dry_run() -> bool:
    return str(env("DRY_RUN", "true")).strip().lower() in ("1", "true", "yes", "on")


def music_volume() -> float:
    try:
        return float(env("MUSIC_VOLUME", get("audio", "music_volume_default", 0.30)))
    except (TypeError, ValueError):
        return 0.30


def ensure_dirs() -> None:
    for rel in ("output", "data", ".cache", "logs"):
        (ROOT / rel).mkdir(parents=True, exist_ok=True)


def write_json(path: str | Path, obj) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)
    return p


def read_json(path: str | Path, default):
    p = Path(path)
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        logging.warning("Could not read JSON %s: %s; using default", p, exc)
        return default


def setup_logging() -> logging.Logger:
    ensure_dirs()
    logger = logging.getLogger("vynix")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        stream = logging.StreamHandler()
        stream.setFormatter(fmt)
        logger.addHandler(stream)
        file_handler = logging.FileHandler(path("logs/run.log"), encoding="utf-8")
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)
    logger.propagate = False
    return logger
