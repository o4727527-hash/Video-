"""Camera rig: shot presets, Bezier-path camera moves, 35-85mm lenses, DOF auto-focus, and motion blur."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from engine.enums import CameraMove, ShotType


@dataclass(frozen=True)
class ShotPreset:
    distance: float
    height_offset: float
    focal_mm: float
    aperture_fstop: float


SHOT_PRESETS: Dict[str, ShotPreset] = {
    ShotType.EXTREME_WIDE.value: ShotPreset(distance=7.5, height_offset=2.2, focal_mm=35.0, aperture_fstop=5.6),
    ShotType.WIDE.value: ShotPreset(distance=4.8, height_offset=1.5, focal_mm=38.0, aperture_fstop=4.0),
    ShotType.MEDIUM.value: ShotPreset(distance=3.0, height_offset=1.35, focal_mm=50.0, aperture_fstop=2.8),
    ShotType.MEDIUM_CLOSE.value: ShotPreset(distance=2.1, height_offset=1.42, focal_mm=65.0, aperture_fstop=2.2),
    ShotType.CLOSE_UP.value: ShotPreset(distance=1.45, height_offset=1.48, focal_mm=85.0, aperture_fstop=1.8),
    ShotType.LOW_ANGLE_HERO.value: ShotPreset(distance=2.7, height_offset=0.55, focal_mm=42.0, aperture_fstop=2.8),
}


def setup_camera(
    shot_type: str,
    camera_move: str,
    start_frame: int,
    end_frame: int,
    target_obj: Optional[Any] = None,
    motion_blur: bool = False,
) -> Any:
    """Create a vertical 9:16 camera with Bezier-path animation and auto-focus DOF."""
    import bpy
    import mathutils

    scene = bpy.context.scene
    scene.render.use_motion_blur = motion_blur
    if motion_blur:
        scene.render.motion_blur_shutter = 0.45

    preset = SHOT_PRESETS.get(shot_type, SHOT_PRESETS[ShotType.MEDIUM.value])

    # Create focus target empty on the subject's upper torso/head
    focus_empty = bpy.data.objects.new("Camera_Focus_Target", None)
    bpy.context.collection.objects.link(focus_empty)
    base_target = (
        mathutils.Vector((target_obj.location.x, target_obj.location.y, target_obj.location.z + 1.25))
        if target_obj is not None
        else mathutils.Vector((0.0, 0.0, 1.25))
    )
    focus_empty.location = base_target

    cam_data = bpy.data.cameras.new("Engine_Camera")
    cam_data.lens = max(35.0, min(85.0, preset.focal_mm))
    cam_data.sensor_width = 36.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = focus_empty
    cam_data.dof.aperture_fstop = preset.aperture_fstop

    cam_obj = bpy.data.objects.new("Engine_Camera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    # Track-to constraint keeps subject framed smoothly throughout Bezier path move
    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = focus_empty
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    # Build Bezier path for camera motion
    d = preset.distance
    hz = base_target.z - 1.25 + preset.height_offset
    p0 = mathutils.Vector((base_target.x, base_target.y - d, hz))
    p1 = p0.copy()

    if camera_move == CameraMove.DOLLY_IN.value or camera_move == CameraMove.PUSH_IN.value:
        p1 = mathutils.Vector((base_target.x, base_target.y - d * 0.72, hz + 0.05))
    elif camera_move == CameraMove.DOLLY_OUT.value:
        p1 = mathutils.Vector((base_target.x, base_target.y - d * 1.32, hz + 0.1))
    elif camera_move == CameraMove.ORBIT_LEFT.value:
        angle = math.radians(-28.0)
        p1 = mathutils.Vector((
            base_target.x + math.sin(angle) * d,
            base_target.y - math.cos(angle) * d,
            hz,
        ))
    elif camera_move == CameraMove.ORBIT_RIGHT.value:
        angle = math.radians(28.0)
        p1 = mathutils.Vector((
            base_target.x + math.sin(angle) * d,
            base_target.y - math.cos(angle) * d,
            hz,
        ))
    elif camera_move == CameraMove.CRANE_UP.value:
        p1 = mathutils.Vector((base_target.x, base_target.y - d * 1.08, hz + 1.25))
    elif camera_move == CameraMove.HANDHELD.value:
        p1 = mathutils.Vector((base_target.x + 0.14, base_target.y - d * 0.94, hz + 0.08))

    curve_data = bpy.data.curves.new("Camera_Bezier_Path", type="CURVE")
    curve_data.dimensions = "3D"
    curve_data.use_path = True
    curve_data.path_duration = max(1, end_frame - start_frame)

    spline = curve_data.splines.new("BEZIER")
    spline.bezier_points.add(1)
    bp0, bp1 = spline.bezier_points[0], spline.bezier_points[1]
    bp0.co = p0
    bp1.co = p1
    bp0.handle_left_type = "AUTO"
    bp0.handle_right_type = "AUTO"
    bp1.handle_left_type = "AUTO"
    bp1.handle_right_type = "AUTO"

    curve_obj = bpy.data.objects.new("Camera_Bezier_Path", curve_data)
    bpy.context.collection.objects.link(curve_obj)

    follow = cam_obj.constraints.new(type="FOLLOW_PATH")
    follow.target = curve_obj
    follow.use_fixed_location = True
    follow.offset_factor = 0.0
    follow.keyframe_insert(data_path="offset_factor", frame=start_frame)
    follow.offset_factor = 1.0
    follow.keyframe_insert(data_path="offset_factor", frame=end_frame)

    # Handheld micro-bobbing on focus target if selected
    if camera_move == CameraMove.HANDHELD.value:
        for f in range(start_frame, end_frame + 1, max(1, (end_frame - start_frame) // 6)):
            phase = (f - start_frame) * 0.35
            focus_empty.location = (
                base_target.x + math.sin(phase) * 0.03,
                base_target.y,
                base_target.z + math.cos(phase * 1.3) * 0.025,
            )
            focus_empty.keyframe_insert(data_path="location", frame=f)

    return cam_obj
