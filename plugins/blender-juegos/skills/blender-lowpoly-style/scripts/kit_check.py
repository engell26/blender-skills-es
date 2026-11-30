"""Modular kit check: grid multiples, pivot convention, coplanar overlaps between pieces, texel density spread.

Usage: blender -b f.blend -P kit_check.py -- --objs Wall_A Wall_B Floor --unit 2.0 [--pivot bottom_center|corner]
                                              [--studs] [--tex 1024]
       blender -b --factory-startup -P kit_check.py -- --demo [clean|adversarial]
World-space bbox of the evaluated mesh. Unit = kit footprint in Blender units (metres, or studs with --studs
where 1 BU = 1 stud and tolerances are 0.001 m / 0.28 m per stud). Checks (verdicts cite SKILL.md rule 6):
 grid     every bbox dimension is a multiple of unit/2 within 1 mm (snap = half footprint). One axis may be a
          wall thickness 0.1-0.2 m instead (INFO) when the other two are on the grid.
 pivot    origin vs convention. bottom_center = bbox centre in x/y, min z. corner = (min x, min y, min z),
          the bottom-front-left corner seen from -Y. Pieces classified as bottom_center / corner / corner_other /
          center / other; a kit that mixes classes is flagged.
 coplanar faces of two different pieces with parallel normals (|dot| >= 1-1e-6), plane distance < 0.001
          and positive-area overlap. Same direction = z-fighting (ERROR). Opposed normals = touching faces
          (INFO: hidden internal faces, expected between adjacent pieces).
 texel    sqrt(UV area * tex^2 / 3D area) per triangle, median per piece; a piece more than +-25% from the
          kit median is flagged (WARN). Skipped for pieces without UVs.
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

TOL_M = 0.001                 # 1 mm [plan]
STUD_M = 0.28                 # 1 stud = 0.28 m [fuente: Roblox docs, ver blender-roblox]
WALL_M = (0.1, 0.2)           # rule 6 wall thickness [fuente: Ian London; WoLD; Level Design Book; Skyrim]
PLANE_TOL = 0.001
PARALLEL = 1.0 - 1e-6
DENSITY_TOL = 0.25            # +-25% across the kit [fuente: Ian London]


def piece_data(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    try:
        me.calc_loop_triangles()
        nv = len(me.vertices)
        co = np.empty(nv * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        mw = ob.matrix_world
        co = co.reshape(nv, 3).astype(np.float64) @ np.array(mw.to_3x3()).T + np.array(mw.translation)
        nt = len(me.loop_triangles)
        tv = np.empty(nt * 3, dtype=np.int64)
        me.loop_triangles.foreach_get("vertices", tv)
        tl = np.empty(nt * 3, dtype=np.int64)
        me.loop_triangles.foreach_get("loops", tl)
        tp = np.empty(nt, dtype=np.int64)
        me.loop_triangles.foreach_get("polygon_index", tp)
        d = {"co": co, "tris": tv.reshape(nt, 3), "tri_poly": tp, "n_polys": len(me.polygons)}
        d["tri_loops"] = tl.reshape(nt, 3)
        if me.uv_layers.active is not None:
            uv = np.empty(len(me.loops) * 2, dtype=np.float32)
            me.uv_layers.active.uv.foreach_get("vector", uv)
            d["uv"] = uv.reshape(-1, 2).astype(np.float64)
        return d
    finally:
        bpy.data.meshes.remove(me)


def face_planes(d):
    """Per polygon: normal, point, list of triangles (3x3)."""
    co, tris, tp = d["co"], d["tris"], d["tri_poly"]
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    n = np.cross(b - a, c - a)
    area = np.linalg.norm(n, axis=1)
    ok = area > 1e-12
    n[ok] /= area[ok][:, None]
    npoly = d["n_polys"]
    pn = np.zeros((npoly, 3))
    pp = np.zeros((npoly, 3))
    parea = np.zeros(npoly)
    for i in np.where(ok)[0]:
        p = tp[i]
        pn[p] += n[i] * area[i]
        parea[p] += area[i]
        pp[p] += (a[i] + b[i] + c[i]) / 3.0 * area[i]
    m = parea > 1e-12
    pn[m] /= np.linalg.norm(pn[m], axis=1)[:, None]
    pp[m] /= parea[m][:, None]
    return pn, pp, m, np.stack([a, b, c], axis=1)


def _proj_tri(tri, u, v):
    return np.stack([tri @ u, tri @ v], axis=1)


def tris_overlap_2d(t1, t2, eps=1e-6):
    """Strict (positive-area) overlap of two 2D triangles by SAT."""
    for t in (t1, t2):
        for i in range(3):
            e = t[(i + 1) % 3] - t[i]
            axis = np.array([-e[1], e[0]])
            nrm = np.linalg.norm(axis)
            if nrm < 1e-12:
                return False
            axis /= nrm
            p1, p2 = t1 @ axis, t2 @ axis
            if min(p1.max(), p2.max()) - max(p1.min(), p2.min()) <= eps:
                return False
    return True


def coplanar_pairs(da, db, max_checks=40000):
    """List of (face_a, face_b, dot) with coplanar positive-area overlap."""
    na, pa, ma, tra = face_planes(da)
    nb, pb, mb, trb = face_planes(db)
    dots = na @ nb.T
    cand = np.argwhere((np.abs(dots) >= PARALLEL) & ma[:, None] & mb[None, :])
    found, checks = {}, 0
    tp_a, tp_b = da["tri_poly"], db["tri_poly"]
    tri_by_a = {}
    for i, p in enumerate(tp_a):
        tri_by_a.setdefault(int(p), []).append(i)
    tri_by_b = {}
    for i, p in enumerate(tp_b):
        tri_by_b.setdefault(int(p), []).append(i)
    for fa, fb in cand:
        if abs(float(na[fa] @ (pb[fb] - pa[fa]))) >= PLANE_TOL:
            continue
        u = np.cross(na[fa], [0, 0, 1.0])
        if np.linalg.norm(u) < 1e-6:
            u = np.cross(na[fa], [1.0, 0, 0])
        u /= np.linalg.norm(u)
        v = np.cross(na[fa], u)
        hit = False
        for ia in tri_by_a.get(int(fa), []):
            ta = _proj_tri(tra[ia], u, v)
            for ib in tri_by_b.get(int(fb), []):
                checks += 1
                if checks > max_checks:
                    return list(found.values()), True
                if tris_overlap_2d(ta, _proj_tri(trb[ib], u, v)):
                    hit = True
                    break
            if hit:
                break
        if hit:
            found[(int(fa), int(fb))] = (int(fa), int(fb), float(dots[fa, fb]))
    return list(found.values()), False


def texel_density(d, tex, scale_div=1.0):
    if "uv" not in d:
        return None
    co, tris, tl = d["co"], d["tris"], d["tri_loops"]
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    area3 = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1) / (scale_div ** 2)
    uv = d["uv"]
    u0, u1, u2 = uv[tl[:, 0]], uv[tl[:, 1]], uv[tl[:, 2]]
    areauv = 0.5 * np.abs((u1[:, 0] - u0[:, 0]) * (u2[:, 1] - u0[:, 1]) - (u2[:, 0] - u0[:, 0]) * (u1[:, 1] - u0[:, 1]))
    ok = (area3 > 1e-12) & (areauv > 1e-12)
    if not ok.any():
        return None
    dens = np.sqrt(areauv[ok] * tex * tex / area3[ok])
    return float(np.median(dens)), float(dens.min()), float(dens.max())


def classify_pivot(origin, lo, hi, tol):
    c = (lo + hi) / 2.0
    at = lambda x, y: abs(x - y) <= tol  # noqa: E731
    if at(origin[2], lo[2]) and at(origin[0], c[0]) and at(origin[1], c[1]):
        return "bottom_center"
    if at(origin[2], lo[2]) and (at(origin[0], lo[0]) or at(origin[0], hi[0])) and (at(origin[1], lo[1]) or at(origin[1], hi[1])):
        return "corner" if (at(origin[0], lo[0]) and at(origin[1], lo[1])) else "corner_other"
    if at(origin[0], c[0]) and at(origin[1], c[1]) and at(origin[2], c[2]):
        return "center"
    return "other"


def audit(obs, unit, pivot, studs, tex):
    k = STUD_M if studs else 1.0
    tol = TOL_M / k
    half = unit / 2.0
    wall = (WALL_M[0] / k, WALL_M[1] / k)
    verdict, pieces, data = [], [], {}
    for ob in obs:
        d = piece_data(ob)
        data[ob.name] = d
        lo, hi = d["co"].min(axis=0), d["co"].max(axis=0)
        dims = hi - lo
        origin = np.array(ob.matrix_world.translation)
        cls = classify_pivot(origin, lo, hi, tol)
        ratios = dims / half
        off = np.abs(ratios - np.rint(ratios)) * half
        on_grid = (off <= tol) & (np.rint(ratios) >= 1)
        note = None
        if not on_grid.all():
            bad_ax = np.where(~on_grid)[0]
            if len(bad_ax) == 1 and wall[0] - tol <= dims[bad_ax[0]] <= wall[1] + tol:
                note = "espesor de muro %.3f en eje %s" % (dims[bad_ax[0]], "XYZ"[bad_ax[0]])
                on_grid = np.ones(3, dtype=bool)
        dens = texel_density(d, tex, 1.0)  # px per BU (px/m, or px/stud with --studs)
        pieces.append({"name": ob.name, "dims": [round(float(x), 4) for x in dims], "origin": [round(float(x), 4) for x in origin],
                       "on_grid": bool(on_grid.all()), "pivot_class": cls, "thin_wall": note,
                       "texel_px_per_unit": None if dens is None else [round(x, 1) for x in dens]})
        if not on_grid.all():
            axes = ", ".join("%s=%.4f (a %.4f del multiplo de %g)" % ("XYZ"[i], dims[i], off[i], half) for i in np.where(~on_grid)[0])
            verdict.append("ERROR [regla 6] '%s' fuera de rejilla (multiplos de unit/2 = %g, tol %.4f): %s" % (ob.name, half, tol, axes))
        elif note:
            verdict.append("INFO [regla 6] '%s': %s (0.1-0.2 m dentro de la huella)" % (ob.name, note))
        if cls != pivot:
            verdict.append("ERROR [regla 6] '%s' pivote '%s' pero el kit usa '%s': origen en %s, bbox min %s max %s"
                           % (ob.name, cls, pivot, [round(float(x), 3) for x in origin],
                              [round(float(x), 3) for x in lo], [round(float(x), 3) for x in hi]))
    classes = sorted({p["pivot_class"] for p in pieces})
    if len(classes) > 1:
        verdict.append("ERROR [regla 6] convencion de pivote mezclada en el kit: %s" % {
            c: [p["name"] for p in pieces if p["pivot_class"] == c] for c in classes})
    # coplanar overlaps
    cop = []
    for i in range(len(obs)):
        for j in range(i + 1, len(obs)):
            A, B = data[obs[i].name], data[obs[j].name]
            la, ha = A["co"].min(axis=0), A["co"].max(axis=0)
            lb, hb = B["co"].min(axis=0), B["co"].max(axis=0)
            if (la > hb + PLANE_TOL).any() or (lb > ha + PLANE_TOL).any():
                continue
            hits, trunc = coplanar_pairs(A, B)
            same = [h for h in hits if h[2] > 0]
            opp = [h for h in hits if h[2] < 0]
            if same or opp:
                cop.append({"a": obs[i].name, "b": obs[j].name, "same_direction": len(same), "opposed": len(opp)})
            if same:
                verdict.append("ERROR [regla 6] '%s' y '%s': %d cara(s) coplanar(es) solapadas con la misma normal (z-fighting)"
                               % (obs[i].name, obs[j].name, len(same)))
            if opp:
                verdict.append("INFO [regla 6] '%s' y '%s': %d cara(s) opuestas en contacto (caras internas ocultas, normal entre piezas contiguas)"
                               % (obs[i].name, obs[j].name, len(opp)))
            if trunc:
                verdict.append("WARN [regla 6] '%s'/'%s': limite de comprobaciones alcanzado, resultado parcial" % (obs[i].name, obs[j].name))
    # texel density
    meds = [p["texel_px_per_unit"][0] for p in pieces if p["texel_px_per_unit"]]
    kit_med = float(np.median(meds)) if meds else None
    if kit_med:
        for p in pieces:
            if p["texel_px_per_unit"]:
                dev = p["texel_px_per_unit"][0] / kit_med - 1.0
                p["density_dev_pct"] = round(100 * dev, 1)
                if abs(dev) > DENSITY_TOL:
                    verdict.append("WARN [regla 6] '%s' densidad %.0f px/%s (%+.0f%% frente a la mediana del kit %.0f; limite +-25%%)"
                                   % (p["name"], p["texel_px_per_unit"][0], "stud" if studs else "m", 100 * dev, kit_med))
    else:
        verdict.append("INFO [regla 6] sin UVs en ninguna pieza: no se mide la densidad de texel")
    errors = [v for v in verdict if v.startswith("ERROR")]
    flagged = sorted({p["name"] for p in pieces if not p["on_grid"] or p["pivot_class"] != pivot} |
                     {c["a"] for c in cop if c["same_direction"]} | {c["b"] for c in cop if c["same_direction"]} |
                     {p["name"] for p in pieces if abs(p.get("density_dev_pct", 0)) > 100 * DENSITY_TOL})
    return {"ok": not errors, "unit": unit, "half_unit": half, "pivot": pivot, "studs": studs, "tol": round(tol, 5),
            "pieces": pieces, "kit_texel_median": None if kit_med is None else round(kit_med, 1),
            "coplanar": cop, "flagged_pieces": flagged, "verdict": verdict}


# ----------------------------------------------------------------------------- demo
def make_piece(name, loc, dims, pivot="bottom_center", k=0.5):
    """Box with box-projected UVs (k UV units per metre) and the requested pivot."""
    w, d, h = dims
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = (v.co.x * w, v.co.y * d, v.co.z * h)
    if pivot == "bottom_center":
        off = (0, 0, h / 2)
    elif pivot == "corner":
        off = (w / 2, d / 2, h / 2)
    else:
        off = (0, 0, 0)
    for v in bm.verts:
        v.co = (v.co.x + off[0], v.co.y + off[1], v.co.z + off[2])
    uvl = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        n = f.normal
        ax = int(np.argmax(np.abs([n.x, n.y, n.z])))
        i, j = [(1, 2), (0, 2), (0, 1)][ax]
        for l in f.loops:
            c = l.vert.co
            l[uvl].uv = (c[i] * k, c[j] * k)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.location = loc
    return ob


def build_demo(kind):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    obs = [make_piece("good_block_2x2x2", (0, 0, 0), (2, 2, 2)),
           make_piece("good_block_4x2x2", (3, 0, 0), (4, 2, 2)),
           make_piece("good_wall_2x0.2x3", (0, 6, 0), (2, 0.2, 3)),
           make_piece("bad_offgrid_2.3x2x2", (0, 10, 0), (2.3, 2, 2)),
           make_piece("bad_pivot_center", (0, 14, 1), (2, 2, 2), pivot="center")]
    if kind == "adversarial":
        obs += [make_piece("bad_zfight_slab", (0, 0, 0), (2, 2, 1)),
                make_piece("bad_density_2x", (10, 0, 0), (2, 2, 2), k=1.0),
                make_piece("corner_pivot_piece", (14, 0, 0), (2, 2, 2), pivot="corner")]
        # corner_pivot_piece: local verts span x,y in [0,2] with origin at the min corner
    return obs


def run(objs=None, unit=2.0, pivot="bottom_center", studs=False, tex=1024, demo=None, **_):
    bx.object_mode()
    if demo:
        obs = build_demo(demo)
    else:
        if not objs:
            raise ValueError("pass --objs A B ... or --demo")
        obs = bx.objects(objs)
    if unit <= 0:
        raise ValueError("--unit must be > 0")
    res = audit(obs, unit, pivot, studs, tex)
    res["tex"] = tex
    return res


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--objs", nargs="*", default=None)
    p.add_argument("--unit", type=float, default=2.0)
    p.add_argument("--pivot", choices=["bottom_center", "corner"], default="bottom_center")
    p.add_argument("--studs", action="store_true")
    p.add_argument("--tex", type=int, default=1024)
    p.add_argument("--demo", nargs="?", const="clean", choices=["clean", "adversarial"])
    bx.cli(run, p)
