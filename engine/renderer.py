"""Fast deterministic 2D/3D CPU software renderer (720x1280 < 0.3s/frame)."""

from __future__ import annotations

import math
import subprocess
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from engine.rig import CharacterSpec, RenderPrimitives, compute_character_primitives
from engine.world import WorldScene

try:
    from PIL import Image, ImageDraw, ImageFont  # type: ignore
    _HAS_PIL = True
except ImportError:
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore
    ImageFont = None  # type: ignore
    _HAS_PIL = False


RGB = Tuple[int, int, int]

# Minimal crisp 5x7 uppercase/punctuation bitmap font for deterministic fallback captions
_FONT_5X7: Dict[str, Tuple[str, ...]] = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01111", "10000", "10000", "10000", "10000", "10000", "01111"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01111", "10000", "10000", "10111", "10001", "10001", "01110"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
    "J": ("00111", "00010", "00010", "00010", "10010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "0": ("01110", "10011", "10101", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("01110", "10000", "11110", "10001", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    ",": ("00000", "00000", "00000", "00000", "01100", "00100", "01000"),
    "!": ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    "?": ("01110", "10001", "00001", "00110", "00100", "00000", "00100"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    ":": ("00000", "01100", "01100", "00000", "01100", "01100", "00000"),
    "'": ("00100", "00100", "01000", "00000", "00000", "00000", "00000"),
    "%": ("11001", "11010", "00100", "00100", "01011", "10011", "00000"),
}


def hex_to_rgb(hex_color: str) -> RGB:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def lerp_rgb(a: RGB, b: RGB, t: float) -> RGB:
    t = max(0.0, min(1.0, t))
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


def shade_rgb(c: RGB, factor: float) -> RGB:
    return (
        max(0, min(255, int(c[0] * factor))),
        max(0, min(255, int(c[1] * factor))),
        max(0, min(255, int(c[2] * factor))),
    )


@dataclass
class CameraState:
    pos: Tuple[float, float, float] = (0.0, 2.0, 0.0)
    yaw_deg: float = 0.0
    pitch_deg: float = -7.0
    fov_deg: float = 54.0

    @classmethod
    def from_preset(cls, preset: str, t: float = 0.0, duration: float = 4.0) -> "CameraState":
        prog = max(0.0, min(1.0, t / max(0.1, duration)))
        if preset == "wide":
            return cls(pos=(0.0, 2.3, -1.6), yaw_deg=0.0, pitch_deg=-8.0, fov_deg=58.0)
        if preset == "closeup":
            return cls(pos=(0.0, 1.55, 2.3), yaw_deg=0.0, pitch_deg=-4.0, fov_deg=44.0)
        if preset == "low_angle":
            return cls(pos=(0.2, 0.9, 1.2), yaw_deg=-2.0, pitch_deg=5.0, fov_deg=52.0)
        if preset == "pan_left":
            return cls(pos=(1.4 - 2.6 * prog, 2.0, 0.2), yaw_deg=-10.0 + 18.0 * prog, pitch_deg=-7.0, fov_deg=54.0)
        if preset == "pan_right":
            return cls(pos=(-1.4 + 2.6 * prog, 2.0, 0.2), yaw_deg=10.0 - 18.0 * prog, pitch_deg=-7.0, fov_deg=54.0)
        if preset == "overhead":
            return cls(pos=(0.0, 5.2, -0.5), yaw_deg=0.0, pitch_deg=-28.0, fov_deg=60.0)
        # default "medium"
        return cls(pos=(0.0, 1.9, 0.35 + 0.35 * prog), yaw_deg=0.0, pitch_deg=-6.0, fov_deg=52.0)


class _FastCanvas:
    """Dual-backend RGB24 canvas: Pillow when available, C-speed bytearray scanlines otherwise."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        if _HAS_PIL:
            self._img = Image.new("RGB", (width, height), (0, 0, 0))
            self._draw = ImageDraw.Draw(self._img)
            self._buf = None
        else:
            self._img = None
            self._draw = None
            self._buf = bytearray(width * height * 3)

    def fill_gradient_v(self, top_rgb: RGB, bot_rgb: RGB, y0: int, y1: int) -> None:
        y0 = max(0, y0)
        y1 = min(self.height, y1)
        if y1 <= y0:
            return
        step = 4
        span = max(1, y1 - y0)
        if _HAS_PIL and self._draw is not None:
            for y in range(y0, y1, step):
                t = (y - y0) / span
                c = lerp_rgb(top_rgb, bot_rgb, t)
                self._draw.rectangle([0, y, self.width - 1, min(y1 - 1, y + step - 1)], fill=c)
        else:
            assert self._buf is not None
            row_bytes = self.width * 3
            for y in range(y0, y1, step):
                t = (y - y0) / span
                c = lerp_rgb(top_rgb, bot_rgb, t)
                band_h = min(step, y1 - y)
                row_data = bytes(c) * self.width
                start = y * row_bytes
                end = start + band_h * row_bytes
                self._buf[start:end] = row_data * band_h

    def fill_rect(self, x0: int, y0: int, x1: int, y1: int, color: RGB) -> None:
        x0 = max(0, min(self.width, x0))
        x1 = max(0, min(self.width, x1))
        y0 = max(0, min(self.height, y0))
        y1 = max(0, min(self.height, y1))
        if x1 <= x0 or y1 <= y0:
            return
        if _HAS_PIL and self._draw is not None:
            self._draw.rectangle([x0, y0, x1 - 1, y1 - 1], fill=color)
        else:
            assert self._buf is not None
            span = x1 - x0
            seg = bytes(color) * span
            row_bytes = self.width * 3
            x_off = x0 * 3
            seg_len = span * 3
            for y in range(y0, y1):
                base = y * row_bytes + x_off
                self._buf[base : base + seg_len] = seg

    def fill_polygon(self, pts: Sequence[Tuple[int, int]], color: RGB, outline: Optional[RGB] = None) -> None:
        if len(pts) < 3:
            return
        if _HAS_PIL and self._draw is not None:
            self._draw.polygon(list(pts), fill=color, outline=outline)
            return

        assert self._buf is not None
        ys = [p[1] for p in pts]
        min_y = max(0, min(ys))
        max_y = min(self.height - 1, max(ys))
        if max_y < min_y:
            return
        n = len(pts)
        row_bytes = self.width * 3
        c_bytes = bytes(color)
        for y in range(min_y, max_y + 1):
            xs: List[int] = []
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if y0 == y1:
                    continue
                if (y0 <= y < y1) or (y1 <= y < y0):
                    x_int = int(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
                    xs.append(x_int)
            if len(xs) >= 2:
                xs.sort()
                row_start = y * row_bytes
                for k in range(0, len(xs) - 1, 2):
                    sx = max(0, xs[k])
                    ex = min(self.width, xs[k + 1] + 1)
                    if ex > sx:
                        self._buf[row_start + sx * 3 : row_start + ex * 3] = c_bytes * (ex - sx)
        if outline is not None:
            for i in range(n):
                self.draw_line(pts[i][0], pts[i][1], pts[(i + 1) % n][0], pts[(i + 1) % n][1], outline, width=1)

    def fill_circle(self, cx: int, cy: int, r: int, color: RGB, outline: Optional[RGB] = None) -> None:
        if r <= 0:
            return
        if _HAS_PIL and self._draw is not None:
            self._draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color, outline=outline, width=2 if outline else 1)
            return

        assert self._buf is not None
        if outline is not None:
            self._fill_circle_raw(cx, cy, r + 2, outline)
        self._fill_circle_raw(cx, cy, r, color)

    def _fill_circle_raw(self, cx: int, cy: int, r: int, color: RGB) -> None:
        assert self._buf is not None
        row_bytes = self.width * 3
        c_bytes = bytes(color)
        r2 = r * r
        y0 = max(0, cy - r)
        y1 = min(self.height - 1, cy + r)
        for y in range(y0, y1 + 1):
            dy = y - cy
            dx = int(math.sqrt(max(0, r2 - dy * dy)))
            sx = max(0, cx - dx)
            ex = min(self.width, cx + dx + 1)
            if ex > sx:
                base = y * row_bytes
                self._buf[base + sx * 3 : base + ex * 3] = c_bytes * (ex - sx)

    def draw_line(self, x0: int, y0: int, x1: int, y1: int, color: RGB, width: int = 2) -> None:
        if _HAS_PIL and self._draw is not None:
            self._draw.line([(x0, y0), (x1, y1)], fill=color, width=max(1, width))
            return
        dx = x1 - x0
        dy = y1 - y0
        length = math.hypot(dx, dy)
        if length < 1.0:
            self.fill_circle(x0, y0, max(1, width // 2), color)
            return
        hw = max(1.0, width * 0.5)
        nx = -dy / length * hw
        ny = dx / length * hw
        quad = [
            (int(x0 + nx), int(y0 + ny)),
            (int(x1 + nx), int(y1 + ny)),
            (int(x1 - nx), int(y1 - ny)),
            (int(x0 - nx), int(y0 - ny)),
        ]
        self.fill_polygon(quad, color)
        if width >= 4:
            self._fill_circle_raw(x0, y0, int(hw), color)
            self._fill_circle_raw(x1, y1, int(hw), color)

    def draw_text(self, text: str, cx: int, cy: int, scale: int = 5, fg: RGB = (255, 255, 255), outline: RGB = (20, 16, 12)) -> None:
        clean = text.upper().strip()
        if not clean:
            return
        char_w = 6 * scale
        total_w = len(clean) * char_w - scale
        char_h = 7 * scale
        start_x = cx - total_w // 2
        start_y = cy - char_h // 2

        # Draw subtle dark translucent-style pill behind caption for guaranteed contrast
        pad_x = 18
        pad_y = 12
        self.fill_rect(start_x - pad_x, start_y - pad_y, start_x + total_w + pad_x, start_y + char_h + pad_y, (18, 22, 28))

        for idx, ch in enumerate(clean):
            glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
            gx = start_x + idx * char_w
            for ry, row_str in enumerate(glyph):
                for rx, bit in enumerate(row_str):
                    if bit == "1":
                        px = gx + rx * scale
                        py = start_y + ry * scale
                        self.fill_rect(px - 2, py - 2, px + scale + 2, py + scale + 2, outline)
            for ry, row_str in enumerate(glyph):
                for rx, bit in enumerate(row_str):
                    if bit == "1":
                        px = gx + rx * scale
                        py = start_y + ry * scale
                        self.fill_rect(px, py, px + scale, py + scale, fg)

    def to_rgb_bytes(self) -> bytes:
        if _HAS_PIL and self._img is not None:
            return self._img.tobytes()
        assert self._buf is not None
        return bytes(self._buf)


class FrameRenderer:
    """Projects low-poly 3D worlds, props, and stickman rigs to 720x1280 RGB24 frames."""

    def __init__(self, width: int = 720, height: int = 1280) -> None:
        self.width = width
        self.height = height

    def _project(
        self,
        pt: Tuple[float, float, float],
        cam: CameraState,
    ) -> Optional[Tuple[int, int, float]]:
        dx = pt[0] - cam.pos[0]
        dy = pt[1] - cam.pos[1]
        dz = pt[2] - cam.pos[2]

        cy, sy = math.cos(math.radians(-cam.yaw_deg)), math.sin(math.radians(-cam.yaw_deg))
        x1 = dx * cy + dz * sy
        z1 = -dx * sy + dz * cy

        cp, sp = math.cos(math.radians(-cam.pitch_deg)), math.sin(math.radians(-cam.pitch_deg))
        y2 = dy * cp - z1 * sp
        z2 = dy * sp + z1 * cp

        if z2 <= 0.35:
            return None

        f = (self.height * 0.5) / math.tan(math.radians(cam.fov_deg * 0.5))
        sx = int(self.width * 0.5 + (x1 / z2) * f)
        sy_px = int(self.height * 0.52 - (y2 / z2) * f)
        return (sx, sy_px, z2)

    def _apply_fog(self, color: RGB, depth: float, fog_rgb: RGB, fog_start: float, fog_end: float, density: float) -> RGB:
        if depth <= fog_start:
            return color
        t = min(1.0, max(0.0, (depth - fog_start) / max(1.0, fog_end - fog_start))) * density
        return lerp_rgb(color, fog_rgb, t)

    def _draw_3d_box(
        self,
        draw_list: List[Tuple[float, str, object]],
        center: Tuple[float, float, float],
        size: Tuple[float, float, float],
        rot_y_deg: float,
        color_hex: str,
        cam: CameraState,
        fog_cfg: dict,
    ) -> None:
        hx, hy, hz = size[0] * 0.5, size[1] * 0.5, size[2] * 0.5
        ry = math.radians(rot_y_deg)
        c, s = math.cos(ry), math.sin(ry)

        local_verts = [
            (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
            (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz),
        ]
        proj: List[Optional[Tuple[int, int, float]]] = []
        for vx, vy, vz in local_verts:
            wx = center[0] + vx * c + vz * s
            wy = center[1] + vy
            wz = center[2] - vx * s + vz * c
            proj.append(self._project((wx, wy, wz), cam))

        if any(p is None for p in proj):
            return

        base_rgb = hex_to_rgb(color_hex)
        fog_rgb = hex_to_rgb(str(fog_cfg.get("color", "#cbd5e1")))
        f_start = float(fog_cfg.get("start", 10.0))
        f_end = float(fog_cfg.get("end", 40.0))
        f_dens = float(fog_cfg.get("density", 0.25))

        # Front, top, left, right faces (no back-face complex math needed with painter sort)
        faces = [
            ((0, 1, 2, 3), 1.0),
            ((3, 2, 6, 7), 1.15),
            ((0, 3, 7, 4), 0.82),
            ((1, 5, 6, 2), 0.9),
        ]
        for idxs, shade in faces:
            pts_3d = [proj[i] for i in idxs]
            avg_z = sum(p[2] for p in pts_3d if p is not None) / 4.0
            pts_2d = [(p[0], p[1]) for p in pts_3d if p is not None]
            col = self._apply_fog(shade_rgb(base_rgb, shade), avg_z, fog_rgb, f_start, f_end, f_dens)
            draw_list.append((avg_z, "poly", (pts_2d, col, shade_rgb(col, 0.72))))

    def render_frame_rgb(
        self,
        world: WorldScene,
        characters: Sequence[CharacterSpec],
        camera_preset: str = "medium",
        t: float = 0.0,
        duration: float = 4.0,
        caption: str = "",
        seed: int = 42,
    ) -> bytes:
        canvas = _FastCanvas(self.width, self.height)
        cam = CameraState.from_preset(camera_preset, t=t, duration=duration)

        # 1. Sky gradient + sun/moon disc
        sky_top = hex_to_rgb(str(world.sky.get("top", "#1e3a8a")))
        sky_hor = hex_to_rgb(str(world.sky.get("horizon", "#bae6fd")))
        horizon_y = int(self.height * 0.46)
        canvas.fill_gradient_v(sky_top, sky_hor, 0, horizon_y)
        sun_pos = world.sky.get("sun_pos", [0.75, 0.8])
        sun_x = int(float(sun_pos[0]) * self.width)
        sun_y = int((1.0 - float(sun_pos[1])) * horizon_y)
        canvas.fill_circle(sun_x, sun_y, int(self.width * 0.065), (254, 243, 199))

        # Background ground fill below horizon
        ground_base = hex_to_rgb(str(world.ground.get("color", "#8c7355")))
        canvas.fill_gradient_v(shade_rgb(ground_base, 0.85), ground_base, horizon_y, self.height)

        fog_cfg = world.fog
        fog_rgb = hex_to_rgb(str(fog_cfg.get("color", "#cbd5e1")))
        f_start = float(fog_cfg.get("start", 10.0))
        f_end = float(fog_cfg.get("end", 40.0))
        f_dens = float(fog_cfg.get("density", 0.25))

        # 2. Ground patches
        for patch in world.ground_patches:
            p2d: List[Tuple[int, int]] = []
            z_sum = 0.0
            valid = True
            for v in patch.vertices:
                pr = self._project(v, cam)
                if pr is None:
                    valid = False
                    break
                p2d.append((pr[0], pr[1]))
                z_sum += pr[2]
            if valid:
                avg_z = z_sum / len(patch.vertices)
                col = self._apply_fog(hex_to_rgb(patch.color), avg_z, fog_rgb, f_start, f_end, f_dens)
                canvas.fill_polygon(p2d, col)

        # 3. Collect 3D props + characters into painter's depth queue
        draw_list: List[Tuple[float, str, object]] = []

        for prop in world.prop_instances:
            ry = math.radians(prop.rot_deg)
            cp, sp = math.cos(ry), math.sin(ry)
            for part in prop.definition.parts:
                lx, ly, lz = [v * prop.scale for v in part.pos]
                wx = prop.pos[0] + lx * cp + lz * sp
                wy = prop.pos[1] + ly
                wz = prop.pos[2] - lx * sp + lz * cp
                sz = (part.size[0] * prop.scale, part.size[1] * prop.scale, part.size[2] * prop.scale)
                if part.shape == "sphere":
                    pr = self._project((wx, wy, wz), cam)
                    if pr:
                        f = (self.height * 0.5) / math.tan(math.radians(cam.fov_deg * 0.5))
                        rad = max(3, int((sz[0] * 0.5 / pr[2]) * f))
                        col = self._apply_fog(hex_to_rgb(part.color), pr[2], fog_rgb, f_start, f_end, f_dens)
                        draw_list.append((pr[2], "circle", (pr[0], pr[1], rad, col, shade_rgb(col, 0.7))))
                elif part.shape == "cone":
                    base_pr = self._project((wx, wy - sz[1] * 0.45, wz), cam)
                    top_pr = self._project((wx, wy + sz[1] * 0.5, wz), cam)
                    if base_pr and top_pr:
                        f = (self.height * 0.5) / math.tan(math.radians(cam.fov_deg * 0.5))
                        half_w = max(4, int((sz[0] * 0.5 / base_pr[2]) * f))
                        tri = [(top_pr[0], top_pr[1]), (base_pr[0] - half_w, base_pr[1]), (base_pr[0] + half_w, base_pr[1])]
                        col = self._apply_fog(hex_to_rgb(part.color), base_pr[2], fog_rgb, f_start, f_end, f_dens)
                        draw_list.append((base_pr[2], "poly", (tri, col, shade_rgb(col, 0.7))))
                else:
                    self._draw_3d_box(draw_list, (wx, wy, wz), sz, prop.rot_deg, part.color, cam, fog_cfg)

        # 4. Characters
        f_len = (self.height * 0.5) / math.tan(math.radians(cam.fov_deg * 0.5))
        for idx, ch in enumerate(characters):
            prims: RenderPrimitives = compute_character_primitives(ch, t=t, seed=seed + idx * 31)
            # Shadow disc on ground
            sh_pr = self._project((ch.pos[0], 0.02, ch.pos[2]), cam)
            if sh_pr:
                sh_r = max(10, int((0.36 / sh_pr[2]) * f_len))
                draw_list.append((sh_pr[2] + 0.3, "circle", (sh_pr[0], sh_pr[1], sh_r, shade_rgb(ground_base, 0.55), None)))

            for p0, p1, rad_m, c_hex in prims.segments:
                q0 = self._project(p0, cam)
                q1 = self._project(p1, cam)
                if q0 and q1:
                    avg_z = (q0[2] + q1[2]) * 0.5
                    px_w = max(4, int((rad_m * 2.0 / avg_z) * f_len))
                    draw_list.append((avg_z, "line", (q0[0], q0[1], q1[0], q1[1], hex_to_rgb(c_hex), px_w)))

            for box_c, box_s, box_yaw, box_col in prims.boxes:
                self._draw_3d_box(draw_list, box_c, box_s, box_yaw, box_col, cam, fog_cfg)

            hq = self._project(prims.head_center, cam)
            if hq:
                hrad = max(12, int((prims.head_radius / hq[2]) * f_len))
                draw_list.append((
                    hq[2] - 0.05,
                    "head",
                    (
                        hq[0],
                        hq[1],
                        hrad,
                        hex_to_rgb(prims.head_color),
                        hex_to_rgb(prims.hair_color),
                        prims.hair_style,
                        prims.emotion,
                        prims.facing_sign,
                    ),
                ))

        # Back-to-front painter's sort
        draw_list.sort(key=lambda item: item[0], reverse=True)
        for _, kind, payload in draw_list:
            if kind == "poly":
                pts, col, outline = payload  # type: ignore[misc]
                canvas.fill_polygon(pts, col, outline=outline)
            elif kind == "circle":
                cx, cy, rad, col, outline = payload  # type: ignore[misc]
                canvas.fill_circle(cx, cy, rad, col, outline=outline)
            elif kind == "line":
                x0, y0, x1, y1, col, w = payload  # type: ignore[misc]
                canvas.draw_line(x0, y0, x1, y1, col, width=w)
            elif kind == "head":
                self._draw_expressive_head(canvas, *payload)  # type: ignore[misc]

        # 5. High-contrast captions
        if caption:
            words = caption.strip().split()
            lines: List[str] = []
            cur: List[str] = []
            for w in words:
                if len(" ".join(cur + [w])) <= 18:
                    cur.append(w)
                else:
                    if cur:
                        lines.append(" ".join(cur))
                    cur = [w]
            if cur:
                lines.append(" ".join(cur))
            base_y = int(self.height * 0.78)
            for li, line in enumerate(lines[:2]):
                canvas.draw_text(line, self.width // 2, base_y + li * 54, scale=4)

        return canvas.to_rgb_bytes()

    def _draw_expressive_head(
        self,
        canvas: _FastCanvas,
        cx: int,
        cy: int,
        r: int,
        skin_rgb: RGB,
        hair_rgb: RGB,
        hair_style: str,
        emotion: str,
        facing_sign: float,
    ) -> None:
        ink = (30, 22, 18)
        # Long hair back layer
        if hair_style == "long":
            canvas.fill_rect(cx - r - 3, cy - r // 2, cx + r + 3, cy + r + int(r * 0.55), hair_rgb)

        canvas.fill_circle(cx, cy, r, skin_rgb, outline=ink)

        # Hair styles
        if hair_style == "short":
            canvas.fill_polygon([(cx - r, cy - r // 4), (cx - r + 4, cy - r - 3), (cx + r - 4, cy - r - 3), (cx + r, cy - r // 4)], hair_rgb)
        elif hair_style == "long":
            canvas.fill_polygon([(cx - r - 2, cy - r // 5), (cx - r + 2, cy - r - 4), (cx + r - 2, cy - r - 4), (cx + r + 2, cy - r // 5)], hair_rgb)
        elif hair_style == "spiky":
            spikes = [
                (cx - r, cy - r // 3),
                (cx - int(r * 0.65), cy - int(r * 1.45)),
                (cx - int(r * 0.25), cy - r),
                (cx, cy - int(r * 1.55)),
                (cx + int(r * 0.3), cy - r),
                (cx + int(r * 0.7), cy - int(r * 1.4)),
                (cx + r, cy - r // 3),
            ]
            canvas.fill_polygon(spikes, hair_rgb)
        elif hair_style == "bun":
            canvas.fill_polygon([(cx - r, cy - r // 4), (cx, cy - r - 2), (cx + r, cy - r // 4)], hair_rgb)
            canvas.fill_circle(cx, cy - r - max(4, r // 3), max(5, r // 2), hair_rgb)
        elif hair_style == "beard":
            canvas.fill_polygon([(cx - r, cy - r // 4), (cx, cy - r), (cx + r, cy - r // 4)], hair_rgb)
            canvas.fill_polygon([(cx - int(r * 0.8), cy + r // 5), (cx + int(r * 0.8), cy + r // 5), (cx, cy + int(r * 1.25))], hair_rgb)

        # Eyes + eyebrows + mouth driven by emotion
        ex_off = max(4, int(r * 0.34))
        ey = cy - max(2, int(r * 0.12))
        eye_r = max(2, int(r * 0.13))
        if emotion == "scared":
            canvas.fill_circle(cx - ex_off, ey, eye_r + 2, (255, 255, 255), outline=ink)
            canvas.fill_circle(cx + ex_off, ey, eye_r + 2, (255, 255, 255), outline=ink)
            canvas.fill_circle(cx - ex_off, ey, max(1, eye_r - 1), ink)
            canvas.fill_circle(cx + ex_off, ey, max(1, eye_r - 1), ink)
        else:
            canvas.fill_circle(cx - ex_off, ey, eye_r, ink)
            canvas.fill_circle(cx + ex_off, ey, eye_r, ink)

        brow_y = ey - max(4, int(r * 0.26))
        bw = max(4, int(r * 0.25))
        if emotion == "angry":
            canvas.draw_line(cx - ex_off - bw, brow_y - 3, cx - ex_off + bw, brow_y + 3, ink, width=max(2, r // 8))
            canvas.draw_line(cx + ex_off - bw, brow_y + 3, cx + ex_off + bw, brow_y - 3, ink, width=max(2, r // 8))
        elif emotion in ("sad", "scared"):
            canvas.draw_line(cx - ex_off - bw, brow_y + 3, cx - ex_off + bw, brow_y - 3, ink, width=max(2, r // 9))
            canvas.draw_line(cx + ex_off - bw, brow_y - 3, cx + ex_off + bw, brow_y + 3, ink, width=max(2, r // 9))
        elif emotion == "happy":
            canvas.draw_line(cx - ex_off - bw, brow_y - 2, cx - ex_off + bw, brow_y - 2, ink, width=max(2, r // 9))
            canvas.draw_line(cx + ex_off - bw, brow_y - 2, cx + ex_off + bw, brow_y - 2, ink, width=max(2, r // 9))

        my = cy + max(4, int(r * 0.36))
        mw = max(5, int(r * 0.36))
        if emotion == "happy":
            canvas.draw_line(cx - mw, my - 2, cx, my + 4, ink, width=max(2, r // 8))
            canvas.draw_line(cx, my + 4, cx + mw, my - 2, ink, width=max(2, r // 8))
        elif emotion == "sad":
            canvas.draw_line(cx - mw, my + 4, cx, my - 2, ink, width=max(2, r // 8))
            canvas.draw_line(cx, my - 2, cx + mw, my + 4, ink, width=max(2, r // 8))
        elif emotion == "scared":
            canvas.fill_circle(cx, my + 1, max(3, int(r * 0.2)), ink)
        elif emotion == "angry":
            canvas.draw_line(cx - mw, my + 2, cx + mw, my - 1, ink, width=max(2, r // 7))
        else:
            canvas.draw_line(cx - mw + 2, my, cx + mw - 2, my, ink, width=max(2, r // 8))


def encode_video_ffmpeg(
    frames: Iterable[bytes],
    out_mp4: str,
    audio_wav: Optional[str] = None,
    width: int = 720,
    height: int = 1280,
    fps: int = 30,
) -> str:
    """Stream raw RGB24 frames to FFmpeg and mux optional WAV audio to H.264 MP4."""
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}",
        "-r", str(fps),
        "-i", "-",
    ]
    if audio_wav:
        cmd.extend(["-i", audio_wav, "-c:a", "aac", "-b:a", "192k", "-shortest"])
    cmd.extend([
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        out_mp4,
    ])
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for frame_bytes in frames:
            proc.stdin.write(frame_bytes)
        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
        ret = proc.wait()
        if ret != 0:
            raise RuntimeError(f"FFmpeg failed (code {ret}): {stderr[-500:]}")
    finally:
        if proc.poll() is None:
            proc.kill()
    return out_mp4
