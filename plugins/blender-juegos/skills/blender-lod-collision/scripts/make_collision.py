"""Collision meshes: box, convex hull (<= max tris, re-hulled from a decimated SOURCE) or per-part hulls.

Usage:
  blender -b f.blend -P make_collision.py -- --obj Rock --mode box|hull|hulls --engine unreal|unity|godot
        [--max-tris 255] [--oriented] [--split N] [--max-hulls 20] [--min-detail 0.025]
  blender -b --factory-startup -P make_collision.py -- --demo
Works on the EVALUATED source in world space and creates wire collision objects (identity transform, no UVs, no
materials, hidden in render) in the source's collection, named per engine:
  unreal: UBX_<Mesh>_00 (box) / UCX_<Mesh>_00.. (convex)  [fuente: Unreal FBX pipeline]
  godot:  <Mesh>-convcolonly (proxy mesh removed at import, a StaticBody3D with a convex shape stays; a mesh box becomes a
          convex hull; several pieces are named <Mesh>_NN-convcolonly)  [fuente: Godot node customization; not run in Godot]
  unity:  <Mesh>_collision (no official suffix exists: you assign the mesh to a MeshCollider)  [consenso]
Modes (rule 5-7):
- box: axis-aligned bbox, or the PCA-oriented box with --oriented.
- hull: bmesh.ops.convex_hull of the source verts. If it has more than --max-tris triangles, the SOURCE is decimated
  (Collapse, triangulated) to a lower ratio and re-hulled, iterating (ratio x0.93) until <= max tris; the hull itself
  is never decimated because that breaks convexity (lab M4: 3-40 mm violations). The iterations are listed.
- hulls: one hull per loose part (each <= max tris); with --split N and a single part, the part is cut into N slabs
  along its longest axis (a rough decomposition, overlap-free by construction but not optimal).
- Loose parts smaller than --min-detail (default 0.025, scene units = m) are left out of the collision (Valve: no
  detail under ~1 inch).
Per collision object: tris, verts, convex (every source-hull vertex on or behind every face plane, tolerance
1e-5 x diagonal, lab M4) and max_plane_violation, over-volume % vs the source (closed sources only),
uncovered_max_pct = how far an ORIGINAL vertex pokes outside the final hull (% of the diagonal; > 0 after iterating
means the hull no longer encloses the original). Warnings: non-uniform scale with a box (UBX fails), a ".001" name
suffix (UCX_ name must equal the render mesh name), > --max-hulls hulls (Source default 20), hull verts > 16 (Unreal
Auto Convex reference), no-op boxes.
Python: import make_collision; make_collision.run(obj="Rock", mode="hull", engine="unreal")
"""
import math
import os
import re
import sys

import bmesh
import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

UNITY_MAX_TRIS = 255   # [fuente: Unity MeshCollider] convex mesh colliders are limited to 255 triangles
UNREAL_HULL_VERTS = 16  # [fuente: Unreal Auto Convex] example Max Hull Verts
SOURCE_MAX_HULLS = 20   # [fuente: Valve] $maxconvexpieces default
MIN_DETAIL = 0.025      # [fuente: Valve] ~1 inch
CONVEX_TOL_REL = 1e-5   # x bbox diagonal; lab M4 violations from decimating a hull were 8e-4..1e-2 of the diagonal
PREFIX = {"unreal": ("UBX_%s_%02d", "UCX_%s_%02d"), "godot": ("%s-convcolonly", "%s-convcolonly"),
          "unity": ("%s_collision", "%s_collision")}


def eval_world(ob):
    eo = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = bpy.data.meshes.new_from_object(eo)
    me.calc_loop_triangles()
    nv = len(me.vertices)
    co = np.empty(nv * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    tr = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", tr)
    bpy.data.meshes.remove(me)
    mw = np.array(ob.matrix_world)
    co = co.reshape(nv, 3).astype(np.float64) @ mw[:3, :3].T + mw[:3, 3]
    tr = tr.reshape(-1, 3)
    if np.linalg.det(mw[:3, :3]) < 0:
        tr = tr[:, [0, 2, 1]]
    return co, tr


def labels(nv, tr):
    lab = np.arange(nv)
    if len(tr) == 0:
        return lab
    a = np.concatenate([tr[:, 0], tr[:, 1], tr[:, 2]])
    b = np.concatenate([tr[:, 1], tr[:, 2], tr[:, 0]])
    for _ in range(10000):
        m = np.minimum(lab[a], lab[b])
        new = lab.copy()
        np.minimum.at(new, a, m)
        np.minimum.at(new, b, m)
        new = new[new]
        if np.array_equal(new, lab):
            break
        lab = new
    return lab


def signed_volume(co, tris):
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def is_closed(tris):
    e = np.sort(np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]), axis=1)
    _, cnt = np.unique(e, axis=0, return_counts=True)
    return bool((cnt == 2).all())


def compact(co, tris):
    used = np.unique(tris)
    remap = -np.ones(len(co), dtype=np.int64)
    remap[used] = np.arange(len(used))
    return co[used], remap[tris]


def hull_arrays(pts):
    """Triangulated convex hull of a point set (bmesh.ops.convex_hull) -> (co, tris)."""
    bm = bmesh.new()
    for p in pts:
        bm.verts.new(p)
    bmesh.ops.convex_hull(bm, input=list(bm.verts), use_existing_faces=False)
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    if not bm.faces:
        bm.free()
        raise ValueError("degenerate hull (coplanar or too few points)")
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.verts.ensure_lookup_table()
    co = np.array([v.co[:] for v in bm.verts])
    tris = np.array([[v.index for v in f.verts] for f in bm.faces], dtype=np.int64)
    bm.free()
    return co, tris


def convexity(co, tris):
    """Lab M4: largest signed distance of any vertex in front of any face plane (m)."""
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    n = np.cross(b - a, c - a)
    ln = np.linalg.norm(n, axis=1)
    ok = ln > 1e-14
    n, a = n[ok] / ln[ok][:, None], a[ok]
    if signed_volume(co, tris) < 0:
        n = -n
    return max(float(((co - a[i]) @ n[i]).max()) for i in range(len(n)))


def outside_dist(pts, co, tris):
    """Max distance of pts in front of any hull face plane (> 0 = pokes outside the hull)."""
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    n = np.cross(b - a, c - a)
    ln = np.linalg.norm(n, axis=1)
    ok = ln > 1e-14
    n, a = n[ok] / ln[ok][:, None], a[ok]
    if signed_volume(co, tris) < 0:
        n = -n
    if len(pts) > 4000:
        pts = pts[np.random.default_rng(1).choice(len(pts), 4000, replace=False)]
    return float(((pts[:, None, :] - a[None]) * n[None]).sum(-1).max(axis=1).max())  # (P,F) planes, worst face per pt


def decimate_arrays(co, tris, ratio):
    me = bpy.data.meshes.new("_col_tmp")
    me.from_pydata(co.tolist(), [], tris.tolist())
    me.update()
    ob = bpy.data.objects.new("_col_tmp", me)
    bpy.context.collection.objects.link(ob)
    m = ob.modifiers.new("dec", "DECIMATE")
    m.decimate_type = "COLLAPSE"
    m.ratio = ratio
    m.use_collapse_triangulate = True
    res = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    res.calc_loop_triangles()
    nv = len(res.vertices)
    rc = np.empty(nv * 3, dtype=np.float32)
    res.vertices.foreach_get("co", rc)
    rt = np.empty(len(res.loop_triangles) * 3, dtype=np.int64)
    res.loop_triangles.foreach_get("vertices", rt)
    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.meshes.remove(me)
    bpy.data.meshes.remove(res)
    return rc.reshape(nv, 3).astype(np.float64), rt.reshape(-1, 3)


def hull_under_limit(co, tris, max_tris, log):
    """Hull of the source; while > max_tris decimate the SOURCE (never the hull) and re-hull."""
    hc, ht = hull_arrays(co[np.unique(tris)])
    log.append({"stage": "raw hull", "source_tris": len(tris), "hull_tris": len(ht), "hull_verts": len(hc)})
    if len(ht) <= max_tris:
        return hc, ht
    ratio = min(0.98, max_tris / max(len(tris), 1))
    for _ in range(80):
        dc, dt = decimate_arrays(co, tris, ratio)
        hc, ht = hull_arrays(dc[np.unique(dt)])
        log.append({"stage": "decimate source + re-hull", "ratio": round(ratio, 4), "source_tris": len(dt),
                    "hull_tris": len(ht), "hull_verts": len(hc)})
        if len(ht) <= max_tris:
            return hc, ht
        ratio *= 0.93
    raise RuntimeError("could not get the hull under %d tris" % max_tris)


def box_arrays(co, oriented):
    if oriented:
        c = co.mean(axis=0)
        w, vec = np.linalg.eigh(np.cov((co - c).T))
        vec = vec[:, ::-1]
        if np.linalg.det(vec) < 0:
            vec[:, 2] *= -1
        p = (co - c) @ vec
        mn, mx = p.min(axis=0), p.max(axis=0)
        corners = np.array([[x, y, z] for x in (mn[0], mx[0]) for y in (mn[1], mx[1]) for z in (mn[2], mx[2])]) @ vec.T + c
    else:
        mn, mx = co.min(axis=0), co.max(axis=0)
        corners = np.array([[x, y, z] for x in (mn[0], mx[0]) for y in (mn[1], mx[1]) for z in (mn[2], mx[2])])
    return hull_arrays(corners)


def make_obj(name, co, tris, collection):
    old = bpy.data.objects.get(name)
    if old is not None:  # re-running replaces the previous collision object instead of creating NAME.001
        old_me = old.data
        bpy.data.objects.remove(old, do_unlink=True)
        if old_me.users == 0:
            bpy.data.meshes.remove(old_me)
    me = bpy.data.meshes.new(name)
    me.from_pydata(co.tolist(), [], tris.tolist())
    me.update()
    ob = bpy.data.objects.new(name, me)
    collection.objects.link(ob)
    ob.display_type = "WIRE"
    ob.hide_render = True
    return ob


def slabs(co, tris, n):
    ext = np.ptp(co, axis=0)
    ax = int(np.argmax(ext))
    cen = co[tris].mean(axis=1)[:, ax]
    edges = np.linspace(cen.min(), cen.max() + 1e-9, n + 1)
    idx = np.clip(np.searchsorted(edges, cen, side="right") - 1, 0, n - 1)
    return [tris[idx == i] for i in range(n) if (idx == i).any()]


def run(obj=None, mode="hull", engine="unreal", max_tris=UNITY_MAX_TRIS, oriented=False, split=1, max_hulls=SOURCE_MAX_HULLS,
        min_detail=MIN_DETAIL, demo=False, **_):
    if demo:
        return _demo()
    src = bx.objects([obj] if isinstance(obj, str) else obj)[0]
    co, tr = eval_world(src)
    diag = float(np.linalg.norm(co.max(axis=0) - co.min(axis=0)))
    lab = labels(len(co), tr)
    parts, ignored = [], []
    for L in np.unique(lab[np.unique(tr)]):
        pt = tr[lab[tr[:, 0]] == L]
        size = float(np.ptp(co[np.unique(pt)], axis=0).max())
        (ignored if size < min_detail and len(np.unique(lab[np.unique(tr)])) > 1 else parts).append((pt, size))
    parts = [p for p, _ in parts]
    out = {"ok": True, "source": src.name, "mode": mode, "engine": engine, "max_tris": max_tris, "bbox_diag_m": round(diag, 4),
           "source_tris": len(tr), "loose_parts": len(parts) + len(ignored),
           "ignored_small_parts": [{"size_m": round(s, 4)} for _, s in ignored], "collision": [], "iterations": [], "verdict": []}
    if not parts:
        raise ValueError("every loose part is smaller than --min-detail")
    v = out["verdict"]
    if re.search(r"\.\d{3}$", src.name):
        v.append("[regla 7] source name '%s' ends with a Blender .001 suffix: the UCX_ name must equal the render mesh name" % src.name)
    sc = src.scale
    if mode == "box" and (abs(sc.x - sc.y) > 1e-4 or abs(sc.y - sc.z) > 1e-4) and engine == "unreal":
        v.append("[regla 7] non-uniform scale %s: Unreal UBX/USP fail with it; apply scale or use a hull (UCX)" % (tuple(round(x, 3) for x in sc),))
    keep = np.concatenate(parts)
    base = src.name
    groups = []
    if mode == "box":
        groups = [keep]
    elif mode == "hull":
        groups = [keep]
    elif mode == "hulls":
        groups = parts if len(parts) > 1 or split <= 1 else slabs(co, parts[0], split)
        if len(groups) > max_hulls:
            v.append("[regla 5] %d hulls > %d (Source default $maxconvexpieces): merge parts or use fewer" % (len(groups), max_hulls))
    else:
        raise ValueError("mode must be box|hull|hulls")
    nboxname, nhullname = PREFIX[engine]
    full_vol = sum(signed_volume(co, p) for p in parts if is_closed(p))
    all_closed = all(is_closed(p) for p in parts)
    coll = src.users_collection[0] if src.users_collection else bpy.context.scene.collection
    tot_vol, tot_tris = 0.0, 0
    for i, g in enumerate(groups):
        log = []
        if mode == "box":
            hc, ht = box_arrays(co[np.unique(g)], oriented)
            log.append({"stage": "oriented box" if oriented else "aabb"})
        else:
            hc, ht = hull_under_limit(co, g, max_tris, log)
        name = (nboxname % (base, i) if engine == "unreal" else nboxname % base) if mode == "box" else \
               (nhullname % (base, i) if engine == "unreal" else nhullname % base)
        if engine == "godot" and len(groups) > 1:
            name = "%s_%02d-convcolonly" % (base, i)
        elif engine == "unity" and len(groups) > 1:
            name = "%s_collision_%02d" % (base, i)
        viol = convexity(hc, ht)
        tol = CONVEX_TOL_REL * diag
        vol = abs(signed_volume(hc, ht))
        tot_vol += vol
        tot_tris += len(ht)
        unc = outside_dist(co[np.unique(g)], hc, ht)
        ob = make_obj(name, hc, ht, coll)
        rec = {"name": ob.name, "tris": len(ht), "verts": len(hc), "convex": viol <= tol, "max_plane_violation_m": round(viol, 7),
               "uncovered_max_pct": round(max(unc, 0.0) / diag * 100, 4)}
        out["collision"].append(rec)
        if mode != "box":
            out["iterations"] += log
        if len(ht) > max_tris and mode != "box":
            v.append("[regla 5] %s has %d tris > %d" % (ob.name, len(ht), max_tris))
        if mode != "box" and len(hc) > UNREAL_HULL_VERTS and engine == "unreal":
            v.append("[regla 5] %s has %d verts > ~%d (Unreal Auto Convex reference): simplify the source or split the hull" % (ob.name, len(hc), UNREAL_HULL_VERTS))
        if viol > tol:
            v.append("[regla 6] %s is NOT convex (violation %.2e m)" % (ob.name, viol))
        if rec["uncovered_max_pct"] > 0.5:
            v.append("[regla 6] %s: an original vertex pokes %.2f%% of the diagonal outside the hull (decimated source)" % (ob.name, rec["uncovered_max_pct"]))
    if all_closed and full_vol > 1e-12:
        out["over_volume_pct"] = round((tot_vol - abs(full_vol)) / abs(full_vol) * 100, 2)
        v.append("[regla 6] collision volume vs source: %+.1f%%" % out["over_volume_pct"])
    else:
        out["over_volume_pct"] = None
    out["total_tris"] = tot_tris
    out["ok"] = all(c["convex"] for c in out["collision"]) and (mode == "box" or all(c["tris"] <= max_tris for c in out["collision"]))
    out["engine_note"] = {"unreal": "UBX_/UCX_<Mesh>_NN; name identical to the render mesh; hulls should not intersect [fuente: Unreal FBX pipeline]",
                          "godot": "-convcolonly drops the proxy mesh and keeps a convex StaticBody3D; use -convcol on the RENDER mesh to let Godot hull it; -col/-colonly make a slow trimesh; Box/Sphere come from empties with -colonly (suffix case-insensitive, keep lowercase) [fuente: Godot docs; not run in Godot]",
                          "unity": "assign the mesh to a MeshCollider with Convex on (<= 255 tris); no suffix convention exists"}[engine]
    return out


# --- demo -----------------------------------------------------------------------------------------------
def _add(name, bm, loc=(0, 0, 0), scale=(1, 1, 1)):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    ob.scale = scale
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _rock():
    from mathutils import Vector, noise
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)
    offs = Vector((12.3, 4.5, 7.8))
    for v in bm.verts:
        p = v.co.copy()
        v.co = p * (1.0 + 0.35 * noise.fractal(p * 1.6 + offs, 1.0, 2.0, 4))
    return bm


def _slim(r):
    r = dict(r)
    r["iterations"] = [dict(i) for i in r["iterations"]]
    return r


def _demo():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    res = {"ok": True, "cases": {}}
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
    _add("Ball", bm)
    res["cases"]["sphere_32x16_hull_unity"] = run(obj="Ball", mode="hull", engine="unity", max_tris=255)  # iterate path
    _add("Rock", _rock())
    res["cases"]["rock_hull_unreal"] = run(obj="Rock", mode="hull", engine="unreal")
    res["cases"]["rock_box_oriented_godot"] = run(obj="Rock", mode="box", engine="godot", oriented=True)
    # a prop of 2 blocks + a tiny bolt (under 2.5 cm) -> hulls per part, the bolt left out
    bm = bmesh.new()
    for loc, size in (((0, 0, 0), (2, 1, 1)), ((3, 0, 0), (1, 1, 2)), ((0.0, 0.0, 1.2), (0.01, 0.01, 0.01))):
        r = bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=size, verts=r["verts"])
        bmesh.ops.translate(bm, vec=loc, verts=r["verts"])
    _add("Prop", bm)
    res["cases"]["prop_hulls_unreal"] = run(obj="Prop", mode="hulls", engine="unreal")
    # adversarial: non-uniform scale + .001 name for a box on Unreal; hull limited to 40 tris on the rock
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    _add("Crate.001", bm, loc=(8, 0, 0), scale=(1, 2, 1))
    bpy.context.view_layer.update()
    res["cases"]["crate_box_unreal_adversarial"] = run(obj="Crate.001", mode="box", engine="unreal")
    res["cases"]["rock_hull_max40_adversarial"] = run(obj="Rock", mode="hull", engine="unreal", max_tris=40)
    # adversarial for the convexity check itself: decimate the HULL (what the skill forbids) and the check must fire
    ball_co, ball_tr = eval_world(bpy.data.objects["Ball"])
    hc, ht = hull_arrays(ball_co)
    dc, dt = decimate_arrays(hc, ht, 255 / len(ht))
    dtol = CONVEX_TOL_REL * float(np.linalg.norm(hc.max(axis=0) - hc.min(axis=0)))
    viol = convexity(dc, dt)
    res["cases"]["decimating_the_hull_itself_adversarial"] = {
        "tris": len(dt), "max_plane_violation_m": round(viol, 5), "tolerance_m": dtol, "convex": viol <= dtol,
        "note": "[regla 6] [medido: lab M4] decimating the hull breaks convexity; the check must report convex=false"}
    ts = bmesh.new(); bmesh.ops.create_uvsphere(ts, u_segments=16, v_segments=8, radius=1.0)
    _add("Tall", ts, loc=(0, 6, 0), scale=(1, 1, 1))
    res["cases"]["single_part_split_3_slabs"] = run(obj="Tall", mode="hulls", engine="godot", split=3)
    res["objects_after"] = sorted(o.name for o in bpy.data.objects)
    return res


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", default=None)
    p.add_argument("--mode", default="hull", choices=["box", "hull", "hulls"])
    p.add_argument("--engine", default="unreal", choices=["unreal", "unity", "godot"])
    p.add_argument("--max-tris", dest="max_tris", type=int, default=UNITY_MAX_TRIS)
    p.add_argument("--oriented", action="store_true")
    p.add_argument("--split", type=int, default=1)
    p.add_argument("--max-hulls", dest="max_hulls", type=int, default=SOURCE_MAX_HULLS)
    p.add_argument("--min-detail", dest="min_detail", type=float, default=MIN_DETAIL)
    p.add_argument("--demo", action="store_true")
    bx.cli(run, p)
