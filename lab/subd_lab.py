"""Headless Blender measurement lab for subdivision-surface modeling rules.

Run:
  blender -b --factory-startup -P lab/subd_lab.py -- --out lab/results [--only E2]

Each experiment_* function returns a dict:
  {"description": str, "units": str, "rows": [dict, ...], ...extra keys}
Extra keys (anything besides description/units/rows) are written to the JSON
and listed as notes in RESULTS.md. Units are meters unless stated.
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
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

SQRT2 = math.sqrt(2.0)
SQRT3 = math.sqrt(3.0)


# --------------------------------------------------------------------------
# Scene / object helpers
# --------------------------------------------------------------------------
def cleanup():
    """Delete every object and mesh so each case starts from a fresh scene."""
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)


def make_object(bm, name="lab", smooth=False):
    """Turn a bmesh into a fresh object linked to the active collection."""
    cleanup()
    if smooth:
        for f in bm.faces:
            f.smooth = True
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    return ob


def add_subsurf(ob, levels=3):
    """Subsurf with limit surface; viewport and render levels equal."""
    m = ob.modifiers.new("ss", "SUBSURF")
    m.levels = levels
    m.render_levels = levels
    m.use_limit_surface = True
    return m


def set_subsurf_levels(ob, levels):
    m = ob.modifiers["ss"]
    m.levels = levels
    m.render_levels = levels


class Evaluated:
    """Plain numpy snapshot of an evaluated mesh (so to_mesh can be cleared)."""
    pass


def evaluate(ob, normals=False, corner_normals=False):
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
        r.corner_vert = np.empty(nl, dtype=np.int32)
        me.loops.foreach_get("vertex_index", r.corner_vert)
        r.n_verts, r.n_polys = nv, npoly
        if normals:
            r.vnormal = np.empty(nv * 3, dtype=np.float32)
            me.vertex_normals.foreach_get("vector", r.vnormal)
            r.vnormal = r.vnormal.reshape(nv, 3).astype(np.float64)
        if corner_normals:
            r.cnormal = np.empty(nl * 3, dtype=np.float32)
            me.corner_normals.foreach_get("vector", r.cnormal)
            r.cnormal = r.cnormal.reshape(nl, 3).astype(np.float64)
            r.pnormal = np.empty(npoly * 3, dtype=np.float32)
            me.polygon_normals.foreach_get("vector", r.pnormal)
            r.pnormal = r.pnormal.reshape(npoly, 3).astype(np.float64)
            r.parea = np.empty(npoly, dtype=np.float32)
            me.polygons.foreach_get("area", r.parea)
        return r
    finally:
        ob_eval.to_mesh_clear()


def polys_of(ev):
    """Polygon index tuples of an Evaluated mesh (for BVHTree)."""
    cv = ev.corner_vert
    return [tuple(cv[s:s + t]) for s, t in zip(ev.loop_start, ev.loop_total)]


def bbox_size(co):
    return co.max(axis=0) - co.min(axis=0)


# --------------------------------------------------------------------------
# Mesh builders
# --------------------------------------------------------------------------
def build_cube(half=1.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0 * half)
    return bm


def build_cylinder(n, radius=1.0, height=2.0):
    """Cylinder with n-gon caps (create_cone with equal radii)."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=n,
                          radius1=radius, radius2=radius, depth=height)
    return bm


def build_quad_sphere(cuts, radius=1.0):
    """Cube subdivided `cuts` times per edge, every vertex pushed to the sphere."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=cuts,
                              use_grid_fill=True)
    for v in bm.verts:
        v.co = v.co.normalized() * radius
    return bm


def build_remapped_cube(d):
    """3x3x3-cut cube surface; axis values {-1,-1+d,1-d,1} (support at d)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=2,
                              use_grid_fill=True)
    for v in bm.verts:
        co = v.co
        for i in range(3):
            if abs(co[i]) < 0.99:  # the +-1/3 values
                co[i] = math.copysign(1.0 - d, co[i])
        v.co = co
    return bm


def set_edge_crease(ob, value, name="crease_edge"):
    """Write a FLOAT/EDGE attribute with `value` on every edge."""
    me = ob.data
    attr = me.attributes.get(name) or me.attributes.new(name, "FLOAT", "EDGE")
    attr.data.foreach_set("value", [value] * len(me.edges))


def set_vertex_crease(ob, value, name="crease_vert"):
    me = ob.data
    attr = me.attributes.get(name) or me.attributes.new(name, "FLOAT", "POINT")
    attr.data.foreach_set("value", [value] * len(me.vertices))


# --------------------------------------------------------------------------
# Measurements
# --------------------------------------------------------------------------
def edge_delta(ev):
    """Distance from the sharp edge point (1,1,0) to the evaluated surface
    along (-1,-1,0)/sqrt2. Ray starts 0.5 outside the point and goes inward."""
    out = Vector((1.0, 1.0, 0.0)).normalized()
    start = Vector((1.0, 1.0, 0.0)) + out * 0.5
    tree = BVHTree.FromPolygons([tuple(v) for v in ev.co.tolist()],
                                polys_of(ev), all_triangles=False)
    hit = tree.ray_cast(start, -out)
    if hit[0] is None:
        return float("nan")
    return hit[3] - 0.5


def face_center_x(ev):
    """x of the evaluated vertex nearest to (1,0,0) (flat-face center)."""
    d = np.linalg.norm(ev.co - np.array([1.0, 0.0, 0.0]), axis=1)
    return float(ev.co[int(d.argmin())][0])


def ring_radii(ev, tol=1e-4):
    """Radii (xy) of vertices on the mid-height plane z=0."""
    sel = ev.co[np.abs(ev.co[:, 2]) < tol]
    return np.hypot(sel[:, 0], sel[:, 1])


def valence_hist(bm):
    h = {}
    for v in bm.verts:
        k = str(len(v.link_edges))
        h[k] = h.get(k, 0) + 1
    return dict(sorted(h.items(), key=lambda kv: int(kv[0])))


# --------------------------------------------------------------------------
# E1: subsurf shrinkage
# --------------------------------------------------------------------------
def experiment_E1():
    shapes = [("cube", lambda: build_cube(1.0))]
    shapes += [("cyl%d" % n, (lambda n=n: build_cylinder(n))) for n in (8, 12, 16, 24, 32)]
    shapes += [("quad_sphere_2cuts", lambda: build_quad_sphere(2))]
    rows = []
    for name, builder in shapes:
        bm = builder()
        cage_size = bbox_size(np.array([tuple(v.co) for v in bm.verts]))
        ob = make_object(bm)
        bm.free()
        add_subsurf(ob, 1)
        for lv in (1, 2, 3, 6):
            set_subsurf_levels(ob, lv)
            ev = evaluate(ob)
            ratio = bbox_size(ev.co) / cage_size
            row = {"shape": name, "level": lv}
            for i, a in enumerate("xyz"):
                row["ext_ratio_" + a] = ratio[i]
            for i, a in enumerate("xyz"):
                row["oversize_" + a] = 1.0 / ratio[i]
            if name == "cube":
                val = float(np.linalg.norm(ev.co, axis=1).max() / SQRT3)
                row["special_name"] = "corner_dist_ratio"
            elif name.startswith("cyl"):
                val = float(ring_radii(ev).mean())
                row["special_name"] = "mid_ring_mean_radius"
            else:
                val = float(np.linalg.norm(ev.co, axis=1).mean())
                row["special_name"] = "mean_radius"
            row["special_value"] = val
            row["oversize_special"] = 1.0 / val
            rows.append(row)
    return {
        "description": "Subsurf shrinkage: evaluated/cage bbox ratio per axis, plus shape-specific radius ratio; oversize = 1/ratio (factor to scale the cage so the result hits the target size).",
        "units": "ratios (dimensionless), cage half-size/radius 1 m",
        "rows": rows,
    }


# --------------------------------------------------------------------------
# E2: support-loop distance -> edge radius
# --------------------------------------------------------------------------
def experiment_E2():
    rows = []
    ds = [("baseline", 1.0 / 3.0)] + [("", d) for d in (0.5, 0.3, 0.2, 0.1, 0.05, 0.02, 0.01)]
    for label, d in ds:
        bm = build_remapped_cube(d)
        ob = make_object(bm)
        bm.free()
        add_subsurf(ob, 3)
        for lv in (3, 6):
            set_subsurf_levels(ob, lv)
            ev = evaluate(ob)
            delta = edge_delta(ev)
            r_eff = delta / (SQRT2 - 1.0)
            rows.append({
                "d": d, "note": "even spacing, no support" if label else "",
                "level": lv, "delta": delta, "r_eff": r_eff,
                "r_eff_over_d": r_eff / d,
                "face_center_x": face_center_x(ev),
            })
    return {
        "description": "Support loop at distance d (fraction of half-size 1) from the edge on a 3x3x3 cube: delta = distance from sharp edge point (1,1,0) to evaluated surface along the diagonal; r_eff = delta/(sqrt2-1); face_center_x = x of evaluated vertex nearest (1,0,0) (ideal 1).",
        "units": "meters (cube half-size 1 m); r_eff_over_d dimensionless",
        "rows": rows,
    }


# --------------------------------------------------------------------------
# E3: edge crease -> edge radius
# --------------------------------------------------------------------------
def _crease_cube_delta(name, c, level=3):
    bm = build_cube(1.0)
    ob = make_object(bm)
    bm.free()
    set_edge_crease(ob, c, name)
    add_subsurf(ob, level)
    return edge_delta(evaluate(ob))


def experiment_E3():
    # Detect the crease attribute: the right name makes delta ~ 0 at c=1.
    base = _crease_cube_delta("crease_edge", 0.0)
    crease_name, verified_delta = None, None
    for cand in ("crease_edge", "crease"):
        dl = _crease_cube_delta(cand, 1.0)
        if dl < 0.01 and base - dl > 0.05:
            crease_name, verified_delta = cand, dl
            break
    if crease_name is None:
        raise RuntimeError("could not find a working edge crease attribute")

    # Vertex crease check: crease all 8 corners fully -> corner stays sharp.
    bm = build_cube(1.0)
    ob = make_object(bm)
    bm.free()
    add_subsurf(ob, 3)
    corner_plain = float(np.linalg.norm(evaluate(ob).co, axis=1).max() / SQRT3)
    set_vertex_crease(ob, 1.0, "crease_vert")
    corner_creased = float(np.linalg.norm(evaluate(ob).co, axis=1).max() / SQRT3)

    rows = []
    for c in (0.0, 0.25, 0.5, 0.75, 0.9, 0.95, 1.0):
        bm = build_cube(1.0)
        ob = make_object(bm)
        bm.free()
        set_edge_crease(ob, c, crease_name)
        add_subsurf(ob, 3)
        for lv in (3, 6):
            set_subsurf_levels(ob, lv)
            ev = evaluate(ob)
            delta = edge_delta(ev)
            rows.append({
                "crease": c, "level": lv, "delta": delta,
                "r_eff": delta / (SQRT2 - 1.0),
                "face_center_x": face_center_x(ev),
            })
    return {
        "description": "Uniform edge crease c on all 12 edges of a plain cube (half-size 1): delta/r_eff measured as in E2 along the diagonal from (1,1,0).",
        "units": "meters (cube half-size 1 m)",
        "rows": rows,
        "crease_api": {
            "edge_attribute": crease_name, "domain": "EDGE", "type": "FLOAT",
            "created_with": "mesh.attributes.new('%s','FLOAT','EDGE')" % crease_name,
            "delta_c0_level3": base, "delta_c1_level3": verified_delta,
            "vertex_attribute": "crease_vert (domain POINT, FLOAT)",
            "vertex_crease_corner_ratio_without": corner_plain,
            "vertex_crease_corner_ratio_with_c1": corner_creased,
        },
    }


# --------------------------------------------------------------------------
# E4: cylinder segment count -> silhouette error
# --------------------------------------------------------------------------
def experiment_E4():
    ns = (6, 8, 12, 16, 24, 32, 48, 64, 96)
    hs = (100, 500, 1000, 2000)
    rows = []
    for n in ns:
        s = 1.0 - math.cos(math.pi / n)
        row = {"N": n, "facet_angle_deg": 360.0 / n, "sagitta": s,
               "sagitta_pct_radius": 100.0 * s}
        for h in hs:
            row["err_px_H%d" % h] = s * h / 2.0
        bm = build_cylinder(n)
        ob = make_object(bm)
        bm.free()
        add_subsurf(ob, 2)
        r = ring_radii(evaluate(ob))
        row["ss2_mid_ring_mean_radius"] = float(r.mean())
        row["ss2_ripple"] = float((r.max() - r.min()) / r.mean())
        rows.append(row)
    min_n = {}
    for h in hs:
        # error < 1 px  <=>  (1-cos(pi/N))*H/2 < 1  <=>  N > pi/acos(1-2/H)
        min_n["H%d" % h] = int(math.floor(math.pi / math.acos(1.0 - 2.0 / h))) + 1
    return {
        "description": "Silhouette error of an N-sided cylinder (radius 1): sagitta s=1-cos(pi/N); pixel error = s*H/2 for diameter spanning H px; ss2_* = mid-height ring after Subsurf level 2 on the raw cylinder (radial ripple = (max_r-min_r)/mean_r).",
        "units": "sagitta in meters (radius 1) and % of radius; err_px_* in pixels; angles in degrees",
        "rows": rows,
        "min_N_for_error_below_1px": min_n,
        "min_N_formula": "N_min = floor(pi / acos(1 - 2/H)) + 1   (from (1-cos(pi/N))*H/2 < 1)",
    }


# --------------------------------------------------------------------------
# E5: poles and sphere construction
# --------------------------------------------------------------------------
def experiment_E5():
    def uv_sphere():
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=1.0)
        return bm

    cases = [("uv_sphere_16x8", uv_sphere),
             ("quad_sphere_2cuts", lambda: build_quad_sphere(2)),
             ("quad_sphere_4cuts", lambda: build_quad_sphere(4))]
    rows, hist = [], {}
    cos15 = math.cos(math.radians(15.0))
    for name, builder in cases:
        bm = builder()
        hist[name] = valence_hist(bm)
        pole_dirs = np.array([v.co.normalized()[:] for v in bm.verts
                              if len(v.link_edges) != 4])
        ncage = len(bm.verts)
        ob = make_object(bm)
        bm.free()
        add_subsurf(ob, 3)
        ev = evaluate(ob)
        r = np.linalg.norm(ev.co, axis=1)
        r_mean = r.mean()
        err = np.abs(r - r_mean) / r_mean
        dirs = ev.co / r[:, None]
        near = (dirs @ pole_dirs.T).max(axis=1) > cos15
        rows.append({
            "construction": name, "cage_verts": ncage,
            "eval_verts": ev.n_verts, "r_mean": float(r_mean),
            "max_err": float(err.max()), "std_err": float(r.std() / r_mean),
            "max_err_near_poles": float(err[near].max()) if near.any() else None,
            "max_err_elsewhere": float(err[~near].max()) if (~near).any() else None,
            "verts_near_poles": int(near.sum()),
        })
    return {
        "description": "Sphere built three ways, Subsurf level 3: radial error |r-r_mean|/r_mean (max, std) of evaluated verts, split between verts within 15 deg of a cage vertex of valence != 4 (poles) and the rest.",
        "units": "errors are fractions of r_mean (dimensionless); r_mean in meters (cage radius 1 m)",
        "rows": rows,
        "cage_valence_histogram": hist,
    }


# --------------------------------------------------------------------------
# E6: cylinder cap topology under subsurf
# --------------------------------------------------------------------------
def _cylinder_with_support(n=16, radius=1.0, support=0.1):
    """Cylinder z in [-1,1], extra ring at z = 1 - support*radius, bottom
    n-gon cap. Returns (bm, top_face); the top cap face is created last."""
    bm = bmesh.new()
    zs = [-1.0, 1.0 - support * radius, 1.0]
    rings = []
    for z in zs:
        rings.append([bm.verts.new((radius * math.cos(2 * math.pi * i / n),
                                    radius * math.sin(2 * math.pi * i / n), z))
                      for i in range(n)])
    for k in range(len(rings) - 1):
        a, b = rings[k], rings[k + 1]
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(list(reversed(rings[0])))
    top = bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    return bm, top


def _top_variant(kind):
    """Returns (bm, label_note). kind in ngon, fan, grid, ring_center_ngon."""
    bm, top = _cylinder_with_support()
    note = ""
    if kind == "fan":
        bmesh.ops.poke(bm, faces=[top], offset=0.0)
    elif kind in ("grid", "ring_center_ngon"):
        bmesh.ops.inset_region(bm, faces=[top], thickness=0.5,
                               use_even_offset=True)
        if kind == "grid":
            # bmesh.ops.grid_fill returned no faces in Blender 5.3 even for a
            # perfect 16-edge square loop, so the 4x4 quad patch is built by
            # hand. Ring verts 2,6,10,14 (45 deg multiples) are the patch
            # corners, 4 segments per side.
            ring = list(top.verts)
            if len(ring) != 16:
                raise RuntimeError("expected a 16-vert inner loop")
            # sort ring by angle so index i sits at angle i*22.5 deg
            ring.sort(key=lambda v: math.atan2(v.co.y, v.co.x) % (2 * math.pi))
            bmesh.ops.delete(bm, geom=[top], context="FACES_ONLY")
            grid = {}
            for i, v in enumerate(ring):
                t = (i - 2) % 16
                side, k = divmod(t, 4)
                pos = [(4 - k, 4), (0, 4 - k), (k, 0), (4, k)][side]
                grid[pos] = v
            for gx in range(1, 4):
                for gy in range(1, 4):
                    grid[(gx, gy)] = bm.verts.new(
                        ((gx - 2) * 0.15, (gy - 2) * 0.15, 1.0))
            interior = [grid[(gx, gy)] for gx in range(1, 4) for gy in range(1, 4)]
            new_faces = [bm.faces.new((grid[(gx, gy)], grid[(gx + 1, gy)],
                                       grid[(gx + 1, gy + 1)], grid[(gx, gy + 1)]))
                         for gx in range(4) for gy in range(4)]
            for _ in range(50):  # Laplacian relax of interior verts (xy only)
                for v in interior:
                    nb = [e.other_vert(v) for e in v.link_edges]
                    v.co.x = sum(n.co.x for n in nb) / len(nb)
                    v.co.y = sum(n.co.y for n in nb) / len(nb)
            note = ("inset x0.5 + hand-built all-quad cap: 4x4 quad patch "
                    "(%d quads) inside the 16-loop; grid_fill unusable" % len(new_faces))
        else:
            note = "inset x0.5: 16 quad ring + center 16-gon (NOT all-quad)"
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    return bm, note


def experiment_E6():
    variants = [("ngon", "single n-gon"), ("fan", "triangle fan (poke)"),
                ("grid", ""), ("ring_center_ngon", "")]
    rows = []
    for kind, label in variants:
        try:
            bm, note = _top_variant(kind)
        except Exception as exc:  # grid_fill can fail: report, do not hide
            rows.append({"variant": kind, "note": "FAILED: %s" % exc})
            continue
        ob = make_object(bm)
        bm.free()
        add_subsurf(ob, 3)
        ev = evaluate(ob, normals=True)
        co = ev.co
        r = np.hypot(co[:, 0], co[:, 1])
        sel = np.where((co[:, 2] > 0.9) & (r < 0.8))[0]
        z = co[sel, 2]
        z_mean = float(z.mean())
        nz = np.clip(ev.vnormal[sel, 2], -1.0, 1.0)
        ang = np.degrees(np.arccos(nz))
        c_idx = sel[int(np.argmin(r[sel]))]
        rows.append({
            "variant": kind, "note": label or note,
            "verts_in_region": int(len(sel)),
            "z_cap_mean": z_mean,
            "flatness_max_abs_dz": float(np.abs(z - z_mean).max()),
            "max_normal_dev_deg": float(ang.max()),
            "center_dimple_dz": float(co[c_idx, 2] - z_mean),
            "center_r": float(r[c_idx]),
        })
    return {
        "description": "Cylinder N=16 (r=1, height 2) with a support ring 0.1 below the top rim; four top-cap topologies at Subsurf level 3. Region = evaluated verts with z>0.9 and r<0.8: flatness = max|z - mean z|, normal deviation from +Z, dimple = z(center vertex) - mean z.",
        "units": "meters (flatness, dimple); degrees (normal deviation)",
        "rows": rows,
    }


# --------------------------------------------------------------------------
# E7: weighted normals on bevelled cube
# --------------------------------------------------------------------------
def _big_face_normal_error(ev):
    """Max angle (deg) between corner normals and the true face normal for
    the corners of faces with area > 50% of the largest face."""
    big = np.where(ev.parea > 0.5 * ev.parea.max())[0]
    worst = 0.0
    for p in big:
        s, t = ev.loop_start[p], ev.loop_total[p]
        cn = ev.cnormal[s:s + t]
        cn = cn / np.linalg.norm(cn, axis=1)[:, None]
        dots = np.clip(cn @ ev.pnormal[p], -1.0, 1.0)
        worst = max(worst, float(np.degrees(np.arccos(dots.min()))))
    return worst, len(big)


def experiment_E7():
    rows = []
    for w in (0.02, 0.05, 0.1):
        for s in (1, 2, 3):
            row = {"width": w, "segments": s}
            for tag in ("none", "weighted_normal", "harden_normals"):
                bm = build_cube(1.0)
                ob = make_object(bm, smooth=True)
                bm.free()
                bev = ob.modifiers.new("bevel", "BEVEL")
                bev.width = w
                bev.segments = s
                bev.limit_method = "ANGLE"
                if tag == "harden_normals":
                    bev.harden_normals = True
                if tag == "weighted_normal":
                    wn = ob.modifiers.new("wn", "WEIGHTED_NORMAL")
                    wn.mode = "FACE_AREA"
                    wn.keep_sharp = True
                ev = evaluate(ob, corner_normals=True)
                err, nbig = _big_face_normal_error(ev)
                row["max_dev_deg_" + tag] = err
                row["big_faces"] = nbig
            rows.append(row)
    return {
        "description": "Bevelled cube (half-size 1, ANGLE limit, shade smooth): max angle between evaluated corner normals and the true face normal over corners of the big flat faces (area > 50% of largest), for no fix, Weighted Normal (FACE_AREA, keep_sharp) after Bevel, and Bevel harden_normals.",
        "units": "bevel width in meters; deviations in degrees",
        "rows": rows,
    }


EXPERIMENTS = [("E1", experiment_E1), ("E2", experiment_E2),
               ("E3", experiment_E3), ("E4", experiment_E4),
               ("E5", experiment_E5), ("E6", experiment_E6),
               ("E7", experiment_E7)]


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------
def clean(o):
    """Recursively round floats to 5 decimals; NaN/inf -> None; numpy -> py."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if (math.isnan(f) or math.isinf(f)) else round(f, 5)
    if isinstance(o, np.integer):
        return int(o)
    return o


def fmt_cell(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return ("%.5f" % v).rstrip("0").rstrip(".") if v != int(v) else str(int(v))
    if isinstance(v, (dict, list)):
        return json.dumps(v)
    return str(v)


def table_md(rows):
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    lines = ["| " + " | ".join(cols) + " |",
             "|" + "|".join("---" for _ in cols) + "|"]
    for r in rows:
        lines.append("| " + " | ".join(fmt_cell(r.get(c)) for c in cols) + " |")
    return "\n".join(lines)


def experiment_md(name, res):
    out = ["## %s" % name, "", res["description"], "",
           "Units: %s" % res["units"], "", table_md(res["rows"]), ""]
    for k, v in res.items():
        if k in ("description", "units", "rows"):
            continue
        out.append("- **%s**: `%s`" % (k, json.dumps(v)))
    if len(out) and out[-1] != "":
        out.append("")
    return "\n".join(out)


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
    out_dir, only = parse_args()
    os.makedirs(out_dir, exist_ok=True)
    files, md = [], ["# Subdivision lab results", "",
                     "Auto-generated by lab/subd_lab.py (Blender %s). Meters unless stated." % bpy.app.version_string, ""]
    for name, fn in EXPERIMENTS:
        if only and name != only:
            continue
        t0 = time.time()
        res = clean(fn())
        cleanup()
        path = os.path.join(out_dir, name + ".json")
        with open(path, "w") as f:
            json.dump(res, f, indent=1)
        files.append(path)
        md.append(experiment_md(name, res))
        print("%s done in %.1fs" % (name, time.time() - t0))
    if not only:
        md_path = os.path.join(out_dir, "RESULTS.md")
        with open(md_path, "w") as f:
            f.write("\n".join(md))
        files.append(md_path)
    return files


if __name__ == "__main__":
    try:
        result = {"ok": True, "files": main()}
        print("@@JSON@@" + json.dumps(result))
    except Exception as exc:
        traceback.print_exc()
        print("@@JSON@@" + json.dumps({"ok": False, "error": str(exc)}))
        sys.exit(1)
