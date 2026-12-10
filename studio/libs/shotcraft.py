"""Video Shotcraft (https://github.com/Vincentwei1021/video-shotcraft) as the shot library.

Its shot cards (references/shots/**.md) name the camera moves / transitions / impact feedback recipes.
Remotion itself is not used: each card is mapped to the equivalent move in the studio's Python camera
(studio.motion.CAMS) and the beat-sync rule from references/music-beat-sync.md (cuts on beats, grid fitted by
least squares) is implemented in studio.music.analyse().
"""
from pathlib import Path

CARD_TO_CAM = {
    "crash-zoom-punch": "crash_zoom", "impact-feedback": "crash_zoom", "slam-entrance-moves": "crash_zoom",
    "tension-camera-moves": "push_in", "graze-face-tour": "push_in", "basic-3d-scene": "push_in",
    "depth-layer-moves": "drift", "light-play-moves": "drift",
    "steep-tilt-glide": "tilt_up", "crane-rise-reveal": "tilt_up",
    "overhead-camera-moves": "pull_out", "space-camera-moves": "pull_out",
    "spotlight-sweep-moves": "pan_left", "scan-bracket-sweep": "pan_right", "cursor-flyover": "pan_right",
}


def cards(root):
    base = Path(root) / "references" / "shots"
    return sorted(p.stem for p in base.rglob("*.md") if p.stem != "ATTRIBUTION") if base.exists() else []


def vocabulary(root):
    have = set(cards(root))
    names = [n for n in CARD_TO_CAM if (n in have or not have)]
    return names or list(CARD_TO_CAM)


def to_camera(card):
    return CARD_TO_CAM.get(str(card), "push_in")
