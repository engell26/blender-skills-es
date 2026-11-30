"""Probe how a Subsurf modifier changes a cage: shrinkage, edge radii, crease and topology risks.

Usage: blender -b f.blend -P subd_probe.py -- --obj Name [--quality N] [--top 20]
       blender -b --factory-startup -P subd_probe.py -- --demo [cube|crease|tri]
Evaluates the object with its first Subsurf modifier (adds a temporary one, levels 3, limit
surface, if there is none; levels/enable are forced for the probe and restored). Reports the
evaluated/cage bbox ratio (+ oversize factor), max cage->surface distance, the predicted
edge radius r = 0.57*d for every edge sharper than 60 deg (measured too for the extremes),
and warnings (crease in [0.6,1) with quality < 10; tri/n-gon next to a sharp edge).
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

R_OVER_D = 0.57       # [medido: lab E2] r_eff / d, scale invariant, calibrated at 90 deg edges
SHARP_DEG = 60.0      # dihedral threshold from the plan
CREASE_QUALITY_FIX = 10


# ------------------------------------------------------------------ evaluated mesh
def evaluated_tree(ob):
    """BVH of the evaluated mesh in WORLD space + local-space coords array."""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    eo = ob.evaluated_get(dg)
    me = eo.to_mesh()
    try:
        nv, nl, npoly = len(me.vertices), len(me.loops), len(me.polygons)
        co = np.empty(nv * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(nv, 3).astype(np.float64)
        ls = np.empty(npoly, dtype=np.int32)
        lt = np.empty(npoly, dtype=np.int32)
        me.polygons.foreach_get("loop_start", ls)
        me.polygons.foreach_get("loop_total", lt)
        cv = np.empty(nl, dtype=np.int32)
        me.loops.foreach_get("vertex_index", cv)
    finally:
        eo.to_mesh_clear()
    mw = ob.matrix_world
    world = [tuple(mw @ Vector(c)) for c in co.tolist()]
    polys = [tuple(cv[s:s + t]) for s, t in zip(ls, lt)]
    return BVHTree.FromPolygons(world, polys, all_triangles=False), co


def measure_edge_radius(tree, mid, n1, n2, reach):
    """Radius of the rounded edge whose cage midpoint is `mid` (world) and adjacent face
    normals n1, n2 (world, unit). Ray from `reach` outside along the bisector; the distance
    from `mid` to the surface is delta = r*(1/cos(turn/2) - 1) [derivado]. None if not applicable."""
    out = Vector(n1) + Vector(n2)
    turn = math.acos(max(-1.0, min(1.0, Vector(n1).dot(Vector(n2)))))
    if out.length < 1e-9 or turn < math.radians(20):
        return None
    out.normalize()
    hit = tree.ray_cast(Vector(mid) + out * reach, -out)
    if hit[0] is None:
        return None
    delta = hit[3] - reach
    return delta / (1.0 / math.cos(turn / 2.0) - 1.0)


# ------------------------------------------------------------------ cage analysis
def _perp_dists(e, mw):
    """Perpendicular distances (world) from the edge line to the vertices that follow the
    edge's endpoints in each adjacent face: the 'support loop distance' d candidates."""
    a, b = mw @ e.verts[0].co, mw @ e.verts[1].co
    ax = (b - a)
    if ax.length < 1e-12:
        return []
    ax.normalize()
    out = []
    for f in e.link_faces:
        cand = []
        for v in e.verts:
            l = next(l for l in f.loops if l.vert == v)
            for nb in (l.link_loop_next.vert, l.link_loop_prev.vert):
                if nb not in e.verts:
                    p = (mw @ nb.co) - a
                    cand.append((p - ax * p.dot(ax)).length)
        out.append(cand)
    return out


def sharp_edge_table(bm, mw, crease, tree, top=20):
    nm = mw.to_3x3().inverted_safe().transposed()
    rows, risky = [], {}
    for e in bm.edges:
        if len(e.link_faces) != 2:
            continue
        ang = e.calc_face_angle(None)
        if ang is None or math.degrees(ang) <= SHARP_DEG:
            continue
        cands = _perp_dists(e, mw)
        allc = [c for fc in cands for c in fc]
        if not allc:
            continue
        d = min(allc)
        row = {"edge": e.index, "angle_deg": round(math.degrees(ang), 1), "d": bx.r(d, 5),
               "d_sides": [bx.r(min(fc), 5) for fc in cands if fc],
               "r_pred": bx.r(R_OVER_D * d, 5), "crease": bx.r(float(crease[e.index]), 3),
               "convex": bool(e.is_convex)}
        rows.append((row, e))
        bad = [f.index for f in e.link_faces if len(f.verts) != 4]
        for fi in bad:
            risky.setdefault(fi, []).append(e.index)
    rows.sort(key=lambda t: t[0]["r_pred"])
    pick = rows[:top] + [t for t in rows[-top:] if t not in rows[:top]]
    reach = max(1e-3, 0.25 * max((mw @ v.co - mw @ bm.verts[0].co).length for v in bm.verts))
    for row, e in pick:
        if row["convex"]:
            n1 = (nm @ e.link_faces[0].normal).normalized()
            n2 = (nm @ e.link_faces[1].normal).normalized()
            mid = mw @ ((e.verts[0].co + e.verts[1].co) / 2.0)
            rm = measure_edge_radius(tree, mid, n1, n2, reach)
            row["r_meas"] = None if rm is None else bx.r(rm, 5)
        else:
            row["r_meas"] = None
    return {"count": len(rows), "angle_deg_over": SHARP_DEG,
            "sharpest_predicted": [t[0] for t in rows[:top]],
            "softest_predicted": [t[0] for t in rows[::-1][:top]]}, risky


def probe_object(ob, quality=None, top=20):
    mods = [m.type for m in ob.modifiers if m.type != "SUBSURF"]
    ss = next((m for m in ob.modifiers if m.type == "SUBSURF"), None)
    temp = ss is None
    saved = None
    if temp:
        ss = ob.modifiers.new("_probe_ss", "SUBSURF")
        ss.levels = ss.render_levels = 3
        ss.use_limit_surface = True
    else:
        saved = (ss.levels, ss.show_viewport)
        if ss.levels < 3:
            ss.levels = 3
        ss.show_viewport = True
    if quality is not None:
        saved_q, ss.quality = ss.quality, quality
    try:
        tree, ev_co = evaluated_tree(ob)
        used = {"temp_modifier": temp, "levels_probe": ss.levels, "quality": ss.quality,
                "use_limit_surface": ss.use_limit_surface, "use_creases": ss.use_creases,
                "boundary_smooth": ss.boundary_smooth}
    finally:
        if temp:
            ob.modifiers.remove(ss)
        else:
            ss.levels, ss.show_viewport = saved
        if quality is not None and not temp:
            ss.quality = saved_q
    mw = ob.matrix_world
    me = ob.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.edges.ensure_lookup_table()
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    try:
        cage = np.array([tuple(v.co) for v in bm.verts])
        cs, es = cage.max(0) - cage.min(0), ev_co.max(0) - ev_co.min(0)
        ratio = np.where(cs > 1e-9, es / np.where(cs > 1e-9, cs, 1), 1.0)
        dists = [tree.find_nearest(mw @ v.co)[3] for v in bm.verts]
        crease = np.zeros(len(me.edges))
        ca = me.attributes.get("crease_edge")
        if ca is not None and ca.domain == "EDGE":
            ca.data.foreach_get("value", crease)
        table, risky = sharp_edge_table(bm, mw, crease, tree, top)
    finally:
        bm.free()

    warnings = []
    in_band = crease[(crease >= 0.6) & (crease < 1.0)]
    if len(in_band) and used["quality"] < CREASE_QUALITY_FIX:
        warnings.append("WARN [regla 3] %d arista(s) con crease en [0.6,1) y quality=%d: se saturan al mismo radio; "
                        "sube quality a 10 (valores %s)" % (len(in_band), used["quality"],
                                                            sorted({round(float(v), 2) for v in in_band})[:6]))
    if risky:
        warnings.append("WARN [regla 5] %d tri/n-gon junto a arista con diedro >%d grados (abolladura): caras %s"
                        % (len(risky), SHARP_DEG, sorted(risky)[:10]))
    if mods:
        warnings.append("INFO la pila tiene otros modificadores %s: la malla evaluada los incluye, la jaula no" % mods)
    if len(crease) and crease.max() > 0 and not used["use_creases"]:
        warnings.append("INFO hay crease pero use_creases=False")
    return {
        "object": ob.name, "subsurf": used,
        "bbox_cage_local": bx.r(tuple(cs), 4), "bbox_eval_local": bx.r(tuple(es), 4),
        "bbox_ratio": bx.r(tuple(float(x) for x in ratio), 4),
        "oversize_factor": bx.r(tuple(float(1.0 / x) for x in ratio), 4),
        "max_cage_to_surface": bx.r(float(max(dists)), 5) if dists else None,
        "mean_cage_to_surface": bx.r(float(np.mean(dists)), 5) if dists else None,
        "sharp_edges": table,
        "crease": {"max": bx.r(float(crease.max()), 3) if len(crease) else 0.0,
                   "edges_creased": int((crease > 0).sum()), "edges_in_0.6_1": int(len(in_band))},
        "warnings": warnings, "ok": not any(w.startswith("WARN") for w in warnings),
    }


# ------------------------------------------------------------------ demos
def _clear():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)


def demo_object(case="cube"):
    _clear()
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    if case == "tri":
        bm.faces.ensure_lookup_table()
        bmesh.ops.triangulate(bm, faces=[bm.faces[0]], quad_method="BEAUTY", ngon_method="BEAUTY")
    me = bpy.data.meshes.new("demo_" + case)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("demo_" + case, me)
    bpy.context.collection.objects.link(ob)
    if case == "crease":
        a = me.attributes.new("crease_edge", "FLOAT", "EDGE")
        a.data.foreach_set("value", [0.8] * len(me.edges))
        m = ob.modifiers.new("Subsurf", "SUBSURF")
        m.levels = m.render_levels = 2
        m.quality = 3
    return ob


def run(obj=None, demo=None, quality=None, top=20, **_):
    bx.object_mode()
    ob = demo_object(demo) if demo else bx.objects([obj])[0] if obj else None
    if ob is None:
        raise ValueError("pass --obj NAME or --demo")
    return probe_object(ob, quality=quality, top=top)


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", default=None)
    p.add_argument("--demo", nargs="?", const="cube", choices=["cube", "crease", "tri"])
    p.add_argument("--quality", type=int, default=None, help="override Subsurf quality for the probe")
    p.add_argument("--top", type=int, default=20)
    bx.cli(run, p)
