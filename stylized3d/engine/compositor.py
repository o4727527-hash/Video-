"""Compositor & color management: AgX/Filmic, Fog Glow bloom, vignette, subtle grain, and mood grade."""

from __future__ import annotations

from typing import Dict, Tuple

from engine.enums import Mood


MOOD_COLOR_GRADE: Dict[str, Tuple[Tuple[float, float, float], Tuple[float, float, float], Tuple[float, float, float]]] = {
    # (lift, gamma, gain)
    Mood.WARM_NOSTALGIC.value: ((0.98, 0.96, 0.94), (1.02, 1.00, 0.96), (1.06, 1.01, 0.94)),
    Mood.COZY_WONDER.value: ((0.97, 0.98, 1.02), (1.00, 1.01, 1.02), (1.04, 1.02, 0.98)),
    Mood.EPIC_ADVENTURE.value: ((0.96, 0.97, 1.00), (1.00, 1.00, 1.00), (1.06, 1.04, 0.99)),
    Mood.MYSTERIOUS_TENSE.value: ((0.92, 0.95, 1.02), (0.96, 0.99, 1.04), (0.96, 1.02, 1.08)),
    Mood.MELANCHOLIC_RAIN.value: ((0.94, 0.96, 1.01), (0.97, 0.99, 1.03), (0.95, 0.99, 1.05)),
    Mood.BRIGHT_COMEDIC.value: ((1.01, 1.01, 1.00), (1.03, 1.02, 1.00), (1.05, 1.04, 1.01)),
}


def setup_compositor(mood: str = Mood.WARM_NOSTALGIC.value) -> None:
    """Configure AgX (or Filmic fallback) and build bloom, color grade, vignette, and grain nodes."""
    import bpy

    scene = bpy.context.scene

    # Color management: AgX in Blender 4.0 with safe Filmic fallback
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium Contrast"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
        try:
            scene.view_settings.look = "Medium Contrast"
        except Exception:
            pass
    scene.view_settings.exposure = 0.15

    scene.use_nodes = True
    tree = scene.node_tree
    nodes = tree.nodes
    links = tree.links
    nodes.clear()

    rl = nodes.new("CompositorNodeRLayers")
    comp = nodes.new("CompositorNodeComposite")

    # Subtle Fog Glow bloom
    glare = nodes.new("CompositorNodeGlare")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "MEDIUM"
    glare.threshold = 0.85
    glare.size = 7
    glare.mix = -0.35

    # Mood color balance
    cb = nodes.new("CompositorNodeColorBalance")
    cb.correction_method = "LIFT_GAMMA_GAIN"
    lift, gamma, gain = MOOD_COLOR_GRADE.get(mood, MOOD_COLOR_GRADE[Mood.WARM_NOSTALGIC.value])
    cb.lift = lift
    cb.gamma = gamma
    cb.gain = gain

    # Soft vignette via Ellipse Mask + Blur + Multiply
    mask = nodes.new("CompositorNodeEllipseMask")
    mask.x = 0.5
    mask.y = 0.5
    mask.width = 0.88
    mask.height = 0.90

    blur = nodes.new("CompositorNodeBlur")
    blur.filter_type = "GAUSS"
    blur.use_relative = True
    blur.factor_x = 18.0
    blur.factor_y = 18.0

    vig_mix = nodes.new("CompositorNodeMixRGB")
    vig_mix.blend_type = "MULTIPLY"
    vig_mix.inputs["Fac"].default_value = 0.22

    # Light procedural film grain
    grain_tex = bpy.data.textures.get("Engine_Film_Grain") or bpy.data.textures.new(
        "Engine_Film_Grain", type="NOISE"
    )
    tex_node = nodes.new("CompositorNodeTexture")
    tex_node.texture = grain_tex

    grain_mix = nodes.new("CompositorNodeMixRGB")
    grain_mix.blend_type = "SOFT_LIGHT"
    grain_mix.inputs["Fac"].default_value = 0.045

    links.new(rl.outputs["Image"], glare.inputs["Image"])
    links.new(glare.outputs["Image"], cb.inputs["Image"])
    links.new(mask.outputs["Mask"], blur.inputs["Image"])
    links.new(cb.outputs["Image"], vig_mix.inputs[1])
    links.new(blur.outputs["Image"], vig_mix.inputs[2])
    links.new(vig_mix.outputs["Image"], grain_mix.inputs[1])
    links.new(tex_node.outputs["Color"], grain_mix.inputs[2])
    links.new(grain_mix.outputs["Image"], comp.inputs["Image"])
