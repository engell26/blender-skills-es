"""Place support loops that give a chosen edge radius under Subsurf (r = 0.57*d, d = 1.75*r).

Usage: blender -b --factory-startup -P subd_support.py -- --demo
       blender -b f.blend -P subd_support.py -- --obj Name --radius 0.02 [--angle 60] [--save out.blend]
The loops come from bmesh.ops.bevel(offset=d, segments=2, profile=1.0, affect=EDGES): the
original edge stays sharp in the middle and one loop lands at distance d on each face.
Importable: support_for_radius(r) -> d, radius_for_support(d) -> r, add_support_loops(bm, edges, r).
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402
import subd_probe as sp  # noqa: E402

R_OVER_D = 0.57      # [medido: lab E2] r_eff/d = 0.569, scale invariant (90 deg edges)
D_OVER_R = 1.75      # inverse, rounded as in the plan; r_eff = 0.569*1.75*r = 0.996*r


def support_for_radius(r):
    """Distance d from the support loop to the edge for a target edge radius r (same units)."""
    if r <= 0:
        raise ValueError("radius must be > 0")
    return D_OVER_R * r


def radius_for_support(d):
    """Edge radius obtained with a support loop at distance d."""
    return R_OVER_D * d


def add_support_loops(bm, edges, r):
    """Bevel `edges` so each gets one loop per side at d = 1.75*r and keeps its sharp middle edge.
    Raises ValueError when d is >= half the face width next to an edge (loops would overlap).
    Returns {"d", "edges", "faces_before", "faces_after", "tris", "ngons"}."""
    d = support_for_radius(r)
    edges = list(edges)
    if not edges:
        raise ValueError("no edges given")
    ident = Matrix.Identity(4)
    for e in edges:
        if len(e.link_faces) != 2:
            raise ValueError("edge %d is not manifold (needs exactly 2 faces)" % e.index)
        width = min(c for fc in sp._perp_dists(e, ident) for c in fc)
        if 2.0 * d >= width:
            raise ValueError("edge %d: d=%.5g is >= half the adjacent face width %.5g; use a smaller radius"
                             % (e.index, d, width))
    before = len(bm.faces)
    bmesh.ops.bevel(bm, geom=edges, offset=d, offset_type="OFFSET", profile_type="SUPERELLIPSE",
                    segments=2, profile=1.0, affect="EDGES", clamp_overlap=False, loop_slide=True)
    bm.normal_update()
    return {"d": d, "edges": len(edges), "faces_before": before, "faces_after": len(bm.faces),
            "tris": sum(1 for f in bm.faces if len(f.verts) == 3),
            "ngons": sum(1 for f in bm.faces if len(f.verts) > 4)}


def _cube_edge_midpoints():
    """12 cube edges (half-size 1): midpoint and the two face normals."""
    out = []
    for i, j in ((0, 1), (0, 2), (1, 2)):
        k = 3 - i - j
        for si in (-1, 1):
            for sj in (-1, 1):
                mid = [0.0, 0.0, 0.0]
                mid[i], mid[j] = si, sj
                n1, n2 = [0.0] * 3, [0.0] * 3
                n1[i], n2[j] = si, sj
                out.append((Vector(mid), Vector(n1), Vector(n2)))
    return out


def run_demo(radius=0.05, tol=0.15):
    sp._clear()
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bm.edges.ensure_lookup_table()
    info = add_support_loops(bm, bm.edges, radius)
    me = bpy.data.meshes.new("demo_support")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("demo_support", me)
    bpy.context.collection.objects.link(ob)
    probe = sp.probe_object(ob)           # adds a temporary Subsurf (levels 3, limit surface)
    m = ob.modifiers.new("ss", "SUBSURF")
    m.levels = m.render_levels = 3
    tree, _ = sp.evaluated_tree(ob)
    meas = [sp.measure_edge_radius(tree, mid, n1, n2, 0.5) for mid, n1, n2 in _cube_edge_midpoints()]
    errs = [abs(x - radius) / radius for x in meas]
    ok = all(e < tol for e in errs)
    if not ok:
        raise AssertionError("measured radius off target by %.1f%% (limit %d%%)" % (100 * max(errs), 100 * tol))
    pe = probe["sharp_edges"]
    return {"ok": True, "target_radius": radius, "support": info,
            "measured_radius_12_edges": {"min": bx.r(min(meas), 5), "max": bx.r(max(meas), 5)},
            "max_rel_error_pct": round(100 * max(errs), 2), "tolerance_pct": 100 * tol,
            "probe": {"sharp_edges": pe["count"],
                      "sharpest_r_pred": pe["sharpest_predicted"][0]["r_pred"],
                      "sharpest_r_meas": pe["sharpest_predicted"][0].get("r_meas"),
                      "warnings": probe["warnings"], "bbox_ratio": probe["bbox_ratio"]}}


def run(obj=None, demo=False, radius=None, angle=60.0, **_):
    bx.object_mode()
    if demo:
        return run_demo(radius or 0.05)
    if not obj or not radius:
        raise ValueError("pass --obj NAME --radius R, or --demo")
    ob = bx.objects([obj])[0]
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.edges.ensure_lookup_table()
    try:
        # radius is in object-local units; the sharp edges are picked by dihedral angle
        sharp = [e for e in bm.edges if len(e.link_faces) == 2
                 and e.calc_face_angle(0.0) > math.radians(angle)]
        info = add_support_loops(bm, sharp, radius)
        bm.to_mesh(ob.data)
    finally:
        bm.free()
    ob.data.update()
    return {"ok": True, "object": ob.name, "radius_local": radius, "support": info,
            "next": "verify with subd_probe.py --obj %s" % ob.name}


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", default=None)
    p.add_argument("--demo", action="store_true", help="cube r=0.05 verified by measurement")
    p.add_argument("--radius", type=float, default=None, help="target edge radius (local units)")
    p.add_argument("--angle", type=float, default=60.0, help="edges sharper than this get loops")
    p.add_argument("--save", default=None)
    bx.cli(run, p)
