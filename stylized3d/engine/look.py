"""Look-dev pass: unified stylized Principled/toon shading and outlines for Blender 4.0.2."""

from __future__ import annotations

from typing import Optional

from engine.enums import OutlineMode


def _get_or_create_outline_material():
    import bpy

    mat = bpy.data.materials.get("Engine_Outline_Ink")
    if mat is None:
        mat = bpy.data.materials.new(name="Engine_Outline_Ink")
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        out = nodes.new("ShaderNodeOutputMaterial")
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = (0.04, 0.025, 0.03, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.95
        links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _stylize_material(mat, is_character: bool, toon_shading: bool) -> None:
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links

    principled = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    if principled is None:
        return

    # Blender 4.0 Principled BSDF socket names
    if is_character:
        if "Subsurface Weight" in principled.inputs:
            principled.inputs["Subsurface Weight"].default_value = 0.22
        if "Subsurface Scale" in principled.inputs:
            principled.inputs["Subsurface Scale"].default_value = 0.035
        if "Subsurface Radius" in principled.inputs:
            principled.inputs["Subsurface Radius"].default_value = (1.0, 0.35, 0.2)
        if "Roughness" in principled.inputs:
            principled.inputs["Roughness"].default_value = max(
                0.35, min(0.65, principled.inputs["Roughness"].default_value)
            )
    else:
        if "Roughness" in principled.inputs:
            principled.inputs["Roughness"].default_value = max(
                0.45, principled.inputs["Roughness"].default_value
            )

    if "Specular IOR Level" in principled.inputs:
        principled.inputs["Specular IOR Level"].default_value = 0.45

    # Saturation / contrast boost via Hue/Saturation/Value node before Base Color
    base_socket = principled.inputs.get("Base Color")
    if base_socket is not None:
        hsv = nodes.new("ShaderNodeHueSaturation")
        hsv.inputs["Saturation"].default_value = 1.18
        hsv.inputs["Value"].default_value = 1.04
        if base_socket.is_linked:
            src_socket = base_socket.links[0].from_socket
            links.new(src_socket, hsv.inputs["Color"])
        else:
            hsv.inputs["Color"].default_value = tuple(base_socket.default_value)
        links.new(hsv.outputs["Color"], base_socket)

    if toon_shading:
        out_node = next((n for n in nodes if n.type == "OUTPUT_MATERIAL"), None)
        if out_node is not None:
            s2rgb = nodes.new("ShaderNodeShaderToRGB")
            ramp = nodes.new("ShaderNodeValToRGB")
            ramp.color_ramp.interpolation = "EASE"
            ramp.color_ramp.elements[0].position = 0.25
            ramp.color_ramp.elements[0].color = (0.28, 0.22, 0.30, 1.0)
            ramp.color_ramp.elements[1].position = 0.65
            ramp.color_ramp.elements[1].color = (1.0, 0.98, 0.95, 1.0)

            mix = nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 0.35
            mix.inputs[6].default_value = tuple(base_socket.default_value) if base_socket else (0.8, 0.8, 0.8, 1.0)

            links.new(principled.outputs["BSDF"], s2rgb.inputs["Shader"])
            links.new(s2rgb.outputs["Color"], ramp.inputs["Fac"])
            links.new(ramp.outputs["Color"], mix.inputs[7])
            # Keep Principled BSDF connected to Material Output for Cycles compatibility


def apply_stylized_look(
    outline_mode: str = OutlineMode.INVERTED_HULL.value,
    toon_shading: bool = False,
) -> None:
    """Apply unified stylized shading and selectable outlines across the scene."""
    import bpy

    outline_mat = _get_or_create_outline_material()
    scene = bpy.context.scene

    if outline_mode == OutlineMode.FREESTYLE.value:
        scene.render.use_freestyle = True
        view_layer = bpy.context.view_layer
        lineset = view_layer.freestyle_settings.linesets.active or view_layer.freestyle_settings.linesets.new("Ink")
        lineset.linestyle.color = (0.05, 0.03, 0.04)
        lineset.linestyle.thickness = 1.6
    else:
        scene.render.use_freestyle = False

    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        is_char = "char_" in obj.name.lower()

        if not obj.data.materials:
            default_mat = bpy.data.materials.new(name=f"{obj.name}_StylizedMat")
            default_mat.use_nodes = True
            bsdf = default_mat.node_tree.nodes.get("Principled BSDF")
            if bsdf is not None:
                bsdf.inputs["Base Color"].default_value = (
                    (0.88, 0.66, 0.56, 1.0) if is_char else (0.42, 0.55, 0.44, 1.0)
                )
            obj.data.materials.append(default_mat)

        for mat in obj.data.materials:
            if mat != outline_mat:
                _stylize_material(mat, is_character=is_char, toon_shading=toon_shading)

        if outline_mode == OutlineMode.INVERTED_HULL.value and is_char:
            if outline_mat.name not in [m.name for m in obj.data.materials if m]:
                obj.data.materials.append(outline_mat)
            mod = obj.modifiers.get("StylizedOutline") or obj.modifiers.new(
                name="StylizedOutline", type="SOLIDIFY"
            )
            mod.thickness = 0.012
            mod.offset = 1.0
            mod.use_flip_normals = True
            mod.use_rim = False
            mod.material_offset = max(0, len(obj.data.materials) - 1)
