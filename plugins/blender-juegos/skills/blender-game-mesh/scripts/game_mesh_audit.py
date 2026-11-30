"""Game-mesh audit on the EVALUATED mesh: GPU verts, hard edges vs UV seams, shading, triangulation,
texel density, UV range/overlap/gap, materials.

Usage:
  blender -b f.blend -P game_mesh_audit.py -- --obj A B [--tex 1024] [--target-density 512] [--mips 4]
  blender -b --factory-startup -P game_mesh_audit.py -- --demo
Every verdict line is "[R<n>] ERROR|WARN|INFO <object>: text"; R<n> = rule number in SKILL.md.
Units: 1 Blender unit = 1 m (density in px per unit). Density per UV island = sqrt(sum UV area * tex^2 / sum 3D area)
(world scale applied). Overlap: island-id raster at 256^2 (pixel centres, strict inside). Gap: exact minimum distance
between UV boundary segments of different islands (<= 4000 segments), in px at --tex.
Python: import game_mesh_audit; game_mesh_audit.run(obj=["Prop"], tex=1024, target_density=512, mips=4)
"""
import math
import os
import sys
import warnings

import bpy

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

GPU_MAX = 65_535                  # R2
RATIO_TARGET, RATIO_ALARM = 1.0, 2.0   # R2 [fuente: meshoptimizer]
HARD_DEG = 0.5                    # corner normals differing by more than this across an edge = hard edge
DEV_WARN = 5.0                    # R4: corner normal vs flat face
DENSITY_TOL_OBJ = 0.10            # R7: +-10 % within an asset
DENSITY_TOL_TARGET = 0.25         # R7: median vs target
STRETCH_WARN = 1.5                # R9: anisotropy sigma_max/sigma_min (our heuristic)
UV_TOL = 1e-4
RASTER_N = 256
MAX_SEGS = 4000
CURVED_MAX_DEG, CURVED_MIN_DEG, CURVED_AREA_RATIO = 45.0, 0.5, 0.5   # copied from shading_audit._planar_faces


def _arr(coll, attr, n, width, dtype="float32"):
    import numpy as np
    a = np.empty(n * width, dtype=dtype)
    coll.foreach_get(attr, a)
    return a.reshape(n, width) if width > 1 else a


def _planar_faces(me, faces, pn, area):
    """Copied from blender-hard-surface/scripts/shading_audit.py: drop candidate faces that are facets of a curve
    (a similar-size neighbour at a dihedral between CURVED_MIN_DEG and CURVED_MAX_DEG)."""
    import numpy as np
    edge_faces = {}
    for p in me.polygons:
        for ek in p.edge_keys:
            edge_faces.setdefault(ek, []).append(p.index)
    cand = set(int(f) for f in faces)
    curved = set()
    lo, hi = math.cos(math.radians(CURVED_MIN_DEG)), math.cos(math.radians(CURVED_MAX_DEG))
    for f in cand:
        for ek in me.polygons[f].edge_keys:
            for g in edge_faces.get(ek, ()):
                if g == f or area[g] < CURVED_AREA_RATIO * area[f]:
                    continue
                c = float(pn[f] @ pn[g])
                if hi < c < lo:
                    curved.add(f)
                    break
            if f in curved:
                break
    return np.array(sorted(cand - curved), dtype=np.int64), len(curved)


def _pt_seg(p, a, b):
    """Distance from points p (n,2) to segments a-b (n,2)."""
    import numpy as np
    ab = b - a
    t = np.clip(((p - a) * ab).sum(1) / np.maximum((ab * ab).sum(1), 1e-18), 0.0, 1.0)
    return np.linalg.norm(p - (a + ab * t[:, None]), axis=1)


def _cross2(o, a, b):
    return (a[:, 0] - o[:, 0]) * (b[:, 1] - o[:, 1]) - (a[:, 1] - o[:, 1]) * (b[:, 0] - o[:, 0])


def min_island_gap(segs, isl):
    """Exact min distance between segments (n,4)=(u0,v0,u1,v1) of different islands. (dist, island pair) or None."""
    import numpy as np
    n = len(segs)
    best, pair = math.inf, None
    a_all, b_all = segs[:, :2], segs[:, 2:]
    for i in range(n):
        m = isl != isl[i]
        if not m.any():
            continue
        a, b = a_all[m], b_all[m]
        p, q = np.repeat(a_all[i][None], len(a), 0), np.repeat(b_all[i][None], len(a), 0)
        d = np.minimum.reduce([_pt_seg(p, a, b), _pt_seg(q, a, b), _pt_seg(a, p, q), _pt_seg(b, p, q)])
        c1, c2, c3, c4 = _cross2(p, q, a), _cross2(p, q, b), _cross2(a, b, p), _cross2(a, b, q)
        d = np.where((c1 * c2 < 0) & (c3 * c4 < 0), 0.0, d)
        k = int(d.argmin())
        if d[k] < best:
            best, pair = float(d[k]), (int(isl[i]), int(isl[m][k]))
    return (best, pair) if pair else None


def overlap_raster(uv_tris, tri_island, n=RASTER_N):
    """Pixels (n x n over 0..1) covered by 2+ different islands. Returns (overlap_px, covered_px, pairs)."""
    import numpy as np
    first = np.full((n, n), -1, dtype=np.int32)
    over = np.zeros((n, n), dtype=bool)
    pairs = set()
    for t, isl in zip(uv_tris, tri_island):
        p = t * n
        x0, x1 = max(int(math.floor(p[:, 0].min())), 0), min(int(math.ceil(p[:, 0].max())), n)
        y0, y1 = max(int(math.floor(p[:, 1].min())), 0), min(int(math.ceil(p[:, 1].max())), n)
        if x1 <= x0 or y1 <= y0:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        d = (p[1, 1] - p[2, 1]) * (p[0, 0] - p[2, 0]) + (p[2, 0] - p[1, 0]) * (p[0, 1] - p[2, 1])
        if abs(d) < 1e-12:
            continue
        w0 = ((p[1, 1] - p[2, 1]) * (gx - p[2, 0]) + (p[2, 0] - p[1, 0]) * (gy - p[2, 1])) / d
        w1 = ((p[2, 1] - p[0, 1]) * (gx - p[2, 0]) + (p[0, 0] - p[2, 0]) * (gy - p[2, 1])) / d
        w2 = 1.0 - w0 - w1
        ins = (w0 > 1e-9) & (w1 > 1e-9) & (w2 > 1e-9)
        if not ins.any():
            continue
        sub_f = first[y0:y1, x0:x1]
        sub_o = over[y0:y1, x0:x1]
        conflict = ins & (sub_f >= 0) & (sub_f != isl)
        if conflict.any():
            for other in np.unique(sub_f[conflict]):
                pairs.add((min(int(other), int(isl)), max(int(other), int(isl))))
            sub_o |= conflict
        sub_f[ins & (sub_f < 0)] = isl
    return int(over.sum()), int((first >= 0).sum()), pairs


def analyze(ob, tex=1024, target=None, mips=4):
    import numpy as np
    eo = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = eo.to_mesh()
    try:
        me.calc_loop_triangles()
        nv, nl, npoly = len(me.vertices), len(me.loops), len(me.polygons)
        out = {"name": ob.name, "blender_verts": nv, "tris": len(me.loop_triangles), "polys": npoly,
               "material_slots": len(ob.material_slots)}
        if npoly == 0:
            out["verdict"] = [f"[R2] WARN {ob.name}: empty mesh"]
            return out
        mw = np.array(eo.matrix_world)
        co = _arr(me.vertices, "co", nv, 3).astype(np.float64) @ mw[:3, :3].T
        vi = _arr(me.loops, "vertex_index", nl, 1, "int32").astype(np.int64)
        cn = _arr(me.corner_normals, "vector", nl, 3).astype(np.float64)
        ls = _arr(me.polygons, "loop_start", npoly, 1, "int32")
        lt = _arr(me.polygons, "loop_total", npoly, 1, "int32")
        uvl = me.uv_layers.active
        uv = _arr(uvl.uv, "vector", nl, 2).astype(np.float64) if uvl else None
        out["uv_layers"] = len(me.uv_layers)
        # --- GPU verts (L1 definition: vertex, corner normal 1e-4, UV per layer 1e-5, corner colour)
        cols = [vi[:, None], np.round(cn / 1e-4).astype(np.int64)]
        for layer in me.uv_layers:
            cols.append(np.round(_arr(layer.uv, "vector", nl, 2).astype(np.float64) / 1e-5).astype(np.int64))
        for ca in me.color_attributes:
            if ca.domain == "CORNER":
                cols.append(np.round(_arr(ca.data, "color", nl, 4).astype(np.float64) * 512).astype(np.int64))
        gpu = len(np.unique(np.concatenate(cols, axis=1), axis=0))
        out.update(gpu_verts=gpu, gpu_over_tris=round(gpu / max(out["tris"], 1), 3),
                   gpu_over_verts=round(gpu / max(nv, 1), 3))
        # --- polygon sizes / triangulation
        out.update(tri_polys=int((lt == 3).sum()), quads=int((lt == 4).sum()), ngons=int((lt > 4).sum()),
                   has_custom_normals=bool(ob.data.has_custom_normals))
        out["triangulate_modifier"] = next(({"keep_custom_normals": m.keep_custom_normals, "quad_method": m.quad_method,
                                              "ngon_method": m.ngon_method} for m in ob.modifiers
                                             if m.type == "TRIANGULATE"), None)
        # --- UV connectivity, hard edges
        ek = {}
        for p in range(npoly):
            s, n = int(ls[p]), int(lt[p])
            for k in range(n):
                l0, l1 = s + k, s + (k + 1) % n
                a, b = int(vi[l0]), int(vi[l1])
                key = (a, b) if a < b else (b, a)
                la, lb = (l0, l1) if a < b else (l1, l0)
                ek.setdefault(key, []).append((p, la, lb))
        parent = list(range(npoly))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        cosh = math.cos(math.radians(HARD_DEG))
        hard, hard_no_border, border_segs = 0, [], []   # border_segs: (poly, u0, v0, u1, v1)
        for key, recs in ek.items():
            cont = False
            if len(recs) == 2:
                (p1, a1, b1), (p2, a2, b2) = recs
                if uv is not None:
                    cont = bool(np.abs(uv[a1] - uv[a2]).max() < 1e-5 and np.abs(uv[b1] - uv[b2]).max() < 1e-5)
                    if cont:
                        parent[find(p1)] = find(p2)
                h = (float(cn[a1] @ cn[a2]) < cosh) or (float(cn[b1] @ cn[b2]) < cosh)
                if h:
                    hard += 1
                    if cont:
                        hard_no_border.append(key)
            if uv is not None and not (len(recs) == 2 and cont):
                for p, la, lb in recs:
                    border_segs.append((p, uv[la][0], uv[la][1], uv[lb][0], uv[lb][1]))
        out["hard_edges"] = hard
        out["hard_edges_not_on_uv_border"] = len(hard_no_border)
        # --- corner deviation on flat faces
        pn = _arr(me.polygon_normals, "vector", npoly, 3).astype(np.float64)
        area = _arr(me.polygons, "area", npoly, 1)
        big = np.where(area > 0.25 * area.max())[0]
        flat_idx, n_curved = _planar_faces(me, big, pn, area)
        devs = []
        for p in flat_idx:
            c = cn[ls[p]:ls[p] + lt[p]]
            c = c / np.maximum(np.linalg.norm(c, axis=1)[:, None], 1e-12)
            devs.append(np.degrees(np.arccos(np.clip(c @ pn[p], -1, 1))))
        d = np.concatenate(devs) if devs else np.zeros(1)
        out["corner_dev_max_deg"] = round(float(d.max()), 3)
        out["faces_over_5deg"] = int(sum(1 for x in devs if x.max() > DEV_WARN))
        out["curved_faces_skipped"] = n_curved
        # --- UV metrics
        v = []
        out["uv"] = None
        if uv is not None:
            tl = _arr(me.loop_triangles, "loops", out["tris"], 3, "int32")
            tp = _arr(me.loop_triangles, "polygon_index", out["tris"], 1, "int32")
            roots = np.array([find(p) for p in range(npoly)])
            uniq = {r: i for i, r in enumerate(sorted(set(roots.tolist())))}
            isl_of_poly = np.array([uniq[r] for r in roots])
            ni = len(uniq)
            P, U = co[vi[tl]], uv[tl]                        # (nt,3,3), (nt,3,2)
            a3 = 0.5 * np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1)
            au = 0.5 * np.abs((U[:, 1, 0] - U[:, 0, 0]) * (U[:, 2, 1] - U[:, 0, 1]) -
                              (U[:, 2, 0] - U[:, 0, 0]) * (U[:, 1, 1] - U[:, 0, 1]))
            ti = isl_of_poly[tp]
            s3, su = np.bincount(ti, a3, ni), np.bincount(ti, au, ni)
            ok = (s3 > 1e-12) & (su > 1e-12)
            dens = np.sqrt(su[ok] / s3[ok]) * tex
            uvd = {"islands": ni}
            if len(dens):
                med = float(np.median(dens))
                dev = np.abs(dens / med - 1.0)
                uvd.update(density_min=round(float(dens.min()), 2), density_median=round(med, 2),
                           density_max=round(float(dens.max()), 2),
                           islands_over_10pct=int((dev > DENSITY_TOL_OBJ).sum()),
                           max_dev_pct=round(float(dev.max()) * 100, 1))
                if target:
                    uvd["median_vs_target"] = round(med / target, 3)
                    if abs(med / target - 1.0) > DENSITY_TOL_TARGET:
                        v.append(f"[R7] WARN {ob.name}: median density {med:.0f} px/m vs target {target:g} (outside +-25 %)")
                if (dev > DENSITY_TOL_OBJ).any():
                    v.append(f"[R7] WARN {ob.name}: {int((dev > DENSITY_TOL_OBJ).sum())} of {len(dens)} islands deviate > 10 % "
                             f"from the median density (max {float(dev.max()) * 100:.0f} %; range {dens.min():.0f}-{dens.max():.0f} px/m)")
            else:
                v.append(f"[R7] WARN {ob.name}: no island with area; UV or 3D area is zero")
            # anisotropy (stretch): singular values of the UV->3D Jacobian per triangle
            e3 = np.stack([P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]], axis=2)          # (nt,3,2)
            eu = np.stack([U[:, 1] - U[:, 0], U[:, 2] - U[:, 0]], axis=2)          # (nt,2,2)
            good = np.abs(np.linalg.det(eu)) > 1e-14
            if good.any():
                jac = e3[good] @ np.linalg.inv(eu[good])
                sv = np.linalg.svd(jac, compute_uv=False)
                st = sv[:, 0] / np.maximum(sv[:, 1], 1e-12)
                uvd["stretch_p95"] = round(float(np.percentile(st, 95)), 3)
                uvd["stretch_max"] = round(float(st.max()), 3)
                if st.max() > STRETCH_WARN:
                    v.append(f"[R9] WARN {ob.name}: stretched UV, anisotropy max {st.max():.2f} (p95 {np.percentile(st, 95):.2f}) > {STRETCH_WARN}")
            # range
            outc = int(((uv < -UV_TOL) | (uv > 1 + UV_TOL)).any(axis=1).sum())
            uvd["corners_out_of_0_1"] = outc
            if outc:
                v.append(f"[R9] WARN {ob.name}: {outc} UV corners outside 0..1 (fine for tiling or UDIM, not for a baked atlas)")
            # overlap
            ovp, cov, pairs = overlap_raster(U, ti)
            uvd["overlap"] = {"pixels": ovp, "pct_of_covered": round(100.0 * ovp / max(cov, 1), 2), "island_pairs": len(pairs),
                              "method": f"raster {RASTER_N}^2, pixel centres, islands = UV-connected faces; self-overlap inside an island ignored"}
            if ovp:
                v.append(f"[R9] WARN {ob.name}: {len(pairs)} island pair(s) overlap ({uvd['overlap']['pct_of_covered']} % of covered UV); "
                         "fine for deliberate mirrors/stacks, not for the lightmap channel or a bake")
            # gap and border
            if border_segs:
                bs = np.array(border_segs, dtype=np.float64)
                sisl = isl_of_poly[bs[:, 0].astype(int)]
                segs = bs[:, 1:5]
                border = float(np.minimum.reduce([segs[:, [0, 2]].min(), segs[:, [1, 3]].min(),
                                                  (1 - segs[:, [0, 2]]).min(), (1 - segs[:, [1, 3]]).min()]))
                border = max(border, 0.0)
                uvd["min_border_px"] = round(border * tex, 2)
                req = 2 ** mips
                uvd["required_gap_px"] = req
                if len(segs) > MAX_SEGS:
                    uvd["min_gap_px"] = None
                    uvd["gap_method"] = f"skipped: {len(segs)} boundary segments > {MAX_SEGS}"
                elif ni > 1:
                    g = min_island_gap(segs, sisl)
                    if g:
                        gpx = g[0] * tex
                        uvd["min_gap_px"] = round(gpx, 2)
                        uvd["gap_island_pair"] = list(g[1])
                        uvd["gap_method"] = f"exact segment-to-segment distance between island boundaries, in px at tex={tex}"
                        if gpx < req:
                            v.append(f"[R8] WARN {ob.name}: min gap {gpx:.1f} px at {tex} px < 2^{mips} = {req} px "
                                     f"(colour bleeds from mip {int(math.floor(math.log2(max(gpx, 1))) + 1)}); islands {g[1]}")
                        elif gpx < 2 * req:
                            v.append(f"[R8] INFO {ob.name}: min gap {gpx:.1f} px < 2 x 2^{mips} = {2 * req} px (recommended gap = 2 x padding)")
                if border * tex < req / 2:
                    v.append(f"[R8] WARN {ob.name}: island {border * tex:.1f} px from the UV border < {req // 2} px (half of 2^{mips})")
            out["uv"] = uvd
        else:
            v.append(f"[R9] INFO {ob.name}: no UV map (texel density, overlap and gap not checked)")
        # --- verdicts for the rest
        if gpu > GPU_MAX:
            v.append(f"[R2] ERROR {ob.name}: {gpu} GPU verts > {GPU_MAX}")
        r = out["gpu_over_tris"]
        if r > RATIO_ALARM:
            v.append(f"[R2] WARN {ob.name}: GPU/tris = {r} > {RATIO_ALARM} (alarm): too many hard edges, seams or flat shading")
        elif r > RATIO_TARGET:
            v.append(f"[R2] INFO {ob.name}: GPU/tris = {r} (target <= {RATIO_TARGET} for UV'd low-poly props; a flat box is {2.0})")
        if hard_no_border:
            v.append(f"[R3] WARN {ob.name}: {len(hard_no_border)} hard edges are not UV borders (a baked normal map bleeds there); "
                     "mark them as seams")
        if out["faces_over_5deg"]:
            v.append(f"[R4] WARN {ob.name}: {out['faces_over_5deg']} flat faces with corner normals up to {out['corner_dev_max_deg']} deg "
                     "off the face (all-smooth shading on planes): Smooth by Angle or Weighted Normal")
        if out["ngons"]:
            v.append(f"[R5] WARN {ob.name}: {out['ngons']} n-gons: triangulate (max-area for cylinder caps) before bake and export")
        elif out["quads"]:
            v.append(f"[R5] INFO {ob.name}: {out['quads']} quads, not triangulated: add a Triangulate modifier at the end of the stack "
                     "and bake/export from that same triangulation")
        tm = out["triangulate_modifier"]
        if tm and out["has_custom_normals"] and not tm["keep_custom_normals"]:
            v.append(f"[R5] WARN {ob.name}: Triangulate modifier with custom normals but keep_custom_normals=False")
        if out["material_slots"] > 1:
            v.append(f"[R10] WARN {ob.name}: {out['material_slots']} material slots: 1 per prop (2-3 per character); each slot is a draw call")
        out["verdict"] = v
        return out
    finally:
        eo.to_mesh_clear()


def check(objs, tex=1024, target=None, mips=4):
    res = [analyze(o, tex, target, mips) for o in objs]
    v = [x for r in res for x in r["verdict"]]
    return {"ok": not any(" ERROR " in x for x in v), "tex": tex, "target_density": target, "mips": mips,
            "objects": res, "verdict": v}


# ---------------------------------------------------------------- demo
def _build(name, bm, loc, uvfn=None, smooth=False, mats=0):
    """bmesh -> object. uvfn(face_index, loop_index_in_face, vert) -> (u, v)."""
    if uvfn:
        lay = bm.loops.layers.uv.new("UVMap")
        bm.faces.ensure_lookup_table()
        bm.faces.index_update()
        for f in bm.faces:
            for k, l in enumerate(f.loops):
                l[lay].uv = uvfn(f.index, k, l.vert)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set("use_smooth", [bool(smooth)] * len(me.polygons))
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.location = loc
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        for i in range(mats):
            m = bpy.data.materials.new(f"{name}_m{i}")
            me.materials.append(m)
    return ob


def _cube_bm(size=1.0):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=size)
    return bm


def _demo_objects():
    import bmesh
    from mathutils import Vector
    objs = {}
    # clean prop: 1 m cube, 6 islands (one per face), uniform 256 px/m at 1024, 70 px gaps, flat, triangulated
    bm = _cube_bm(1.0)
    cols = [0.04, 0.36, 0.68]

    def uv_clean(fi, k, vert):
        cx, cy = cols[fi % 3], cols[fi // 3 % 2]
        n = vert.normal
        # project each face on its own plane axes
        f = bm.faces[fi]
        ax = max(range(3), key=lambda i: abs(f.normal[i]))
        a, b = [i for i in range(3) if i != ax]
        return (cx + (vert.co[a] + 0.5) * 0.25, cy + (vert.co[b] + 0.5) * 0.25)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.faces.ensure_lookup_table()
    # triangulation splits faces: group tris of one cube face by normal axis for the UV (same function works per tri)
    lay = bm.loops.layers.uv.new("UVMap")
    face_slot = {}
    for f in bm.faces:
        key = tuple(round(x) for x in f.normal)
        face_slot.setdefault(key, len(face_slot))
    for f in bm.faces:
        s = face_slot[tuple(round(x) for x in f.normal)]
        ax = max(range(3), key=lambda i: abs(f.normal[i]))
        a, b = [i for i in range(3) if i != ax]
        for l in f.loops:
            l[lay].uv = (cols[s % 3] + (l.vert.co[a] + 0.5) * 0.25, cols[s // 3 % 2] + (l.vert.co[b] + 0.5) * 0.25)
    objs["CleanProp"] = _build("CleanProp", bm, (0, 0, 0), None, smooth=False, mats=1)
    # adversarial 1: flat cube with a CONTINUOUS uv (function of position): hard edges, no UV borders, out of range, self-overlap
    bm = _cube_bm(2.0)
    objs["SharpNoSeam"] = _build("SharpNoSeam", bm, (5, 0, 0),
                                 lambda fi, k, v: (0.5 + 0.4 * v.co.x + 0.3 * v.co.z, 0.5 + 0.25 * v.co.y + 0.1 * v.co.z), mats=1)
    # adversarial 2: separate 1x1 m quads. "Layout": overlap (q0,q1), a 4:1 stretched island, 3 materials.
    # "Touching": two equal islands 5 px apart at 1024.
    def quads(name, loc, rects, mats):
        bm = bmesh.new()
        for i in range(len(rects)):
            vs = [bm.verts.new((i * 1.5 + dx, 0, dz)) for dx, dz in ((0, 0), (1, 0), (1, 1), (0, 1))]
            bm.faces.new(vs)

        def uvf(fi, k, v):
            x0, y0, x1, y1 = rects[fi]
            return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))[k]
        return _build(name, bm, loc, uvf, mats=mats)
    objs["Layout"] = quads("Layout", (10, 0, 0), [(0.05, 0.05, 0.30, 0.30), (0.20, 0.05, 0.45, 0.30), (0.75, 0.05, 0.95, 0.10)], 3)
    objs["Touching"] = quads("Touching", (12, 3, 0), [(0.05, 0.05, 0.30, 0.30), (0.305, 0.05, 0.555, 0.30)], 1)
    # adversarial 3: all-smooth 8-sided prism with n-gon caps (unrelated to UV)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=8, radius1=0.5, radius2=0.5, depth=1.0)
    objs["SmoothNgon"] = _build("SmoothNgon", bm, (15, 0, 0), lambda fi, k, v: (0.1 + 0.1 * v.co.x + 0.2, 0.3 + 0.2 * v.co.y), smooth=True, mats=1)
    # adversarial 4: Triangulate modifier + custom normals without keep_custom_normals
    bm = _cube_bm(1.0)
    ob = _build("TriNoKeep", bm, (20, 0, 0), lambda fi, k, v: (0.2 + 0.1 * v.co.x, 0.2 + 0.1 * v.co.y), mats=1)
    ob.data.normals_split_custom_set([(0, 0, 1)] * len(ob.data.loops))
    ob.modifiers.new("Triangulate", "TRIANGULATE")
    objs["TriNoKeep"] = ob
    # adversarial 5: flat-shaded triangulated jittered sphere: every triangle keeps its own 3 GPU verts (ratio ~3)
    import random
    rnd = random.Random(2)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=1.0)
    for vv in bm.verts:
        vv.co += Vector((rnd.uniform(-.03, .03), rnd.uniform(-.03, .03), rnd.uniform(-.03, .03)))
    bmesh.ops.triangulate(bm, faces=bm.faces)
    objs["FlatSoup"] = _build("FlatSoup", bm, (25, 0, 0), lambda fi, k, v: (0.5 + 0.4 * v.co.x, 0.5 + 0.4 * v.co.z), smooth=False, mats=1)
    return objs


def _demo():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    o = _demo_objects()
    clean = check([o["CleanProp"]], tex=1024, target=256, mips=4)
    adv = check([o[k] for k in ("SharpNoSeam", "Layout", "Touching", "SmoothNgon", "TriNoKeep", "FlatSoup")], tex=1024, target=256, mips=4)
    rules = sorted({int(x[2:x.index("]")]) for x in adv["verdict"] if " INFO " not in x})
    return {"ok": not any(" WARN " in x or " ERROR " in x for x in clean["verdict"]) and bool(adv["verdict"]),
            "demo": "CleanProp: no WARN; adversarial must fire R2,R3,R4,R5,R7,R8,R9,R10",
            "adversarial_rules_warn_or_error": rules, "clean": _compact(clean), "adversarial": _compact(adv)}


def _compact(res):
    keys = ("name", "blender_verts", "tris", "gpu_verts", "gpu_over_tris", "hard_edges", "hard_edges_not_on_uv_border",
            "corner_dev_max_deg", "faces_over_5deg", "ngons", "quads", "material_slots", "uv")
    return {"ok": res["ok"], "objects": [{k: o.get(k) for k in keys} for o in res["objects"]], "verdict": res["verdict"]}


def run(obj=None, tex=1024, target_density=512.0, mips=4, demo=False, **_):
    if demo:
        return _demo()
    objs = bx.objects([obj] if isinstance(obj, str) else obj)
    return check(objs, tex, target_density, mips)


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", nargs="*", default=None)
    p.add_argument("--tex", type=int, default=1024)
    p.add_argument("--target-density", dest="target_density", type=float, default=512.0)
    p.add_argument("--mips", type=int, default=4)
    p.add_argument("--demo", action="store_true")
    bx.cli(run, p)
