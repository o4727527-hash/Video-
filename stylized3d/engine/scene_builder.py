"""Scene builder: imports environment, characters, props, ground-snaps, avoids overlaps, and animates."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from engine.assets import AssetManager


@dataclass
class BuiltScene:
    scene_id: str
    main_character: Optional[Any]
    characters: List[Any] = field(default_factory=list)
    props: List[Any] = field(default_factory=list)
    environment_objs: List[Any] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


def clear_scene() -> None:
    """Remove all objects and orphan data from the current Blender scene."""
    import bpy

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for block_coll in (
        bpy.data.meshes,
        bpy.data.materials,
        bpy.data.lights,
        bpy.data.cameras,
        bpy.data.actions,
    ):
        for block in list(block_coll):
            if block.users == 0:
                block_coll.remove(block)


def _root_of(objects: List[Any]) -> Optional[Any]:
    roots = [o for o in objects if o.parent is None]
    if roots:
        return roots[0]
    return objects[0] if objects else None


def snap_to_ground(
    obj: Any,
    ground_objects: List[Any],
    ray_start_z: float = 20.0,
) -> None:
    """Raycast downward onto environment geometry to place object cleanly on ground."""
    import bpy
    import mathutils

    if not ground_objects:
        return
    depsgraph = bpy.context.evaluated_depsgraph_get()
    origin = mathutils.Vector((obj.location.x, obj.location.y, ray_start_z))
    direction = mathutils.Vector((0.0, 0.0, -1.0))

    hit, location, _normal, _idx, hit_obj, _mat = bpy.context.scene.ray_cast(
        depsgraph, origin, direction
    )
    if hit and hit_obj in ground_objects:
        obj.location.z = location.z


def resolve_xy_overlap(
    position: Tuple[float, float, float],
    occupied: List[Tuple[float, float, float]],
    min_radius: float = 0.85,
) -> Tuple[float, float, float]:
    """Nudge XY coordinates outward if another character/prop already occupies that radius."""
    x, y, z = position
    for step in range(12):
        conflict = False
        for ox, oy, r in occupied:
            dist = math.hypot(x - ox, y - oy)
            if dist < (min_radius + r) * 0.5:
                conflict = True
                angle = (step * 0.85) + 0.35
                x += math.cos(angle) * min_radius * 0.65
                y += math.sin(angle) * min_radius * 0.65
                break
        if not conflict:
            break
    occupied.append((x, y, min_radius))
    return (x, y, z)


def apply_animation_clip(
    root_obj: Any,
    clip_name: str,
    start_frame: int,
    end_frame: int,
) -> None:
    """Bind a bundled NLA/Action clip to the character armature and loop across the shot."""
    import bpy

    armatures = [root_obj] if root_obj.type == "ARMATURE" else [
        c for c in root_obj.children_recursive if c.type == "ARMATURE"
    ]
    if not armatures:
        # Subtle procedural breathing/bobbing for non-rigged placeholder characters
        root_obj.keyframe_insert(data_path="location", frame=start_frame)
        mid = (start_frame + end_frame) // 2
        root_obj.location.z += 0.04
        root_obj.keyframe_insert(data_path="location", frame=mid)
        root_obj.location.z -= 0.04
        root_obj.keyframe_insert(data_path="location", frame=end_frame)
        return

    arm = armatures[0]
    if arm.animation_data is None:
        arm.animation_data_create()

    matched_action = None
    for action in bpy.data.actions:
        if clip_name and clip_name.lower() in action.name.lower():
            matched_action = action
            break
    if matched_action is None and bpy.data.actions:
        matched_action = bpy.data.actions[0]

    if matched_action is not None:
        arm.animation_data.action = matched_action
        track = arm.animation_data.nla_tracks.new()
        strip = track.strips.new(matched_action.name, start_frame, matched_action)
        action_len = max(1.0, matched_action.frame_range[1] - matched_action.frame_range[0])
        strip.repeat = max(1.0, (end_frame - start_frame) / action_len)


def setup_eye_look_at(root_obj: Any, target_obj: Any) -> None:
    """Add damped track constraints to eye bones if the rig exposes them."""
    armatures = [root_obj] if root_obj.type == "ARMATURE" else [
        c for c in root_obj.children_recursive if c.type == "ARMATURE"
    ]
    if not armatures or target_obj is None:
        return
    arm = armatures[0]
    for pbone in arm.pose.bones:
        lname = pbone.name.lower()
        if "eye" in lname and ("l" in lname or "r" in lname or "look" in lname):
            con = pbone.constraints.new(type="DAMPED_TRACK")
            con.target = target_obj
            con.track_axis = "TRACK_Y"


def scatter_background_props(
    asset_manager: AssetManager,
    prop_ids: List[str],
    ground_objects: List[Any],
    occupied: List[Tuple[float, float, float]],
    seed: int,
    count: int = 6,
    force_placeholder: bool = False,
) -> Tuple[List[Any], List[str]]:
    """Scatter instanced/duplicated background props in an outer ring for depth."""
    if not prop_ids:
        return [], []
    rng = random.Random(seed)
    scattered: List[Any] = []
    errors: List[str] = []

    for i in range(count):
        pid = prop_ids[i % len(prop_ids)]
        objs, err = asset_manager.import_into_blender(
            pid,
            name_prefix=f"scatter_{i}",
            force_placeholder=force_placeholder,
        )
        if err:
            errors.append(err)
        root = _root_of(objs)
        if root is None:
            continue
        angle = rng.uniform(0.0, math.tau)
        radius = rng.uniform(3.5, 7.5)
        pos = resolve_xy_overlap(
            (math.cos(angle) * radius, math.sin(angle) * radius, 0.0),
            occupied,
            min_radius=0.7,
        )
        root.location = pos
        root.rotation_euler[2] = rng.uniform(0.0, math.tau)
        s = rng.uniform(0.75, 1.25)
        root.scale = (root.scale[0] * s, root.scale[1] * s, root.scale[2] * s)
        snap_to_ground(root, ground_objects)
        scattered.extend(objs)

    return scattered, errors


def build_scene_from_spec(
    scene_spec: Dict[str, Any],
    asset_manager: AssetManager,
    start_frame: int = 1,
    end_frame: int = 48,
    force_placeholder: bool = False,
) -> BuiltScene:
    """Assemble environment, characters, props, animations, and scatter for one scene."""
    import mathutils

    clear_scene()
    errors: List[str] = []
    occupied: List[Tuple[float, float, float]] = []

    env_objs, env_err = asset_manager.import_into_blender(
        scene_spec["environment"],
        name_prefix="env",
        force_placeholder=force_placeholder,
    )
    if env_err:
        errors.append(env_err)
    ground_meshes = [o for o in env_objs if o.type == "MESH"]

    char_roots: List[Any] = []
    for idx, c_spec in enumerate(scene_spec.get("characters", [])):
        c_objs, c_err = asset_manager.import_into_blender(
            c_spec["asset_id"],
            name_prefix=f"char_{idx}",
            force_placeholder=force_placeholder,
        )
        if c_err:
            errors.append(c_err)
        root = _root_of(c_objs)
        if root is None:
            continue
        pos = resolve_xy_overlap(tuple(c_spec["position"]), occupied, min_radius=0.9)
        root.location = pos

        facing_vec = mathutils.Vector(c_spec["facing"])
        if facing_vec.length > 1e-4:
            yaw = math.atan2(facing_vec.y, facing_vec.x) + math.pi / 2.0
            root.rotation_euler[2] = yaw

        snap_to_ground(root, ground_meshes)
        apply_animation_clip(root, c_spec.get("animation_clip", "idle"), start_frame, end_frame)
        char_roots.append(root)

    prop_roots: List[Any] = []
    for idx, p_spec in enumerate(scene_spec.get("props", [])):
        p_objs, p_err = asset_manager.import_into_blender(
            p_spec["asset_id"],
            name_prefix=f"prop_{idx}",
            force_placeholder=force_placeholder,
        )
        if p_err:
            errors.append(p_err)
        root = _root_of(p_objs)
        if root is None:
            continue
        pos = resolve_xy_overlap(tuple(p_spec["position"]), occupied, min_radius=0.6)
        root.location = pos
        root.rotation_euler[2] = math.radians(float(p_spec.get("rotation_z_deg", 0.0)))
        sc = float(p_spec.get("scale", 1.0))
        root.scale = (root.scale[0] * sc, root.scale[1] * sc, root.scale[2] * sc)
        snap_to_ground(root, ground_meshes)
        prop_roots.append(root)

    # Scatter extra instances of scene props for richer framing if props are provided
    prop_ids = [p["asset_id"] for p in scene_spec.get("props", [])]
    if prop_ids:
        scattered, scat_errs = scatter_background_props(
            asset_manager=asset_manager,
            prop_ids=prop_ids,
            ground_objects=ground_meshes,
            occupied=occupied,
            seed=int(scene_spec.get("seed", 42)),
            count=4,
            force_placeholder=force_placeholder,
        )
        prop_roots.extend(scattered)
        errors.extend(scat_errs)

    main_char = char_roots[0] if char_roots else None
    return BuiltScene(
        scene_id=scene_spec["id"],
        main_character=main_char,
        characters=char_roots,
        props=prop_roots,
        environment_objs=env_objs,
        errors=errors,
    )
