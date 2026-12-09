"""Data-driven low-poly 3D world and prop loader."""

from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"


@dataclass(frozen=True)
class PropPart:
    shape: str  # "box" | "cylinder" | "cone" | "sphere"
    pos: Tuple[float, float, float]
    size: Tuple[float, float, float]
    color: str


@dataclass(frozen=True)
class PropDefinition:
    name: str
    category: str
    footprint: Tuple[float, float]
    parts: Tuple[PropPart, ...]


@dataclass(frozen=True)
class PropInstance:
    definition: PropDefinition
    pos: Tuple[float, float, float]
    rot_deg: float
    scale: float


@dataclass(frozen=True)
class GroundPatch:
    vertices: Tuple[Tuple[float, float, float], ...]
    color: str


@dataclass
class WorldScene:
    name: str
    ground: Dict[str, object]
    sky: Dict[str, object]
    fog: Dict[str, object]
    flat_palette: Tuple[str, ...]
    ambient_bed: str
    prop_instances: List[PropInstance] = field(default_factory=list)
    ground_patches: List[GroundPatch] = field(default_factory=list)
    seed: int = 0


_WORLDS_CACHE: Optional[Dict[str, dict]] = None
_PROPS_CACHE: Optional[Dict[str, PropDefinition]] = None


def _load_worlds_raw() -> Dict[str, dict]:
    global _WORLDS_CACHE
    if _WORLDS_CACHE is None:
        with open(CONFIG_DIR / "worlds.json", "r", encoding="utf-8") as f:
            data = json.load(f)
        _WORLDS_CACHE = data.get("worlds", {})
    return _WORLDS_CACHE


def _load_props_raw() -> Dict[str, PropDefinition]:
    global _PROPS_CACHE
    if _PROPS_CACHE is None:
        with open(CONFIG_DIR / "props.json", "r", encoding="utf-8") as f:
            data = json.load(f)
        parsed: Dict[str, PropDefinition] = {}
        for name, spec in data.get("props", {}).items():
            parts = tuple(
                PropPart(
                    shape=str(p["shape"]),
                    pos=(float(p["pos"][0]), float(p["pos"][1]), float(p["pos"][2])),
                    size=(float(p["size"][0]), float(p["size"][1]), float(p["size"][2])),
                    color=str(p["color"]),
                )
                for p in spec.get("parts", [])
            )
            fp = spec.get("footprint", [1.0, 1.0])
            parsed[name] = PropDefinition(
                name=name,
                category=str(spec.get("category", "misc")),
                footprint=(float(fp[0]), float(fp[1])),
                parts=parts,
            )
        _PROPS_CACHE = parsed
    return _PROPS_CACHE


def clear_cache() -> None:
    """Reset JSON config caches (useful in tests)."""
    global _WORLDS_CACHE, _PROPS_CACHE
    _WORLDS_CACHE = None
    _PROPS_CACHE = None


def list_worlds() -> List[str]:
    return sorted(_load_worlds_raw().keys())


def list_props() -> List[str]:
    return sorted(_load_props_raw().keys())


def get_prop_definition(name: str) -> PropDefinition:
    props = _load_props_raw()
    if name not in props:
        raise ValueError(f"Unknown prop '{name}'. Available: {sorted(props.keys())}")
    return props[name]


def _hex_shift(hex_color: str, delta: int) -> str:
    h = hex_color.lstrip("#")
    r = max(0, min(255, int(h[0:2], 16) + delta))
    g = max(0, min(255, int(h[2:4], 16) + delta))
    b = max(0, min(255, int(h[4:6], 16) + delta))
    return f"#{r:02x}{g:02x}{b:02x}"


def _build_ground_patches(ground_cfg: dict, seed: int) -> List[GroundPatch]:
    rng = random.Random(seed)
    base_color = str(ground_cfg.get("color", "#8c7355"))
    grid_color = str(ground_cfg.get("grid_color", "#735d42"))
    elevation = float(ground_cfg.get("elevation", 0.05))

    patches: List[GroundPatch] = []
    xs = [-12.0, -6.0, 0.0, 6.0, 12.0]
    zs = [1.5, 5.5, 10.0, 16.0, 24.0]

    def elev(ix: int, iz: int) -> float:
        if elevation <= 0.0:
            return 0.0
        wave = math.sin(ix * 1.3 + iz * 0.9 + (seed % 17)) * elevation
        jitter = (rng.random() - 0.5) * elevation * 0.5
        return round(wave + jitter, 4)

    heights = [[elev(ix, iz) for ix in range(len(xs))] for iz in range(len(zs))]
    for iz in range(len(zs) - 1):
        for ix in range(len(xs) - 1):
            x0, x1 = xs[ix], xs[ix + 1]
            z0, z1 = zs[iz], zs[iz + 1]
            v00 = (x0, heights[iz][ix], z0)
            v10 = (x1, heights[iz][ix + 1], z0)
            v11 = (x1, heights[iz + 1][ix + 1], z1)
            v01 = (x0, heights[iz + 1][ix], z1)
            c = base_color if (ix + iz) % 2 == 0 else grid_color
            delta = rng.randint(-6, 6)
            patches.append(GroundPatch(vertices=(v00, v10, v11, v01), color=_hex_shift(c, delta)))
    return patches


def load_world(
    name: str,
    seed: int = 42,
    extra_props: Optional[List[dict]] = None,
) -> WorldScene:
    """Build a complete low-poly WorldScene from config/worlds.json & config/props.json."""
    worlds = _load_worlds_raw()
    if name not in worlds:
        raise ValueError(f"Unknown world '{name}'. Available: {sorted(worlds.keys())}")
    props_lib = _load_props_raw()
    w = worlds[name]

    prop_instances: List[PropInstance] = []
    for item in w.get("props", []):
        p_name = str(item["name"])
        if p_name not in props_lib:
            raise ValueError(f"World '{name}' references unknown prop '{p_name}'")
        pos = item.get("pos", [0, 0, 6])
        prop_instances.append(
            PropInstance(
                definition=props_lib[p_name],
                pos=(float(pos[0]), float(pos[1]), float(pos[2])),
                rot_deg=float(item.get("rot", 0.0)),
                scale=float(item.get("scale", 1.0)),
            )
        )

    if extra_props:
        rng = random.Random(seed + 101)
        for idx, ep in enumerate(extra_props):
            if isinstance(ep, str):
                p_name = ep
                angle = -3.2 + (idx % 5) * 1.6
                pos = (angle, 0.0, 6.0 + (idx // 5) * 2.5)
                rot = rng.uniform(-30.0, 30.0)
                scale = 1.0
            else:
                p_name = str(ep["name"])
                raw_pos = ep.get("pos", [-2.0 + idx * 1.5, 0.0, 6.5])
                pos = (float(raw_pos[0]), float(raw_pos[1]), float(raw_pos[2]))
                rot = float(ep.get("rot", 0.0))
                scale = float(ep.get("scale", 1.0))
            if p_name not in props_lib:
                raise ValueError(f"Extra prop '{p_name}' not found in props.json")
            prop_instances.append(
                PropInstance(
                    definition=props_lib[p_name],
                    pos=pos,
                    rot_deg=rot,
                    scale=scale,
                )
            )

    ground_cfg = dict(w["ground"])
    sky_cfg = dict(w["sky"])
    fog_cfg = dict(w["fog"])
    palette = tuple(str(c) for c in w.get("flat_palette", []))
    ambient_bed = str(w.get("ambient_bed", "wind"))
    ground_patches = _build_ground_patches(ground_cfg, seed=seed)

    return WorldScene(
        name=name,
        ground=ground_cfg,
        sky=sky_cfg,
        fog=fog_cfg,
        flat_palette=palette,
        ambient_bed=ambient_bed,
        prop_instances=prop_instances,
        ground_patches=ground_patches,
        seed=seed,
    )
