"""Compare a low-poly object against its dense source (world space) and MEASURE the conversion error.

Usage:
  blender -b f.blend -P compare_source.py -- --src Dense --low Dense_LP [--samples 20000] [--grid 256] [--screen-px 100]
  blender -b --factory-startup -P compare_source.py -- --demo [clean|bad]
Both evaluated meshes (modifiers applied) are moved to WORLD space (matrix_world on positions, inverse-transpose on
corner normals), so objects with different transforms compare correctly. D = bbox diagonal of the source (world).
Metrics (lab C1/C3/C4, ported unchanged):
- haus_max_pct (p99.9) / haus_mean_pct / haus_p95_pct: `samples` area-uniform points on each mesh, distance to the
  other mesh through BVHTree.find_nearest, both directions pooled, % of D;
- iou_front / iou_side / iou_top: orthographic silhouettes on a grid x grid raster (front = XZ, side = YZ, top = XY);
- vol_ratio: |volume low| / |volume src| (null when either mesh is not closed);
- normal_dev_deg / normal_dev_p95_deg: angle between the source shading normal and the low shading normal at the
  nearest point (barycentric interpolation of corner_normals);
- thin_tris_pct: triangles with min angle < 10 deg or aspect > 10;
- color_de_mean / color_de_p95: dE76 (Lab) between the source colour at the samples and the low colour at the nearest
  point; only when BOTH objects have colour (see surface_color), else null.
tol_haus_pct = 100 / screen_px (1 px of a screen_px-px tall object, in % of D).
Verdict lines (ERROR|WARN|INFO [regla N] text): ERROR [regla 3] haus_max_pct > tol or any IoU < 0.97;
WARN [regla 7] normal_dev_p95 > 25 deg; INFO [regla 10] thin tris; INFO [regla 8] dE.
surface_color(ob, me, tri_idx, bary) -> (sRGB (n,3), source): priority 1 active colour attribute (POINT|CORNER),
2 Image Texture feeding Principled Base Color (active UV, bilinear, repeat), 3 Base Color of the face material,
4 grey 0.8. Colour spaces (measured in Blender 5.3): attribute.color is LINEAR for FLOAT and BYTE colours;
Image.pixels of a BYTE image (PNG 8 bit, sRGB) returns the stored sRGB-encoded values (0.8 -> 0.8), while a FLOAT
image returns linear values. So byte+sRGB pixels are used as they are, everything else is treated as linear and encoded.
Python: import compare_source; compare_source.run(src="Dense", low="Dense_LP")
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector, noise
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bpyx as bx  # noqa: E402

IOU_MIN = 0.97
NORMAL_P95_WARN = 25.0
GREY = 0.8
SRC_RANK = {"attribute": 3, "image": 2, "material": 1, "none": 0}


# --------------------------------------------------------------------------- mesh helpers
def eval_mesh(ob):
    """New Mesh datablock with the object's modifiers applied (caller frees with free_mesh)."""
    return bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))


def free_mesh(me):
    if me is not None and me.name in bpy.data.meshes and bpy.data.meshes[me.name] == me:
        bpy.data.meshes.remove(me)


def temp_object(me, name="tmp"):
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def drop_object(ob):
    bpy.data.objects.remove(ob, do_unlink=True)


def tri_count(me):
    me.calc_loop_triangles()
    return len(me.loop_triangles)


def is_closed(me):
    cnt = np.zeros(len(me.edges), dtype=np.int64)
    ev = np.empty(len(me.loops), dtype=np.int64)
    me.loops.foreach_get("edge_index", ev)
    np.add.at(cnt, ev, 1)
    return bool((cnt == 2).all()), int((cnt != 2).sum())


def signed_volume(co, tris):
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


class MD:
    """Numpy view of a mesh in WORLD space: positions, loop triangles, corner normals, BVH."""

    def __init__(self, me, mw, bvh=True):
        me.calc_loop_triangles()
        M = np.array(mw, dtype=np.float64)
        nv = len(me.vertices)
        co = np.empty(nv * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        self.co = co.reshape(nv, 3).astype(np.float64) @ M[:3, :3].T + M[:3, 3]
        nt = len(me.loop_triangles)
        tr = np.empty(nt * 3, dtype=np.int32)
        me.loop_triangles.foreach_get("vertices", tr)
        self.tris = tr.reshape(nt, 3).astype(np.int64)
        tl = np.empty(nt * 3, dtype=np.int32)
        me.loop_triangles.foreach_get("loops", tl)
        self.tl = tl.reshape(nt, 3).astype(np.int64)
        cn = np.empty(len(me.loops) * 3, dtype=np.float32)
        me.corner_normals.foreach_get("vector", cn)
        cn = cn.reshape(-1, 3).astype(np.float64) @ np.linalg.inv(M[:3, :3])  # inverse-transpose, row form
        self.cn = cn / np.maximum(np.linalg.norm(cn, axis=1, keepdims=True), 1e-12)
        self.nt = nt
        self.bvh = BVHTree.FromPolygons(self.co.tolist(), self.tris.tolist(), all_triangles=True) \
            if bvh and nt else None

    def tri_pts(self):
        return self.co[self.tris[:, 0]], self.co[self.tris[:, 1]], self.co[self.tris[:, 2]]

    def tri_area(self):
        a, b, c = self.tri_pts()
        return 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)

    def normal_at(self, idx, bary):
        n = (self.cn[self.tl[idx, 0]] * bary[:, :1] + self.cn[self.tl[idx, 1]] * bary[:, 1:2]
             + self.cn[self.tl[idx, 2]] * bary[:, 2:3])
        return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def sample_tris(md, n, rng):
    """n area-uniform points: (tri idx, barycentric (n,3), points (n,3))."""
    area = md.tri_area()
    idx = rng.choice(md.nt, size=n, p=area / area.sum())
    r1 = np.sqrt(rng.random(n))
    r2 = rng.random(n)
    bary = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], axis=1)
    a, b, c = md.tri_pts()
    pts = bary[:, :1] * a[idx] + bary[:, 1:2] * b[idx] + bary[:, 2:3] * c[idx]
    return idx, bary, pts


def nearest(md, pts):
    """Nearest surface point per query: (loc (n,3), tri index (n,), dist (n,))."""
    n = len(pts)
    loc = np.empty((n, 3))
    idx = np.empty(n, dtype=np.int64)
    dist = np.empty(n)
    fn = md.bvh.find_nearest
    for i in range(n):
        r = fn(Vector(pts[i]))
        loc[i] = r[0]
        idx[i] = r[2]
        dist[i] = r[3]
    return loc, idx, dist


def bary_of(md, idx, p):
    a, b, c = md.co[md.tris[idx, 0]], md.co[md.tris[idx, 1]], md.co[md.tris[idx, 2]]
    v0, v1, v2 = b - a, c - a, p - a
    d00 = (v0 * v0).sum(1)
    d01 = (v0 * v1).sum(1)
    d11 = (v1 * v1).sum(1)
    d20 = (v2 * v0).sum(1)
    d21 = (v2 * v1).sum(1)
    den = d00 * d11 - d01 * d01
    bad = np.abs(den) < 1e-30
    den = np.where(bad, 1.0, den)
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    u = 1 - v - w
    bar = np.stack([u, v, w], axis=1)
    bar[bad] = 1.0 / 3.0
    bar = np.clip(bar, 0, None)
    return bar / np.maximum(bar.sum(1, keepdims=True), 1e-12)


# --------------------------------------------------------------------------- vectorised silhouette raster
def raster_fast(xy, n):
    """Boolean n x n mask of projected triangles xy (T,3,2) in pixel units (pixel centre = i+0.5).
    Small bboxes (<=12 px) are filled with a vectorised loop over pixel offsets; big ones per triangle."""
    grid = np.zeros((n, n), dtype=bool)
    x0 = np.maximum(np.ceil(xy[:, :, 0].min(1) - 0.5).astype(np.int64), 0)
    y0 = np.maximum(np.ceil(xy[:, :, 1].min(1) - 0.5).astype(np.int64), 0)
    x1 = np.minimum(np.floor(xy[:, :, 0].max(1) - 0.5).astype(np.int64), n - 1)
    y1 = np.minimum(np.floor(xy[:, :, 1].max(1) - 0.5).astype(np.int64), n - 1)
    wx, wy = x1 - x0 + 1, y1 - y0 + 1
    ok = (wx > 0) & (wy > 0)
    A, B, C = xy[:, 0], xy[:, 1], xy[:, 2]
    area2 = (B[:, 0] - A[:, 0]) * (C[:, 1] - A[:, 1]) - (B[:, 1] - A[:, 1]) * (C[:, 0] - A[:, 0])
    ok &= np.abs(area2) > 1e-12
    small = ok & (np.maximum(wx, wy) <= 12)
    big = np.where(ok & ~small)[0]
    s = np.where(small)[0]
    if len(s):
        ax, ay, bx_, by, cx, cy = A[s, 0], A[s, 1], B[s, 0], B[s, 1], C[s, 0], C[s, 1]
        sx0, sy0, swx, swy = x0[s], y0[s], wx[s], wy[s]
        for dy in range(int(swy.max())):
            for dx in range(int(swx.max())):
                m = (dx < swx) & (dy < swy)
                px = sx0 + dx + 0.5
                py = sy0 + dy + 0.5
                w0 = (bx_ - ax) * (py - ay) - (by - ay) * (px - ax)
                w1 = (cx - bx_) * (py - by) - (cy - by) * (px - bx_)
                w2 = (ax - cx) * (py - cy) - (ay - cy) * (px - cx)
                ins = m & (((w0 >= 0) & (w1 >= 0) & (w2 >= 0)) | ((w0 <= 0) & (w1 <= 0) & (w2 <= 0)))
                grid[(sy0 + dy)[ins], (sx0 + dx)[ins]] = True
    for t in big:
        (ax, ay), (bx_, by), (cx, cy) = xy[t]
        px, py = np.meshgrid(np.arange(x0[t], x1[t] + 1) + 0.5, np.arange(y0[t], y1[t] + 1) + 0.5)
        w0 = (bx_ - ax) * (py - ay) - (by - ay) * (px - ax)
        w1 = (cx - bx_) * (py - by) - (cy - by) * (px - bx_)
        w2 = (ax - cx) * (py - cy) - (ay - cy) * (px - cx)
        ins = ((w0 >= 0) & (w1 >= 0) & (w2 >= 0)) | ((w0 <= 0) & (w1 <= 0) & (w2 <= 0))
        grid[y0[t]:y1[t] + 1, x0[t]:x1[t] + 1] |= ins
    return grid


VIEW_AXES = {"front": (0, 2), "side": (1, 2), "top": (0, 1)}  # world (horizontal, vertical): XZ, YZ, XY


def view_tf(co, grid):
    mn, mx = co.min(0), co.max(0)
    tf = {}
    for k, (u, v) in VIEW_AXES.items():
        ext = max(mx[u] - mn[u], mx[v] - mn[v]) or 1.0
        tf[k] = ((u, v), 0.96 * grid / ext, np.array([(mn[u] + mx[u]) / 2, (mn[v] + mx[v]) / 2]))
    return tf


def view_masks(md, tf, grid):
    out = {}
    for k, ((u, v), s, c) in tf.items():
        p = (md.co[:, [u, v]] - c) * s + grid / 2.0
        out[k] = raster_fast(p[md.tris], grid)
    return out


def iou(a, b):
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else 1.0


def thin_stats(md, diag):
    """% of triangles with min angle < 10 deg or aspect (longest edge / height) > 10 (or degenerate)."""
    a, b, c = md.tri_pts()
    e = np.stack([np.linalg.norm(b - c, axis=1), np.linalg.norm(c - a, axis=1), np.linalg.norm(a - b, axis=1)], 1)
    area = md.tri_area()
    el = np.maximum(e, 1e-12)
    cosang = (el[:, [1, 2, 0]] ** 2 + el[:, [2, 0, 1]] ** 2 - el ** 2) / (2 * el[:, [1, 2, 0]] * el[:, [2, 0, 1]])
    minang = np.degrees(np.arccos(np.clip(cosang, -1, 1))).min(1)
    longest = el.max(1)
    height = 2 * area / longest
    aspect = np.where(height > 1e-12, longest / np.maximum(height, 1e-12), np.inf)
    thin = (minang < 10.0) | (aspect > 10.0) | (area < 1e-14 * diag * diag)
    return float(100.0 * thin.mean())


# --------------------------------------------------------------------------- colour
_M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
_WP = np.array([0.95047, 1.0, 1.08883])


def srgb_to_lab(c):
    c = np.asarray(c, dtype=float)
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    xyz = (lin @ _M.T) / _WP
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16.0 / 116.0)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def lab_to_srgb(lab):
    lab = np.asarray(lab, dtype=float)
    fy = (lab[..., 0] + 16) / 116
    fx = fy + lab[..., 1] / 500
    fz = fy - lab[..., 2] / 200
    f = np.stack([fx, fy, fz], axis=-1)
    xyz = np.where(f ** 3 > 0.008856, f ** 3, (f - 16.0 / 116.0) / 7.787) * _WP
    lin = np.clip(xyz @ np.linalg.inv(_M).T, 0, 1)
    return np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * lin ** (1 / 2.4) - 0.055)


def srgb_enc(c):
    c = np.clip(np.asarray(c, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def srgb_dec(c):
    c = np.clip(np.asarray(c, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, np.power((c + 0.055) / 1.055, 2.4))


_IMG_CACHE = {}


def clear_caches():
    _IMG_CACHE.clear()


def _principled(mat):
    if mat is None or mat.node_tree is None:
        return None
    return bx.node(mat.node_tree, "BSDF_PRINCIPLED")


def _trace_image(sock, max_depth=3):
    """Image Texture node feeding `sock` directly or through up to `max_depth` simple intermediate nodes."""
    if not sock.is_linked:
        return None
    queue = [(sock.links[0].from_node, 0)]
    while queue:
        n, d = queue.pop(0)
        if n.type == "TEX_IMAGE" and n.image is not None:
            return n
        if d < max_depth:
            for inp in n.inputs:
                if inp.is_linked:
                    queue.append((inp.links[0].from_node, d + 1))
    return None


def _image_srgb(img):
    """(h, w, 3) float32 sRGB-encoded pixels of `img`, cached per image (see module docstring for the colour space)."""
    key = (img.name_full, tuple(img.size), bool(img.is_float))
    arr = _IMG_CACHE.get(key)
    if arr is None:
        w, h = img.size
        buf = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        arr = buf.reshape(h, w, 4)[..., :3].astype(np.float64)
        if img.is_float or img.colorspace_settings.name != "sRGB":
            arr = srgb_enc(arr)
        arr = arr.astype(np.float32)
        _IMG_CACHE[key] = arr
    return arr


def _bilinear(tex, uv):
    h, w = tex.shape[:2]
    x = uv[:, 0] * w - 0.5
    y = uv[:, 1] * h - 0.5
    x0, y0 = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    x0, x1 = x0 % w, (x0 + 1) % w
    y0, y1 = y0 % h, (y0 + 1) % h
    return (tex[y0, x0] * (1 - fx) * (1 - fy) + tex[y0, x1] * fx * (1 - fy)
            + tex[y1, x0] * (1 - fx) * fy + tex[y1, x1] * fx * fy)


def _slot_materials(ob, me):
    mats = [s.material for s in ob.material_slots] if ob is not None else []
    return mats or list(me.materials)


def color_source(ob, me):
    """Cheap detection of the best colour source an object has: attribute|image|material|none."""
    attr = me.color_attributes.active_color
    if attr is not None and attr.domain in ("POINT", "CORNER"):
        return "attribute"
    best = "none"
    for m in _slot_materials(ob, me):
        if m is None:
            continue
        pr = _principled(m)
        if pr is not None and _trace_image(pr.inputs["Base Color"]) is not None and me.uv_layers.active is not None:
            return "image"
        best = "material"
    return best


def surface_color(ob, me, tri_idx, bary):
    """sRGB colour (n,3) at (loop-triangle index, barycentric) points of the evaluated mesh `me` of object `ob`.
    Returns (rgb, source) with source = highest-priority source actually used: attribute|image|material|none."""
    me.calc_loop_triangles()
    tri_idx = np.asarray(tri_idx, dtype=np.int64)
    bary = np.asarray(bary, dtype=np.float64)
    n = len(tri_idx)
    nt = len(me.loop_triangles)
    tl = np.empty(nt * 3, dtype=np.int32)
    me.loop_triangles.foreach_get("loops", tl)
    tl = tl.reshape(nt, 3)[tri_idx].astype(np.int64)
    out = np.full((n, 3), GREY, dtype=np.float64)
    used = {"none"}
    attr = me.color_attributes.active_color
    if attr is not None and attr.domain in ("POINT", "CORNER"):
        cols = np.empty(len(attr.data) * 4, dtype=np.float32)
        attr.data.foreach_get("color", cols)  # linear for FLOAT_COLOR and BYTE_COLOR
        cols = cols.reshape(-1, 4)[:, :3].astype(np.float64)
        if attr.domain == "CORNER":
            idx = tl
        else:
            tv = np.empty(nt * 3, dtype=np.int32)
            me.loop_triangles.foreach_get("vertices", tv)
            idx = tv.reshape(nt, 3)[tri_idx].astype(np.int64)
        lin = (cols[idx] * bary[:, :, None]).sum(1)
        return srgb_enc(lin), "attribute"
    poly = np.empty(nt, dtype=np.int32)
    me.loop_triangle_polygons.foreach_get("value", poly)
    mi = np.empty(len(me.polygons), dtype=np.int32)
    me.polygons.foreach_get("material_index", mi)
    tmat = mi[poly[tri_idx]] if len(mi) else np.zeros(n, dtype=np.int32)
    mats = _slot_materials(ob, me)
    uvl = me.uv_layers.active
    uv = None
    for m_i in np.unique(tmat):
        sel = np.where(tmat == m_i)[0]
        mat = mats[m_i] if 0 <= m_i < len(mats) else None
        pr = _principled(mat)
        if pr is None:
            if mat is not None:
                out[sel] = srgb_enc(np.array(mat.diffuse_color[:3]))
                used.add("material")
            continue
        node = _trace_image(pr.inputs["Base Color"])
        if node is not None and uvl is not None:
            if uv is None:
                uv = np.empty(len(me.loops) * 2, dtype=np.float32)
                uvl.uv.foreach_get("vector", uv)
                uv = uv.reshape(-1, 2).astype(np.float64)
            p = (uv[tl[sel]] * bary[sel][:, :, None]).sum(1)
            out[sel] = _bilinear(_image_srgb(node.image), p)
            used.add("image")
        else:
            out[sel] = srgb_enc(np.array(pr.inputs["Base Color"].default_value[:3]))
            used.add("material")
    best = max(used, key=lambda s: SRC_RANK[s])
    return out, best


# --------------------------------------------------------------------------- source reference + compare
class SrcRef:
    """Everything about the source that is reused across candidates (samples, silhouettes, BVH, colour)."""

    def __init__(self, ob, me, samples=20000, grid=256):
        self.ob, self.me, self.grid = ob, me, grid
        self.mw = np.array(ob.matrix_world)
        self.md = MD(me, ob.matrix_world)
        self.idx, self.bary, self.pts = sample_tris(self.md, samples, np.random.default_rng(2024))
        self.nrm = self.md.normal_at(self.idx, self.bary)
        co = self.md.co
        self.diag = float(np.linalg.norm(co.max(0) - co.min(0)))
        self.tf = view_tf(co, grid)
        self.masks = view_masks(self.md, self.tf, grid)
        self.closed = is_closed(me)[0]
        self.vol = abs(signed_volume(self.md.co, self.md.tris)) if self.closed else None
        self.color_src = color_source(ob, me)
        self.samples = samples
        self._lab = None

    def sample_lab(self):
        if self._lab is None:
            rgb, _ = surface_color(self.ob, self.me, self.idx, self.bary)
            self._lab = srgb_to_lab(rgb)
        return self._lab


def compare(ref, low_me, low_mw, low_ob=None, detail=None):
    """Metrics of low_me (matrix low_mw) versus the SrcRef `ref`. Colour stats only when low_ob is given."""
    T = MD(low_me, low_mw)
    D = ref.diag
    out = {"tris_src": int(ref.md.nt), "tris_low": int(T.nt)}
    if T.nt == 0:
        return out
    loc, tidx, d_sl = nearest(T, ref.pts)
    bar = bary_of(T, tidx, loc)
    ang = np.degrees(np.arccos(np.clip((ref.nrm * T.normal_at(tidx, bar)).sum(1), -1, 1)))
    _, _, lp = sample_tris(T, ref.samples, np.random.default_rng(777))
    d_ls = np.array([ref.md.bvh.find_nearest(Vector(p))[3] for p in lp])
    d_all = np.concatenate([d_sl, d_ls]) / D
    out["haus_max_pct"] = float(100 * np.percentile(d_all, 99.9))
    out["haus_mean_pct"] = float(100 * d_all.mean())
    out["haus_p95_pct"] = float(100 * np.percentile(d_all, 95))
    lm = view_masks(T, ref.tf, ref.grid)
    for k in ("front", "side", "top"):
        out["iou_" + k] = iou(ref.masks[k], lm[k])
    closed = is_closed(low_me)[0]
    out["vol_ratio"] = (abs(signed_volume(T.co, T.tris)) / ref.vol) if (closed and ref.vol) else None
    out["normal_dev_deg"] = float(ang.mean())
    out["normal_dev_p95_deg"] = float(np.percentile(ang, 95))
    out["thin_tris_pct"] = thin_stats(T, D)
    out["color_de_mean"] = out["color_de_p95"] = None
    if low_ob is not None and ref.color_src != "none" and color_source(low_ob, low_me) != "none":
        low_rgb, _ = surface_color(low_ob, low_me, tidx, bar)
        de = np.linalg.norm(ref.sample_lab() - srgb_to_lab(low_rgb), axis=1)
        out["color_de_mean"], out["color_de_p95"] = float(de.mean()), float(np.percentile(de, 95))
    if detail is not None:
        detail.update({"tidx": tidx, "bar": bar, "ndev": ang, "md": T})
    return out


def pass_fast(m, tol_haus):
    """Acceptance test of rule 3 on a metrics dict."""
    return (m["haus_max_pct"] <= tol_haus
            and min(m["iou_front"], m["iou_side"], m["iou_top"]) >= IOU_MIN)


def verdict_lines(m, tol_haus):
    v = []
    if m.get("haus_max_pct") is None:
        return ["ERROR [regla 3] el low no tiene triangulos"]
    if m["haus_max_pct"] > tol_haus:
        v.append("ERROR [regla 3] Hausdorff max (p99.9) %.3f%% de D > tolerancia %.3f%% (100/screen_px): sube el presupuesto o cambia de metodo"
                 % (m["haus_max_pct"], tol_haus))
    for k in ("front", "side", "top"):
        if m["iou_" + k] < IOU_MIN:
            v.append("ERROR [regla 3] IoU de silueta %s = %.4f < %.2f" % (k, m["iou_" + k], IOU_MIN))
    if m["normal_dev_p95_deg"] > NORMAL_P95_WARN:
        v.append("WARN [regla 7] desviacion de normales p95 = %.1f deg > %.0f: prueba Smooth by Angle / Weighted Normal o mas triangulos"
                 % (m["normal_dev_p95_deg"], NORMAL_P95_WARN))
    v.append("INFO [regla 10] triangulos finos (angulo min < 10 deg o aspecto > 10): %.1f%%" % m["thin_tris_pct"])
    if m.get("color_de_mean") is not None:
        v.append("INFO [regla 8] dE76 de color medio %.2f, p95 %.2f" % (m["color_de_mean"], m["color_de_p95"]))
    return v


def round_metrics(m):
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items()}


# --------------------------------------------------------------------------- decimation helpers (shared with convert_lowpoly)
def decimate_mesh(me, **props):
    """Apply a Decimate modifier with `props` to a copy of `me` and return the evaluated mesh."""
    ob = temp_object(me.copy(), "dec_copy")
    m = ob.modifiers.new("dec", "DECIMATE")
    for k, v in props.items():
        setattr(m, k, v)
    res = eval_mesh(ob)
    data = ob.data
    drop_object(ob)
    free_mesh(data)
    return res


def collapse_to(me, target, tol=0.05, max_iter=4, symmetry=None):
    """COLLAPSE (triangulate on) with the ratio tuned in <= max_iter passes to land within tol of target tris."""
    props = {"use_symmetry": True, "symmetry_axis": symmetry} if symmetry else {}
    ratio = min(1.0, target / max(tri_count(me), 1))
    best, best_n, used = None, None, 0
    for it in range(max_iter):
        r = decimate_mesh(me, decimate_type="COLLAPSE", ratio=ratio, use_collapse_triangulate=True, **props)
        n = tri_count(r)
        used = it + 1
        if best is None or abs(n - target) < abs(best_n - target):
            free_mesh(best)
            best, best_n = r, n
        else:
            free_mesh(r)
        if abs(best_n - target) / target <= tol or n == 0:
            break
        ratio = float(np.clip(ratio * target / max(n, 1), 1e-4, 1.0))
    return best, {"collapse_iters": used, "ratio": round(ratio, 5)}


# --------------------------------------------------------------------------- demo sources
def build_blob():
    """UV sphere 160x80 + fractal noise (amplitude 15 % of R, fixed seed offset), triangulated, Smooth by Angle 30."""
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=160, v_segments=80, radius=1.0)
    offs = Vector((3.7, 9.1, 5.3))
    d = np.array([noise.fractal(v.co * 1.8 + offs, 1.0, 2.0, 4) for v in bm.verts])
    d = d / np.abs(d).max()
    for v, dv in zip(bm.verts, d):
        v.co = v.co * (1.0 + 0.15 * dv)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new("blob")
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(30.0))
    ob = temp_object(me, "blob")
    return ob


def _demo(kind):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    src = build_blob()
    src_me = src.data
    target = 1000 if kind == "clean" else 150
    low_me, info = collapse_to(src_me, target)
    low = temp_object(low_me, "blob_low")
    low_me.shade_smooth()
    low_me.set_sharp_from_angle(angle=math.radians(30.0))
    res = run(src="blob", low="blob_low", samples=20000, grid=256, screen_px=100.0)
    res["sanity"] = _slim(run(src="blob", low="blob", samples=20000, grid=256, screen_px=100.0))
    res["demo"] = {"kind": kind, "target_tris": target, **info, "src_tris": tri_count(src_me)}
    has_err = any(v.startswith("ERROR") for v in res["verdict"])
    s = res["sanity"]
    sane = s["haus_max_pct"] < 1e-3 and min(s["iou_front"], s["iou_side"], s["iou_top"]) > 0.9999
    res["demo"]["expect"] = "no ERROR" if kind == "clean" else "ERROR (Hausdorff or IoU)"
    res["demo"]["expectation_met"] = bool(sane and ((not has_err) if kind == "clean" else has_err))
    return res


def _slim(r):
    return {k: r[k] for k in ("haus_max_pct", "haus_mean_pct", "iou_front", "iou_side", "iou_top") if k in r}


def run(src=None, low=None, samples=20000, grid=256, screen_px=100.0, demo=None, **_):
    bx.object_mode()
    if demo:
        return _demo(demo)
    if not src or not low:
        raise ValueError("--src and --low are required")
    clear_caches()
    s_ob, l_ob = bx.objects([src])[0], bx.objects([low])[0]
    s_me, l_me = eval_mesh(s_ob), eval_mesh(l_ob)
    try:
        ref = SrcRef(s_ob, s_me, samples=int(samples), grid=int(grid))
        m = compare(ref, l_me, l_ob.matrix_world, low_ob=l_ob)
    finally:
        free_mesh(s_me)
        free_mesh(l_me)
    tol = 100.0 / float(screen_px)
    out = {"ok": True, "src": src, "low": low, "samples": int(samples), "grid": int(grid), "screen_px": screen_px,
           "diag_world": round(ref.diag, 5), "tol_haus_pct": round(tol, 4), **round_metrics(m)}
    out["verdict"] = verdict_lines(m, tol)
    out["ok"] = not any(v.startswith("ERROR") for v in out["verdict"])
    return out


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--src", default=None)
    p.add_argument("--low", default=None)
    p.add_argument("--samples", type=int, default=20000)
    p.add_argument("--grid", type=int, default=256)
    p.add_argument("--screen-px", dest="screen_px", type=float, default=100.0)
    p.add_argument("--demo", nargs="?", const="clean", choices=["clean", "bad"], default=None)
    bx.cli(run, p)
