"""Lighting rig: HDRI world + 3-point key/fill/rim + 6 mood presets + optional cheap fog."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from engine.assets import AssetManager
from engine.enums import Mood, TimeOfDay


@dataclass(frozen=True)
class MoodLightingPreset:
    key_color: Tuple[float, float, float]
    key_energy: float
    fill_color: Tuple[float, float, float]
    fill_energy: float
    rim_color: Tuple[float, float, float]
    rim_energy: float
    world_color: Tuple[float, float, float]
    world_strength: float
    fog_density: float
    fog_color: Tuple[float, float, float]


MOOD_PRESETS: Dict[str, MoodLightingPreset] = {
    Mood.WARM_NOSTALGIC.value: MoodLightingPreset(
        key_color=(1.0, 0.80, 0.56),
        key_energy=380.0,
        fill_color=(0.70, 0.82, 1.0),
        fill_energy=95.0,
        rim_color=(1.0, 0.65, 0.35),
        rim_energy=240.0,
        world_color=(0.95, 0.72, 0.52),
        world_strength=0.65,
        fog_density=0.012,
        fog_color=(1.0, 0.85, 0.68),
    ),
    Mood.COZY_WONDER.value: MoodLightingPreset(
        key_color=(1.0, 0.88, 0.72),
        key_energy=340.0,
        fill_color=(0.62, 0.76, 1.0),
        fill_energy=110.0,
        rim_color=(0.95, 0.82, 1.0),
        rim_energy=210.0,
        world_color=(0.60, 0.74, 0.96),
        world_strength=0.70,
        fog_density=0.010,
        fog_color=(0.82, 0.88, 1.0),
    ),
    Mood.EPIC_ADVENTURE.value: MoodLightingPreset(
        key_color=(1.0, 0.92, 0.80),
        key_energy=460.0,
        fill_color=(0.55, 0.74, 1.0),
        fill_energy=120.0,
        rim_color=(1.0, 0.75, 0.40),
        rim_energy=310.0,
        world_color=(0.68, 0.82, 1.0),
        world_strength=0.85,
        fog_density=0.008,
        fog_color=(0.88, 0.92, 1.0),
    ),
    Mood.MYSTERIOUS_TENSE.value: MoodLightingPreset(
        key_color=(0.68, 0.84, 1.0),
        key_energy=240.0,
        fill_color=(0.28, 0.38, 0.62),
        fill_energy=65.0,
        rim_color=(0.45, 0.90, 0.85),
        rim_energy=260.0,
        world_color=(0.14, 0.20, 0.34),
        world_strength=0.45,
        fog_density=0.024,
        fog_color=(0.35, 0.48, 0.68),
    ),
    Mood.MELANCHOLIC_RAIN.value: MoodLightingPreset(
        key_color=(0.76, 0.84, 0.96),
        key_energy=210.0,
        fill_color=(0.45, 0.56, 0.72),
        fill_energy=80.0,
        rim_color=(0.70, 0.82, 1.0),
        rim_energy=175.0,
        world_color=(0.34, 0.42, 0.56),
        world_strength=0.55,
        fog_density=0.022,
        fog_color=(0.55, 0.64, 0.76),
    ),
    Mood.BRIGHT_COMEDIC.value: MoodLightingPreset(
        key_color=(1.0, 0.96, 0.88),
        key_energy=420.0,
        fill_color=(0.80, 0.90, 1.0),
        fill_energy=160.0,
        rim_color=(1.0, 0.92, 0.65),
        rim_energy=220.0,
        world_color=(0.78, 0.90, 1.0),
        world_strength=0.95,
        fog_density=0.003,
        fog_color=(0.95, 0.97, 1.0),
    ),
}

TIME_KEY_ELEVATION_DEG: Dict[str, float] = {
    TimeOfDay.DAWN.value: 18.0,
    TimeOfDay.MORNING.value: 36.0,
    TimeOfDay.NOON.value: 62.0,
    TimeOfDay.GOLDEN_HOUR.value: 20.0,
    TimeOfDay.DUSK.value: 14.0,
    TimeOfDay.NIGHT.value: 40.0,
}


def _create_area_light(
    name: str,
    location: Tuple[float, float, float],
    target_pos: Tuple[float, float, float],
    color: Tuple[float, float, float],
    energy: float,
    size: float,
) -> Any:
    import bpy
    import mathutils

    ldata = bpy.data.lights.new(name=name, type="AREA")
    ldata.color = color
    ldata.energy = energy
    ldata.size = size
    lobj = bpy.data.objects.new(name=name, object_data=ldata)
    bpy.context.collection.objects.link(lobj)
    lobj.location = location

    direction = mathutils.Vector(target_pos) - mathutils.Vector(location)
    rot_quat = direction.to_track_quat("-Z", "Y")
    lobj.rotation_euler = rot_quat.to_euler()
    return lobj


def setup_lighting(
    mood: str,
    time_of_day: str,
    target_obj: Optional[Any] = None,
    asset_manager: Optional[AssetManager] = None,
    volumetric_fog: bool = False,
    force_placeholder: bool = False,
) -> None:
    """Configure HDRI/procedural world, 3-point key/fill/rim rig, and optional cheap fog."""
    import bpy

    preset = MOOD_PRESETS.get(mood, MOOD_PRESETS[Mood.WARM_NOSTALGIC.value])
    scene = bpy.context.scene

    # World setup
    world = scene.world or bpy.data.worlds.new("EngineWorld")
    scene.world = world
    world.use_nodes = True
    wnodes = world.node_tree.nodes
    wlinks = world.node_tree.links
    wnodes.clear()

    w_out = wnodes.new("ShaderNodeOutputWorld")
    w_bg = wnodes.new("ShaderNodeBackground")
    w_bg.inputs["Color"].default_value = (*preset.world_color, 1.0)
    w_bg.inputs["Strength"].default_value = preset.world_strength
    wlinks.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    # Try HDRI if asset_manager is active and not in placeholder mode
    if asset_manager is not None and not force_placeholder:
        hdri_id = (
            "hdri_polyhaven_moonlit_night"
            if time_of_day == TimeOfDay.NIGHT.value
            else "hdri_polyhaven_golden_bay"
        )
        resolved = asset_manager.resolve(hdri_id)
        if not resolved.is_placeholder and resolved.local_path is not None:
            try:
                tex = wnodes.new("ShaderNodeTexEnvironment")
                tex.image = bpy.data.images.load(str(resolved.local_path), check_existing=True)
                wlinks.new(tex.outputs["Color"], w_bg.inputs["Color"])
            except Exception:
                pass

    # Optional cheap volumetric fog box around scene
    if volumetric_fog and preset.fog_density > 0.0:
        bpy.ops.mesh.primitive_cube_add(size=22.0, location=(0.0, 0.0, 6.0))
        fog_box = bpy.context.active_object
        fog_box.name = "Engine_Volumetric_Fog"
        fog_mat = bpy.data.materials.new("Engine_Fog_Mat")
        fog_mat.use_nodes = True
        fnodes = fog_mat.node_tree.nodes
        flinks = fog_mat.node_tree.links
        fnodes.clear()
        f_out = fnodes.new("ShaderNodeOutputMaterial")
        f_vol = fnodes.new("ShaderNodeVolumePrincipled")
        f_vol.inputs["Color"].default_value = (*preset.fog_color, 1.0)
        f_vol.inputs["Density"].default_value = preset.fog_density
        f_vol.inputs["Anisotropy"].default_value = 0.35
        flinks.new(f_vol.outputs["Volume"], f_out.inputs["Volume"])
        fog_box.data.materials.append(fog_mat)

    target_pos = (
        (target_obj.location.x, target_obj.location.y, target_obj.location.z + 1.1)
        if target_obj is not None
        else (0.0, 0.0, 1.1)
    )

    elev = math.radians(TIME_KEY_ELEVATION_DEG.get(time_of_day, 32.0))
    key_dist = 5.5
    key_pos = (
        target_pos[0] + math.cos(elev) * key_dist * 0.78,
        target_pos[1] - math.cos(elev) * key_dist * 0.62,
        target_pos[2] + math.sin(elev) * key_dist + 1.0,
    )
    fill_pos = (target_pos[0] - 4.2, target_pos[1] - 3.6, target_pos[2] + 2.0)
    rim_pos = (target_pos[0] - 2.2, target_pos[1] + 4.4, target_pos[2] + 3.0)

    _create_area_light("Key_Light", key_pos, target_pos, preset.key_color, preset.key_energy, size=2.4)
    _create_area_light("Fill_Light", fill_pos, target_pos, preset.fill_color, preset.fill_energy, size=4.2)
    _create_area_light("Rim_Light", rim_pos, target_pos, preset.rim_color, preset.rim_energy, size=1.6)
