"""Asset manager: manifest resolution, caching, checksums, license tracking, and safe placeholders."""

from __future__ import annotations

import hashlib
import json
import math
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_MANIFEST = Path(__file__).resolve().parent.parent / "config" / "assets.json"
ALLOWED_LICENSES = {"CC0-1.0", "CC0", "PDM-1.0", "PUBLIC_DOMAIN"}


@dataclass
class AssetRecord:
    id: str
    source: str
    url: str
    url_unverified: bool
    sha256: str
    license: str
    asset_type: str
    fmt: str
    scale: float
    forward_axis: str
    notes: str = ""


@dataclass
class ResolvedAsset:
    record: AssetRecord
    local_path: Optional[Path]
    is_placeholder: bool
    error: Optional[str] = None


def parse_asset_manifest(path: str | Path = DEFAULT_MANIFEST) -> Tuple[Path, Dict[str, AssetRecord]]:
    """Parse config/assets.json into a cache directory path and asset ID dictionary."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    cache_dir = Path(raw.get("cache_dir", "~/.cache/engine_assets")).expanduser()
    records: Dict[str, AssetRecord] = {}
    for item in raw.get("assets", []):
        lic = str(item.get("license", "")).upper()
        if lic not in ALLOWED_LICENSES:
            raise ValueError(f"Asset '{item.get('id')}' has non-CC0/PD license: '{lic}'")
        rec = AssetRecord(
            id=item["id"],
            source=item.get("source", "Unknown"),
            url=item["url"],
            url_unverified=bool(item.get("url_unverified", True)),
            sha256=item.get("sha256", ""),
            license=item["license"],
            asset_type=item["type"],
            fmt=item.get("format", "gltf"),
            scale=float(item.get("scale", 1.0)),
            forward_axis=str(item.get("forward_axis", "-Y")),
            notes=item.get("notes", ""),
        )
        records[rec.id] = rec
    return cache_dir, records


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_licenses_ledger(
    records: List[AssetRecord],
    out_path: str | Path,
) -> Path:
    """Persist verified license metadata for all assets used in a render."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "assets": [
            {
                "id": r.id,
                "source": r.source,
                "license": r.license,
                "url": r.url,
                "url_unverified": r.url_unverified,
                "sha256": r.sha256,
            }
            for r in records
        ],
    }
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


class AssetManager:
    """Downloads, caches, validates, and imports 3D assets into Blender with safe fallbacks."""

    def __init__(
        self,
        manifest_path: str | Path = DEFAULT_MANIFEST,
        cache_dir: Optional[str | Path] = None,
        offline_mode: bool = False,
    ) -> None:
        parsed_cache, self.records = parse_asset_manifest(manifest_path)
        self.cache_dir = Path(cache_dir).expanduser() if cache_dir else parsed_cache
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.offline_mode = offline_mode
        self.used_records: Dict[str, AssetRecord] = {}

    def resolve(self, asset_id: str, retries: int = 3, timeout_sec: int = 30) -> ResolvedAsset:
        if asset_id not in self.records:
            dummy = AssetRecord(
                id=asset_id,
                source="ProceduralFallback",
                url="",
                url_unverified=True,
                sha256="",
                license="CC0-1.0",
                asset_type="prop",
                fmt="procedural",
                scale=1.0,
                forward_axis="-Y",
            )
            return ResolvedAsset(
                record=dummy,
                local_path=None,
                is_placeholder=True,
                error=f"Unknown asset_id '{asset_id}' in manifest.",
            )

        rec = self.records[asset_id]
        self.used_records[asset_id] = rec
        asset_dir = self.cache_dir / asset_id
        asset_dir.mkdir(parents=True, exist_ok=True)

        cached = self._find_cached_model(asset_dir, rec.fmt)
        if cached is not None:
            if rec.sha256 and compute_sha256(cached) != rec.sha256:
                cached.unlink(missing_ok=True)
            else:
                return ResolvedAsset(record=rec, local_path=cached, is_placeholder=False)

        if self.offline_mode:
            return ResolvedAsset(
                record=rec,
                local_path=None,
                is_placeholder=True,
                error=f"Offline mode enabled and '{asset_id}' is not cached.",
            )

        raw_ext = ".zip" if rec.url.lower().endswith(".zip") else f".{rec.fmt}"
        download_target = asset_dir / f"download{raw_ext}"

        last_err: Optional[str] = None
        for attempt in range(1, retries + 1):
            try:
                req = urllib.request.Request(
                    rec.url,
                    headers={"User-Agent": "Stylized3DEngine/1.0 (+CC0-Asset-Fetcher)"},
                )
                with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                    data = resp.read()
                download_target.write_bytes(data)

                if rec.sha256:
                    actual = compute_sha256(download_target)
                    if actual != rec.sha256:
                        raise ValueError(
                            f"SHA256 mismatch for {asset_id}: expected {rec.sha256}, got {actual}"
                        )

                if download_target.suffix.lower() == ".zip":
                    with zipfile.ZipFile(download_target, "r") as zf:
                        zf.extractall(asset_dir)
                    model_file = self._find_cached_model(asset_dir, rec.fmt)
                else:
                    model_file = download_target

                if model_file is None or not model_file.exists():
                    raise FileNotFoundError(
                        f"Downloaded '{asset_id}' but no .{rec.fmt} file found in {asset_dir}"
                    )

                return ResolvedAsset(record=rec, local_path=model_file, is_placeholder=False)
            except (urllib.error.URLError, TimeoutError, zipfile.BadZipFile, ValueError, FileNotFoundError) as exc:
                last_err = f"Attempt {attempt}/{retries} failed for '{asset_id}': {exc}"
                time.sleep(min(2 * attempt, 5))

        return ResolvedAsset(
            record=rec,
            local_path=None,
            is_placeholder=True,
            error=last_err or f"Failed to resolve '{asset_id}'",
        )

    @staticmethod
    def _find_cached_model(asset_dir: Path, fmt: str) -> Optional[Path]:
        exts = [f".{fmt.lower()}"]
        if fmt.lower() == "gltf":
            exts = [".glb", ".gltf"]
        for ext in exts:
            matches = sorted(asset_dir.rglob(f"*{ext}"))
            if matches:
                return matches[0]
        return None

    def import_into_blender(
        self,
        asset_id: str,
        name_prefix: str = "",
        force_placeholder: bool = False,
    ) -> Tuple[List[Any], Optional[str]]:
        """Import an asset into the active Blender scene, normalizing scale, origin, and axis."""
        import bpy

        resolved = (
            ResolvedAsset(
                record=self.records.get(
                    asset_id,
                    AssetRecord(
                        id=asset_id,
                        source="Procedural",
                        url="",
                        url_unverified=True,
                        sha256="",
                        license="CC0-1.0",
                        asset_type="prop",
                        fmt="procedural",
                        scale=1.0,
                        forward_axis="-Y",
                    ),
                ),
                local_path=None,
                is_placeholder=True,
                error="Forced placeholder mode",
            )
            if force_placeholder
            else self.resolve(asset_id)
        )

        if resolved.is_placeholder or resolved.local_path is None:
            objs = self._create_procedural_placeholder(
                asset_id=asset_id,
                asset_type=resolved.record.asset_type,
                name_prefix=name_prefix,
            )
            return objs, resolved.error

        before = set(bpy.data.objects)
        path_str = str(resolved.local_path)
        ext = resolved.local_path.suffix.lower()

        try:
            if ext in {".glb", ".gltf"}:
                bpy.ops.import_scene.gltf(filepath=path_str)
            elif ext == ".fbx":
                bpy.ops.import_scene.fbx(filepath=path_str)
            elif ext == ".obj":
                bpy.ops.wm.obj_import(filepath=path_str)
            elif ext == ".blend":
                with bpy.data.libraries.load(path_str, link=False) as (data_from, data_to):
                    data_to.objects = list(data_from.objects)
                for obj in data_to.objects:
                    if obj is not None:
                        bpy.context.collection.objects.link(obj)
            else:
                raise ValueError(f"Unsupported asset format: {ext}")
        except Exception as exc:
            objs = self._create_procedural_placeholder(
                asset_id=asset_id,
                asset_type=resolved.record.asset_type,
                name_prefix=name_prefix,
            )
            return objs, f"Blender import failed for '{asset_id}': {exc}"

        imported = [obj for obj in bpy.data.objects if obj not in before]
        self._normalize_objects(imported, resolved.record, name_prefix)
        return imported, None

    @staticmethod
    def _normalize_objects(objects: List[Any], record: AssetRecord, name_prefix: str) -> None:
        import mathutils

        roots = [o for o in objects if o.parent is None]
        axis_rot = {
            "-Y": 0.0,
            "+Y": math.pi,
            "Y": math.pi,
            "+X": -math.pi / 2.0,
            "-X": math.pi / 2.0,
        }.get(record.forward_axis.upper(), 0.0)

        for obj in objects:
            if name_prefix:
                obj.name = f"{name_prefix}_{obj.name}"

        for root in roots:
            root.scale = (
                root.scale[0] * record.scale,
                root.scale[1] * record.scale,
                root.scale[2] * record.scale,
            )
            if abs(axis_rot) > 1e-4:
                root.rotation_euler[2] += axis_rot

        # Shift root Z so bounding box bottom rests at Z = 0
        min_z = None
        for obj in objects:
            if obj.type == "MESH":
                for corner in obj.bound_box:
                    world_pt = obj.matrix_world @ mathutils.Vector(corner)
                    if min_z is None or world_pt.z < min_z:
                        min_z = world_pt.z
        if min_z is not None and abs(min_z) > 1e-4:
            for root in roots:
                root.location.z -= min_z

    @staticmethod
    def _create_procedural_placeholder(
        asset_id: str,
        asset_type: str,
        name_prefix: str = "",
    ) -> List[Any]:
        """Create a clean stylized primitive placeholder so the pipeline never crashes."""
        import bpy

        label = f"{name_prefix}_{asset_id}_placeholder" if name_prefix else f"{asset_id}_placeholder"
        created: List[Any] = []

        if asset_type == "character":
            # Stylized capsule-like character proxy: body + head + two eye spheres
            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.35, location=(0.0, 0.0, 0.75))
            body = bpy.context.active_object
            body.name = f"{label}_body"
            body.scale = (0.85, 0.7, 1.35)
            created.append(body)

            bpy.ops.mesh.primitive_uv_sphere_add(radius=0.28, location=(0.0, 0.0, 1.48))
            head = bpy.context.active_object
            head.name = f"{label}_head"
            head.parent = body
            head.matrix_parent_inverse = body.matrix_world.inverted()
            created.append(head)

            for side, x_off in (("L", -0.09), ("R", 0.09)):
                bpy.ops.mesh.primitive_uv_sphere_add(
                    radius=0.055, location=(x_off, -0.24, 1.50)
                )
                eye = bpy.context.active_object
                eye.name = f"{label}_eye_{side}"
                eye.parent = body
                eye.matrix_parent_inverse = body.matrix_world.inverted()
                created.append(eye)

        elif asset_type == "environment":
            bpy.ops.mesh.primitive_plane_add(size=24.0, location=(0.0, 0.0, 0.0))
            ground = bpy.context.active_object
            ground.name = f"{label}_ground"
            created.append(ground)

        else:
            bpy.ops.mesh.primitive_cube_add(size=0.6, location=(0.0, 0.0, 0.3))
            prop = bpy.context.active_object
            prop.name = label
            created.append(prop)

        return created
