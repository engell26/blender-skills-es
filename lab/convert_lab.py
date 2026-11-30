"""Headless Blender lab: converting dense models into low poly (C1-C4).

Run:
  blender -b --factory-startup -P lab/convert_lab.py -- --out lab/results [--only C1]

Writes <out>/C*.json (one per experiment) and <out>/RESULTS_convert.md, regenerated from every C*.json
present (so --only C3 refreshes just that section). Helpers are imported (not modified) from
lab/lowpoly_lab.py and lab/lowpoly_lab2.py.

Conventions
 - Every dense source is a closed(ish) triangle mesh with Smooth by Angle 30 applied. That shading is the
   reference normal field: normal_dev_deg compares it to the low's shading (corner) normals.
 - Every low produced in C1/C2 gets Smooth by Angle 30 before measuring (C3 varies this on purpose).
 - All distances are normalised by D = bbox diagonal of the source, reported in % of D.
"""
import json
import math
import os
import sys
import time
import traceback

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, noise
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

try:
    _HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:
    _HERE = os.path.abspath("lab")
sys.path.insert(0, _HERE)
import lowpoly_lab as L  # noqa: E402
import lowpoly_lab2 as L2  # noqa: E402

OUT_DIR = "lab/results"
N_PTS = 20000          # surface samples per mesh (lower to 10000 if too slow)
GRID = 256             # silhouette raster (lower to 192 if too slow)
BUDGETS = [300, 1000, 3000, 8000]
QUADRIFLOW_TIMEOUT = 120.0
SRC_NAMES = ["organic", "blob", "hard", "figure"]


# --------------------------------------------------------------------------
# Generic mesh helpers
# --------------------------------------------------------------------------
def eval_copy(ob):
    return L2.eval_copy(ob)


def free_mesh(me):
    if me is not None and me.name in bpy.data.meshes and bpy.data.meshes[me.name] == me:
        bpy.data.meshes.remove(me)


def shade_angle(me, deg=30.0):
    """Smooth by Angle without operators: all faces smooth, edges sharper than deg marked sharp."""
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(deg))


def triangulate_me(me):
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bm.to_mesh(me)
    bm.free()
    return me


def temp_object(me, name="tmp"):
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def drop_object(ob):
    bpy.data.objects.remove(ob, do_unlink=True)


def mesh_area(me):
    co, tris = L.mesh_arrays(me)
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    return float(0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1).sum())


def tri_count(me):
    return len(me.loop_triangles)


class MD:
    """Numpy view of a mesh: positions, loop triangles, corner normals, BVH."""

    def __init__(self, me, bvh=True):
        self.co, self.tris = L.mesh_arrays(me)
        nt = len(self.tris)
        tl = np.empty(nt * 3, dtype=np.int32)
        me.loop_triangles.foreach_get("loops", tl)
        self.tl = tl.reshape(nt, 3).astype(np.int64)
        cn = np.empty(len(me.loops) * 3, dtype=np.float32)
        me.corner_normals.foreach_get("vector", cn)
        self.cn = cn.reshape(-1, 3).astype(np.float64)
        self.bvh = BVHTree.FromPolygons(self.co.tolist(), self.tris.tolist(), all_triangles=True) \
            if bvh and nt else None
        self.nt = nt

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


# --------------------------------------------------------------------------
# Vectorised silhouette raster
# --------------------------------------------------------------------------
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
        ax, ay, bx, by, cx, cy = A[s, 0], A[s, 1], B[s, 0], B[s, 1], C[s, 0], C[s, 1]
        sx0, sy0, swx, swy = x0[s], y0[s], wx[s], wy[s]
        for dy in range(int(swy.max())):
            for dx in range(int(swx.max())):
                m = (dx < swx) & (dy < swy)
                px = sx0 + dx + 0.5
                py = sy0 + dy + 0.5
                w0 = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
                w1 = (cx - bx) * (py - by) - (cy - by) * (px - bx)
                w2 = (ax - cx) * (py - cy) - (ay - cy) * (px - cx)
                ins = m & (((w0 >= 0) & (w1 >= 0) & (w2 >= 0)) | ((w0 <= 0) & (w1 <= 0) & (w2 <= 0)))
                grid[(sy0 + dy)[ins], (sx0 + dx)[ins]] = True
    for t in big:
        (ax, ay), (bx, by), (cx, cy) = xy[t]
        px, py = np.meshgrid(np.arange(x0[t], x1[t] + 1) + 0.5, np.arange(y0[t], y1[t] + 1) + 0.5)
        w0 = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
        w1 = (cx - bx) * (py - by) - (cy - by) * (px - bx)
        w2 = (ax - cx) * (py - cy) - (ay - cy) * (px - cx)
        ins = ((w0 >= 0) & (w1 >= 0) & (w2 >= 0)) | ((w0 <= 0) & (w1 <= 0) & (w2 <= 0))
        grid[y0[t]:y1[t] + 1, x0[t]:x1[t] + 1] |= ins
    return grid


VIEW_AXES = {"front": (0, 2), "side": (1, 2), "top": (0, 1)}  # (horizontal, vertical)


def view_tf(co):
    mn, mx = co.min(0), co.max(0)
    tf = {}
    for k, (u, v) in VIEW_AXES.items():
        ext = max(mx[u] - mn[u], mx[v] - mn[v])
        tf[k] = ((u, v), 0.96 * GRID / ext, np.array([(mn[u] + mx[u]) / 2, (mn[v] + mx[v]) / 2]))
    return tf


def masks(md, tf):
    out = {}
    for k, ((u, v), s, c) in tf.items():
        p = (md.co[:, [u, v]] - c) * s + GRID / 2.0
        out[k] = raster_fast(p[md.tris], GRID)
    return out


def iou(a, b):
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else 1.0


# --------------------------------------------------------------------------
# compare()
# --------------------------------------------------------------------------
_SC = {}


def src_data(me):
    key = me.as_pointer()
    c = _SC.get(key)
    if c is not None and c["name"] == me.name and c["nv"] == len(me.vertices):
        return c
    md = MD(me)
    rng = np.random.default_rng(2024)
    idx, bary, pts = sample_tris(md, N_PTS, rng)
    co = md.co
    tf = view_tf(co)
    c = {"name": me.name, "nv": len(me.vertices), "md": md, "idx": idx, "bary": bary, "pts": pts,
         "nrm": md.normal_at(idx, bary), "diag": float(np.linalg.norm(co.max(0) - co.min(0))),
         "tf": tf, "masks": masks(md, tf), "closed": L2.is_closed(me)[0]}
    c["vol"] = abs(L2.signed_volume(md.co, md.tris)) if c["closed"] else None
    _SC[key] = c
    return c


def thin_stats(md):
    a, b, c = md.tri_pts()
    e = np.stack([np.linalg.norm(b - c, axis=1), np.linalg.norm(c - a, axis=1), np.linalg.norm(a - b, axis=1)], 1)
    area = md.tri_area()
    el = np.maximum(e, 1e-12)
    # angle opposite each edge via law of cosines
    cosang = (el[:, [1, 2, 0]] ** 2 + el[:, [2, 0, 1]] ** 2 - el ** 2) / (2 * el[:, [1, 2, 0]] * el[:, [2, 0, 1]])
    minang = np.degrees(np.arccos(np.clip(cosang, -1, 1))).min(1)
    longest = el.max(1)
    height = 2 * area / longest
    aspect = np.where(height > 1e-12, longest / np.maximum(height, 1e-12), np.inf)
    thin = (minang < 10.0) | (aspect > 10.0) | (area < 1e-14)
    return float(100.0 * thin.mean())


def compare(src_me, low_me, fast=False, detail=None):
    """Metrics of low_me versus src_me (object space, % of source bbox diagonal D).
    fast=True skips silhouettes and the low->source direction (normals/haus source side only)."""
    S = src_data(src_me)
    T = MD(low_me)
    D = S["diag"]
    out = {"tris": int(T.nt)}
    if T.nt == 0:
        return out
    loc, tidx, d_sl = nearest(T, S["pts"])
    bar = bary_of(T, tidx, loc)
    ang = np.degrees(np.arccos(np.clip((S["nrm"] * T.normal_at(tidx, bar)).sum(1), -1, 1)))
    out["normal_dev_deg"] = float(ang.mean())
    out["normal_dev_p95_deg"] = float(np.percentile(ang, 95))
    if detail is not None:
        detail.update({"d_s2l": d_sl / D, "ndev": ang, "tidx": tidx})
    if fast:
        d_all = d_sl
    else:
        rng = np.random.default_rng(777)
        _, _, lp = sample_tris(T, N_PTS, rng)
        d_ls = np.array([S["md"].bvh.find_nearest(Vector(p))[3] for p in lp])
        d_all = np.concatenate([d_sl, d_ls])
    d_all = d_all / D
    out["haus_max"] = float(100 * np.percentile(d_all, 99.9))
    out["haus_mean"] = float(100 * d_all.mean())
    out["haus_p95"] = float(100 * np.percentile(d_all, 95))
    if not fast:
        lm = masks(T, S["tf"])
        for k in ("front", "side", "top"):
            out["iou_" + k] = iou(S["masks"][k], lm[k])
        closed = L2.is_closed(low_me)[0]
        out["low_closed"] = bool(closed)
        out["vol_ratio"] = (abs(L2.signed_volume(T.co, T.tris)) / S["vol"]) if (closed and S["vol"]) else None
        out["thin_tris"] = thin_stats(T)
    return out


# --------------------------------------------------------------------------
# Sources
# --------------------------------------------------------------------------
SRC_INFO = {}
_SOURCES = {}


def _finish_source(me, name, close_note=""):
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-6)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(me)
    bm.free()
    shade_angle(me, 30.0)
    closed, bad = L2.is_closed(me)
    co, tris = L.mesh_arrays(me)
    SRC_INFO[name] = {"tris": int(len(tris)), "verts": int(len(co)), "closed": bool(closed),
                      "nonmanifold_edges": int(bad), "note": close_note,
                      "volume": abs(L2.signed_volume(co, tris)) if closed else None,
                      "bbox_diag": float(np.linalg.norm(co.max(0) - co.min(0)))}
    me.name = name
    return me


def build_organic():
    bm = bmesh.new()
    bmesh.ops.create_monkey(bm)
    me0 = bpy.data.meshes.new("org0")
    bm.to_mesh(me0)
    bm.free()
    ob = temp_object(me0)
    m = ob.modifiers.new("ss", "SUBSURF")
    m.levels = 3
    m.render_levels = 3
    me = eval_copy(ob)
    drop_object(ob)
    free_mesh(me0)
    closed0, bad0 = L2.is_closed(me)
    note = "Suzanne + Subsurf L3 (open: %d boundary edges)" % bad0
    if not closed0:
        bm = bmesh.new()
        bm.from_mesh(me)
        be = [e for e in bm.edges if len(e.link_faces) != 2]
        bmesh.ops.holes_fill(bm, edges=be, sides=100000)
        bm.to_mesh(me)
        bm.free()
        note += "; holes_fill"
        closed1, bad1 = L2.is_closed(me)
        if not closed1:
            ob = temp_object(me)
            sm = ob.modifiers.new("sol", "SOLIDIFY")
            sm.thickness = 0.05
            me2 = eval_copy(ob)
            drop_object(ob)
            free_mesh(me)
            me = me2
            note += "; holes_fill left %d open edges -> Solidify 0.05" % bad1
    return _finish_source(me, "organic", note)


def build_blob():
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=160, v_segments=80, radius=1.0)
    offs = Vector((3.7, 9.1, 5.3))
    d = np.array([noise.fractal(v.co * 1.8 + offs, 1.0, 2.0, 4) for v in bm.verts])
    d = d / np.abs(d).max()
    for v, dv in zip(bm.verts, d):
        v.co = v.co * (1.0 + 0.15 * dv)
    me = bpy.data.meshes.new("blob")
    bm.to_mesh(me)
    bm.free()
    return _finish_source(me, "blob", "UV sphere 160x80 (128x64 gives only ~16k tris, below 20k) + fractal noise, amp 15% of R, fixed offset")


def build_hard():
    def prim(name, builder):
        bm = bmesh.new()
        builder(bm)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        return temp_object(me, name)

    def cube(bm):
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(2.0, 1.0, 1.0), verts=list(bm.verts))

    def hole(bm):
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=32, radius1=0.2, radius2=0.2, depth=3.0)
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=list(bm.verts))
        bmesh.ops.translate(bm, vec=(-0.5, 0, 0), verts=list(bm.verts))

    def boss(bm):
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=32, radius1=0.3, radius2=0.3, depth=1.0)
        bmesh.ops.translate(bm, vec=(0.5, 0, 0.5), verts=list(bm.verts))

    base, cut, bo = prim("hbase", cube), prim("hcut", hole), prim("hboss", boss)
    b = base.modifiers.new("bev", "BEVEL")
    b.width = 0.08
    b.segments = 3
    b.limit_method = "ANGLE"
    d1 = base.modifiers.new("diff", "BOOLEAN")
    d1.operation = "DIFFERENCE"
    d1.solver = "EXACT"
    d1.object = cut
    d2 = base.modifiers.new("union", "BOOLEAN")
    d2.operation = "UNION"
    d2.solver = "EXACT"
    d2.object = bo
    me = eval_copy(base)
    for ob in (base, cut, bo):
        m = ob.data
        drop_object(ob)
        free_mesh(m)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    base_tris = len(bm.faces)
    cuts = max(1, int(math.ceil(math.sqrt(24000.0 / max(base_tris, 1)))) - 1)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=cuts, use_grid_fill=True)
    bm.to_mesh(me)
    bm.free()
    return _finish_source(me, "hard", "cube 2x1x1, Bevel 0.08 x3seg, Boolean diff cyl32 (through Y), Boolean union cyl32 boss (+Z), triangulated (%d tris) then flat-subdivided cuts=%d for density" % (base_tris, cuts))


def build_figure():
    mb = bpy.data.metaballs.new("fig")
    mb.resolution = 0.05
    mb.render_resolution = 0.05
    mb.threshold = 0.6
    ob = bpy.data.objects.new("fig", mb)
    bpy.context.collection.objects.link(ob)

    def el(co, size, rot=None):
        e = mb.elements.new(type="ELLIPSOID")
        e.co = co
        e.radius = 1.0
        e.size_x, e.size_y, e.size_z = size
        e.stiffness = 2.0
        return e

    el((0, 0, 1.25), (0.22, 0.13, 0.32))                       # torso
    el((0, 0, 1.72), (0.12, 0.12, 0.13))                       # head
    el((0, 0, 1.52), (0.06, 0.06, 0.07))                       # neck
    for s in (-1, 1):
        el((s * 0.40, 0, 1.38), (0.07, 0.07, 0.26))            # upper arm (vertical, symmetric)
        el((s * 0.45, 0, 1.00), (0.06, 0.06, 0.24))            # forearm
        el((s * 0.12, 0, 0.60), (0.10, 0.10, 0.26))            # thigh
        el((s * 0.12, 0, 0.20), (0.08, 0.08, 0.24))            # shin
    me = eval_copy(ob)
    drop_object(ob)
    bpy.data.metaballs.remove(mb)
    for _ in range(3):
        n = len(me.loop_triangles)
        if 24000 <= n <= 45000:
            break
        area = mesh_area(me)
        vs = math.sqrt(2.0 * area / 30000.0)
        me.remesh_voxel_size = vs
        o = temp_object(me, "figvox")
        L.select_only(o)
        bpy.ops.object.voxel_remesh()
        me = o.data
        drop_object(o)
    return _finish_source(me, "figure", "6 ellipsoid+head+neck metaballs (torso, head, neck, 2 arms, 2 legs; arm/leg = 2 elements) -> mesh, voxel remesh to ~30k tris")


def sources():
    """4 dense closed meshes (Mesh datablocks, triangulated, Smooth by Angle 30). Cached; details in SRC_INFO."""
    if not _SOURCES:
        for name, fn in (("organic", build_organic), ("blob", build_blob), ("hard", build_hard),
                         ("figure", build_figure)):
            _SOURCES[name] = fn()
    return dict(_SOURCES)


def source_object(me):
    return temp_object(me, "srcobj_" + me.name)


# --------------------------------------------------------------------------
# Conversion methods
# --------------------------------------------------------------------------
def decimate_mesh(src_me, **props):
    return L2.decimate_mesh(src_me, **props)


def collapse_to(me, target, tol=0.05, max_iter=3, **props):
    """COLLAPSE (triangulate on) with the ratio tuned in <=3 passes to land within tol of target tris."""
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
    return best, {"collapse_iters": used, "ratio": ratio}


def planar_to(me, target, tol=0.10):
    """PLANAR (DISSOLVE) with angle by bisection. Returns (mesh|None, info)."""
    def run(a):
        r = decimate_mesh(me, decimate_type="DISSOLVE", angle_limit=a, delimit=set(), use_dissolve_boundaries=False)
        return r, tri_count(r)
    hi = math.pi
    r, n = run(hi)
    if n > target * (1 + tol):
        free_mesh(r)
        return None, {"reason": "at max angle 180deg still %d tris (target %d)" % (n, target)}
    best, best_n, best_a = r, n, hi
    lo = 0.0
    for _ in range(14):
        mid = 0.5 * (lo + hi)
        r, n = run(mid)
        if abs(n - target) < abs(best_n - target):
            free_mesh(best)
            best, best_n, best_a = r, n, mid
        else:
            free_mesh(r)
        if n > target:
            lo = mid
        else:
            hi = mid
        if abs(best_n - target) / target <= 0.02:
            break
    info = {"angle_deg": math.degrees(best_a)}
    if abs(best_n - target) / target > tol:
        free_mesh(best)
        info["reason"] = "closest result %d tris at %.1f deg (outside +-%d%% of %d)" % (
            best_n, math.degrees(best_a), int(tol * 100), target)
        return None, info
    return best, info


def voxel_remesh_mesh(me, size):
    m = me.copy()
    m.remesh_voxel_size = size
    o = temp_object(m, "vox")
    L.select_only(o)
    bpy.ops.object.voxel_remesh()
    out = o.data
    drop_object(o)
    return out


QF = {"disabled": None}


def quadriflow_mesh(me, target_faces):
    m = me.copy()
    o = temp_object(m, "qf")
    L.select_only(o)
    t0 = time.time()
    try:
        r = bpy.ops.object.quadriflow_remesh(target_faces=int(target_faces), use_mesh_symmetry=False, seed=1)
        dt = time.time() - t0
        if "FINISHED" not in r:
            raise RuntimeError("quadriflow returned %s" % r)
        out = o.data
        out = out
        if dt > QUADRIFLOW_TIMEOUT:
            QF["disabled"] = "took %.0f s (> %d s)" % (dt, QUADRIFLOW_TIMEOUT)
        return out
    finally:
        o2 = bpy.data.objects.get("qf")
        if o2 is not None:
            m2 = o2.data
            drop_object(o2)
            if "FINISHED" not in locals().get("r", ()):
                free_mesh(m2)


METHODS = {"a_collapse": "COLLAPSE", "b_collapse_symX": "COLLAPSE symmetry X",
           "c_planar": "PLANAR (bisection angle)", "d_voxel_collapse": "Voxel remesh ~4x budget + COLLAPSE",
           "e_quadriflow": "QuadriFlow target_faces=budget/2"}


def run_method(src_me, name, method, budget):
    """Return (low mesh | None, info). Mesh has no extra shading applied."""
    info = {}
    t0 = time.time()
    low = None
    if method == "a_collapse":
        low, i = collapse_to(src_me, budget)
        info.update(i)
    elif method == "b_collapse_symX":
        low, i = collapse_to(src_me, budget, use_symmetry=True, symmetry_axis="X")
        info.update(i)
    elif method == "c_planar":
        low, i = planar_to(src_me, budget)
        info.update(i)
    elif method == "d_voxel_collapse":
        vs = math.sqrt(2.0 * mesh_area(src_me) / (4.0 * budget))
        vm = voxel_remesh_mesh(src_me, vs)
        triangulate_me(vm)
        low, i = collapse_to(vm, budget)
        info.update(i)
        info["voxel_size"] = vs
        info["voxel_tris"] = tri_count(vm)
        free_mesh(vm)
    elif method == "e_quadriflow":
        if QF["disabled"]:
            return None, {"reason": "not available: " + QF["disabled"]}
        try:
            low = quadriflow_mesh(src_me, budget // 2)
        except Exception as exc:
            msg = str(exc).strip().splitlines()[-1][:160] if str(exc).strip() else repr(exc)
            if QF["disabled"] is None and ("not" in msg.lower() and "avail" in msg.lower()):
                QF["disabled"] = msg
            return None, {"reason": "not available / failed: " + msg}
    info["time_s"] = time.time() - t0
    return low, info


def lowpoly_ok(low):
    return low is not None and tri_count(low) > 0


# --------------------------------------------------------------------------
# C0: sanity
# --------------------------------------------------------------------------
def experiment_C0():
    srcs = sources()
    rows = []
    for name, me in srcs.items():
        t0 = time.time()
        m = compare(me, me)
        m.update({"source": name, "elapsed_s": time.time() - t0})
        rows.append(m)
    lab = srgb_to_lab(np.array([[1, 1, 1], [0, 0, 0], [1, 0, 0], [0.2, 0.5, 0.8]], dtype=float))
    rt = lab_to_srgb(lab)
    rows.append({"source": "lab_roundtrip", "max_abs_err": float(np.abs(rt - np.array([[1, 1, 1], [0, 0, 0], [1, 0, 0], [0.2, 0.5, 0.8]])).max()),
                 "white_Lab": lab[0].tolist(), "red_Lab": lab[2].tolist()})
    ok = all(r.get("haus_max", 1) < 1e-3 and abs(r.get("iou_front", 0) - 1) < 1e-9 and r.get("normal_dev_deg", 1) < 1e-2
             for r in rows[:4])
    return {"id": "C0", "desc": "Sanity: compare(src, src) must give haus_max~0, IoU=1, normal_dev~0; plus Lab round trip. Also source stats.",
            "params": {"N_PTS": N_PTS, "GRID": GRID}, "results": rows,
            "summary": {"sanity_ok": bool(ok), "sources": SRC_INFO,
                        "findings": ["Sanity compare(src,src): haus_max <= %.2g %% D, IoU(front/side/top) = 1, normal_dev <= %.2g deg on all 4 sources (%s)."
                                     % (max(r["haus_max"] for r in rows[:4]), max(r["normal_dev_deg"] for r in rows[:4]),
                                        "OK" if ok else "FAIL")]}}


# --------------------------------------------------------------------------
# C1: method vs budget
# --------------------------------------------------------------------------
WINNERS = {}


def metrics_row(src_me, low):
    shade_angle(low, 30.0)
    return compare(src_me, low)


def experiment_C1():
    srcs = sources()
    rows = []
    for sname in SRC_NAMES:
        src = srcs[sname]
        for B in BUDGETS:
            methods = ["a_collapse"] + (["b_collapse_symX"] if sname in ("organic", "figure") else []) + \
                      ["c_planar", "d_voxel_collapse", "e_quadriflow"]
            for meth in methods:
                row = {"source": sname, "budget": B, "method": meth}
                try:
                    low, info = run_method(src, sname, meth, B)
                    row["time_s"] = info.pop("time_s", None)
                    if lowpoly_ok(low):
                        row.update(metrics_row(src, low))
                        row["note"] = json.dumps(info) if info else ""
                    else:
                        row["tris"] = None
                        row["note"] = json.dumps(info)
                        row["unavailable_reason"] = info.get("reason", "empty result")
                    free_mesh(low)
                except Exception:
                    row["error"] = traceback.format_exc()
                    row["unavailable_reason"] = "exception: " + row["error"].strip().splitlines()[-1][:160]
                rows.append(row)
                print("  C1 %s %d %s tris=%s hm=%s" % (sname, B, meth, row.get("tris"),
                                                       None if "haus_mean" not in row else round(row["haus_mean"], 3)), flush=True)
    # summary
    winners, minb, minb_any = [], {}, {}
    findings = []
    for sname in SRC_NAMES:
        for B in BUDGETS:
            cand = [r for r in rows if r["source"] == sname and r["budget"] == B and r.get("haus_mean") is not None]
            if not cand:
                continue
            w = min(cand, key=lambda r: r["haus_mean"])
            WINNERS[(sname, B)] = w["method"]
            winners.append({"source": sname, "budget": B, "winner": w["method"], "tris": w["tris"],
                            "haus_mean": w["haus_mean"], "haus_max": w["haus_max"],
                            "iou_min": min(w["iou_front"], w["iou_side"], w["iou_top"]),
                            "runner_up": (sorted(cand, key=lambda r: r["haus_mean"])[1]["method"] if len(cand) > 1 else None)})

    def meets(r):
        return (r.get("haus_mean") is not None and min(r["iou_front"], r["iou_side"], r["iou_top"]) >= 0.97
                and r["haus_max"] <= 1.0)

    for sname in SRC_NAMES:
        minb[sname] = None
        minb_any[sname] = None
        for B in BUDGETS:
            w = next((x for x in winners if x["source"] == sname and x["budget"] == B), None)
            if w:
                wr = next(r for r in rows if r["source"] == sname and r["budget"] == B and r["method"] == w["winner"])
                if minb[sname] is None and meets(wr):
                    minb[sname] = {"budget": B, "method": w["winner"]}
            anyr = [r for r in rows if r["source"] == sname and r["budget"] == B and meets(r)]
            if anyr and minb_any[sname] is None:
                minb_any[sname] = {"budget": B, "methods": [r["method"] for r in anyr]}
    # quantitative findings
    wins = {}
    for w in winners:
        wins[w["winner"]] = wins.get(w["winner"], 0) + 1
    findings.append("Winner by haus_mean over %d (source,budget) cells: %s." % (
        len(winners), ", ".join("%s %d" % (k, v) for k, v in sorted(wins.items(), key=lambda x: -x[1]))))
    for sname in SRC_NAMES:
        ws = [w for w in winners if w["source"] == sname]
        if ws:
            findings.append("%s: best haus_mean %s; minimum budget with IoU>=0.97 (3 views) and haus_max<=1%%D for the winning method = %s (any method: %s)."
                            % (sname, ", ".join("%d->%.2f%%" % (w["budget"], w["haus_mean"]) for w in ws),
                               minb[sname]["budget"] if minb[sname] else ">8000", minb_any[sname]["budget"] if minb_any[sname] else ">8000"))
    unav = sorted({(r["method"], r.get("unavailable_reason", "")[:80]) for r in rows if r.get("unavailable_reason")})
    return {"id": "C1", "desc": "Method vs triangle budget. Each low gets Smooth by Angle 30 and is compared with the source (haus/IoU/normals in compare()).",
            "params": {"budgets": BUDGETS, "methods": METHODS, "N_PTS": N_PTS, "GRID": GRID,
                       "collapse_tol": 0.05, "planar_tol": 0.10, "quadriflow_timeout_s": QUADRIFLOW_TIMEOUT},
            "results": rows,
            "summary": {"winners": winners, "min_budget_to_quality_winner": minb, "min_budget_to_quality_any_method": minb_any,
                        "unavailable": [list(u) for u in unav], "findings": findings}}


# --------------------------------------------------------------------------
# C2: protect zones with a vertex group
# --------------------------------------------------------------------------
def vertex_curvature(me):
    co, tris = L.mesh_arrays(me)
    nv, nt = len(co), len(tris)
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    fn = np.cross(b - a, c - a)
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-20)
    e = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    f = np.tile(np.arange(nt), 3)
    key = np.minimum(e[:, 0], e[:, 1]) * nv + np.maximum(e[:, 0], e[:, 1])
    order = np.argsort(key, kind="stable")
    ks, fs = key[order], f[order]
    i = np.where(ks[:-1] == ks[1:])[0]
    ang = np.arccos(np.clip((fn[fs[i]] * fn[fs[i + 1]]).sum(1), -1, 1))
    va, vb = ks[i] // nv, ks[i] % nv
    s = np.bincount(va, ang, nv) + np.bincount(vb, ang, nv)
    cnt = np.bincount(va, minlength=nv) + np.bincount(vb, minlength=nv)
    curv = s / np.maximum(cnt, 1)
    p90 = np.percentile(curv[cnt > 0], 90)
    return np.clip(curv / max(p90, 1e-12), 0, 1), float(np.degrees(p90))


def with_group(me, w):
    m = me.copy()
    ob = temp_object(m, "vg")
    vg = ob.vertex_groups.new(name="curv")
    q = np.round(w, 2)
    for val in np.unique(q):
        if val > 0:
            vg.add(np.where(q == val)[0].tolist(), float(val), "REPLACE")
    drop_object(ob)
    return m


def experiment_C2():
    srcs = sources()
    rows = []
    notes = {}
    for sname in ("figure", "organic"):
        src = srcs[sname]
        w, p90deg = vertex_curvature(src)
        notes[sname] = {"curvature_p90_deg": p90deg, "weight_mean": float(w.mean()), "frac_w_ge_0.5": float((w >= 0.5).mean())}
        vsrc = with_group(src, w)
        kd = KDTree(len(src.vertices))
        for i, v in enumerate(src.vertices):
            kd.insert(v.co, i)
        kd.balance()
        S = src_data(src)
        wv = w
        wtri = (wv[S["md"].tris[S["idx"]]] * S["bary"]).sum(1)  # interpolated weight at each source sample
        for B in (1000, 3000):
            flat_stats = None
            for mode, fac, inv in [("flat", 0, False)] + [("vgroup", f, i) for f in (1, 5, 10) for i in (False, True)]:
                row = {"source": sname, "budget": B, "mode": mode, "factor": fac, "invert": inv}
                try:
                    t0 = time.time()
                    if mode == "flat":
                        low, info = collapse_to(src, B)
                    else:
                        low, info = collapse_to(vsrc, B, vertex_group="curv", vertex_group_factor=float(fac),
                                                invert_vertex_group=inv)
                    row["time_s"] = time.time() - t0
                    shade_angle(low, 30.0)
                    det = {}
                    row.update(compare(src, low, detail=det))
                    row["collapse_iters"] = info["collapse_iters"]
                    # empirical vertex-group effect: weight at surviving vertices / triangle centroids
                    T = MD(low, bvh=False)
                    lv = T.co
                    wl = np.array([wv[kd.find(Vector(p))[1]] for p in lv])
                    used = np.unique(T.tris)
                    row["mean_w_surviving_verts"] = float(wl[used].mean())
                    cen = lv[T.tris].mean(1)
                    wc = np.array([wv[kd.find(Vector(p))[1]] for p in cen])
                    row["tris_in_high_curv_pct"] = float(100 * (wc >= 0.5).mean())
                    d = det["d_s2l"] * 100
                    hi = wtri >= 0.5
                    row["haus_mean_high_curv"] = float(d[hi].mean())
                    row["haus_mean_low_curv"] = float(d[~hi].mean())
                    row["normal_dev_high_curv"] = float(det["ndev"][hi].mean())
                    free_mesh(low)
                except Exception:
                    row["error"] = traceback.format_exc()
                rows.append(row)
                print("  C2 %s %d %s f=%s inv=%s hm=%s tihc=%s" % (sname, B, mode, fac, inv, row.get("haus_mean"),
                                                              row.get("tris_in_high_curv_pct")), flush=True)
        free_mesh(vsrc)
    # interpret invert empirically
    findings = []
    interp = {}
    for sname in ("figure", "organic"):
        for B in (1000, 3000):
            fl = next((r for r in rows if r["source"] == sname and r["budget"] == B and r["mode"] == "flat" and "haus_mean" in r), None)
            f10 = next((r for r in rows if r["source"] == sname and r["budget"] == B and r["factor"] == 10 and not r["invert"] and "haus_mean" in r), None)
            f10i = next((r for r in rows if r["source"] == sname and r["budget"] == B and r["factor"] == 10 and r["invert"] and "haus_mean" in r), None)
            if fl and f10 and f10i:
                interp["%s_%d" % (sname, B)] = {
                    "flat_tris_in_high_curv_pct": fl["tris_in_high_curv_pct"],
                    "invert_false_f10": f10["tris_in_high_curv_pct"], "invert_true_f10": f10i["tris_in_high_curv_pct"],
                    "flat_haus_mean": fl["haus_mean"], "invert_false_haus_mean": f10["haus_mean"], "invert_true_haus_mean": f10i["haus_mean"]}
    if interp:
        diffs = [v["invert_false_f10"] - v["flat_tris_in_high_curv_pct"] for v in interp.values()]
        diffi = [v["invert_true_f10"] - v["flat_tris_in_high_curv_pct"] for v in interp.values()]
        if np.mean(diffs) > np.mean(diffi):
            meaning = ("invert_vertex_group=False: weight PROTECTS (more triangles survive where weight is high; mean +%.1f pts of tris in high-curvature zone vs flat); "
                       "invert=True does the opposite (%.1f pts)." % (np.mean(diffs), np.mean(diffi)))
        else:
            meaning = ("invert_vertex_group=False: weight makes collapse MORE likely where weight is high (tris in high-curv zone change %.1f pts vs flat); "
                       "invert=True protects the weighted zone (%.1f pts)." % (np.mean(diffs), np.mean(diffi)))
        findings.append("Empirical invert semantics (factor 10, mean over figure/organic x 1000/3000): " + meaning)
        best = {}
        for r in rows:
            if "haus_mean" not in r or abs(r["tris"] - r["budget"]) > 0.10 * r["budget"]:
                continue
            k = (r["source"], r["budget"])
            if k not in best or r["haus_mean"] < best[k]["haus_mean"]:
                best[k] = r
        for k, r in best.items():
            fl = next(x for x in rows if x["source"] == k[0] and x["budget"] == k[1] and x["mode"] == "flat" and "haus_mean" in x)
            findings.append("%s %d tris: flat haus_mean %.3f%% / haus_mean_high_curv %.3f%%; best = %s f=%s inv=%s with haus_mean %.3f%% / high_curv %.3f%% (normal_dev %.2f vs %.2f deg)."
                            % (k[0], k[1], fl["haus_mean"], fl["haus_mean_high_curv"], r["mode"], r["factor"], r["invert"],
                               r["haus_mean"], r["haus_mean_high_curv"], r["normal_dev_deg"], fl["normal_dev_deg"]))
    stalled = [r for r in rows if "tris" in r and abs(r["tris"] - r["budget"]) > 0.10 * r["budget"]]
    if stalled:
        findings.insert(1, "%d of %d vgroup runs could NOT reach the budget (tris %d-%d for targets 1000/3000; e.g. figure invert=False stalls at ~22k, organic invert=True at ~6.9k) because frozen (non-targeted) vertices cannot collapse; they are excluded from 'best' below and are not equal-budget comparable."
                        % (len(stalled), len([r for r in rows if r["mode"] == "vgroup"]), min(r["tris"] for r in stalled), max(r["tris"] for r in stalled)))
    return {"id": "C2", "desc": "Vertex-group protection of high-curvature zones in COLLAPSE. Weight = mean dihedral angle of incident edges normalised to p90 (clamped 0..1). Surviving-vertex weight measured at the nearest source vertex.",
            "params": {"budgets": [1000, 3000], "factors": [1, 5, 10], "invert": [False, True]},
            "results": rows, "summary": {"curvature": notes, "invert_semantics": interp, "findings": findings}}


# --------------------------------------------------------------------------
# C3: normals of the low
# --------------------------------------------------------------------------
def winner_method(sname, B):
    m = WINNERS.get((sname, B))
    if m:
        return m
    p = os.path.join(OUT_DIR, "C1.json")
    if os.path.exists(p):
        with open(p) as f:
            js = json.load(f)
        for w in js.get("summary", {}).get("winners", []):
            if w["source"] == sname and w["budget"] == B:
                return w["winner"]
    return "a_collapse"


def normals_variant(low, src_obj, variant):
    me = low.copy()
    if variant == "flat":
        me.shade_flat()
        return me
    if variant.startswith("smooth_by_angle_"):
        shade_angle(me, float(variant.rsplit("_", 1)[1]))
        return me
    ob = temp_object(me, "nv")
    try:
        if variant.startswith("weighted_normal_"):
            shade_angle(me, 30.0)
            m = ob.modifiers.new("wn", "WEIGHTED_NORMAL")
            m.mode = "FACE_AREA"
            m.weight = int(variant.rsplit("_", 1)[1])
            m.keep_sharp = True
        elif variant == "data_transfer_custom" or variant.startswith("dt_"):
            me.shade_smooth()
            m = ob.modifiers.new("dt", "DATA_TRANSFER")
            m.object = src_obj
            m.use_loop_data = True
            m.data_types_loops = {"CUSTOM_NORMAL"}
            m.loop_mapping = "POLYINTERP_NEAREST" if variant == "data_transfer_custom" else variant[3:]
        else:
            raise ValueError(variant)
        out = eval_copy(ob)
    finally:
        drop_object(ob)
        free_mesh(me)
    return out


def experiment_C3():
    srcs = sources()
    variants = ["flat", "smooth_by_angle_30", "smooth_by_angle_45", "smooth_by_angle_60",
                "weighted_normal_50", "weighted_normal_100", "data_transfer_custom",
                "dt_NEAREST_POLYNOR", "dt_NEAREST_NORMAL", "dt_POLYINTERP_LNORPROJ"]
    rows = []
    for sname in ("organic", "blob", "hard"):
        src = srcs[sname]
        sob = source_object(src)
        for B in (1000, 3000):
            meth = winner_method(sname, B)
            low, info = run_method(src, sname, meth, B)
            if not lowpoly_ok(low):
                rows.append({"source": sname, "budget": B, "method": meth, "variant": "-", "error": "low unavailable: %s" % info})
                continue
            for var in variants:
                row = {"source": sname, "budget": B, "method": meth, "variant": var, "tris": tri_count(low)}
                try:
                    v = normals_variant(low, sob, var)
                    row["has_custom_normals"] = bool(v.has_custom_normals)
                    row.update({k: x for k, x in compare(src, v, fast=True).items() if k.startswith("normal_dev") or k == "haus_mean"})
                    free_mesh(v)
                except Exception:
                    row["error"] = traceback.format_exc()
                rows.append(row)
                print("  C3 %s %d %s %s nd=%s" % (sname, B, meth, var, row.get("normal_dev_deg")), flush=True)
            free_mesh(low)
        drop_object(sob)
    findings = []
    best = {}
    for sname in ("organic", "blob", "hard"):
        for B in (1000, 3000):
            rr = [r for r in rows if r["source"] == sname and r["budget"] == B and "normal_dev_deg" in r]
            if not rr:
                continue
            g = {r["variant"]: r for r in rr}
            b = min(rr, key=lambda r: r["normal_dev_deg"])
            best["%s_%d" % (sname, B)] = b["variant"]
            if "flat" in g and "data_transfer_custom" in g and "smooth_by_angle_30" in g:
                findings.append("%s %d tris (%s): normal_dev mean flat %.1f / SbA30 %.1f / WN100 %.1f / DataTransfer %.1f deg (p95 %.1f / %.1f / %.1f / %.1f); best = %s."
                                % (sname, B, rr[0]["method"], g["flat"]["normal_dev_deg"], g["smooth_by_angle_30"]["normal_dev_deg"],
                                   g.get("weighted_normal_100", {}).get("normal_dev_deg", float("nan")),
                                   g["data_transfer_custom"]["normal_dev_deg"],
                                   g["flat"]["normal_dev_p95_deg"], g["smooth_by_angle_30"]["normal_dev_p95_deg"],
                                   g.get("weighted_normal_100", {}).get("normal_dev_p95_deg", float("nan")),
                                   g["data_transfer_custom"]["normal_dev_p95_deg"], b["variant"]))
    return {"id": "C3", "desc": "Normals of the C1-winner low (1000/3000 tris) vs the source Smooth-by-Angle-30 normal field. Variants: flat, Smooth by Angle 30/45/60, Weighted Normal (FACE_AREA, w50/w100, keep_sharp, over SbA30), Data Transfer CUSTOM_NORMAL (POLYINTERP_NEAREST, applied) from the source.",
            "params": {"variants": variants}, "results": rows, "summary": {"best_variant": best, "findings": findings}}


# --------------------------------------------------------------------------
# C4: colour to palette
# --------------------------------------------------------------------------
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


def kmeans_lab(X, w, k, iters=20, seed=11):
    rng = np.random.default_rng(seed)
    n = len(X)
    k = min(k, n)
    cen = [X[rng.choice(n, p=w / w.sum())]]
    for _ in range(1, k):  # k-means++ init, area weighted
        d2 = np.min([((X - c) ** 2).sum(1) for c in cen], axis=0) * w
        cen.append(X[rng.choice(n, p=d2 / d2.sum())] if d2.sum() > 0 else X[rng.integers(n)])
    cen = np.array(cen)
    for _ in range(iters):
        lab = ((X[:, None, :] - cen[None]) ** 2).sum(2).argmin(1)
        for j in range(k):
            m = lab == j
            if m.any():
                cen[j] = (X[m] * w[m, None]).sum(0) / w[m].sum()
            else:
                cen[j] = X[((X - cen[lab]) ** 2).sum(1).argmax()]
    lab = ((X[:, None, :] - cen[None]) ** 2).sum(2).argmin(1)
    return cen, lab


def synth_color(co, name, bbox):
    mn, mx = bbox
    ext = mx - mn
    t = (co[:, 2] - mn[2]) / ext[2]
    base = np.array([0.15, 0.35, 0.85])[None] * (1 - t)[:, None] + np.array([0.95, 0.65, 0.15])[None] * t[:, None]
    offs = Vector((1.3, 7.7, 2.9))
    n1 = np.array([noise.noise(Vector(p) * (3.0 / ext.max()) + offs) for p in co])
    n2 = np.array([noise.noise(Vector(p) * (7.0 / ext.max()) - offs) for p in co])
    blot = np.stack([n1, -n1 * 0.5 + n2 * 0.5, n2], axis=1)
    col = base + 0.35 * blot * (np.abs(n1) > 0.15)[:, None]
    if name == "figure":
        anchor = np.array([(mn[0] + mx[0]) / 2, mn[1] + 0.35 * ext[1], mn[2] + 0.9 * ext[2]])
        rad = 0.09 * np.linalg.norm(ext)
    else:
        anchor = np.array([(mn[0] + mx[0]) / 2, mn[1], mn[2] + 0.65 * ext[2]])
        rad = 0.20 * np.linalg.norm(ext)
    dd = np.linalg.norm(co - anchor, axis=1)
    f = np.clip((rad - dd) / (0.2 * rad), 0, 1)
    f = f * f * (3 - 2 * f)
    col = col * (1 - f[:, None]) + np.array([0.9, 0.15, 0.55])[None] * f[:, None]
    return np.clip(col, 0, 1), anchor.tolist(), rad


def experiment_C4():
    srcs = sources()
    rows, pal = [], {}
    ks = [4, 8, 16, 32]
    findings = []
    knees = {}
    for sname in ("figure", "blob"):
        src = srcs[sname]
        S = src_data(src)
        smd = S["md"]
        bb = (smd.co.min(0), smd.co.max(0))
        vcol, anchor, rad = synth_color(smd.co, sname, bb)
        ca = src.color_attributes.new("synth", "FLOAT_COLOR", "POINT")
        rgba = np.concatenate([vcol, np.ones((len(vcol), 1))], axis=1).astype(np.float32)
        ca.data.foreach_set("color", rgba.ravel())
        src_c = (vcol[smd.tris[S["idx"]]] * S["bary"][:, :, None]).sum(1)   # source colour at samples
        src_lab = srgb_to_lab(src_c)
        low, info = collapse_to(src, 1000)
        shade_angle(low, 30.0)
        T = MD(low)
        a, b, c = T.tri_pts()
        area = T.tri_area()
        cent = (a + b + c) / 3

        def src_color_at(pts):
            _, idx, _ = nearest(smd, pts)
            ploc = np.array([smd.bvh.find_nearest(Vector(p))[0] for p in pts])
            bar = bary_of(smd, idx, ploc)
            return (vcol[smd.tris[idx]] * bar[:, :, None]).sum(1)

        colA = src_color_at(cent)
        bw = [(0.6, 0.2, 0.2), (0.2, 0.6, 0.2), (0.2, 0.2, 0.6), (0.1, 0.45, 0.45), (0.45, 0.1, 0.45), (0.45, 0.45, 0.1)]
        colB = (colA + sum(src_color_at(np.array([w0 * a[i] + w1 * b[i] + w2 * c[i] for i in range(T.nt)])
                           if False else (w0 * a + w1 * b + w2 * c)) for (w0, w1, w2) in bw)) / 7.0
        # low faces nearest to each source sample
        _, lt, _ = nearest(T, S["pts"])
        for tag, colF in (("a_centroid", colA), ("b_mean7", colB)):
            labF = srgb_to_lab(colF)
            de0 = np.linalg.norm(src_lab - labF[lt], axis=1)
            rows.append({"source": sname, "face_color": tag, "k": None, "tris": int(T.nt),
                         "dE76_mean": float(de0.mean()), "dE76_p95": float(np.percentile(de0, 95))})
            means = {}
            for k in ks:
                cen, lab = kmeans_lab(labF, area, k)
                q = cen[lab]
                de = np.linalg.norm(src_lab - q[lt], axis=1)
                means[k] = float(de.mean())
                rows.append({"source": sname, "face_color": tag, "k": k, "tris": int(T.nt),
                             "dE76_mean": float(de.mean()), "dE76_p95": float(np.percentile(de, 95))})
                if k == 8:
                    pal["%s_%s_k8" % (sname, tag)] = np.round(lab_to_srgb(cen), 3).tolist()
            knee = None
            for k in ks[:-1]:
                if means[2 * k] >= 0.85 * means[k]:
                    knee = k
                    break
            knees["%s_%s" % (sname, tag)] = knee if knee is not None else ">=32 (no knee)"
            print("  C4 %s %s means=%s knee=%s" % (sname, tag, {k: round(v, 2) for k, v in means.items()}, knees["%s_%s" % (sname, tag)]), flush=True)
        free_mesh(low)
    for key, kn in knees.items():
        sel = [r for r in rows if "%s_%s" % (r["source"], r["face_color"]) == key]
        r0 = next(r for r in sel if r["k"] is None)
        r8 = next(r for r in sel if r["k"] == 8)
        r32 = next(r for r in sel if r["k"] == 32)
        findings.append("%s (1000 tris): unquantised dE76 mean %.2f (p95 %.2f); k=8 %.2f; k=32 %.2f; knee k = %s."
                        % (key, r0["dE76_mean"], r0["dE76_p95"], r8["dE76_mean"], r32["dE76_mean"], kn))
    for sname in ("figure", "blob"):
        ra = next((r for r in rows if r["source"] == sname and r["face_color"] == "a_centroid" and r["k"] is None), None)
        rb = next((r for r in rows if r["source"] == sname and r["face_color"] == "b_mean7" and r["k"] is None), None)
        if ra and rb:
            findings.append("%s: mean of 7 samples vs nearest-centroid colour changes dE76 mean from %.2f to %.2f (%+.0f%%)."
                            % (sname, ra["dE76_mean"], rb["dE76_mean"], 100 * (rb["dE76_mean"] / ra["dE76_mean"] - 1)))
    return {"id": "C4", "desc": "Per-face colour for the 1000-tri COLLAPSE low from a synthetic vertex colour (height gradient + noise blots + 'face' patch), then k-means palette in Lab (k-means++ init, area weighted, 20 iters, seed 11). dE76 between source colour at 20k samples and the quantised colour of the nearest low face.",
            "params": {"k": ks, "knee_rule": "first k where dE_mean(2k) >= 0.85*dE_mean(k)", "b_sampling": "centroid + 6 barycentric points, averaged in sRGB"},
            "results": rows, "summary": {"knee": knees, "palette_k8_srgb": pal, "findings": findings}}


# --------------------------------------------------------------------------
# Driver / output
# --------------------------------------------------------------------------
EXPERIMENTS = [("C0", experiment_C0), ("C1", experiment_C1), ("C2", experiment_C2),
               ("C3", experiment_C3), ("C4", experiment_C4)]


def md_section(name, js):
    out = ["## %s" % name, "", js.get("desc", ""), ""]
    if "error" in js:
        out += ["**FAILED**", "", "```", js["error"], "```", ""]
        return "\n".join(out)
    rows = js.get("results", [])
    summ = js.get("summary", {})
    pr = js.get("params", {})
    out.append("Params: `%s`" % json.dumps(pr))
    out.append("")
    if name == "C0":
        out.append(L.table_md([r for r in rows if "haus_max" in r]))
        out.append("")
        out.append("Source stats: `%s`" % json.dumps(summ.get("sources")))
    elif name == "C1":
        cols = ["source", "budget", "method", "tris", "time_s", "haus_mean", "haus_p95", "haus_max", "iou_front", "iou_side",
                "iou_top", "vol_ratio", "normal_dev_deg", "normal_dev_p95_deg", "thin_tris", "unavailable_reason"]
        out.append(L.table_md([{c: r.get(c) for c in cols} for r in rows]))
        out += ["", "### Winners (by haus_mean)", "", L.table_md(summ.get("winners", [])), "",
                "Minimum budget (IoU>=0.97 on 3 views and haus_max<=1%%D), winning method: `%s`" % json.dumps(summ.get("min_budget_to_quality_winner")),
                "", "Any method: `%s`" % json.dumps(summ.get("min_budget_to_quality_any_method")), "",
                "Unavailable: `%s`" % json.dumps(summ.get("unavailable"))]
    elif name == "C2":
        cols = ["source", "budget", "mode", "factor", "invert", "tris", "haus_mean", "haus_max", "haus_mean_high_curv",
                "haus_mean_low_curv", "normal_dev_deg", "normal_dev_high_curv", "mean_w_surviving_verts", "tris_in_high_curv_pct"]
        out.append(L.table_md([{c: r.get(c) for c in cols} for r in rows]))
        out += ["", "Invert semantics (measured): `%s`" % json.dumps(summ.get("invert_semantics")),
                "", "Curvature: `%s`" % json.dumps(summ.get("curvature"))]
    elif name == "C3":
        cols = ["source", "budget", "method", "variant", "tris", "normal_dev_deg", "normal_dev_p95_deg", "haus_mean", "has_custom_normals"]
        out.append(L.table_md([{c: r.get(c) for c in cols} for r in rows]))
        out += ["", "Best variant: `%s`" % json.dumps(summ.get("best_variant"))]
    elif name == "C4":
        out.append(L.table_md(rows))
        out += ["", "Knee: `%s`" % json.dumps(summ.get("knee"))]
    else:
        out.append(L.table_md(rows))
    out.append("")
    out.append("Elapsed: %.1f s" % (js.get("elapsed_s") or 0))
    out.append("")
    return "\n".join(out)


def write_md(out_dir):
    md = ["# Dense -> low-poly conversion lab (C1-C4)", "",
          "Auto-generated by lab/convert_lab.py (Blender %s). Distances in %% of source bbox diagonal D." % bpy.app.version_string, ""]
    finds, sections, extra = [], [], []
    caps = {"C0": 1, "C1": 2, "C2": 2, "C3": 2, "C4": 1}
    for name, _ in EXPERIMENTS:
        p = os.path.join(out_dir, name + ".json")
        if os.path.exists(p):
            with open(p) as f:
                js = json.load(f)
            sections.append(md_section(name, js))
            fl = [("%s: " % name) + x for x in js.get("summary", {}).get("findings", [])]
            finds += fl[:caps.get(name, 2)]
            extra += fl[caps.get(name, 2):]
    md.append("## Hallazgos")
    md.append("")
    for s in finds:
        md.append("- " + s)
    md.append("")
    md += ["## Hallazgos adicionales (detalle)", ""] + ["- " + x for x in extra] + [""]
    md += sections
    path = os.path.join(out_dir, "RESULTS_convert.md")
    with open(path, "w") as f:
        f.write("\n".join(md))
    return path


def main():
    global OUT_DIR
    OUT_DIR, only = L.parse_args()
    os.makedirs(OUT_DIR, exist_ok=True)
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    files = []
    for name, fn in EXPERIMENTS:
        if only and name != only:
            continue
        t0 = time.time()
        print("%s start" % name, flush=True)
        try:
            res = L.clean(fn())
        except Exception:
            res = {"id": name, "desc": "FAILED", "params": {}, "results": [], "summary": {},
                   "error": traceback.format_exc()}
            print(res["error"], flush=True)
        res["elapsed_s"] = round(time.time() - t0, 1)
        path = os.path.join(OUT_DIR, name + ".json")
        with open(path, "w") as f:
            json.dump(res, f, indent=1)
        files.append(path)
        print("%s done in %.1fs" % (name, time.time() - t0), flush=True)
    files.append(write_md(OUT_DIR))
    return files


if __name__ == "__main__":
    try:
        result = {"ok": True, "files": main()}
        print("@@JSON@@" + json.dumps(result))
    except Exception as exc:
        traceback.print_exc()
        print("@@JSON@@" + json.dumps({"ok": False, "error": str(exc)}))
        sys.exit(1)
