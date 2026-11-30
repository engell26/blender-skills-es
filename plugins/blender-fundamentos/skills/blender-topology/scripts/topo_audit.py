"""Audit mesh topology: quad %, n-gons, poles by valence, quad aspect, angles, non-manifold.

Usage: blender -b f.blend -P topo_audit.py -- --obj Name [--deform] [--max-poles 50]
       blender -b --factory-startup -P topo_audit.py -- --demo [clean|bad] [--deform]
Audits the base mesh (the cage), not the subdivided result. Poles are counted only on
interior verts (all edges have 2 faces). Verdict lines are prefixed ERROR/WARN and cite the
rule number of SKILL.md.
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

# Audit heuristics (consenso, our own thresholds). --deform tightens them.
NORMAL = {"aspect": 4.0, "ang_lo": 45.0, "ang_hi": 135.0}
DEFORM = {"aspect": 3.0, "ang_lo": 50.0, "ang_hi": 130.0}
# Cage density (rule 18): median turn between neighbour face normals on CURVED edges
# (0.05 deg < turn < 30 deg; flat and hard edges excluded). Quad-sphere cage with 4 cuts = 16 deg;
# blind test #2: lean cage 3.4 deg, brute-force cage (10x the faces) 0.6-1.5 deg.
TURN_FLAT, TURN_HARD, TURN_DENSE, TURN_MIN_EDGES = 0.05, 30.0, 2.0, 200


def _quad_aspect(f):
    e = [l.edge.calc_length() for l in f.loops]
    a, b = (e[0] + e[2]) / 2.0, (e[1] + e[3]) / 2.0
    lo, hi = min(a, b), max(a, b)
    return hi / lo if lo > 1e-12 else float("inf")


def audit_bmesh(bm, mw, deform=False, max_poles=50):
    th = DEFORM if deform else NORMAL
    nf = len(bm.faces)
    tris = [f for f in bm.faces if len(f.verts) == 3]
    quads = [f for f in bm.faces if len(f.verts) == 4]
    ngons = [f for f in bm.faces if len(f.verts) > 4]
    pct = 100.0 * len(quads) / nf if nf else 0.0

    hist, poles = {}, {"3": [], "5": [], "6+": [], "lt3": []}
    n_boundary_verts = 0
    for v in bm.verts:
        val = len(v.link_edges)
        hist[str(val)] = hist.get(str(val), 0) + 1
        if any(len(e.link_faces) != 2 for e in v.link_edges):
            n_boundary_verts += 1
            continue
        key = "lt3" if val < 3 else "3" if val == 3 else "5" if val == 5 else "6+" if val > 5 else None
        if key:
            poles[key].append({"idx": v.index, "valence": val,
                               "co": bx.r(tuple(mw @ v.co), 4)})
    pole_counts = {k: len(v) for k, v in poles.items()}
    pole_list = {k: v[:max_poles] for k, v in poles.items()}

    asp = np.array([_quad_aspect(f) for f in quads]) if quads else np.array([])
    asp_f = asp[np.isfinite(asp)]
    aspect = {"p50": bx.r(float(np.percentile(asp_f, 50))) if len(asp_f) else None,
              "p95": bx.r(float(np.percentile(asp_f, 95))) if len(asp_f) else None,
              "max": bx.r(float(asp_f.max())) if len(asp_f) else None,
              "count_gt_%g" % th["aspect"]: int((asp > th["aspect"]).sum())}
    ang_bad = 0
    for f in quads:
        for l in f.loops:
            a = math.degrees(l.calc_angle())
            if a < th["ang_lo"] or a > th["ang_hi"]:
                ang_bad += 1
                break
    bm.normal_update()
    turns = np.array([math.degrees(e.link_faces[0].normal.angle(e.link_faces[1].normal, 0.0))
                      for e in bm.edges if len(e.link_faces) == 2])
    curved = turns[(turns > TURN_FLAT) & (turns < TURN_HARD)] if len(turns) else turns
    density = {"curved_edges": int(len(curved)),
               "median_turn_deg": bx.r(float(np.median(curved))) if len(curved) else None,
               "p25_turn_deg": bx.r(float(np.percentile(curved, 25))) if len(curved) else None}
    n_nonman = sum(1 for e in bm.edges if len(e.link_faces) not in (1, 2))
    n_bound = sum(1 for e in bm.edges if len(e.link_faces) == 1)

    verdict = []
    if nf and pct < 98.0:
        verdict.append("ERROR [regla 1] %.1f%% quads (<98%%): %d tris, %d n-gons" % (pct, len(tris), len(ngons)))
    if ngons:
        verdict.append("ERROR [regla 1] %d n-gon(s): lleva 0 tras el blockout" % len(ngons))
    if deform and tris:
        verdict.append("ERROR [regla 1] --deform: %d tri(s) en malla que deforma" % len(tris))
    elif tris and pct >= 98.0:
        verdict.append("WARN [regla 1] %d tri(s): solo en zonas planas sin deformar ni subdividir" % len(tris))
    if pole_counts["6+"]:
        verdict.append("ERROR [regla 2] %d polo(s) de valencia 6+: parte cada uno en dos 5-polos" % pole_counts["6+"])
    if pole_counts["lt3"]:
        verdict.append("WARN [regla 2] %d vertice(s) interior(es) de valencia <3: disuelve" % pole_counts["lt3"])
    if pole_counts["3"] + pole_counts["5"]:
        verdict.append("WARN [regla 2] %d polo(s) 3/5: comprueba que estan en zona plana y fuera de lineas de deformacion"
                       % (pole_counts["3"] + pole_counts["5"]))
    if aspect["count_gt_%g" % th["aspect"]]:
        verdict.append("WARN [regla 5] %d quad(s) con aspecto > %g:1 (heuristica propia)"
                       % (aspect["count_gt_%g" % th["aspect"]], th["aspect"]))
    if ang_bad:
        verdict.append("WARN [regla 5] %d quad(s) con angulo interior <%g o >%g grados (heuristica propia)"
                       % (ang_bad, th["ang_lo"], th["ang_hi"]))
    if len(curved) >= TURN_MIN_EDGES and density["median_turn_deg"] < TURN_DENSE:
        verdict.append("WARN [regla 18] jaula densa: en las zonas curvas cada arista gira %.2f grados de mediana "
                       "(una jaula Subsurf eficiente gira ~5-15; esfera de cubo de 4 cortes = 16). "
                       "Quita bucles que no sean de soporte ni de silueta" % density["median_turn_deg"])
    if n_nonman:
        verdict.append("ERROR [regla 1] %d arista(s) no-manifold (0 o >2 caras)" % n_nonman)
    if n_bound:
        verdict.append("WARN [regla 1] %d arista(s) de borde abierto" % n_bound)
    errors = [v for v in verdict if v.startswith("ERROR")]
    return {
        "ok": not errors, "deform": deform,
        "faces": nf, "tris": len(tris), "quads": len(quads), "ngons": len(ngons),
        "pct_quads": round(pct, 2),
        "valence_hist": dict(sorted(hist.items(), key=lambda kv: int(kv[0]))),
        "boundary_verts_not_counted_as_poles": n_boundary_verts,
        "pole_counts": pole_counts, "poles": pole_list,
        "quad_aspect": aspect, "angle_outlier_quads": ang_bad, "cage_density": density,
        "non_manifold_edges": n_nonman, "boundary_edges": n_bound,
        "thresholds": th, "verdict": verdict,
    }


# ------------------------------------------------------------------ demo meshes
def _clear():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    for me in list(bpy.data.meshes):
        bpy.data.meshes.remove(me)


def _quad_sphere(cuts=4):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=cuts, use_grid_fill=True)
    for v in bm.verts:
        v.co = v.co.normalized()
    return bm


def _bad_mesh():
    """6-pole fan, pentagon+hexagon, long thin quad, skewed quad, non-manifold edge (3 tris on one edge)."""
    bm = bmesh.new()
    c = bm.verts.new((0, 0, 0))
    u = [bm.verts.new((math.cos(math.radians(60 * i)), math.sin(math.radians(60 * i)), 0)) for i in range(6)]
    s = [bm.verts.new((1.7 * math.cos(math.radians(60 * i + 30)), 1.7 * math.sin(math.radians(60 * i + 30)), 0))
         for i in range(6)]
    for i in range(6):
        bm.faces.new((c, u[i], s[i], u[(i + 1) % 6]))
    for n, x in ((5, 6.0), (6, 10.0)):
        bm.faces.new([bm.verts.new((x + math.cos(2 * math.pi * k / n), math.sin(2 * math.pi * k / n), 0))
                      for k in range(n)])
    q = [bm.verts.new(p) for p in ((14, 0, 0), (24, 0, 0), (24, 0.5, 0), (14, 0.5, 0))]
    bm.faces.new(q)
    bm.faces.new([bm.verts.new(p) for p in ((40, 0, 0), (42, 0, 0), (42.6, 0.5, 0), (40.6, 0.5, 0))])  # skewed ~40 deg
    a, b = bm.verts.new((30, 0, 0)), bm.verts.new((31, 0, 0))
    for p in ((30.5, 1, 0), (30.5, -1, 0), (30.5, 0, 1)):
        bm.faces.new((a, b, bm.verts.new(p)))
    return bm


def _demo_object(case):
    _clear()
    bm = _quad_sphere(4) if case == "clean" else _bad_mesh()
    me = bpy.data.meshes.new("demo_" + case)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("demo_" + case, me)
    bpy.context.collection.objects.link(ob)
    return ob


def run(obj=None, demo=None, deform=False, max_poles=50, **_):
    bx.object_mode()
    if demo:
        ob = _demo_object(demo)
    else:
        if not obj:
            raise ValueError("pass --obj NAME or --demo")
        ob = bx.objects([obj])[0]
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.edges.index_update()
    bm.verts.index_update()
    try:
        res = audit_bmesh(bm, ob.matrix_world, deform=deform, max_poles=max_poles)
    finally:
        bm.free()
    res["object"] = ob.name
    return res


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", default=None, help="mesh object name")
    p.add_argument("--demo", nargs="?", const="clean", choices=["clean", "bad"],
                   help="built-in mesh: clean (quad sphere) or bad (adversarial)")
    p.add_argument("--deform", action="store_true", help="tighter thresholds, tris are errors")
    p.add_argument("--max-poles", type=int, default=50, dest="max_poles")
    bx.cli(run, p)
