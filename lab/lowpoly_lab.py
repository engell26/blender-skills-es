"""Headless Blender measurement lab for low-poly game-mesh rules.

Run:
  blender -b --factory-startup -P lab/lowpoly_lab.py -- --out lab/results [--only L2]

Each experiment_* function returns a dict:
  {"description": str, "units": str, "rows": [dict, ...], ...extra keys}
Results go to <out>/L*.json; <out>/RESULTS_lowpoly.md is regenerated from every
L*.json present (so --only L2 refreshes just that section). Meters unless stated.
"""
import bmesh
import bpy
import json
import math
import os
import sys
import time
import traceback

import numpy as np
from mathutils import Vector, noise
from mathutils.bvhtree import BVHTree

OUT_DIR = "lab/results"


# --------------------------------------------------------------------------
# Scene / object helpers (same conventions as subd_lab.py)
# --------------------------------------------------------------------------
def cleanup():
    """Delete every object, mesh, material and image for a fresh scene."""
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)
    for ma in list(bpy.data.materials):
        bpy.data.materials.remove(ma)
    for im in list(bpy.data.images):
        bpy.data.images.remove(im)


def new_object(bm, name="lab", smooth=False):
    """bmesh -> object linked to the active collection (no cleanup)."""
    if smooth:
        for f in bm.faces:
            f.smooth = True
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    return ob


def make_object(bm, name="lab", smooth=False):
    """Turn a bmesh into a fresh object after wiping the scene."""
    cleanup()
    return new_object(bm, name, smooth)


def select_only(ob):
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob


def smooth_by_angle(ob, deg=30.0):
    """Smooth by Angle operator (adds no modifier in 5.3)."""
    select_only(ob)
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(deg))


def edit_op(ob, fn):
    """Run fn() in edit mode with everything selected, then return to object mode."""
    select_only(ob)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bpy.ops.mesh.select_all(action="SELECT")
        fn()
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")


def ensure_uv(ob):
    if not ob.data.uv_layers:
        ob.data.uv_layers.new(name="UVMap")


def mark_seams(ob, predicate):
    """Seam = predicate(edge) for every edge (bmesh, object mode)."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    for e in bm.edges:
        e.seam = bool(predicate(e))
    bm.to_mesh(ob.data)
    bm.free()


class Evaluated:
    pass


def evaluate(ob, corner_normals=False):
    """Evaluate modifiers and copy the result into numpy arrays."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    ob_eval = ob.evaluated_get(depsgraph)
    me = ob_eval.to_mesh()
    try:
        r = Evaluated()
        nv, nl, npoly = len(me.vertices), len(me.loops), len(me.polygons)
        r.co = np.empty(nv * 3, dtype=np.float32)
        me.vertices.foreach_get("co", r.co)
        r.co = r.co.reshape(nv, 3).astype(np.float64)
        r.loop_start = np.empty(npoly, dtype=np.int32)
        r.loop_total = np.empty(npoly, dtype=np.int32)
        me.polygons.foreach_get("loop_start", r.loop_start)
        me.polygons.foreach_get("loop_total", r.loop_total)
        r.n_verts, r.n_polys = nv, npoly
        if corner_normals:
            r.cnormal = np.empty(nl * 3, dtype=np.float32)
            me.corner_normals.foreach_get("vector", r.cnormal)
            r.cnormal = r.cnormal.reshape(nl, 3).astype(np.float64)
            # Face normals from positions (Newell). me.polygon_normals returned
            # wrong values on the evaluated mesh after WeightedNormal (cyl12).
            cv = np.empty(nl, dtype=np.int32)
            me.loops.foreach_get("vertex_index", cv)
            r.pnormal = np.zeros((npoly, 3))
            for p in range(npoly):
                pts = r.co[cv[r.loop_start[p]:r.loop_start[p] + r.loop_total[p]]]
                nrm = np.cross(pts, np.roll(pts, -1, axis=0)).sum(axis=0)
                r.pnormal[p] = nrm / np.linalg.norm(nrm)
            r.parea = np.empty(npoly, dtype=np.float32)
            me.polygons.foreach_get("area", r.parea)
        return r
    finally:
        ob_eval.to_mesh_clear()


# --------------------------------------------------------------------------
# Mesh builders
# --------------------------------------------------------------------------
def build_cube(half=1.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0 * half)
    return bm


def build_cylinder(n, radius=1.0, height=2.0):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=n,
                          radius1=radius, radius2=radius, depth=height)
    return bm


def build_quad_sphere(cuts, radius=1.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=cuts,
                              use_grid_fill=True)
    for v in bm.verts:
        v.co = v.co.normalized() * radius
    return bm


def build_prop():
    """Deterministic prop: cube, top face inset+extruded twice, +X face inset+extruded."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)

    def face_by_normal(vec):
        bm.faces.ensure_lookup_table()
        return max(bm.faces, key=lambda f: f.normal.dot(Vector(vec)))

    def inset_extrude(vec, thickness, dist):
        f = face_by_normal(vec)
        r = bmesh.ops.inset_individual(bm, faces=[f], thickness=thickness, depth=0.0)
        f = r["faces"][0] if r.get("faces") else f
        ext = bmesh.ops.extrude_face_region(bm, geom=[f])
        verts = [g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, vec=Vector(vec) * dist, verts=verts)
        bm.normal_update()

    inset_extrude((0, 0, 1), 0.25, 0.6)
    inset_extrude((0, 0, 1), 0.2, 0.4)
    inset_extrude((1, 0, 0), 0.3, 0.5)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    return bm


# --------------------------------------------------------------------------
# L1: GPU vertex count
# --------------------------------------------------------------------------
def gpu_counts(ob):
    me = ob.data
    nl = len(me.loops)
    vi = np.empty(nl, dtype=np.int64)
    me.loops.foreach_get("vertex_index", vi)
    cn = np.empty(nl * 3, dtype=np.float32)
    me.corner_normals.foreach_get("vector", cn)
    cols = [vi[:, None], np.round(cn.reshape(nl, 3).astype(np.float64) / 1e-4).astype(np.int64)]
    uv_layer = me.uv_layers.active
    if uv_layer is not None:
        uv = np.empty(nl * 2, dtype=np.float32)
        uv_layer.uv.foreach_get("vector", uv)
        cols.append(np.round(uv.reshape(nl, 2).astype(np.float64) / 1e-5).astype(np.int64))
    key = np.concatenate(cols, axis=1)
    gpu = len(np.unique(key, axis=0))
    return len(me.vertices), len(me.loop_triangles), gpu


def experiment_L1():
    meshes = [("cube", build_cube),
              ("cyl8", lambda: build_cylinder(8)),
              ("cyl16", lambda: build_cylinder(16)),
              ("cyl32", lambda: build_cylinder(32)),
              ("quad_sphere_3cuts", lambda: build_quad_sphere(3)),
              ("prop", build_prop)]
    configs = ["a_smooth", "b_flat", "c_smooth_by_angle30", "d_c_plus_smartuv",
               "e_c_plus_seams_on_sharp"]
    rows = []
    for name, builder in meshes:
        for cfg in configs:
            row = {"mesh": name, "config": cfg}
            try:
                bm = builder()
                ob = make_object(bm, name, smooth=(cfg != "b_flat"))
                bm.free()
                if cfg in ("c_smooth_by_angle30", "d_c_plus_smartuv",
                           "e_c_plus_seams_on_sharp"):
                    smooth_by_angle(ob, 30.0)
                if cfg == "d_c_plus_smartuv":
                    ensure_uv(ob)
                    edit_op(ob, lambda: bpy.ops.uv.smart_project(
                        angle_limit=math.radians(66.0), island_margin=0.02))
                if cfg == "e_c_plus_seams_on_sharp":
                    ensure_uv(ob)
                    mark_seams(ob, lambda e: not e.smooth)
                    edit_op(ob, lambda: bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.02))
                nv, nt, ng = gpu_counts(ob)
                row.update({"blender_verts": nv, "tris": nt, "gpu_verts": ng,
                            "gpu_over_verts": ng / nv, "gpu_over_tris": ng / nt,
                            "has_uv": ob.data.uv_layers.active is not None})
            except Exception:
                row["error"] = traceback.format_exc()
            rows.append(row)
    return {
        "description": "GPU vertex count = unique (vertex_index, corner normal rounded 1e-4, uv rounded 1e-5 or None) over all loops. Configs: a all smooth/no UV; b all flat/no UV; c smooth + Smooth by Angle 30 deg/no UV; d = c + Smart UV Project (66 deg, margin 0.02); e = c + seams exactly on sharp edges + ANGLE_BASED unwrap. Ratios: gpu/blender verts and gpu/tris.",
        "units": "counts; ratios dimensionless",
        "rows": rows,
    }


# --------------------------------------------------------------------------
# L2: decimation methods vs geometric error
# --------------------------------------------------------------------------
N_SAMPLES = 5000
RASTER_N = 256


def mesh_arrays(me):
    nv = len(me.vertices)
    co = np.empty(nv * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    nt = len(me.loop_triangles)
    tr = np.empty(nt * 3, dtype=np.int32)
    me.loop_triangles.foreach_get("vertices", tr)
    return co.reshape(nv, 3).astype(np.float64), tr.reshape(nt, 3).astype(np.int64)


def evaluated_mesh_copy(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    return bpy.data.meshes.new_from_object(ob.evaluated_get(dg))


def build_source(name):
    """Return a Mesh datablock for the named source."""
    cleanup()
    bm = bmesh.new()
    if name == "uv_sphere_64x32":
        bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=1.0)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
    elif name == "suzanne_ss2":
        bmesh.ops.create_monkey(bm)
        ob = new_object(bm, name)
        m = ob.modifiers.new("ss", "SUBSURF")
        m.levels = 2
        m.render_levels = 2
        me = evaluated_mesh_copy(ob)
    elif name == "rock":
        bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)
        offs = Vector((12.3, 4.5, 7.8))
        for v in bm.verts:
            p = v.co.copy()
            d = noise.fractal(p * 1.6 + offs, 1.0, 2.0, 4)
            v.co = p * (1.0 + 0.35 * d)
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
    else:
        raise ValueError(name)
    bm.free()
    return me


def sample_surface(co, tris, n, rng):
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    idx = rng.choice(len(tris), size=n, p=area / area.sum())
    r1 = np.sqrt(rng.random(n))
    r2 = rng.random(n)
    return ((1 - r1)[:, None] * a[idx] + (r1 * (1 - r2))[:, None] * b[idx]
            + (r1 * r2)[:, None] * c[idx])


def nearest_dists(pts, tree):
    return np.array([tree.find_nearest(Vector(p))[3] for p in pts])


def build_tree(co, tris):
    return BVHTree.FromPolygons(co.tolist(), tris.tolist(), all_triangles=True)


def raster(xy, n=RASTER_N):
    """Boolean n x n mask of projected triangles xy (T,3,2) in pixel units
    (pixel i has centre i+0.5). Edge-function test at pixel centres."""
    grid = np.zeros((n, n), dtype=bool)
    mn = np.ceil(xy.min(axis=1) - 0.5).astype(int)
    mx = np.floor(xy.max(axis=1) - 0.5).astype(int)
    for t in range(len(xy)):
        x0, y0 = max(mn[t, 0], 0), max(mn[t, 1], 0)
        x1, y1 = min(mx[t, 0], n - 1), min(mx[t, 1], n - 1)
        if x1 < x0 or y1 < y0:
            continue
        (ax, ay), (bx, by), (cx, cy) = xy[t]
        px, py = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        w0 = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
        w1 = (cx - bx) * (py - by) - (cy - by) * (px - bx)
        w2 = (ax - cx) * (py - cy) - (ay - cy) * (px - cx)
        eps = 1e-12
        inside = ((w0 >= -eps) & (w1 >= -eps) & (w2 >= -eps)) | \
                 ((w0 <= eps) & (w1 <= eps) & (w2 <= eps))
        grid[y0:y1 + 1, x0:x1 + 1] |= inside
    return grid


VIEWS = {"x": (1, 2), "y": (0, 2), "z": (0, 1)}  # (horizontal axis, vertical axis)


def view_transform(co):
    """Per-view (axes, scale, centre) fixed from the source bbox."""
    mn, mx = co.min(axis=0), co.max(axis=0)
    tf = {}
    for k, (u, v) in VIEWS.items():
        ext = max(mx[u] - mn[u], mx[v] - mn[v])
        tf[k] = ((u, v), 0.96 * RASTER_N / ext,
                 np.array([(mn[u] + mx[u]) / 2, (mn[v] + mx[v]) / 2]))
    return tf


def view_masks(co, tris, tf):
    out = {}
    for k, ((u, v), s, c) in tf.items():
        p = (co[:, [u, v]] - c) * s + RASTER_N / 2.0
        out[k] = raster(p[tris])
    return out


def iou(a, b):
    union = (a | b).sum()
    return float((a & b).sum() / union) if union else 1.0


def decimate_copy(src_me, kind, param):
    ob = bpy.data.objects.new("dec_copy", src_me.copy())
    bpy.context.collection.objects.link(ob)
    m = ob.modifiers.new("dec", "DECIMATE")
    m.decimate_type = kind
    if kind == "COLLAPSE":
        m.ratio = param
        m.use_collapse_triangulate = False
    elif kind == "UNSUBDIV":
        m.iterations = int(param)
    else:
        m.angle_limit = math.radians(param)
    res = evaluated_mesh_copy(ob)
    bpy.data.objects.remove(ob, do_unlink=True)
    return res


def experiment_L2():
    sources = ["uv_sphere_64x32", "suzanne_ss2", "rock"]
    cases = [("COLLAPSE", r) for r in (0.5, 0.25, 0.1, 0.05)] + \
            [("UNSUBDIV", i) for i in (1, 2, 3)] + \
            [("DISSOLVE", a) for a in (1.0, 5.0, 15.0)]
    rows, src_info = [], {}
    for si, sname in enumerate(sources):
        src_me = build_source(sname)
        sco, stri = mesh_arrays(src_me)
        diag = float(np.linalg.norm(sco.max(axis=0) - sco.min(axis=0)))
        src_info[sname] = {"tris": int(len(stri)), "verts": int(len(sco)), "bbox_diag_m": diag}
        stree = build_tree(sco, stri)
        spts = sample_surface(sco, stri, N_SAMPLES, np.random.default_rng(1000 + si))
        tf = view_transform(sco)
        smask = view_masks(sco, stri, tf)
        for ci, (kind, param) in enumerate(cases):
            row = {"source": sname, "method": kind, "param": param}
            try:
                res_me = decimate_copy(src_me, kind, param)
                dco, dtri = mesh_arrays(res_me)
                bpy.data.meshes.remove(res_me)
                row["tris"] = int(len(dtri))
                row["tri_ratio"] = len(dtri) / len(stri)
                if len(dtri) == 0:
                    raise RuntimeError("empty result")
                dtree = build_tree(dco, dtri)
                fwd = nearest_dists(spts, dtree)
                dpts = sample_surface(dco, dtri, N_SAMPLES,
                                      np.random.default_rng(2000 + 100 * si + ci))
                rev = nearest_dists(dpts, stree)
                for tag, d in (("", fwd), ("rev_", rev)):
                    row[tag + "err_mean_pct"] = 100 * d.mean() / diag
                    row[tag + "err_p95_pct"] = 100 * np.percentile(d, 95) / diag
                    row[tag + "err_max_pct"] = 100 * d.max() / diag
                row["hausdorff_pct"] = 100 * max(fwd.max(), rev.max()) / diag
                row["err_max_m"] = fwd.max()
                dmask = view_masks(dco, dtri, tf)
                ious = {k: iou(smask[k], dmask[k]) for k in VIEWS}
                for k in VIEWS:
                    row["iou_" + k] = ious[k]
                row["iou_min"] = min(ious.values())
            except Exception:
                row["error"] = traceback.format_exc()
            rows.append(row)
            print("  L2 %s %s %s tris=%s" % (sname, kind, param, row.get("tris")), flush=True)
    return {
        "description": "Decimate modifier (applied on a copy) vs source. Error = distance from %d area-weighted uniform surface samples (fixed RNG seeds) on the source to the decimated surface via BVHTree.find_nearest (err_*), and the reverse direction (rev_err_*); hausdorff = max of both maxima. All errors in percent of the SOURCE bbox diagonal. iou_* = silhouette IoU from orthographic +X/+Y/+Z views rasterised to %dx%d boolean grids (same view transform for both meshes, pixel-centre edge-function test). COLLAPSE use_collapse_triangulate=False; DISSOLVE = planar angle_limit in degrees; UNSUBDIV param = iterations. Rock = ico sphere (subdiv 4) displaced by mathutils.noise.fractal (offset (12.3,4.5,7.8), amplitude 0.35) applied directly in bmesh (equivalent to a displace modifier, deterministic)." % (N_SAMPLES, RASTER_N, RASTER_N),
        "units": "errors in % of bbox diagonal (err_max_m in meters); IoU 0..1; tri counts via loop_triangles",
        "rows": rows,
        "sources": src_info,
    }


# --------------------------------------------------------------------------
# L3: LOD switch from pixel error (derived from L2)
# --------------------------------------------------------------------------
def experiment_L3(l2=None):
    if l2 is None:
        with open(os.path.join(OUT_DIR, "L2.json")) as f:
            l2 = json.load(f)

    def h(pct, px):
        return float("inf") if not pct else px * 100.0 / pct

    rows = []
    for r in l2["rows"]:
        if "err_max_pct" not in r:
            continue
        rows.append({
            "source": r["source"], "method": r["method"], "param": r["param"],
            "tri_ratio": r["tri_ratio"],
            "err_max_pct": r["err_max_pct"], "err_p95_pct": r["err_p95_pct"],
            "H_1px_max": h(r["err_max_pct"], 1), "H_2px_max": h(r["err_max_pct"], 2),
            "H_1px_p95": h(r["err_p95_pct"], 1), "H_2px_p95": h(r["err_p95_pct"], 2),
            "H_1px_hausdorff": h(r["hausdorff_pct"], 1),
        })
    return {
        "description": "From L2: bbox diagonal spanning H screen pixels gives an error of err_pct/100*H px. H_Npx = N*100/err_pct = screen size (px of the full bbox diagonal) above which the error exceeds N px; below it the LOD is indistinguishable at N px. _max uses the forward max error, _p95 the 95th percentile, _hausdorff the symmetric max. Empty cell (null) = zero measured error (lossless at any size).",
        "units": "H in pixels of the full bbox diagonal",
        "rows": rows,
    }


# --------------------------------------------------------------------------
# L4: low-poly smooth vs hard shading error on lit faces
# --------------------------------------------------------------------------
def face_dev_stats(ev, polys):
    devs = []
    for p in polys:
        s, t = ev.loop_start[p], ev.loop_total[p]
        cn = ev.cnormal[s:s + t]
        cn = cn / np.linalg.norm(cn, axis=1)[:, None]
        dots = np.clip(cn @ ev.pnormal[p], -1.0, 1.0)
        devs.append(np.degrees(np.arccos(dots)))
    if not devs:
        return None, None
    d = np.concatenate(devs)
    return float(d.max()), float(d.mean())


def experiment_L4():
    shapes = [("cube", None)] + [("cyl%d" % n, n) for n in (6, 8, 12, 16)]
    configs = ["a_smooth", "b_smooth_by_angle30", "c_sba30_plus_weighted_normal", "d_flat"]
    rows = []
    for name, n in shapes:
        for cfg in configs:
            row = {"shape": name, "config": cfg}
            try:
                bm = build_cube(1.0) if n is None else build_cylinder(n)
                ob = make_object(bm, name, smooth=(cfg != "d_flat"))
                bm.free()
                if cfg in ("b_smooth_by_angle30", "c_sba30_plus_weighted_normal"):
                    smooth_by_angle(ob, 30.0)
                if cfg == "c_sba30_plus_weighted_normal":
                    wn = ob.modifiers.new("wn", "WEIGHTED_NORMAL")
                    wn.mode = "FACE_AREA"
                    wn.keep_sharp = True
                ev = evaluate(ob, corner_normals=True)
                allp = np.arange(ev.n_polys)
                if n is None:
                    row["flat_max_dev_deg"], row["flat_mean_dev_deg"] = face_dev_stats(ev, allp)
                else:
                    cap = allp[np.abs(ev.pnormal[:, 2]) > 0.99]
                    side = allp[np.abs(ev.pnormal[:, 2]) < 0.01]
                    row["cap_max_dev_deg"], row["cap_mean_dev_deg"] = face_dev_stats(ev, cap)
                    row["side_max_dev_deg"], row["side_mean_dev_deg"] = face_dev_stats(ev, side)
                    row["expected_half_angle_deg"] = 180.0 / n
                    sn = ev.pnormal[side]
                    dots = np.clip(sn @ sn.T, -1.0, 1.0)
                    np.fill_diagonal(dots, -1.0)
                    row["neighbor_side_angle_deg"] = float(
                        np.degrees(np.arccos(dots.max(axis=1))).mean())
                    row["flat_step_deg"] = 360.0 / n
                    row["flat_lambert_step_max"] = 2.0 * math.sin(math.pi / n)
            except Exception:
                row["error"] = traceback.format_exc()
            rows.append(row)
    return {
        "description": "Max/mean angle between evaluated corner normals and the true polygon normal. Cube: all faces (flat_*). Cylinders: caps (|nz|>0.99) and sides (|nz|<0.01). Configs: a all smooth; b Smooth by Angle 30 deg; c = b + WeightedNormal (FACE_AREA, keep_sharp) evaluated; d flat. For sides: expected_half_angle_deg = 180/N (max deviation of a purely side-smoothed face), neighbor_side_angle_deg measured between adjacent side polygon normals (= 360/N), flat_step_deg = shading step between adjacent faces when flat, flat_lambert_step_max = worst-case Lambert intensity jump 2*sin(pi/N).",
        "units": "degrees; flat_lambert_step_max dimensionless (0..1 intensity)",
        "rows": rows,
    }


# --------------------------------------------------------------------------
# L5: normal-map bake gradients (Cycles, CPU)
# --------------------------------------------------------------------------
TEX = 256


def cross_tree_edges(ob):
    """Edge indices of a BFS spanning tree of the face-dual graph from face 0
    (uncut edges). Cutting every other edge yields a cross-shaped net."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    seen, tree, queue = {0}, set(), [0]
    while queue:
        f = bm.faces[queue.pop(0)]
        for e in f.edges:
            for g in e.link_faces:
                if g.index not in seen:
                    seen.add(g.index)
                    tree.add(e.index)
                    queue.append(g.index)
    bm.free()
    return tree


def build_l5_high():
    bm = build_cube(1.0)
    ob = new_object(bm, "high")
    bm.free()
    m = ob.modifiers.new("bevel", "BEVEL")
    m.width = 0.05
    m.segments = 4
    m.limit_method = "ANGLE"
    me = evaluated_mesh_copy(ob)
    bpy.data.objects.remove(ob, do_unlink=True)
    bm = bmesh.new()
    bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    high = new_object(bm, "high_applied", smooth=True)
    bm.free()
    return high


def build_l5_low(variant):
    bm = build_cube(1.0)
    ob = new_object(bm, "low", smooth=True)
    bm.free()
    ensure_uv(ob)
    if variant in ("b_sharp_seams_6islands", "c_sharp_no_seams_cross"):
        smooth_by_angle(ob, 30.0)
    if variant == "b_sharp_seams_6islands":
        mark_seams(ob, lambda e: not e.smooth)
    else:
        tree = cross_tree_edges(ob)
        mark_seams(ob, lambda e: e.index not in tree)
    edit_op(ob, lambda: bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.03))
    return ob


def setup_bake(low):
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"
    scn.cycles.device = "CPU"
    scn.cycles.samples = 1
    scn.cycles.use_adaptive_sampling = False
    scn.cycles.use_denoising = False
    b = scn.render.bake
    b.use_selected_to_active = True
    b.cage_extrusion = 0.06
    b.max_ray_distance = 0.0
    b.margin = 4
    b.margin_type = "EXTEND"
    b.normal_space = "TANGENT"
    b.use_clear = True
    img = bpy.data.images.new("bake", TEX, TEX, alpha=False, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    mat = bpy.data.materials.new("bakemat")
    mat.use_nodes = True
    node = mat.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = img
    mat.node_tree.nodes.active = node
    low.data.materials.append(mat)
    return img


def decode(px, x, y):
    """Decoded unit normals at float UV coords arrays x,y (texel nearest)."""
    i = np.clip(np.floor(x * TEX).astype(int), 0, TEX - 1)
    j = np.clip(np.floor(y * TEX).astype(int), 0, TEX - 1)
    n = px[j, i, :3] * 2.0 - 1.0
    return n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)


def analyze_bake(low, px):
    bm = bmesh.new()
    bm.from_mesh(low.data)
    bm.edges.ensure_lookup_table()
    uvl = bm.loops.layers.uv.active
    # texel centres
    g = (np.arange(TEX) + 0.5) / TEX
    gx, gy = np.meshgrid(g, g)
    faces, all_dev = [], []
    for f in bm.faces:
        p = np.array([l[uvl].uv[:] for l in f.loops], dtype=np.float64)
        M = np.column_stack([p[1] - p[0], p[3] - p[0]])
        if abs(np.linalg.det(M)) < 1e-9:
            continue
        inv = np.linalg.inv(M)
        d = np.stack([gx - p[0, 0], gy - p[0, 1]], axis=-1) @ inv.T
        s, t = d[..., 0], d[..., 1]
        mask = (s >= 0.2) & (s <= 0.8) & (t >= 0.2) & (t <= 0.8)
        n = px[..., :3][mask] * 2.0 - 1.0
        n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        dev = np.degrees(np.arccos(np.clip(n[:, 2], -1, 1)))
        all_dev.append(dev)
        faces.append({"face": f.index, "texels": int(mask.sum()),
                      "mean_dev_deg": float(dev.mean()), "max_dev_deg": float(dev.max())})
    dev = np.concatenate(all_dev)
    # edge pair differences (2 texels inside each side)
    cls = {"seam": [], "fold": []}
    ts = np.linspace(0.15, 0.85, 8)
    off = 2.0 / TEX
    for e in bm.edges:
        if len(e.link_faces) != 2:
            continue
        side_n, side_uv = [], []
        for f in e.link_faces:
            uv = {l.vert.index: np.array(l[uvl].uv[:]) for l in f.loops}
            a, b = uv[e.verts[0].index], uv[e.verts[1].index]
            cen = np.mean([l[uvl].uv[:] for l in f.loops], axis=0)
            dvec = b - a
            nrm = np.array([-dvec[1], dvec[0]])
            nrm /= max(np.linalg.norm(nrm), 1e-12)
            if nrm @ (cen - a) < 0:
                nrm = -nrm
            pts = a[None, :] + ts[:, None] * dvec[None, :] + off * nrm[None, :]
            side_n.append(decode(px, pts[:, 0], pts[:, 1]))
            side_uv.append((a, b))
        same = (np.allclose(side_uv[0][0], side_uv[1][0], atol=1e-6) and
                np.allclose(side_uv[0][1], side_uv[1][1], atol=1e-6)) or \
               (np.allclose(side_uv[0][0], side_uv[1][1], atol=1e-6) and
                np.allclose(side_uv[0][1], side_uv[1][0], atol=1e-6))
        ang = np.degrees(np.arccos(np.clip((side_n[0] * side_n[1]).sum(axis=1), -1, 1)))
        cls["fold" if same else "seam"].append(ang)
    bm.free()
    out = {"face_centre_mean_dev_deg": float(dev.mean()),
           "face_centre_max_dev_deg": float(dev.max()),
           "per_face": faces}
    for k, v in cls.items():
        out["edges_" + k] = len(v)
        out[k + "_max_angle_deg"] = float(np.max(v)) if v else None
        out[k + "_mean_angle_deg"] = float(np.mean(v)) if v else None
    return out


def experiment_L5():
    variants = ["a_smooth_single_island", "b_sharp_seams_6islands", "c_sharp_no_seams_cross"]
    rows = []
    for var in variants:
        row = {"variant": var}
        try:
            cleanup()
            high = build_l5_high()
            low = build_l5_low(var)
            img = setup_bake(low)
            select_only(high)
            low.select_set(True)
            bpy.context.view_layer.objects.active = low
            bpy.ops.object.bake(type="NORMAL")
            px = np.empty(TEX * TEX * 4, dtype=np.float32)
            img.pixels.foreach_get(px)
            px = px.reshape(TEX, TEX, 4)
            try:
                img.filepath_raw = os.path.join(OUT_DIR, "L5_%s.png" % var)
                img.file_format = "PNG"
                img.save()
            except Exception as exc:
                row["png_save_error"] = str(exc)
            row["islands_note"] = {"a": "cross net (1 island)", "b": "6 islands",
                                   "c": "cross net (1 island)"}[var[0]]
            row.update(analyze_bake(low, px))
        except Exception:
            row["error"] = traceback.format_exc()
        rows.append(row)
        print("  L5 %s %s" % (var, "ERROR" if "error" in row else "ok"), flush=True)
    return {
        "description": "Normal bake (Cycles CPU, samples 1, selected-to-active, cage_extrusion 0.06, margin 4 px, 256 px, tangent space). High = 2 m cube, Bevel width 0.05 segments 4 applied, smooth. Low = 2 m cube: a all smooth + cross-net single island; b Smooth by Angle 30 (all 12 edges sharp) + seams on all of them (6 islands); c sharp edges but only the 7 cross-net cuts are seams (5 sharp edges inside the island). face_centre_*_dev_deg = deviation of baked normal from (0,0,1) over texels in the central 60%% of each face (s,t in [0.2,0.8] of the face UV parallelogram). seam_/fold_*_angle_deg = angle between baked normals sampled 2 texels inside each side of an edge (8 points along 15-85%% of the edge), grouped into UV-island borders (seam) and edges interior to an island (fold).",
        "units": "degrees",
        "rows": rows,
    }


EXPERIMENTS = [("L1", experiment_L1), ("L2", experiment_L2), ("L3", experiment_L3),
               ("L4", experiment_L4), ("L5", experiment_L5)]


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------
def clean(o):
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if (math.isnan(f) or math.isinf(f)) else round(f, 5)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def fmt_cell(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return ("%.5f" % v).rstrip("0").rstrip(".") if v != int(v) else str(int(v))
    if isinstance(v, (dict, list)):
        return json.dumps(v)
    return str(v).replace("\n", " ")[:300]


def table_md(rows):
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    if not cols:
        return "(no rows)"
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for r in rows:
        lines.append("| " + " | ".join(fmt_cell(r.get(c)) for c in cols) + " |")
    return "\n".join(lines)


def experiment_md(name, res):
    out = ["## %s" % name, "", res.get("description", ""), "",
           "Units: %s" % res.get("units", ""), "", table_md(res.get("rows", [])), ""]
    for k, v in res.items():
        if k in ("description", "units", "rows"):
            continue
        out.append("- **%s**: `%s`" % (k, json.dumps(v)))
    out.append("")
    return "\n".join(out)


def write_md(out_dir):
    md = ["# Low-poly lab results", "",
          "Auto-generated by lab/lowpoly_lab.py (Blender %s). Meters unless stated." % bpy.app.version_string, ""]
    for name, _ in EXPERIMENTS:
        p = os.path.join(out_dir, name + ".json")
        if os.path.exists(p):
            with open(p) as f:
                md.append(experiment_md(name, json.load(f)))
    path = os.path.join(out_dir, "RESULTS_lowpoly.md")
    with open(path, "w") as f:
        f.write("\n".join(md))
    return path


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out, only = "lab/results", None
    i = 0
    while i < len(argv):
        if argv[i] == "--out":
            out = argv[i + 1]
            i += 2
        elif argv[i] == "--only":
            only = argv[i + 1]
            i += 2
        else:
            i += 1
    return os.path.abspath(out), only


def main():
    global OUT_DIR
    OUT_DIR, only = parse_args()
    os.makedirs(OUT_DIR, exist_ok=True)
    files, raw = [], {}
    for name, fn in EXPERIMENTS:
        if only and name != only:
            continue
        t0 = time.time()
        print("%s start" % name, flush=True)
        try:
            r = fn(raw["L2"]) if name == "L3" and "L2" in raw else fn()
            raw[name] = r
            res = clean(r)
        except Exception:
            res = {"description": "FAILED", "units": "", "rows": [],
                   "error": traceback.format_exc()}
            print(res["error"], flush=True)
        cleanup()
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
