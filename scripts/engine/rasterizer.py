import numpy as np
from .math3d import look_at, perspective

try:
    from numba import njit
    HAS_NUMBA = True
except ImportError:
    HAS_NUMBA = False
    def njit(*a, **k):
        def deco(f): return f
        return deco


@njit(cache=True, fastmath=True)
def _kernel(verts, faces, colors, offsets, MVP, W, H, light_dir,
            fog_color, fog_density, sky_top, sky_bottom, horizon):
    color = np.empty((H, W, 3), np.float32)
    depth = np.full((H, W), 1e30, np.float32)

    for y in range(H):
        f = y / float(H - 1)
        if f < horizon:
            a = f / max(horizon, 1e-5)
            r = sky_top[0] * (1 - a) + sky_bottom[0] * a
            g = sky_top[1] * (1 - a) + sky_bottom[1] * a
            b = sky_top[2] * (1 - a) + sky_bottom[2] * a
        else:
            r, g, b = sky_bottom[0], sky_bottom[1], sky_bottom[2]
        color[y, :, 0] = r
        color[y, :, 1] = g
        color[y, :, 2] = b

    for ti in range(faces.shape[0]):
        i0, i1, i2 = faces[ti, 0], faces[ti, 1], faces[ti, 2]
        v0x, v0y, v0z = verts[i0, 0], verts[i0, 1], verts[i0, 2]
        v1x, v1y, v1z = verts[i1, 0], verts[i1, 1], verts[i1, 2]
        v2x, v2y, v2z = verts[i2, 0], verts[i2, 1], verts[i2, 2]

        p0x = MVP[0, 0]*v0x + MVP[0, 1]*v0y + MVP[0, 2]*v0z + MVP[0, 3]
        p0y = MVP[1, 0]*v0x + MVP[1, 1]*v0y + MVP[1, 2]*v0z + MVP[1, 3]
        p0z = MVP[2, 0]*v0x + MVP[2, 1]*v0y + MVP[2, 2]*v0z + MVP[2, 3]
        p0w = MVP[3, 0]*v0x + MVP[3, 1]*v0y + MVP[3, 2]*v0z + MVP[3, 3]
        p1x = MVP[0, 0]*v1x + MVP[0, 1]*v1y + MVP[0, 2]*v1z + MVP[0, 3]
        p1y = MVP[1, 0]*v1x + MVP[1, 1]*v1y + MVP[1, 2]*v1z + MVP[1, 3]
        p1z = MVP[2, 0]*v1x + MVP[2, 1]*v1y + MVP[2, 2]*v1z + MVP[2, 3]
        p1w = MVP[3, 0]*v1x + MVP[3, 1]*v1y + MVP[3, 2]*v1z + MVP[3, 3]
        p2x = MVP[0, 0]*v2x + MVP[0, 1]*v2y + MVP[0, 2]*v2z + MVP[0, 3]
        p2y = MVP[1, 0]*v2x + MVP[1, 1]*v2y + MVP[1, 2]*v2z + MVP[1, 3]
        p2z = MVP[2, 0]*v2x + MVP[2, 1]*v2y + MVP[2, 2]*v2z + MVP[2, 3]
        p2w = MVP[3, 0]*v2x + MVP[3, 1]*v2y + MVP[3, 2]*v2z + MVP[3, 3]

        if p0w <= 1e-5 or p1w <= 1e-5 or p2w <= 1e-5:
            continue
        iw0, iw1, iw2 = 1.0 / p0w, 1.0 / p1w, 1.0 / p2w
        sx0 = (p0x * iw0 * 0.5 + 0.5) * W
        sy0 = (1.0 - (p0y * iw0 * 0.5 + 0.5)) * H
        sx1 = (p1x * iw1 * 0.5 + 0.5) * W
        sy1 = (1.0 - (p1y * iw1 * 0.5 + 0.5)) * H
        sx2 = (p2x * iw2 * 0.5 + 0.5) * W
        sy2 = (1.0 - (p2y * iw2 * 0.5 + 0.5)) * H

        area = (sx1 - sx0) * (sy2 - sy0) - (sx2 - sx0) * (sy1 - sy0)
        if abs(area) < 1e-8:
            continue
        minx = int(max(0, np.floor(min(sx0, min(sx1, sx2)))))
        maxx = int(min(W - 1, np.ceil(max(sx0, max(sx1, sx2)))))
        miny = int(max(0, np.floor(min(sy0, min(sy1, sy2)))))
        maxy = int(min(H - 1, np.ceil(max(sy0, max(sy1, sy2)))))
        if maxx < minx or maxy < miny:
            continue

        e1x, e1y, e1z = v1x - v0x, v1y - v0y, v1z - v0z
        e2x, e2y, e2z = v2x - v0x, v2y - v0y, v2z - v0z
        nx = e1y * e2z - e1z * e2y
        ny = e1z * e2x - e1x * e2z
        nz = e1x * e2y - e1y * e2x
        nl = np.sqrt(nx * nx + ny * ny + nz * nz)
        if nl < 1e-8:
            continue
        nx /= nl; ny /= nl; nz /= nl
        ndl = nx * light_dir[0] + ny * light_dir[1] + nz * light_dir[2]
        if ndl < 0.0:
            ndl = 0.0
        if ndl > 0.25:
            cr = colors[ti, 0] * 0.92 + 0.08
            cg = colors[ti, 1] * 0.92 + 0.08
            cb = colors[ti, 2] * 0.92 + 0.08
        else:
            cr = colors[ti, 0] * 0.55
            cg = colors[ti, 1] * 0.55
            cb = colors[ti, 2] * 0.55

        inv_area = 1.0 / area
        off = offsets[ti]
        for y in range(miny, maxy + 1):
            py = y + 0.5
            for x in range(minx, maxx + 1):
                px = x + 0.5
                w0 = ((sx1 - px) * (sy2 - py) - (sx2 - px) * (sy1 - py)) * inv_area
                w1 = ((sx2 - px) * (sy0 - py) - (sx0 - px) * (sy2 - py)) * inv_area
                w2 = 1.0 - w0 - w1
                if w0 >= 0.0 and w1 >= 0.0 and w2 >= 0.0:
                    iw = w0 * iw0 + w1 * iw1 + w2 * iw2
                    z = 1.0 / iw + off
                    if z < depth[y, x]:
                        depth[y, x] = z
                        fog = 1.0 - np.exp(-fog_density * z)
                        color[y, x, 0] = cr * (1 - fog) + fog_color[0] * fog
                        color[y, x, 1] = cg * (1 - fog) + fog_color[1] * fog
                        color[y, x, 2] = cb * (1 - fog) + fog_color[2] * fog
    return color


def render_mesh(layers, camera, W, H, sky_top, sky_bottom, fog_color, fog_density):
    verts, faces, colors, offsets = [], [], [], []
    base = 0
    for mesh, off in layers:
        v, f, c = mesh.arrays()
        verts.append(v)
        faces.append(f + base)
        colors.append(c)
        offsets.append(np.full(len(f), off, np.float32))
        base += len(v)
    if not verts:
        return np.full((H, W, 3), 240, np.uint8)
    verts = np.ascontiguousarray(np.vstack(verts), np.float32)
    faces = np.ascontiguousarray(np.vstack(faces), np.int32)
    colors = np.ascontiguousarray(np.vstack(colors), np.float32)
    offsets = np.ascontiguousarray(np.concatenate(offsets), np.float32)

    view = look_at(camera.pos, camera.target, camera.up)
    proj = perspective(camera.fov, W / float(H), 0.1, 120.0)
    MVP = np.ascontiguousarray(proj @ view, np.float32)
    light = np.array([0.35, 0.86, 0.36], np.float32)
    light /= np.linalg.norm(light)

    out = _kernel(verts, faces, colors, offsets, MVP, W, H, light,
                  np.asarray(fog_color, np.float32), float(fog_density),
                  np.asarray(sky_top, np.float32), np.asarray(sky_bottom, np.float32), 0.52)
    return (np.clip(out, 0, 1) * 255).astype(np.uint8)


def warmup():
    from .mesh import Mesh, add_sphere
    m = Mesh(); add_sphere(m, (0, 0, 0), 1.0, (0.5, 0.5, 0.5), 6, 4)
    v, f, c = m.arrays()
    dummy = np.eye(4, dtype=np.float32)
    _kernel(v, f, c, np.zeros(len(f), np.float32), dummy, 64, 64,
            np.array([0, 1, 0], np.float32), np.zeros(3, np.float32), 0.0,
            np.zeros(3, np.float32), np.zeros(3, np.float32), 0.5)
