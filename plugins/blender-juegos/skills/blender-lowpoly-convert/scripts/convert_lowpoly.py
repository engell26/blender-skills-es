"""Convert a dense model (sculpt, scan, store model) into a low-poly game mesh and MEASURE the result against the source.

Usage:
  blender -b f.blend -P convert_lowpoly.py -- --obj Dense [--budget N | --auto] [--method collapse|planar|voxel]
        [--symmetry X|Y|Z] [--normals auto|flat|sba30|wn50] [--color auto|none] [--k N] [--de-target 5]
        [--atlas out.png] [--screen-px 100] [--apply]
  blender -b --factory-startup -P convert_lowpoly.py -- --demo [clean|adversarial]
Creates <src>_LP in the source's collection with the source's matrix_world; the source is never touched (the work
runs on a copy of its EVALUATED mesh). Steps, each reported in the JSON:
 1 cleanup (rule 1): merge by distance 1e-5*D, loose verts/edges removed, normals recalculated outward; counts of pieces,
   boundary / non-manifold edges, n-gons, materials, unapplied scale. Holes are reported, never filled.
 2 budget (rules 2, 3): --budget N lands within +-5 % of N tris (up to 4 ratio iterations); --auto bisects log(budget)
   in 150..20000 for the MINIMUM that gives Hausdorff max <= 100/screen_px % of D and IoU >= 0.97 in 3 views (fast
   metrics 10k samples / grid 192 while searching, full ones at the end, <= 10 evaluations). Nothing passes at 20000:
   ERROR [regla 3] and the 20000 result is delivered. > 20000 tris: WARN [regla 9] (Roblox decimates to 20,000).
 3 method (rule 4): collapse = Decimate COLLAPSE (triangulate on); planar = angle bisection (ERROR [regla 4] with the floor
   reached if it cannot get to the budget); voxel = voxel remesh ~4x budget then COLLAPSE. The result is always triangles.
 4 symmetry (rule 5): --symmetry measures the source asymmetry (mean distance source -> mirrored source about the object
   origin, % of D). > 0.05 %: WARN [regla 5], symmetry off. Else Decimate use_symmetry (collapse stages only).
 5 normals (rule 7): auto tries flat, Smooth by Angle 30 and Weighted Normal (FACE_AREA, 50, keep_sharp over SbA30) and
   keeps the lowest mean normal_dev_deg versus the source; or the one requested. Never Data Transfer.
 6 colour (rule 8): per-face colour = source colour (compare_source.surface_color) at the source point nearest to each face
   centroid, k-means in Lab (seed fixed, 20 iters, area weighted). --k N, else the smallest k in {4,8,16,32,64} with
   mean dE76 <= --de-target (else 64 + WARN: bake a texture). Written as CORNER/BYTE_COLOR 'LP_Color' (active).
 7 atlas (rules 8, 9): --atlas out.png calls palette_atlas.run(source="face_colors") of blender-lowpoly-style.
 8 output: metrics = compare_source.compare (same dict), verdict (ERROR|WARN|INFO [regla N]), INFO [regla 11] when the
   source is rigged (decimation does not keep joint loops).
Persistence: the low is always baked (no live modifier). Like make_lods.py (whose --apply only bakes and whose CLI saves
nothing), the session is not written by itself; --apply here calls bpy.ops.wm.save_mainfile() when the .blend has a path.
Python: import convert_lowpoly; convert_lowpoly.run(obj="Dense", auto=True, color="auto")
"""
import importlib.util
import math
import os
import sys
import tempfile

import bmesh
import bpy
import numpy as np
from mathutils import Vector, noise
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bpyx as bx  # noqa: E402
import compare_source as cs  # noqa: E402

BUDGET_MIN, BUDGET_MAX = 150, 20000      # auto search range; Roblox decimates above 20000 tris [rule 9]
MAX_EVALS = 10
ASYM_MAX_PCT = 0.05                       # rule 5 threshold
K_LADDER = (2, 4, 8, 16, 32, 64)
NORMAL_VARIANTS = ["flat", "sba30", "wn50"]


# --------------------------------------------------------------------------- mesh utilities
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


def mesh_area(me):
    md = cs.MD(me, np.eye(4), bvh=False)
    return float(md.tri_area().sum())


def local_diag(me):
    co = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    return float(np.linalg.norm(co.max(0) - co.min(0)))


# --------------------------------------------------------------------------- 1 cleanup
def clean_copy(src_me, ob):
    """Cleaned, triangulated COPY of the evaluated source mesh + counts. The source is never modified."""
    me = src_me.copy()
    bm = bmesh.new()
    bm.from_mesh(me)
    dl = local_diag(me)
    v0 = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-5 * dl)
    merged = v0 - len(bm.verts)
    loose_e = [e for e in bm.edges if not e.link_faces]
    if loose_e:
        bmesh.ops.delete(bm, geom=loose_e, context="EDGES")
    loose_v = [v for v in bm.verts if not v.link_edges]
    if loose_v:
        bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.verts.ensure_lookup_table()
    # connected pieces (vertex flood fill)
    seen, pieces = set(), 0
    for v in bm.verts:
        if v.index in seen:
            continue
        pieces += 1
        stack = [v]
        seen.add(v.index)
        while stack:
            cur = stack.pop()
            for e in cur.link_edges:
                o = e.other_vert(cur)
                if o.index not in seen:
                    seen.add(o.index)
                    stack.append(o)
    boundary = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    nonmanifold = sum(1 for e in bm.edges if len(e.link_faces) > 2)
    ngons = sum(1 for f in bm.faces if len(f.verts) > 4)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bm.to_mesh(me)
    bm.free()
    mats = [s.material for s in ob.material_slots if s.material]
    counts = {"merged_verts": merged, "loose_edges_removed": len(loose_e), "loose_verts_removed": len(loose_v),
              "pieces": pieces, "boundary_edges": boundary, "nonmanifold_edges": nonmanifold, "ngons": ngons,
              "materials": len({m.name for m in mats}), "scale": [round(float(s), 4) for s in ob.scale],
              "tris": tri_count(me)}
    return me, counts


def tri_count(me):
    return cs.tri_count(me)


# --------------------------------------------------------------------------- 3 methods
def voxel_remesh_mesh(me, size):
    m = me.copy()
    m.remesh_voxel_size = size
    o = cs.temp_object(m, "vox")
    bpy.context.view_layer.update()  # new objects are not in the view layer until it is updated
    bx.select_only([o])
    bpy.ops.object.voxel_remesh()
    out = o.data
    cs.drop_object(o)
    return out


def planar_to(me, target, tol=0.05):
    """PLANAR (DISSOLVE) with the angle by bisection. Returns (mesh, info); info['reached'] False when the
    closest result is outside +-tol (the mesh returned is then the closest one, 'floor_tris' says how far)."""
    def go(a):
        r = cs.decimate_mesh(me, decimate_type="DISSOLVE", angle_limit=a, delimit=set(), use_dissolve_boundaries=False)
        return r, tri_count(r)
    hi = math.pi
    r, n = go(hi)
    if n > target * (1 + tol):
        return r, {"reached": False, "angle_deg": 180.0, "floor_tris": n}
    best, best_n, best_a = r, n, hi
    lo = 0.0
    for _ in range(14):
        mid = 0.5 * (lo + hi)
        r, n = go(mid)
        if abs(n - target) < abs(best_n - target):
            cs.free_mesh(best)
            best, best_n, best_a = r, n, mid
        else:
            cs.free_mesh(r)
        if n > target:
            lo = mid
        else:
            hi = mid
        if abs(best_n - target) / target <= 0.02:
            break
    return best, {"reached": abs(best_n - target) / target <= tol, "angle_deg": round(math.degrees(best_a), 2),
                  "floor_tris": best_n}


def make_low(clean, method, target, symmetry):
    """(low mesh, info) with about `target` triangles. Always triangles."""
    if method == "collapse":
        low, info = cs.collapse_to(clean, target, symmetry=symmetry)
        info["reached"] = abs(tri_count(low) - target) / target <= 0.05
    elif method == "planar":
        low, info = planar_to(clean, target)
        triangulate_me(low)
    elif method == "voxel":
        vs = math.sqrt(2.0 * mesh_area(clean) / (4.0 * target))
        vm = voxel_remesh_mesh(clean, vs)
        triangulate_me(vm)
        low, info = cs.collapse_to(vm, target, symmetry=symmetry)
        info.update({"voxel_size": round(vs, 6), "voxel_tris": tri_count(vm),
                     "reached": abs(tri_count(low) - target) / target <= 0.05})
        cs.free_mesh(vm)
    else:
        raise ValueError("method must be collapse|planar|voxel")
    return low, info


# --------------------------------------------------------------------------- 2 budget
def search_budget(clean, ref_fast, mw, method, symmetry, tol, hi_cap):
    """Minimum budget in [150, min(20000, hi_cap)] that passes rule 3 (bisection on log(budget))."""
    evals = []
    meshes = {}

    def ev(b):
        low, info = make_low(clean, method, b, symmetry)
        m = cs.compare(ref_fast, low, mw)
        ok = cs.pass_fast(m, tol)
        evals.append({"budget": b, "tris": m["tris_low"], "haus_max_pct": round(m["haus_max_pct"], 4),
                      "iou_min": round(min(m["iou_front"], m["iou_side"], m["iou_top"]), 4), "ok": bool(ok)})
        meshes[b] = (low, info)
        return ok

    def keep_only(keep):
        for b in list(meshes):
            if b not in keep:
                cs.free_mesh(meshes.pop(b)[0])

    hi = max(BUDGET_MIN, min(BUDGET_MAX, hi_cap))
    if not ev(hi):
        keep_only({hi})
        return hi, meshes[hi], evals, False
    best = hi
    lo = BUDGET_MIN
    if lo < hi:
        if ev(lo):
            keep_only({lo})
            return lo, meshes[lo], evals, True
        while len(evals) < MAX_EVALS and hi / lo > 1.06:
            mid = int(round(math.sqrt(lo * hi)))
            if mid in meshes or mid <= lo or mid >= hi:
                break
            if ev(mid):
                hi = best = mid
            else:
                lo = mid
            keep_only({best})
    keep_only({best})
    return best, meshes[best], evals, True


# --------------------------------------------------------------------------- 4 symmetry
def asymmetry_pct(src_me, axis, n=10000):
    """Mean distance from the source samples to the source mirrored about the object origin on `axis`, % of D."""
    md = cs.MD(src_me, np.eye(4), bvh=False)
    _, _, pts = cs.sample_tris(md, n, np.random.default_rng(99))
    ax = "XYZ".index(axis)
    mir = md.co.copy()
    mir[:, ax] *= -1.0
    tree = BVHTree.FromPolygons(mir.tolist(), md.tris.tolist(), all_triangles=True)
    d = np.array([tree.find_nearest(Vector(p))[3] for p in pts])
    diag = float(np.linalg.norm(md.co.max(0) - md.co.min(0)))
    return float(100.0 * d.mean() / diag)


# --------------------------------------------------------------------------- 5 normals
def normals_variant(low_me, variant):
    me = low_me.copy()
    if variant == "flat":
        me.shade_flat()
        return me
    shade_angle(me, 30.0)
    if variant == "sba30":
        return me
    if variant == "wn50":
        ob = cs.temp_object(me, "nv")
        try:
            m = ob.modifiers.new("wn", "WEIGHTED_NORMAL")
            m.mode = "FACE_AREA"
            m.weight = 50
            m.keep_sharp = True
            out = cs.eval_mesh(ob)
        finally:
            cs.drop_object(ob)
            cs.free_mesh(me)
        return out
    raise ValueError("normals must be auto|flat|sba30|wn50")


def normal_dev(ref, me, mw):
    T = cs.MD(me, mw)
    loc, tidx, _ = cs.nearest(T, ref.pts)
    bar = cs.bary_of(T, tidx, loc)
    ang = np.degrees(np.arccos(np.clip((ref.nrm * T.normal_at(tidx, bar)).sum(1), -1, 1)))
    return float(ang.mean())


# --------------------------------------------------------------------------- 6 colour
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


def hex8(rgb8):
    return "#%02X%02X%02X" % tuple(int(v) for v in rgb8)


def color_step(ref, src_ob, low_me, mw, k, de_target):
    """Quantise the per-face source colour and write 'LP_Color'. Returns (info dict, verdict lines)."""
    T = cs.MD(low_me, mw, bvh=True)
    if T.nt != len(low_me.polygons):
        raise RuntimeError("colour step needs a triangulated low (faces != triangles)")
    a, b, c = T.tri_pts()
    cent = (a + b + c) / 3.0
    area = T.tri_area()
    loc, sidx, _ = cs.nearest(ref.md, cent)
    rgb, used = cs.surface_color(src_ob, ref.me, sidx, cs.bary_of(ref.md, sidx, loc))
    face_lab = cs.srgb_to_lab(rgb)
    _, lt, _ = cs.nearest(T, ref.pts)  # low face nearest to each source sample
    src_lab = ref.sample_lab()
    # k is chosen by the PALETTE error (face colour before vs after quantisation, area weighted).
    # The error vs the source also contains faces that straddle a colour boundary; no palette fixes
    # that (only more triangles), so it is reported (floor = unquantised) but never drives k.
    floor = float(np.linalg.norm(src_lab - face_lab[lt], axis=1).mean())
    ladder = [int(k)] if k else K_LADDER
    tried, chosen = {}, None
    for kk in ladder:
        cen, lab = kmeans_lab(face_lab, area, kk)
        pal8 = np.rint(np.clip(cs.lab_to_srgb(cen), 0, 1) * 255.0)  # what is written (8 bit)
        qf = cs.srgb_to_lab(pal8 / 255.0)[lab]
        pe = float((np.linalg.norm(face_lab - qf, axis=1) * area).sum() / area.sum())
        de = float(np.linalg.norm(src_lab - qf[lt], axis=1).mean())
        tried[kk] = {"palette_de": round(pe, 3), "total_de": round(de, 3)}
        chosen = (kk, pal8, lab, de, pe)
        if pe <= de_target:
            break
    verdict = []
    kk, pal8, lab, de, pe = chosen
    if not k and pe > de_target:
        verdict.append("WARN [regla 8] ni k=%d llega a dE76 de paleta <= %.1f (medio %.2f): degradados; hornea una textura de color"
                       % (ladder[-1], de_target, pe))
    if floor > 2 * de_target:
        verdict.append("WARN [regla 8] dE76 sin cuantizar ya es %.2f: caras que cruzan bordes de color; sube el presupuesto, la paleta no lo arregla"
                       % floor)
    face8 = pal8[lab]
    lin = cs.srgb_dec(face8 / 255.0)
    n_loops = len(low_me.loops)
    total = np.empty(len(low_me.polygons), dtype=np.int32)
    low_me.polygons.foreach_get("loop_total", total)
    loop_face = np.repeat(np.arange(len(total)), total)  # loops are stored polygon after polygon
    buf = np.ones((n_loops, 4), dtype=np.float32)
    buf[:, :3] = lin[loop_face]
    if "LP_Color" in low_me.color_attributes:
        low_me.color_attributes.remove(low_me.color_attributes["LP_Color"])
    attr = low_me.color_attributes.new("LP_Color", "BYTE_COLOR", "CORNER")
    attr.data.foreach_set("color", buf.ravel())
    low_me.color_attributes.active_color = attr
    low_me.color_attributes.default_color_name = "LP_Color"
    hexes = np.array([hex8(c) for c in pal8])
    share = {}
    for h, ar in zip(hexes[lab], area):
        share[h] = share.get(h, 0.0) + float(ar)
    tot = sum(share.values()) or 1.0
    palette = [{"hex": h, "area_pct": round(100 * s / tot, 2)} for h, s in sorted(share.items(), key=lambda kv: -kv[1])]
    info = {"source": used, "k": int(kk), "k_tried": tried, "de76_palette": round(pe, 3),
            "de76_mean_quantized": round(de, 3), "de76_unquantized_floor": round(floor, 3),
            "de_target": de_target, "palette": palette}
    return info, verdict


# --------------------------------------------------------------------------- 7 atlas
def load_palette_atlas():
    here = os.path.dirname(os.path.realpath(__file__))
    path = os.path.normpath(os.path.join(here, "..", "..", "blender-lowpoly-style", "scripts", "palette_atlas.py"))
    if not os.path.isfile(path):
        return None, path
    spec = importlib.util.spec_from_file_location("palette_atlas", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, path


# --------------------------------------------------------------------------- rig check (rule 11)
def rig_info(ob):
    bones = {b.name for a in bpy.data.objects if a.type == "ARMATURE" for b in a.data.bones}
    has_mod = any(m.type == "ARMATURE" for m in ob.modifiers)
    groups = [g.name for g in ob.vertex_groups if g.name in bones]
    return has_mod, groups


# --------------------------------------------------------------------------- run
def run(obj=None, budget=None, auto=False, method="collapse", symmetry=None, normals="auto", color="auto", k=None,
        de_target=5.0, atlas=None, screen_px=100.0, apply=False, demo=None, samples=20000, grid=256, **_):
    bx.object_mode()
    if demo:
        return _demo(demo)
    if obj is None:
        raise ValueError("--obj is required")
    if bool(budget) == bool(auto):
        raise ValueError("pass exactly one of --budget N or --auto")
    if method not in ("collapse", "planar", "voxel"):
        raise ValueError("method must be collapse|planar|voxel")
    if normals not in ("auto", *NORMAL_VARIANTS):
        raise ValueError("normals must be auto|flat|sba30|wn50")
    cs.clear_caches()
    src = bx.objects([obj])[0]
    if src.type != "MESH":
        raise ValueError("%s is not a mesh" % src.name)
    mw = src.matrix_world.copy()
    tol = 100.0 / float(screen_px)
    verdict = []
    out = {"ok": True, "source": src.name, "method": method, "screen_px": screen_px, "tol_haus_pct": round(tol, 4)}
    src_me = cs.eval_mesh(src)
    ref = cs.SrcRef(src, src_me, samples=int(samples), grid=int(grid))
    out["diag_world"] = round(ref.diag, 5)
    out["tris_src"] = int(ref.md.nt)
    keep = []  # meshes freed at the end
    try:
        # 1 cleanup (rule 1)
        clean, cc = clean_copy(src_me, src)
        keep.append(clean)
        out["cleanup"] = cc
        if any(abs(s - 1.0) > 1e-4 for s in src.scale):
            verdict.append("WARN [regla 1] escala sin aplicar %s: aplica la escala (Ctrl+A) antes de exportar; el low hereda la misma matrix_world"
                           % cc["scale"])
        if cc["boundary_edges"]:
            verdict.append("WARN [regla 1] %d aristas de borde (agujeros): no se rellenan automaticamente; el decimado puede abrirlos mas"
                           % cc["boundary_edges"])
        if cc["nonmanifold_edges"]:
            verdict.append("WARN [regla 1] %d aristas no-manifold (3+ caras): revisa la malla" % cc["nonmanifold_edges"])
        if cc["pieces"] > 1:
            verdict.append("INFO [regla 1] %d piezas conectadas" % cc["pieces"])
        verdict.append("INFO [regla 1] limpieza: %d verts fusionados, %d aristas y %d verts sueltos borrados, %d n-gons, %d material(es)"
                       % (cc["merged_verts"], cc["loose_edges_removed"], cc["loose_verts_removed"], cc["ngons"], cc["materials"]))

        # 4 symmetry (rule 5) -- decided before decimating
        sym_used = None
        out["symmetry"] = {"requested": symmetry, "asymmetry_pct": None, "used": False}
        if symmetry:
            if symmetry not in ("X", "Y", "Z"):
                raise ValueError("symmetry must be X|Y|Z")
            asym = asymmetry_pct(src_me, symmetry)
            out["symmetry"]["asymmetry_pct"] = round(asym, 4)
            if asym > ASYM_MAX_PCT:
                verdict.append("WARN [regla 5] el source no es simetrico en %s (asimetria media %.3f%% de D > %.2f%%): simetria desactivada"
                               % (symmetry, asym, ASYM_MAX_PCT))
            elif method == "planar":
                verdict.append("WARN [regla 5] el metodo planar (Dissolve) no tiene simetria: se ignora --symmetry %s" % symmetry)
            else:
                sym_used = symmetry
                out["symmetry"]["used"] = True
                verdict.append("INFO [regla 5] simetria %s activa (asimetria del source %.4f%% de D)" % (symmetry, asym))

        # 2/3 budget + method (rules 2, 3, 4, 9)
        bud = {"mode": "auto" if auto else "budget"}
        if auto:
            ref_fast = cs.SrcRef(src, src_me, samples=10000, grid=192)
            target, (low_me, info), evals, found = search_budget(clean, ref_fast, mw, method, sym_used, tol, int(ref.md.nt))
            bud.update({"evaluations": evals, "n_evals": len(evals), "found": found, "target": target})
            if not found:
                verdict.append("ERROR [regla 3] ni %d tris cumplen Hausdorff max <= %.3f%% e IoU >= %.2f: se entrega el de %d; el modelo necesita retopo manual o dividirlo en piezas"
                               % (BUDGET_MAX, tol, cs.IOU_MIN, target))
        else:
            target = int(budget)
            low_me, info = make_low(clean, method, target, sym_used)
            bud.update({"target": target})
            if target > BUDGET_MAX:
                verdict.append("WARN [regla 9] presupuesto %d > %d tris: Roblox decima las mallas a 20.000 triangulos" % (target, BUDGET_MAX))
        keep.append(low_me)
        n_low = tri_count(low_me)
        bud.update({"tris": n_low, **info})
        out["budget"] = bud
        out["method_info"] = info
        if n_low > BUDGET_MAX and (not budget or budget <= BUDGET_MAX):
            verdict.append("WARN [regla 9] el low tiene %d tris > %d: Roblox lo decima a 20.000" % (n_low, BUDGET_MAX))
        if info.get("reached") is False:
            if method == "planar":
                verdict.append("ERROR [regla 4] planar no llega a %d tris: suelo alcanzado %d tris (angulo %s deg); usa collapse o voxel"
                               % (target, info.get("floor_tris", n_low), info.get("angle_deg")))
            else:
                verdict.append("WARN [regla 2] %s dejo %d tris para un objetivo de %d (fuera de +-5%%)" % (method, n_low, target))

        # 5 normals (rule 7)
        nv = {}
        if normals == "auto":
            variants = {}
            for v in NORMAL_VARIANTS:
                me_v = normals_variant(low_me, v)
                nv[v] = round(normal_dev(ref, me_v, mw), 3)
                variants[v] = me_v
            chosen = min(nv, key=nv.get)
            for v, me_v in variants.items():
                if v != chosen:
                    cs.free_mesh(me_v)
            final_me = variants[chosen]
        else:
            chosen = normals
            final_me = normals_variant(low_me, chosen)
            nv[chosen] = round(normal_dev(ref, final_me, mw), 3)
        out["normals"] = {"chosen": chosen, "normal_dev_deg": nv}
        verdict.append("INFO [regla 7] normales '%s' (desviacion media %s deg; nunca Data Transfer)"
                       % (chosen, ", ".join("%s %.1f" % kv for kv in nv.items())))
        cs.free_mesh(low_me)
        keep.remove(low_me)
        keep.append(final_me)
        low_me = final_me

        # 6 colour (rule 8)
        has_color = color == "auto" and ref.color_src != "none"
        out["color"] = {"source": ref.color_src, "enabled": bool(has_color)}
        if has_color:
            cinfo, cv = color_step(ref, src, low_me, mw, k, float(de_target))
            out["color"].update(cinfo)
            verdict += cv
            verdict.append("INFO [regla 8] color por cara: fuente '%s', k=%d, dE76 de paleta %.2f (objetivo %.1f), frente al original %.2f (suelo sin cuantizar %.2f), %d colores"
                           % (cinfo["source"], cinfo["k"], cinfo["de76_palette"], de_target, cinfo["de76_mean_quantized"],
                              cinfo["de76_unquantized_floor"], len(cinfo["palette"])))

        # 8 output object
        name = src.name + "_LP"
        old = bpy.data.objects.get(name)
        if old is not None:
            old_me = old.data
            bpy.data.objects.remove(old, do_unlink=True)
            cs.free_mesh(old_me)
        keep.remove(low_me)
        low_me.name = name
        low = bpy.data.objects.new(name, low_me)
        for c in (src.users_collection or [bpy.context.scene.collection]):
            c.objects.link(low)
        low.matrix_world = mw
        out["low"] = low.name

        # final metrics: the same dict compare_source returns
        ev_low = cs.eval_mesh(low)
        try:
            m = cs.compare(ref, ev_low, low.matrix_world, low_ob=low)
        finally:
            cs.free_mesh(ev_low)
        out["metrics"] = cs.round_metrics(m)
        out["tris_low"] = m["tris_low"]
        mv = cs.verdict_lines(m, tol)

        # 7 atlas (rules 8, 9)
        cmd = ("blender -b file.blend -P <skill blender-lowpoly-style>/scripts/palette_atlas.py -- --obj %s --from face_colors --out atlas.png"
               % low.name)
        if atlas:
            pa, pa_path = load_palette_atlas()
            if pa is None:
                verdict.append("WARN [regla 9] no encuentro palette_atlas.py (%s): ejecuta `%s`" % (pa_path, cmd))
            elif not has_color:
                verdict.append("WARN [regla 9] --atlas pedido pero el low no tiene color por cara (color=none o el source sin color): no hay atlas")
            else:
                ares = pa.run(objects=[low.name], source="face_colors", out=atlas)
                out["atlas"] = ares
                if ares.get("ok") and os.path.isfile(bpy.path.abspath(atlas)):
                    verdict.append("INFO [regla 9] atlas de paleta escrito en %s (%s colores, %s px)"
                                   % (atlas, ares.get("colours"), ares.get("atlas_px")))
                else:
                    verdict.append("ERROR [regla 9] palette_atlas fallo o no escribio %s: revisa out['atlas']['verdict']" % atlas)
        elif has_color:
            verdict.append("INFO [regla 9] Roblox no trae el Base Color plano ni el color de vertice en UGC; ejecuta `%s`" % cmd)

        verdict += mv
        had, groups = rig_info(src)
        if had or groups:
            verdict.append("INFO [regla 11] el source esta riggeado (%s): el decimado no deja bucles de articulacion; usa un modelo low retopologizado a mano si deforma"
                           % ("modificador Armature" if had else "grupos de vertices con nombre de hueso"))
        out["verdict"] = verdict
        out["ok"] = not any(v.startswith("ERROR") for v in verdict)

        if apply:
            if bpy.data.filepath:
                bpy.ops.wm.save_mainfile()
                out["saved"] = bpy.data.filepath
            else:
                verdict.append("WARN [regla 1] --apply: el .blend no tiene ruta en disco, no se guardo (usa save_as_mainfile)")
    finally:
        for me in keep:
            cs.free_mesh(me)
        cs.free_mesh(src_me)
    return out


# --------------------------------------------------------------------------- demos
def build_figure():
    """Metaball figure (torso, head, neck, 2x arm, 2x leg) -> mesh -> voxel remesh to ~30k tris (lab 'figure')."""
    mb = bpy.data.metaballs.new("fig")
    mb.resolution = 0.05
    mb.render_resolution = 0.05
    mb.threshold = 0.6
    ob = bpy.data.objects.new("fig", mb)
    bpy.context.collection.objects.link(ob)

    def el(co, size):
        e = mb.elements.new(type="ELLIPSOID")
        e.co = co
        e.radius = 1.0
        e.size_x, e.size_y, e.size_z = size
        e.stiffness = 2.0

    el((0, 0, 1.25), (0.22, 0.13, 0.32))
    el((0, 0, 1.72), (0.12, 0.12, 0.13))
    el((0, 0, 1.52), (0.06, 0.06, 0.07))
    for s in (-1, 1):
        el((s * 0.40, 0, 1.38), (0.07, 0.07, 0.26))
        el((s * 0.45, 0, 1.00), (0.06, 0.06, 0.24))
        el((s * 0.12, 0, 0.60), (0.10, 0.10, 0.26))
        el((s * 0.12, 0, 0.20), (0.08, 0.08, 0.24))
    me = cs.eval_mesh(ob)
    cs.drop_object(ob)
    bpy.data.metaballs.remove(mb)
    for _ in range(3):
        n = tri_count(me)
        if 24000 <= n <= 45000:
            break
        vs = math.sqrt(2.0 * mesh_area(me) / 30000.0)
        me.remesh_voxel_size = vs
        o = cs.temp_object(me, "figvox")
        bpy.context.view_layer.update()  # new objects are not in the view layer until it is updated
        bx.select_only([o])
        bpy.ops.object.voxel_remesh()
        me = o.data
        cs.drop_object(o)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-6)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(me)
    bm.free()
    shade_angle(me, 30.0)
    me.name = "figure"
    return cs.temp_object(me, "figure")


def synth_color(co, bbox):
    """Height gradient + noise blotches + a 'face' patch (lab C4)."""
    mn, mx = bbox
    ext = mx - mn
    t = (co[:, 2] - mn[2]) / ext[2]
    base = np.array([0.15, 0.35, 0.85])[None] * (1 - t)[:, None] + np.array([0.95, 0.65, 0.15])[None] * t[:, None]
    offs = Vector((1.3, 7.7, 2.9))
    n1 = np.array([noise.noise(Vector(p) * (3.0 / ext.max()) + offs) for p in co])
    n2 = np.array([noise.noise(Vector(p) * (7.0 / ext.max()) - offs) for p in co])
    blot = np.stack([n1, -n1 * 0.5 + n2 * 0.5, n2], axis=1)
    col = base + 0.35 * blot * (np.abs(n1) > 0.15)[:, None]
    anchor = np.array([(mn[0] + mx[0]) / 2, mn[1] + 0.35 * ext[1], mn[2] + 0.9 * ext[2]])
    rad = 0.09 * np.linalg.norm(ext)
    dd = np.linalg.norm(co - anchor, axis=1)
    f = np.clip((rad - dd) / (0.2 * rad), 0, 1)
    f = f * f * (3 - 2 * f)
    col = col * (1 - f[:, None]) + np.array([0.9, 0.15, 0.55])[None] * f[:, None]
    return np.clip(col, 0, 1)


def _demo(kind):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if kind == "clean":
        src = build_figure()
        me = src.data
        co = np.empty(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3).astype(np.float64)
        col = synth_color(co, (co.min(0), co.max(0)))
        ca = me.color_attributes.new("synth", "FLOAT_COLOR", "POINT")
        ca.data.foreach_set("color", np.concatenate([col, np.ones((len(col), 1))], axis=1).astype(np.float32).ravel())
        me.color_attributes.active_color = ca
        atlas = os.path.join(tempfile.mkdtemp(prefix="convert_demo_"), "palette.png")
        res = run(obj="figure", auto=True, normals="auto", color="auto", atlas=atlas)
        tris = res["tris_low"]
        res["demo"] = {"kind": "clean", "atlas_path": atlas, "atlas_written": os.path.isfile(atlas),
                       "expect": "no ERROR and atlas written (tris = minimum that passes rule 3; the lab only tested 1000, not the minimum)",
                       "expectation_met": bool(res["ok"] and os.path.isfile(atlas) and tris <= 2000)}
    else:
        src = cs.build_blob()
        res = run(obj="blob", budget=120, symmetry="X", normals="auto", color="auto")
        warn5 = any(v.startswith("WARN [regla 5]") for v in res["verdict"])
        err3 = any(v.startswith("ERROR [regla 3]") for v in res["verdict"])
        res["demo"] = {"kind": "adversarial", "expect": "WARN [regla 5] (symmetry off) + ERROR [regla 3] at 120 tris",
                       "expectation_met": bool(warn5 and err3 and not res["symmetry"]["used"])}
    return res


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", default=None)
    p.add_argument("--budget", type=int, default=None)
    p.add_argument("--auto", action="store_true")
    p.add_argument("--method", default="collapse", choices=["collapse", "planar", "voxel"])
    p.add_argument("--symmetry", default=None, choices=["X", "Y", "Z"])
    p.add_argument("--normals", default="auto", choices=["auto", "flat", "sba30", "wn50"])
    p.add_argument("--color", default="auto", choices=["auto", "none"])
    p.add_argument("--k", type=int, default=None)
    p.add_argument("--de-target", dest="de_target", type=float, default=5.0)
    p.add_argument("--atlas", default=None)
    p.add_argument("--screen-px", dest="screen_px", type=float, default=100.0)
    p.add_argument("--apply", action="store_true")
    p.add_argument("--demo", nargs="?", const="clean", choices=["clean", "adversarial"], default=None)
    bx.cli(run, p)
