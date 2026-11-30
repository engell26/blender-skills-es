"""Build a LOD chain with Decimate and MEASURE each level (error in px, silhouette IoU, seam drift).

Usage:
  blender -b f.blend -P make_lods.py -- --obj Rock [--ratios 0.5 0.25 0.125] [--method collapse|planar|auto]
        [--engine unity|unreal|godot] [--apply] [--max-px 1000] [--tol-px 1] [--screen-h 1080] [--symmetry X]
  blender -b --factory-startup -P make_lods.py -- --demo
Creates X_LOD1..n next to the source (same transform; the source's modifiers are baked into each copy first).
Without --apply each LOD keeps its Decimate modifier; with --apply the result is baked. Per LOD (rule 1, 3):
- tris and ratio (evaluated loop_triangles);
- error mean / p95 / max as % of the bbox diagonal: 5000 area-weighted samples (fixed seed) on the source to the
  LOD through BVHTree.find_nearest (lab L2), plus the reverse direction; hausdorff = max of both maxima;
- silhouette IoU from orthographic +X/+Y/+Z rasters at 256x256 (lab L2); iou_min;
- seam drift (lab M1): border edges = mesh boundary OR seam flag OR UV discontinuity; max distance of the LOD's
  border-edge midpoints to the SOURCE border segments, in % of the diagonal (warn > 1 %); uv_islands before/after;
- H_1px = tol * 100 / err_max_pct = bbox-diagonal size in px ABOVE which the error exceeds tol px (lab L3), also
  H_2px, H_1px_hausdorff. null = lossless.
Switch schedule: the 50 % / 2x-distance default puts LOD k at diag_px = max_px / 2^k (max_px = on-screen bbox diagonal
at the closest gameplay distance). suggested_switch_px = min(schedule, H_tol), kept non-increasing; a warning says
when the default schedule would exceed tol px. screen_fraction = suggested px / screen_h (bbox diagonal / screen
height: an approximation, not the exact Unity height or Unreal bounding-sphere definition).
Methods: collapse (organic; no seam delimit in the API), planar = Decimate DISSOLVE with delimit SEAM, SHARP, UV,
MATERIAL (hard surface; the angle is searched 5..90 deg until the ratio is reached), auto = planar when >= 50 % of
the interior edges have dihedral < 5 deg, else collapse. use_collapse_triangulate is on (game meshes are triangles).
Python: import make_lods; make_lods.run(obj="Rock", ratios=[0.5, 0.25])
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from bpy_extras import object_utils  # noqa: F401  (keeps the import check honest on 5.3)
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

N_SAMPLES = 5000
RASTER_N = 256
SEAM_DRIFT_WARN_PCT = 1.0
PLANAR_ANGLES = [5, 10, 15, 20, 30, 45, 60, 90]
MIN_LOD_TRIS = 64      # [fuente: Unity Mesh LOD] generator stops near 64 tris
SKIP_LOD_TRIS = 256    # [fuente: Unity Mesh LOD] no LODs generated below 256 tris
CHAIN_STOP_TRIS = 1000  # [fuente: Simplygon] below ~1k tris another LOD adds little
VIEWS = {"x": (1, 2), "y": (0, 2), "z": (0, 1)}


# --- geometry helpers (lab L2 / M1) -------------------------------------------------------------------
def eval_copy(ob):
    return bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))


def mesh_arrays(me):
    me.calc_loop_triangles()
    nv = len(me.vertices)
    co = np.empty(nv * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    tr = np.empty(len(me.loop_triangles) * 3, dtype=np.int32)
    me.loop_triangles.foreach_get("vertices", tr)
    return co.reshape(nv, 3).astype(np.float64), tr.reshape(-1, 3).astype(np.int64)


def sample_surface(co, tris, n, rng):
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    idx = rng.choice(len(tris), size=n, p=area / area.sum())
    r1, r2 = np.sqrt(rng.random(n)), rng.random(n)
    return (1 - r1)[:, None] * a[idx] + (r1 * (1 - r2))[:, None] * b[idx] + (r1 * r2)[:, None] * c[idx]


def build_tree(co, tris):
    return BVHTree.FromPolygons(co.tolist(), tris.tolist(), all_triangles=True)


def nearest_dists(pts, tree):
    return np.array([tree.find_nearest(Vector(p))[3] for p in pts])


def raster(xy, n=RASTER_N):
    grid = np.zeros((n, n), dtype=bool)
    mn = np.ceil(xy.min(axis=1) - 0.5).astype(int)
    mx = np.floor(xy.max(axis=1) - 0.5).astype(int)
    for t in range(len(xy)):
        x0, y0 = max(mn[t, 0], 0), max(mn[t, 1], 0)
        x1, y1 = min(mx[t, 0], n - 1), min(mx[t, 1], n - 1)
        if x1 < x0 or y1 < y0:
            continue
        (ax, ay), (bx_, by), (cx, cy) = xy[t]
        px, py = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        w0 = (bx_ - ax) * (py - ay) - (by - ay) * (px - ax)
        w1 = (cx - bx_) * (py - by) - (cy - by) * (px - bx_)
        w2 = (ax - cx) * (py - cy) - (ay - cy) * (px - cx)
        e = 1e-12
        grid[y0:y1 + 1, x0:x1 + 1] |= ((w0 >= -e) & (w1 >= -e) & (w2 >= -e)) | ((w0 <= e) & (w1 <= e) & (w2 <= e))
    return grid


def view_transform(co):
    mn, mx = co.min(axis=0), co.max(axis=0)
    tf = {}
    for k, (u, v) in VIEWS.items():
        ext = max(mx[u] - mn[u], mx[v] - mn[v]) or 1.0
        tf[k] = ((u, v), 0.96 * RASTER_N / ext, np.array([(mn[u] + mx[u]) / 2, (mn[v] + mx[v]) / 2]))
    return tf


def view_masks(co, tris, tf):
    out = {}
    for k, ((u, v), s, c) in tf.items():
        out[k] = raster(((co[:, [u, v]] - c) * s + RASTER_N / 2.0)[tris])
    return out


def iou(a, b):
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else 1.0


def _uv_at(loop, v, uvl):
    return loop[uvl].uv if loop.vert == v else loop.link_loop_next[uvl].uv


def border_segments(me):
    """(segments (M,6), uv_islands) with border = boundary OR seam OR UV discontinuity (lab M1)."""
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    uvl = bm.loops.layers.uv.active
    parent = list(range(len(bm.faces)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    segs = []
    for e in bm.edges:
        lf = list(e.link_loops)
        border = e.seam or len(lf) != 2
        if len(lf) == 2:
            same = True
            if uvl is not None:
                v0, v1 = e.verts
                la, lb = lf
                same = (np.allclose(_uv_at(la, v0, uvl), _uv_at(lb, v0, uvl), atol=1e-6) and
                        np.allclose(_uv_at(la, v1, uvl), _uv_at(lb, v1, uvl), atol=1e-6))
                border = border or not same
            if same:
                parent[find(lf[0].face.index)] = find(lf[1].face.index)
        if border:
            segs.append(np.concatenate([np.array(e.verts[0].co), np.array(e.verts[1].co)]))
    islands = len({find(i) for i in range(len(bm.faces))})
    bm.free()
    return np.array(segs).reshape(-1, 6), islands


def midpoints(segs):
    return (segs[:, :3] + segs[:, 3:]) / 2.0


def point_seg_dist(pts, segs):
    a, b = segs[:, :3], segs[:, 3:]
    ab = b - a
    ab2 = np.maximum((ab * ab).sum(1), 1e-18)
    out = np.empty(len(pts))
    for i, p in enumerate(pts):
        t = np.clip(((p - a) * ab).sum(1) / ab2, 0, 1)
        out[i] = np.linalg.norm(a + t[:, None] * ab - p, axis=1).min()
    return out


def flat_edge_fraction(me, deg=5.0):
    bm = bmesh.new()
    bm.from_mesh(me)
    ang = [e.calc_face_angle(None) for e in bm.edges if len(e.link_faces) == 2]
    bm.free()
    ang = [a for a in ang if a is not None]
    return float(np.mean([math.degrees(a) < deg for a in ang])) if ang else 0.0


# --- decimation -----------------------------------------------------------------------------------------
def set_decimate(mod, method, param, symmetry):
    mod.decimate_type = "COLLAPSE" if method == "collapse" else "DISSOLVE"
    if method == "collapse":
        mod.ratio = param
        mod.use_collapse_triangulate = True
    else:
        mod.angle_limit = math.radians(param)
        mod.delimit = {"SEAM", "SHARP", "UV", "MATERIAL"}
    if symmetry:
        mod.use_symmetry = True
        mod.symmetry_axis = symmetry


def decimate_mesh(base_me, method, param, symmetry=None):
    ob = bpy.data.objects.new("_dec_tmp", base_me.copy())
    bpy.context.collection.objects.link(ob)
    set_decimate(ob.modifiers.new("dec", "DECIMATE"), method, param, symmetry)
    res = eval_copy(ob)
    bpy.data.objects.remove(ob, do_unlink=True)
    return res


def pick_param(base_me, method, ratio, symmetry):
    """collapse: the ratio. planar: first angle in PLANAR_ANGLES that reaches the tri ratio (else the last)."""
    if method == "collapse":
        return ratio
    base_tris = len(mesh_arrays(base_me)[1])
    last = PLANAR_ANGLES[-1]
    for a in PLANAR_ANGLES:
        m = decimate_mesh(base_me, "planar", a, symmetry)
        t = len(mesh_arrays(m)[1])
        bpy.data.meshes.remove(m)
        if t <= ratio * base_tris:
            return a
    return last


def h_px(err_pct, tol):
    return None if err_pct <= 1e-9 else round(tol * 100.0 / err_pct, 1)


def measure(src_co, src_tr, src_tree, src_samples, src_masks, tf, src_segs, src_islands, diag, lod_me, tol):
    co, tr = mesh_arrays(lod_me)
    tree = build_tree(co, tr)
    fwd = nearest_dists(src_samples, tree) / diag * 100.0
    rev = nearest_dists(sample_surface(co, tr, N_SAMPLES, np.random.default_rng(54321)), src_tree) / diag * 100.0
    masks = view_masks(co, tr, tf)
    ious = {k: round(iou(src_masks[k], masks[k]), 5) for k in masks}
    segs, islands = border_segments(lod_me)
    seam = {"uv_islands": islands, "uv_islands_source": src_islands}
    if len(src_segs):
        d = point_seg_dist(midpoints(segs), src_segs) / diag * 100.0 if len(segs) else np.array([0.0])
        seam.update(seam_drift_pct=round(float(d.max()), 4), seam_frac_off=round(float((d > 1e-2).mean()), 4))
    else:
        seam.update(seam_drift_pct=None, seam_frac_off=None)
    emax, hd = float(fwd.max()), float(max(fwd.max(), rev.max()))
    return {"tris": len(tr), "err_mean_pct": round(float(fwd.mean()), 4), "err_p95_pct": round(float(np.percentile(fwd, 95)), 4),
            "err_max_pct": round(emax, 4), "hausdorff_pct": round(hd, 4), "iou": ious, "iou_min": min(ious.values()),
            "H_1px": h_px(emax, 1.0), "H_2px": h_px(emax, 2.0), "H_tol_px": h_px(emax, tol),
            "H_1px_hausdorff": h_px(hd, 1.0), **seam}


def run(obj=None, ratios=None, method="auto", engine="unity", apply=False, max_px=1000.0, tol_px=1.0,
        screen_h=1080.0, symmetry=None, demo=False, **_):
    if demo:
        return _demo()
    ratios = [float(r) for r in (ratios or [0.5, 0.25, 0.125])]
    src = bx.objects([obj] if isinstance(obj, str) else obj)[0]
    base_me = eval_copy(src)  # source with its modifiers baked
    co, tr = mesh_arrays(base_me)
    diag = float(np.linalg.norm(co.max(axis=0) - co.min(axis=0)))
    src_tris = len(tr)
    flat = flat_edge_fraction(base_me)
    used = method if method != "auto" else ("planar" if flat >= 0.5 else "collapse")
    src_tree = build_tree(co, tr)
    samples = sample_surface(co, tr, N_SAMPLES, np.random.default_rng(12345))
    tf = view_transform(co)
    masks = view_masks(co, tr, tf)
    segs, islands = border_segments(base_me)
    out = {"ok": True, "source": src.name, "source_tris": src_tris, "bbox_diag_m": round(diag, 4), "method": used,
           "method_requested": method, "flat_edge_fraction_lt_5deg": round(flat, 3), "engine": engine,
           "max_px": max_px, "tol_px": tol_px, "lods": [], "verdict": []}
    if src_tris < SKIP_LOD_TRIS:
        out["verdict"].append("[regla 2] source has %d tris < %d: skip LODs (Unity generates none below 256)" % (src_tris, SKIP_LOD_TRIS))
    prev_sugg = float(max_px)
    for k, ratio in enumerate(ratios, start=1):
        param = pick_param(base_me, used, ratio, symmetry)
        lme = decimate_mesh(base_me, used, param, symmetry)
        m = measure(co, tr, src_tree, samples, masks, tf, segs, islands, diag, lme, tol_px)
        sched = max_px / (2 ** k)
        htol = m["H_tol_px"]
        sugg = min(sched, htol) if htol else sched
        sugg = min(sugg, prev_sugg)
        prev_sugg = sugg
        err_at_sched = m["err_max_pct"] / 100.0 * sched
        name = "%s_LOD%d" % (src.name, k)
        lod = bpy.data.objects.new(name, base_me.copy())
        for c in src.users_collection:
            c.objects.link(lod)
        lod.matrix_world = src.matrix_world
        if apply:
            lod.data = lme
        else:
            set_decimate(lod.modifiers.new("LOD", "DECIMATE"), used, param, symmetry)
            bpy.data.meshes.remove(lme)
        w = []
        if err_at_sched > tol_px:
            w.append("[regla 1] default 50%%/x2 schedule puts %s at %.0f px where the error is %.2f px > %.1f: switch at <= %.0f px"
                     % (name, sched, err_at_sched, tol_px, sugg))
        if m["seam_drift_pct"] is not None and m["seam_drift_pct"] > SEAM_DRIFT_WARN_PCT:
            w.append("[regla 3] %s seam drift %.2f%% of the diagonal > 1%%: collapse has no seam delimit; use planar or a manual LOD"
                     % (name, m["seam_drift_pct"]))
        if m["tris"] < MIN_LOD_TRIS:
            w.append("[regla 2] %s has %d tris < 64: stop the chain" % (name, m["tris"]))
        elif m["tris"] <= CHAIN_STOP_TRIS:
            w.append("[regla 2] %s is <= ~1k tris: another LOD adds little; consider an impostor or billboard" % name)
        if out["lods"] and m["tris"] == out["lods"][-1]["tris"]:
            w.append("[regla 3] %s has the same tris as the previous LOD (%d): drop it" % (name, m["tris"]))
        if used == "planar" and m["tris"] > ratio * src_tris * 1.05:
            w.append("[regla 3] planar reached only %.0f%% of the source tris (target %.0f%%, angle %s deg): the mesh has few flat edges"
                     % (m["tris"] / src_tris * 100, ratio * 100, param))
        out["lods"].append({"name": name, "ratio_target": ratio, "param": param if used == "planar" else ratio,
                            "tris_ratio": round(m["tris"] / src_tris, 4), "scheduled_switch_px": round(sched, 1),
                            "error_px_at_scheduled": round(err_at_sched, 3), "suggested_switch_px": round(sugg, 1),
                            "screen_fraction": round(sugg / screen_h, 4), "warnings": w, **m})
        out["verdict"] += w
    bpy.data.meshes.remove(base_me)
    out["naming"] = {"unity": "X_LOD0 (rename the source), X_LOD1, ... in one FBX create the LODGroup [fuente: Unity docs]",
                     "unreal": "X_LOD1..n suffix convention [consenso]; Unreal can also auto-generate LODs (LODPercentTriangles=50)",
                     "godot": "Godot generates Mesh LOD at import (meshoptimizer, 1 px threshold); manual LODs go in Visibility Ranges"}[engine]
    out["ok"] = not out["verdict"]
    return out


# --- demo ------------------------------------------------------------------------------------------------
def _select_only(ob):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob


def _edit_op(ob, fn):
    _select_only(ob)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bpy.ops.mesh.select_all(action="SELECT")
        fn()
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")


def _prop_bm():
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)

    def inset_extrude(vec, thickness, dist):
        bm.faces.ensure_lookup_table()
        f = max(bm.faces, key=lambda f: f.normal.dot(Vector(vec)))
        r = bmesh.ops.inset_individual(bm, faces=[f], thickness=thickness, depth=0.0)
        f = r["faces"][0] if r.get("faces") else f
        ext = bmesh.ops.extrude_face_region(bm, geom=[f])
        bmesh.ops.translate(bm, vec=Vector(vec) * dist, verts=[g for g in ext["geom"] if isinstance(g, bmesh.types.BMVert)])
        bm.normal_update()

    inset_extrude((0, 0, 1), 0.25, 0.6)
    inset_extrude((1, 0, 0), 0.3, 0.5)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=3, use_grid_fill=True)  # flat faces get dissolvable edges
    return bm


def _demo():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    res = {"ok": True, "cases": {}}
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
    me = bpy.data.meshes.new("Sphere"); bm.to_mesh(me); bm.free()
    sph = bpy.data.objects.new("Sphere", me); bpy.context.scene.collection.objects.link(sph)
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.uv_layers.new(name="UVMap")
    _edit_op(sph, lambda: bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.02))
    res["cases"]["sphere_32x16_smartuv_collapse"] = _slim(run(obj="Sphere", ratios=[0.5, 0.25, 0.125], method="collapse", engine="unity"))
    bm = _prop_bm()
    me = bpy.data.meshes.new("Prop"); bm.to_mesh(me); bm.free()
    prop = bpy.data.objects.new("Prop", me); bpy.context.scene.collection.objects.link(prop)
    me.uv_layers.new(name="UVMap")
    _edit_op(prop, lambda: bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.02))
    res["cases"]["hard_surface_prop_auto"] = _slim(run(obj="Prop", ratios=[0.5, 0.25], method="auto", engine="unreal", apply=True))
    # adversarial: a 12-tri cube (below the 256 skip limit) with collapse at 0.25 -> tiny LOD, silhouette destroyed
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    me = bpy.data.meshes.new("Crate"); bm.to_mesh(me); bm.free()
    crate = bpy.data.objects.new("Crate", me); bpy.context.scene.collection.objects.link(crate)
    res["cases"]["crate_12tris_adversarial"] = _slim(run(obj="Crate", ratios=[0.25], method="collapse", engine="godot", max_px=1000))
    res["objects_after"] = sorted(o.name for o in bpy.data.objects)
    return res


def _slim(r):
    keep = ("source", "source_tris", "method", "flat_edge_fraction_lt_5deg", "engine", "verdict", "naming")
    out = {k: r[k] for k in keep if k in r}
    out["lods"] = [{k: l[k] for k in ("name", "tris", "tris_ratio", "err_mean_pct", "err_p95_pct", "err_max_pct", "iou_min",
                                      "seam_drift_pct", "uv_islands_source", "uv_islands", "H_1px", "H_2px",
                                      "error_px_at_scheduled", "suggested_switch_px", "screen_fraction", "param") if k in l}
                   for l in r.get("lods", [])]
    return out


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", default=None)
    p.add_argument("--ratios", nargs="*", type=float, default=None)
    p.add_argument("--method", default="auto", choices=["collapse", "planar", "auto"])
    p.add_argument("--engine", default="unity", choices=["unity", "unreal", "godot"])
    p.add_argument("--apply", action="store_true")
    p.add_argument("--max-px", dest="max_px", type=float, default=1000.0)
    p.add_argument("--tol-px", dest="tol_px", type=float, default=1.0)
    p.add_argument("--screen-h", dest="screen_h", type=float, default=1080.0)
    p.add_argument("--symmetry", default=None, choices=["X", "Y", "Z"])
    p.add_argument("--demo", action="store_true")
    bx.cli(run, p)
