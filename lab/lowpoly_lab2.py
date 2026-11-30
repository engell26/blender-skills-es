"""Headless Blender measurement lab, round 2 (M1-M7) for low-poly game-mesh rules.

Run:
  blender -b --factory-startup -P lab/lowpoly_lab2.py -- --out lab/results [--only M3]

Reuses helpers from lab/lowpoly_lab.py (imported, not modified). Results go to
<out>/M*.json and <out>/RESULTS_lowpoly2.md (separate file so the generated
RESULTS_lowpoly.md with the L sections is never touched). The .md is regenerated
from every M*.json present, so --only M3 refreshes just that section.
"""
import json
import math
import os
import shutil
import struct
import sys
import time
import traceback

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

try:
    _HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:
    _HERE = os.path.abspath("lab")
sys.path.insert(0, _HERE)
import lowpoly_lab as L  # noqa: E402

OUT_DIR = "lab/results"


class _Shim:
    def __init__(self, me):
        self.data = me


def eval_copy(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    return bpy.data.meshes.new_from_object(ob.evaluated_get(dg))


def signed_volume(co, tris):
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def is_closed(me):
    cnt = np.zeros(len(me.edges), dtype=np.int64)
    ev = np.empty(len(me.loops), dtype=np.int64)
    me.loops.foreach_get("edge_index", ev)
    np.add.at(cnt, ev, 1)
    return bool((cnt == 2).all()), int((cnt != 2).sum())


# --------------------------------------------------------------------------
# M1: Decimate vs UV seams and sharp edges
# --------------------------------------------------------------------------
def build_m1_cylinder(n=32, rings=9):
    bm = bmesh.new()
    vs = []
    for j in range(rings):
        z = -1.0 + 2.0 * j / (rings - 1)
        vs.append([bm.verts.new((math.cos(2 * math.pi * k / n), math.sin(2 * math.pi * k / n), z))
                   for k in range(n)])
    for j in range(rings - 1):
        for k in range(n):
            k2 = (k + 1) % n
            bm.faces.new([vs[j][k], vs[j][k2], vs[j + 1][k2], vs[j + 1][k]])
    bm.faces.new(vs[0][::-1])
    bm.faces.new(vs[-1])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    return bm


def m1_seam(e):
    a, b = e.verts[0].co, e.verts[1].co
    if abs(abs(a.z) - 1) < 1e-6 and abs(abs(b.z) - 1) < 1e-6 and abs(a.z - b.z) < 1e-6:
        return True  # cap ring edge
    return a.x > 0.99 and b.x > 0.99 and abs(a.y) < 1e-6 and abs(b.y) < 1e-6  # vertical seam


def m1_sources():
    out = {}
    bm = build_m1_cylinder()
    ob = L.make_object(bm, "cyl32", smooth=True)
    bm.free()
    L.smooth_by_angle(ob, 30.0)
    L.ensure_uv(ob)
    L.mark_seams(ob, m1_seam)
    L.edit_op(ob, lambda: bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.02))
    out["cyl32_h8_seams"] = ob.data.copy()
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
    ob = L.new_object(bm, "sph", smooth=True)  # no cleanup: keeps the cylinder mesh copy alive
    bm.free()
    L.ensure_uv(ob)
    L.edit_op(ob, lambda: bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.02))
    out["uvsphere_32x16_smartuv"] = ob.data.copy()
    return out


def uv_at(l, v, uvl):
    return l[uvl].uv if l.vert == v else l.link_loop_next[uvl].uv


def analyze_m1(me, ref=None):
    """Return metrics dict and (border segment array) for a mesh with UVs."""
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    uvl = bm.loops.layers.uv.active
    res = {"verts": len(bm.verts), "tris": len(bm.calc_loop_triangles()) if False else None}
    tris_l = bm.calc_loop_triangles()
    res["tris"] = len(tris_l)
    res["sharp_edges"] = int(sum(1 for e in bm.edges if not e.smooth))
    res["seam_flag_edges"] = int(sum(1 for e in bm.edges if e.seam))
    segs = []
    n_border = 0
    parent = list(range(len(bm.faces)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for e in bm.edges:
        lf = list(e.link_loops)
        border = e.seam or len(lf) != 2
        if len(lf) == 2 and uvl is not None:
            v0, v1 = e.verts
            la, lb = lf
            same = (np.allclose(uv_at(la, v0, uvl), uv_at(lb, v0, uvl), atol=1e-6) and
                    np.allclose(uv_at(la, v1, uvl), uv_at(lb, v1, uvl), atol=1e-6))
            if not same:
                border = True
            if same:
                ra, rb = find(la.face.index), find(lb.face.index)
                parent[ra] = rb
        elif len(lf) == 2:
            ra, rb = find(lf[0].face.index), find(lf[1].face.index)
            parent[ra] = rb
        if border:
            n_border += 1
            segs.append(np.concatenate([np.array(e.verts[0].co), np.array(e.verts[1].co)]))
    segs = np.array(segs).reshape(-1, 6)
    res["border_edges"] = n_border
    res["uv_islands"] = len({find(i) for i in range(len(bm.faces))}) if uvl is not None else None
    # UV stretch
    if uvl is not None and tris_l:
        a3 = np.empty(len(tris_l))
        auv = np.empty(len(tris_l))
        for i, t in enumerate(tris_l):
            p = [np.array(l.vert.co) for l in t]
            a3[i] = 0.5 * np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0]))
            q = [np.array(l[uvl].uv) for l in t]
            d1, d2 = q[1] - q[0], q[2] - q[0]
            auv[i] = 0.5 * abs(d1[0] * d2[1] - d1[1] * d2[0])
        glob = auv.sum() / a3.sum()
        ok = a3 > 1e-12
        ratio = (auv[ok] / a3[ok]) / glob
        res["uv_ratio_p5"] = float(np.percentile(ratio, 5))
        res["uv_ratio_p95"] = float(np.percentile(ratio, 95))
        res["uv_ratio_min"] = float(ratio.min())
        res["uv_ratio_max"] = float(ratio.max())
        res["uv_collapsed_tris"] = int((auv <= 1e-9).sum())
    bm.free()
    return res, segs


def point_seg_dist(pts, segs):
    """pts (N,3), segs (M,6) -> min distance per point to any segment."""
    a, b = segs[:, :3], segs[:, 3:]
    ab = b - a
    ab2 = np.maximum((ab * ab).sum(1), 1e-18)
    out = np.empty(len(pts))
    for i, p in enumerate(pts):
        t = np.clip(((p - a) * ab).sum(1) / ab2, 0, 1)
        d = np.linalg.norm(a + t[:, None] * ab - p, axis=1)
        out[i] = d.min()
    return out


def decimate_mesh(src_me, **props):
    ob = bpy.data.objects.new("dec_copy", src_me.copy())
    bpy.context.collection.objects.link(ob)
    m = ob.modifiers.new("dec", "DECIMATE")
    for k, v in props.items():
        setattr(m, k, v)
    res = eval_copy(ob)
    bpy.data.objects.remove(ob, do_unlink=True)
    return res


def experiment_M1():
    props = sorted(p.identifier for p in bpy.types.DecimateModifier.bl_rna.properties)
    srcs = m1_sources()
    rows = []
    for sname, src in srcs.items():
        base, base_segs = analyze_m1(src)
        co = np.array([v.co for v in src.vertices])
        diag = float(np.linalg.norm(co.max(0) - co.min(0)))
        base.update({"gpu_verts": L.gpu_counts(_Shim(src))[2]})
        rows.append(dict({"mesh": sname, "method": "source", "param": "", "variant": ""}, **base))
        cases = []
        for r in (0.5, 0.25, 0.1):
            for tri in (False, True):
                cases.append(("COLLAPSE", r, "triangulate=%s" % tri,
                              dict(decimate_type="COLLAPSE", ratio=r, use_collapse_triangulate=tri)))
        for dl in (("SEAM", "SHARP", "UV"), ()):
            cases.append(("DISSOLVE", 5.0, "delimit=%s" % (",".join(dl) or "none"),
                          dict(decimate_type="DISSOLVE", angle_limit=math.radians(5.0), delimit=set(dl))))
        for kind, param, var, kw in cases:
            row = {"mesh": sname, "method": kind, "param": param, "variant": var}
            try:
                me = decimate_mesh(src, **kw)
                met, segs = analyze_m1(me)
                met["gpu_verts"] = L.gpu_counts(_Shim(me))[2] if me.uv_layers else None
                if len(segs) and len(base_segs):
                    mid = 0.5 * (segs[:, :3] + segs[:, 3:])
                    d = point_seg_dist(mid, base_segs)
                    met["seam_maxdist_m"] = float(d.max())
                    met["seam_maxdist_pct_diag"] = 100 * float(d.max()) / diag
                    met["seam_frac_off_1e-4"] = float((d > 1e-4).mean())
                row.update(met)
                bpy.data.meshes.remove(me)
            except Exception:
                row["error"] = traceback.format_exc()
            rows.append(row)
            print("  M1 %s %s %s %s" % (sname, kind, param, var), flush=True)
    return {
        "description": "Decimate applied on a copy. Sources: cyl32_h8_seams = 32-side cylinder, 8 height segments, ngon caps, Smooth by Angle 30, seams on both cap rings + 1 vertical seam, ANGLE_BASED unwrap; uvsphere_32x16_smartuv = UV sphere 32x16 smooth + Smart UV Project 66 deg. gpu_verts = L1 definition. uv_islands = face groups connected through edges whose UVs match at both ends. UV stretch = (UV area / 3D area) per loop triangle divided by the global ratio sum(UV)/sum(3D); p5/p95/min/max reported, uv_collapsed_tris = tris with UV area <= 1e-9. border edges = mesh boundary OR seam flag OR UV discontinuity; seam_maxdist = max distance of the decimated mesh border-edge midpoints to the ORIGINAL border-edge segments (m; also % of bbox diag; seam_frac_off = fraction of midpoints farther than 1e-4). sharp_edges = edges with use_edge_sharp. DISSOLVE = planar 5 deg with the given delimit set.",
        "units": "counts; ratios dimensionless; distances m",
        "rows": rows,
        "decimate_modifier_properties_5_3": props,
        "collapse_has_delimit": "delimit" in props,
        "note_delimit": "In the Blender API 'delimit' is a property of the whole DecimateModifier but is only used by decimate_type DISSOLVE; COLLAPSE has no delimit/seam/UV option (only vertex_group, vertex_group_factor, invert_vertex_group, use_collapse_triangulate, use_symmetry, symmetry_axis).",
    }


# --------------------------------------------------------------------------
# M2: elbow loops under an armature
# --------------------------------------------------------------------------
RAD, JOINT = 0.05, 0.3


def build_tube(n, joint_xs, wedge=False):
    xs = sorted([0.0, 0.1, 0.2] + list(joint_xs) + [0.4, 0.5, 0.6])
    bm = bmesh.new()
    vs = []
    for x in xs:
        vs.append([bm.verts.new((x, RAD * math.cos(math.pi / n + 2 * math.pi * k / n),
                                 RAD * math.sin(math.pi / n + 2 * math.pi * k / n)))
                   for k in range(n)])
    for i in range(len(xs) - 1):
        for k in range(n):
            k2 = (k + 1) % n
            bm.faces.new([vs[i][k], vs[i][k2], vs[i + 1][k2], vs[i + 1][k]])
    bm.faces.new(vs[0][::-1])
    bm.faces.new(vs[-1])
    n_extra = 0
    if wedge:
        i0 = min(range(len(xs)), key=lambda i: abs(xs[i] - JOINT))
        # inner side = -Z (tube bends toward -Z for +rotation about Y): verts with angle 270 deg are between k=5,6 for n=8
        ka, kb = (5, 6) if n == 8 else (n * 3 // 4 - 1, n * 3 // 4)
        edges = [bm.edges.get((vs[i0][k], vs[i0 + 1][k])) for k in (ka, kb)]
        r = bmesh.ops.bisect_edges(bm, edges=edges, cuts=1)
        newv = [g for g in r["geom_split"] if isinstance(g, bmesh.types.BMVert)]
        n_extra = len(newv)
        bmesh.ops.connect_verts(bm, verts=newv)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    return bm, n_extra


def make_armature():
    arm = bpy.data.armatures.new("arm")
    ao = bpy.data.objects.new("arm", arm)
    bpy.context.collection.objects.link(ao)
    L.select_only(ao)
    bpy.ops.object.mode_set(mode="EDIT")
    b1 = arm.edit_bones.new("b1")
    b1.head, b1.tail = (0, 0, 0), (JOINT, 0, 0)
    b2 = arm.edit_bones.new("b2")
    b2.head, b2.tail = (JOINT, 0, 0), (2 * JOINT, 0, 0)
    b2.parent = b1
    b2.use_connect = True
    bpy.ops.object.mode_set(mode="OBJECT")
    return ao


def linear_weights(ob, ao, band=0.1):
    for vg in list(ob.vertex_groups):
        ob.vertex_groups.remove(vg)
    g1, g2 = ob.vertex_groups.new(name="b1"), ob.vertex_groups.new(name="b2")
    for v in ob.data.vertices:
        t = min(max((v.co.x - (JOINT - band)) / (2 * band), 0.0), 1.0)
        if 1 - t > 0:
            g1.add([v.index], 1 - t, "REPLACE")
        if t > 0:
            g2.add([v.index], t, "REPLACE")
    for m in list(ob.modifiers):
        ob.modifiers.remove(m)
    ob.parent = ao
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = ao


def skin_tube(ob, ao):
    """Automatic weights; fall back to linear. Returns method string."""
    try:
        L.select_only(ob)
        ao.select_set(True)
        bpy.context.view_layer.objects.active = ao
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")
        n = len(ob.data.vertices)
        tot = np.zeros(n)
        for v in ob.data.vertices:
            tot[v.index] = sum(g.weight for g in v.groups)
        if len(ob.vertex_groups) == 2 and (tot > 1e-6).all():
            return "ARMATURE_AUTO"
        raise RuntimeError("auto weights left %d unweighted verts" % int((tot <= 1e-6).sum()))
    except Exception as exc:
        linear_weights(ob, ao)
        return "linear_fallback(%s)" % str(exc).strip().splitlines()[-1][:80]


def tube_metrics(ob, ao, theta_deg, rest_co, rest_tris, rest_vol, joint_idx, inner_idx):
    pb = ao.pose.bones["b2"]
    pb.rotation_mode = "QUATERNION"
    m3 = ao.data.bones["b2"].matrix_local.to_3x3()
    rot = Matrix.Rotation(math.radians(theta_deg), 3, "Y")
    pb.rotation_quaternion = (m3.inverted() @ rot @ m3).to_quaternion()
    bpy.context.view_layer.update()
    me = eval_copy(ob)
    co, tris = L.mesh_arrays(me)
    bpy.data.meshes.remove(me)
    vol = abs(signed_volume(co, tris))
    d = np.sqrt((co[:, 0] - JOINT) ** 2 + co[:, 2] ** 2)
    tip = co[rest_co[:, 0] > 0.6 - 1e-6].mean(axis=0)
    th = math.radians(theta_deg)
    exp_tip = np.array([JOINT + JOINT * math.cos(th), 0.0, -JOINT * math.sin(th)])
    tree = BVHTree.FromPolygons(co.tolist(), tris.tolist(), all_triangles=True)
    pairs = tree.overlap(tree)
    tsets = [set(t) for t in tris.tolist()]
    n_int = sum(1 for i, j in pairs if i < j and not (tsets[i] & tsets[j]))
    pb.rotation_quaternion = (1, 0, 0, 0)
    return {"volume_ratio": vol / rest_vol,
            "min_dist_axis_over_r_all": float(d[joint_idx].min() / RAD),
            "min_dist_axis_over_r_inner": float(d[inner_idx].min() / RAD),
            "self_intersect_pairs": int(n_int),
            "tip_error_m": float(np.linalg.norm(tip - exp_tip))}


def experiment_M2():
    configs = [("a_1loop", [0.3], False), ("b_2loops_pm0.02", [0.28, 0.32], False),
               ("c_3loops_pm0.025", [0.275, 0.3, 0.325], False),
               ("d_3loops_wedge", [0.275, 0.3, 0.325], True)]
    rows = []
    for n in (8, 6):
        for cname, jx, wedge in configs:
            if wedge and n != 8:
                continue
            try:
                bm, nx = build_tube(n, jx, wedge)
                ob = L.make_object(bm, "tube%d_%s" % (n, cname))
                bm.free()
                ao = make_armature()
                method = skin_tube(ob, ao)
                me = ob.data
                rest_co, rest_tris = L.mesh_arrays(me)
                rest_vol = abs(signed_volume(rest_co, rest_tris))
                joint_idx = np.where(np.abs(rest_co[:, 0] - JOINT) <= 0.05 + 1e-9)[0]
                inner_idx = joint_idx[rest_co[joint_idx, 2] < -1e-9]
                d0 = np.sqrt((rest_co[:, 0] - JOINT) ** 2 + rest_co[:, 2] ** 2)
                w2 = np.array([next((g.weight for g in me.vertices[i].groups
                                     if ob.vertex_groups[g.group].name == "b2"), 0.0) for i in joint_idx])
                closed, nonman = is_closed(me)
                for th in (90, 135):
                    row = {"sides": n, "config": cname, "angle_deg": th, "weights": method,
                           "verts": len(me.vertices), "extra_wedge_verts": nx, "closed": closed,
                           "rest_min_dist_all": float(d0[joint_idx].min() / RAD),
                           "rest_min_dist_inner": float(d0[inner_idx].min() / RAD),
                           "joint_b2_w_min": float(w2.min()), "joint_b2_w_max": float(w2.max())}
                    row.update(tube_metrics(ob, ao, th, rest_co, rest_tris, rest_vol, joint_idx, inner_idx))
                    rows.append(row)
                    print("  M2 %d %s %d vol=%.3f" % (n, cname, th, row["volume_ratio"]), flush=True)
            except Exception:
                rows.append({"sides": n, "config": cname, "error": traceback.format_exc()})
    return {
        "description": "Tube along +X (radius 0.05, length 0.6, ring angles offset pi/N, ngon end caps) with base rings at x=0,0.1,0.2,0.4,0.5,0.6 plus the joint loops of each config at joint x=0.3; bones b1 (0..0.3) and b2 (0.3..0.6). Weights: ARMATURE_AUTO if it succeeds, else linear +-0.1 m (see 'weights' column). Pose: b2 rotated about world Y through the joint (tube bends toward -Z; inner side = -Z). tip_error_m = distance of deformed end-cap centre to the rigid expectation (validates the rotation). volume_ratio = |signed volume| deformed / rest (triangulated). min_dist_axis_over_r_* = min over joint-region verts (rest |x-0.3|<=0.05) of the distance to the bend axis (line through (0.3,0,0) along Y) divided by radius; _all uses all joint-region verts, _inner only those with rest z<0; rest_* give the undeformed baseline for the same quantity. self_intersect_pairs = BVHTree.overlap(self) triangle pairs sharing no vertex (unordered). Wedge (d): 1 extra partial loop = 2 extra verts bisecting the two longitudinal edges of the single inner (-Z) quad between loop 0.3 and 0.325, joined by an edge (neighbouring quads become ngons). 6-sided d not run.",
        "units": "ratios dimensionless; counts",
        "rows": rows,
    }


# --------------------------------------------------------------------------
# M3: palette atlas bleeding (numpy only)
# --------------------------------------------------------------------------
def make_atlas(size, cell, rng):
    n = size // cell
    cols = np.empty((n * n, 3))
    for i in range(n * n):
        perm = rng.permutation(3)
        c = np.zeros(3)
        c[perm[0]] = 1.0
        c[perm[1]] = rng.random()
        cols[i] = c
    grid = cols.reshape(n, n, 3)
    return np.repeat(np.repeat(grid, cell, axis=0), cell, axis=1), grid


def mip_chain(img):
    out = [img]
    while out[-1].shape[0] > 1:
        a = out[-1]
        out.append(0.25 * (a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]))
    return out


def sample_bilinear(tex, u, v):
    """u,v arrays in [0,1]; texel space = u*size - 0.5; clamp to edge."""
    s = tex.shape[0]
    x, y = u * s - 0.5, v * s - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]

    def t(ix, iy):
        return tex[np.clip(iy, 0, s - 1), np.clip(ix, 0, s - 1)]

    return (t(x0, y0) * (1 - fx) * (1 - fy) + t(x0 + 1, y0) * fx * (1 - fy) +
            t(x0, y0 + 1) * (1 - fx) * fy + t(x0 + 1, y0 + 1) * fx * fy)


def experiment_M3():
    rng = np.random.default_rng(3003)
    rows = []
    for size in (64, 256):
        for cell in (1, 2, 4, 8, 16):
            img, grid = make_atlas(size, cell, rng)
            chain = mip_chain(img)
            n = size // cell
            c = (np.arange(n) + 0.5) * cell / size
            uu, vv = np.meshgrid(c, c)
            per_level = []
            for lvl, tex in enumerate(chain):
                s = sample_bilinear(tex, uu, vv)
                err = np.linalg.norm(s - grid, axis=-1)
                per_level.append(float(err.max()))
            clean = [e < 0.02 for e in per_level]
            contiguous = 0
            while contiguous + 1 < len(clean) and clean[contiguous + 1]:
                contiguous += 1
            # nearest on mip 0
            ix = np.clip(np.floor(uu * size).astype(int), 0, size - 1)
            iy = np.clip(np.floor(vv * size).astype(int), 0, size - 1)
            nerr = float(np.linalg.norm(img[iy, ix] - grid, axis=-1).max())
            rows.append({"atlas_px": size, "cell_px": cell, "log2_cell": int(math.log2(cell)),
                         "max_clean_mip_contiguous": contiguous if clean[0] else None,
                         "max_clean_mip_any": max((i for i, ok in enumerate(clean) if ok), default=None),
                         "linear_max_err_per_mip": [round(e, 4) for e in per_level],
                         "nearest_mip0_max_err": nerr, "nearest_mip0_clean": nerr < 0.02,
                         "rule_ok": contiguous == int(math.log2(cell)) or
                                    (contiguous >= int(math.log2(cell)))})
    return {
        "description": "Square-cell colour atlases (random saturated colours: one channel 1, one 0, one random; seed 3003), 2x2 box mip chain down to 1x1, bilinear sample at each cell centre with texel coord u*size-0.5 (clamp-to-edge). Error = RGB Euclidean distance to the true cell colour, max over all cells; clean = < 0.02. max_clean_mip_contiguous = highest k with mips 0..k all clean. nearest = nearest-texel lookup on mip 0.",
        "units": "RGB distance (0..sqrt2); mip level index",
        "rows": rows,
        "rule": "A cell of c px is clean up to mip log2(c) (cell >= 2^k px keeps mip k clean); cells of 1 px bleed from mip 1; nearest on mip 0 never bleeds when sampling cell centres.",
    }


# --------------------------------------------------------------------------
# M4: convex hull vs 255-triangle limit
# --------------------------------------------------------------------------
def hull_bm(bm_src):
    bm = bm_src.copy()
    r = bmesh.ops.convex_hull(bm, input=list(bm.verts), use_existing_faces=False)
    hull_faces = {g for g in r["geom"] if isinstance(g, bmesh.types.BMFace)}
    other = [f for f in bm.faces if f not in hull_faces]
    if other:
        bmesh.ops.delete(bm, geom=other, context="FACES_ONLY")
    loose_e = [e for e in bm.edges if not e.link_faces]
    if loose_e:
        bmesh.ops.delete(bm, geom=loose_e, context="EDGES")
    loose = [v for v in bm.verts if not v.link_faces]
    if loose:
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    return bm


def bm_to_arrays(bm):
    bm.verts.ensure_lookup_table()
    co = np.array([v.co[:] for v in bm.verts])
    tris = np.array([[v.index for v in f.verts] for f in bm.faces], dtype=np.int64)
    return co, tris


def convexity(co, tris):
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    n = np.cross(b - a, c - a)
    ln = np.linalg.norm(n, axis=1)
    ok = ln > 1e-14
    n = n[ok] / ln[ok][:, None]
    a = a[ok]
    vol = signed_volume(co, tris)
    if vol < 0:
        n = -n
    # max signed distance of any vertex in front of any face plane
    viol = max(float(((co - a[i]) @ n[i]).max()) for i in range(len(n)))
    return viol, viol <= 1e-5


def prop_bm():
    return L.build_prop()


def rock_bm():
    me = L.build_source("rock")
    bm = bmesh.new()
    bm.from_mesh(me)
    return bm


def monkey_bm():
    bm = bmesh.new()
    bmesh.ops.create_monkey(bm)
    return bm


def sphere_bm():
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
    return bm


def shrink_hull(co, tris, target_tris=None, target_verts=None):
    """Decimate COLLAPSE (triangulate on) lowering the ratio until the limit is met."""
    me = bpy.data.meshes.new("hull")
    me.from_pydata(co.tolist(), [], tris.tolist())
    me.update()
    ratio = 0.98
    if target_tris is not None:
        ratio = min(0.98, target_tris / len(tris))
    best = None
    for _ in range(60):
        r = decimate_mesh(me, decimate_type="COLLAPSE", ratio=ratio, use_collapse_triangulate=True)
        dco, dtri = L.mesh_arrays(r)
        bpy.data.meshes.remove(r)
        # drop unreferenced verts
        used = np.unique(dtri)
        okv = len(used)
        ok = (target_tris is not None and len(dtri) <= target_tris) or \
             (target_verts is not None and okv <= target_verts)
        best = (dco, dtri, ratio, okv)
        if ok:
            break
        ratio *= 0.93
    bpy.data.meshes.remove(me)
    dco, dtri, ratio, okv = best
    used = np.unique(dtri)
    remap = -np.ones(len(dco), dtype=np.int64)
    remap[used] = np.arange(len(used))
    return dco[used], remap[dtri], ratio


def experiment_M4():
    items = [("cyl16", lambda: L.build_cylinder(16)), ("cyl32", lambda: L.build_cylinder(32)),
             ("uvsphere_32x16", sphere_bm), ("suzanne", monkey_bm),
             ("prop", prop_bm), ("rock", rock_bm)]
    rows = []
    for name, builder in items:
        row = {"mesh": name}
        try:
            bm = builder()
            if name == "prop":
                row["mesh_note"] = "L1 prop is not a valid solid (edges with 3-4 faces, overlapping extrusion walls): volume skipped, hull only"
            bmesh.ops.triangulate(bm, faces=list(bm.faces))
            bm.verts.ensure_lookup_table()
            co, tris = bm_to_arrays(bm)
            nonman = sum(1 for e in bm.edges if len(e.link_faces) != 2)
            closed = nonman == 0
            mvol = abs(signed_volume(co, tris)) if closed else None
            hb = hull_bm(bm)
            hco, htri = bm_to_arrays(hb)
            hb.free()
            bm.free()
            hvol = abs(signed_volume(hco, htri))
            row.update({"mesh_verts": len(co), "mesh_tris": len(tris), "closed": closed,
                        "nonmanifold_edges": nonman, "hull_verts": len(hco), "hull_tris": len(htri),
                        "mesh_volume": mvol, "hull_volume": hvol,
                        "hull_over_volume_pct": 100 * (hvol - mvol) / mvol if mvol else None})
            viol, conv = convexity(hco, htri)
            row["hull_convex"] = conv
            for tag, kw in (("tris255", {"target_tris": 255}), ("verts32", {"target_verts": 32})):
                if tag == "tris255" and len(htri) <= 255:
                    row[tag + "_note"] = "hull already <=255 tris"
                    row[tag + "_tris"], row[tag + "_verts"] = len(htri), len(hco)
                    row[tag + "_over_volume_pct"] = row["hull_over_volume_pct"]
                    row[tag + "_convex"] = conv
                    continue
                if tag == "verts32" and len(hco) <= 32:
                    row[tag + "_note"] = "hull already <=32 verts"
                    row[tag + "_tris"], row[tag + "_verts"] = len(htri), len(hco)
                    row[tag + "_over_volume_pct"] = row["hull_over_volume_pct"]
                    row[tag + "_convex"] = conv
                    continue
                dco, dtri, ratio, = shrink_hull(hco, htri, **kw)
                dvol = abs(signed_volume(dco, dtri))
                viol, conv2 = convexity(dco, dtri)
                row[tag + "_tris"], row[tag + "_verts"] = len(dtri), len(dco)
                row[tag + "_ratio_used"] = ratio
                row[tag + "_over_volume_pct"] = 100 * (dvol - mvol) / mvol if mvol else None
                row[tag + "_vs_hull_volume_pct"] = 100 * (dvol - hvol) / hvol
                row[tag + "_convex"] = conv2
                row[tag + "_max_plane_violation"] = viol
        except Exception:
            row["error"] = traceback.format_exc()
        rows.append(row)
        print("  M4 %s hull_tris=%s" % (name, row.get("hull_tris")), flush=True)
    return {
        "description": "bmesh.ops.convex_hull on triangulated mesh verts (interior/unused geometry deleted, hull triangulated). over-volume % = (hull volume - mesh volume)/mesh volume with signed (abs) tetra-sum volume, only for closed meshes (Suzanne is not closed -> null). tris255_*/verts32_*: Decimate COLLAPSE (triangulate on) applied to the hull with the ratio lowered x0.93 per step until <=255 tris / <=32 used verts; over_volume is relative to the ORIGINAL mesh volume, vs_hull relative to the hull volume; convex = every vertex is on or behind every face plane within 1e-5 (max_plane_violation = largest signed excess, m).",
        "units": "counts; % ; volume in m^3",
        "rows": rows,
    }


# --------------------------------------------------------------------------
# M5: export verification (glTF / FBX)
# --------------------------------------------------------------------------
def make_prop_object(wn=False):
    bm = L.build_prop()
    ob = L.make_object(bm, "prop", smooth=True)
    bm.free()
    L.smooth_by_angle(ob, 30.0)
    L.ensure_uv(ob)
    L.mark_seams(ob, lambda e: not e.smooth)
    L.edit_op(ob, lambda: bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.02))
    if wn:
        m = ob.modifiers.new("wn", "WEIGHTED_NORMAL")
        m.mode = "FACE_AREA"
        m.keep_sharp = True
        L.select_only(ob)
        bpy.ops.object.modifier_apply(modifier="wn")
    return ob


def read_glb(path):
    with open(path, "rb") as f:
        data = f.read()
    magic, ver, length = struct.unpack("<III", data[:12])
    off, js = 12, None
    while off < length:
        clen, ctype = struct.unpack("<II", data[off:off + 8])
        if ctype == 0x4E4F534A:
            js = json.loads(data[off + 8:off + 8 + clen].decode("utf8"))
        off += 8 + clen
    return js


def glb_info(path):
    js = read_glb(path)
    pos, attrs, tris = [], set(), 0
    for me in js["meshes"]:
        for pr in me["primitives"]:
            a = js["accessors"][pr["attributes"]["POSITION"]]
            pos.append({"count": a["count"], "min": a["min"], "max": a["max"]})
            attrs |= set(pr["attributes"].keys())
            if "indices" in pr:
                tris += js["accessors"][pr["indices"]]["count"] // 3
    nodes = [{k: n[k] for k in ("name", "translation", "rotation", "scale") if k in n} for n in js["nodes"]]
    return {"position_accessors": pos, "position_count_total": sum(p["count"] for p in pos),
            "attributes": sorted(attrs), "tris": tris, "nodes": nodes}


def loop_table(ob):
    me = ob.data
    mw = ob.matrix_world
    nm = mw.to_3x3().inverted_safe().transposed()
    nl, npoly = len(me.loops), len(me.polygons)
    vi = np.empty(nl, dtype=np.int64)
    me.loops.foreach_get("vertex_index", vi)
    co = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3).astype(np.float64)
    wco = np.array([(mw @ Vector(c))[:] for c in co])
    cn = np.empty(nl * 3, dtype=np.float32)
    me.corner_normals.foreach_get("vector", cn)
    cn = cn.reshape(nl, 3).astype(np.float64)
    cn = np.array([(nm @ Vector(c)).normalized()[:] for c in cn])
    ls = np.empty(npoly, dtype=np.int32)
    lt = np.empty(npoly, dtype=np.int32)
    me.polygons.foreach_get("loop_start", ls)
    me.polygons.foreach_get("loop_total", lt)
    fn = np.zeros((nl, 3))
    for p in range(npoly):
        pts = wco[vi[ls[p]:ls[p] + lt[p]]]
        n = np.cross(pts, np.roll(pts, -1, axis=0)).sum(axis=0)
        fn[ls[p]:ls[p] + lt[p]] = n / np.linalg.norm(n)
    return wco[vi], cn, fn


def compare_tables(src, imp):
    sp, sc, sf = src
    ip, ic, ifn = imp
    fs = np.hstack([sp, sf])
    fi = np.hstack([ip, ifn])
    d = np.linalg.norm(fi[:, None, :] - fs[None, :, :], axis=2)
    j = d.argmin(axis=1)
    md = d.min(axis=1)
    good = md < 1e-3
    ang = np.degrees(np.arccos(np.clip((ic[good] * sc[j[good]]).sum(1), -1, 1)))
    return {"src_loops": len(sp), "imp_loops": len(ip), "unmatched_loops": int((~good).sum()),
            "max_normal_diff_deg": float(ang.max()) if len(ang) else None,
            "mean_normal_diff_deg": float(ang.mean()) if len(ang) else None,
            "loops_over_1deg": int((ang > 1.0).sum())}


def import_fbx(path):
    L.cleanup()
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def experiment_M5(tmp):
    os.makedirs(tmp, exist_ok=True)
    res = {"rows": [], "units": ""}
    # ---- glTF ----
    ob = make_prop_object()
    nv, nt, ng = L.gpu_counts(ob)
    res["prop_blender_verts"], res["prop_tris"], res["prop_gpu_verts"] = nv, nt, ng
    p = os.path.join(tmp, "prop.glb")
    bpy.ops.export_scene.gltf(filepath=p, export_format="GLB")
    gi = glb_info(p)
    res["gltf_prop"] = gi
    res["gltf_position_count_equals_gpu"] = gi["position_count_total"] == ng
    # cube axis check
    for tag, move_obj in (("obj_at_z1", True), ("verts_at_z1", False)):
        bm = L.build_cube(1.0)
        if not move_obj:
            bmesh.ops.translate(bm, vec=(0, 0, 1), verts=list(bm.verts))
        cob = L.make_object(bm, "cube2m")
        bm.free()
        if move_obj:
            cob.location = (0, 0, 1)
        cp = os.path.join(tmp, "cube_%s.glb" % tag)
        bpy.ops.export_scene.gltf(filepath=cp, export_format="GLB")
        ci = glb_info(cp)
        acc = ci["position_accessors"][0]
        tr = ci["nodes"][0].get("translation", [0, 0, 0]) if ci["nodes"] else [0, 0, 0]
        res["gltf_cube_" + tag] = {
            "accessor_min": acc["min"], "accessor_max": acc["max"], "node_translation": tr,
            "world_y_range": [acc["min"][1] + tr[1], acc["max"][1] + tr[1]],
            "world_z_range": [acc["min"][2] + tr[2], acc["max"][2] + tr[2]]}
    # ---- FBX defaults ----
    rna = bpy.ops.export_scene.fbx.get_rna_type().properties
    res["fbx_defaults"] = {k: (rna[k].default if rna[k].type != "ENUM" or not rna[k].is_enum_flag
                               else sorted(rna[k].default_flag))
                           for k in ("global_scale", "apply_unit_scale", "axis_forward", "axis_up",
                                     "apply_scale_options", "mesh_smooth_type", "use_triangles",
                                     "bake_space_transform", "use_mesh_modifiers", "add_leaf_bones")
                           if k in rna}
    # ---- FBX round trips ----
    variants = [("A_default", False, False, None), ("B_triangulate", False, True, None),
                ("C_weighted_normal", True, False, None), ("D_wn_plus_triangulate", True, True, None),
                ("D_wn_triangulate_smooth_FACE", True, True, "FACE"),
                ("D_wn_triangulate_smooth_EDGE", True, True, "EDGE")]
    for name, wn, tri, smooth in variants:
        row = {"variant": name}
        try:
            ob = make_prop_object(wn=wn)
            src = loop_table(ob)
            row["src_has_custom_normals"] = bool(ob.data.has_custom_normals)
            src_dims = list(ob.dimensions)
            path = os.path.join(tmp, name + ".fbx")
            kw = {"filepath": path}
            if tri:
                kw["use_triangles"] = True
            if smooth:
                kw["mesh_smooth_type"] = smooth
            bpy.ops.export_scene.fbx(**kw)
            objs = import_fbx(path)
            meshes = [o for o in objs if o.type == "MESH"]
            io = meshes[0]
            row["import_objects"] = [o.type for o in objs]
            row["src_dimensions"] = src_dims
            row["imp_has_custom_normals"] = bool(io.data.has_custom_normals)
            row["imp_dimensions"] = list(io.dimensions)
            row["imp_location"] = list(io.location)
            row["imp_rotation_deg"] = [math.degrees(a) for a in io.rotation_euler]
            row["imp_scale"] = list(io.scale)
            row["imp_loops_tris"] = len(io.data.loops) // 3 if tri else None
            row.update(compare_tables(src, loop_table(io)))
        except Exception:
            row["error"] = traceback.format_exc()
        res["rows"].append(row)
        print("  M5 %s %s" % (name, "ERROR" if "error" in row else "ok"), flush=True)
    res["description"] = "Prop from L1 (Smooth by Angle 30, seams on sharp edges, ANGLE_BASED unwrap). glTF: export_format GLB, default settings, GLB JSON parsed with struct+json; POSITION count summed over primitives vs the L1 GPU-vertex count of the same mesh. Cube check: 2 m cube at z 0..2 in two ways (object at (0,0,1) -> node translation; or vertices offset -> accessor values). FBX: defaults read from the operator RNA; each variant exported and re-imported into a clean scene; objects' dimensions/location/rotation/scale reported. Normal comparison: for every re-imported loop find the source loop with same world position + face normal (6D nearest, match tolerance 1e-3) and report the angle between corner normals (max/mean; loops over 1 deg)."
    return res


# --------------------------------------------------------------------------
# M6: defaults dump
# --------------------------------------------------------------------------
def jsonable(v):
    if isinstance(v, set):
        return sorted(v)
    if hasattr(v, "__len__") and not isinstance(v, str):
        try:
            return [jsonable(x) for x in v]
        except Exception:
            return str(v)
    if isinstance(v, (int, float, str, bool)) or v is None:
        return v
    return str(v)


def op_defaults(op, names=None):
    props = op.get_rna_type().properties
    out = {}
    for p in props:
        if p.identifier == "rna_type":
            continue
        if names is not None and p.identifier not in names:
            continue
        d = p.default_flag if getattr(p, "is_enum_flag", False) else \
            (p.default_array[:] if getattr(p, "is_array", False) and p.type != "STRING" else p.default)
        out[p.identifier] = jsonable(d)
    return out


def experiment_M6():
    rows = []

    def add(item, d):
        for k, v in d.items():
            rows.append({"item": item, "prop": k, "default": v})

    L.cleanup()
    bm = L.build_cube()
    ob = L.new_object(bm, "m6")
    bm.free()
    for mtype, key, names in (("WEIGHTED_NORMAL", "WeightedNormal modifier",
                               ["mode", "weight", "thresh", "keep_sharp", "use_face_influence"]),
                              ("TRIANGULATE", "Triangulate modifier",
                               ["quad_method", "ngon_method", "min_vertices", "keep_custom_normals"]),
                              ("DECIMATE", "Decimate modifier", None)):
        m = ob.modifiers.new("t", mtype)
        d = {}
        for p in m.bl_rna.properties:
            if p.identifier in ("rna_type", "name", "type", "persistent_uid", "execution_time", "is_active",
                                "is_override_data", "show_viewport", "show_render", "show_in_editmode",
                                "show_on_cage", "show_expanded", "use_pin_to_last", "use_apply_on_spline") or (names and p.identifier not in names):
                continue
            d[p.identifier] = jsonable(getattr(m, p.identifier))
        add(key, d)
        ob.modifiers.remove(m)
    ops = [("shade_smooth_by_angle", bpy.ops.object, ["angle", "keep_sharp_edges"]),
           ("shade_auto_smooth", bpy.ops.object, ["angle"]),
           ("smart_project", bpy.ops.uv, ["angle_limit", "island_margin"]),
           ("unwrap", bpy.ops.uv, ["method", "margin"]),
           ("pack_islands", bpy.ops.uv, ["margin", "margin_method"])]
    for name, ns, names in ops:
        try:
            op = getattr(ns, name)
            d = op_defaults(op)
            full = {k: v for k, v in d.items() if k in names}
            if "angle" in full or "angle_limit" in full:
                for k in list(full):
                    if isinstance(full[k], float) and k.startswith("angle"):
                        full[k + "_deg"] = math.degrees(full[k])
            add("bpy.ops.%s.%s" % (ns.__name__.split(".")[-1], name), full)
            rows.append({"item": "bpy.ops.%s.%s" % (ns.__name__.split(".")[-1], name),
                         "prop": "(all properties)", "default": sorted(d)})
        except Exception as exc:
            rows.append({"item": "bpy.ops.%s.%s" % (ns.__name__.split(".")[-1], name),
                         "prop": "error", "default": str(exc)[:200]})
    b = bpy.context.scene.render.bake
    add("scene.render.bake (factory startup)",
        {k: jsonable(getattr(b, k)) for k in ("margin", "margin_type", "use_cage", "cage_extrusion",
                                              "max_ray_distance", "normal_space", "normal_r",
                                              "normal_g", "normal_b")})
    return {"description": "Defaults read from the 5.3 API: modifier defaults by adding a fresh modifier and reading its properties; operator defaults via bpy.ops.X.get_rna_type().properties[...].default (angles in radians, *_deg added); bake settings from scene.render.bake after --factory-startup.",
            "units": "as in the API", "rows": rows}


# --------------------------------------------------------------------------
# M7: cylinder silhouette error
# --------------------------------------------------------------------------
SS = 8


def experiment_M7():
    Ns = [6, 8, 12, 16, 24, 32]
    scan = list(range(3, 65))
    rows, minrows = [], []
    for H in (20, 50, 100, 200):
        W = H + 6
        M = W * SS
        g = (np.arange(M) + 0.5) / SS - W / 2.0
        X, Y = np.meshgrid(g, g)
        rho = np.hypot(X, Y)
        theta = np.arctan2(Y, X)
        R = H / 2.0
        circle = rho <= R

        def poly_mask(N):
            sector = 2 * np.pi / N
            ang = np.mod(theta, sector) - sector / 2
            return rho <= R * math.cos(math.pi / N) / np.cos(ang)

        def cov(mask):
            return mask.reshape(W, SS, W, SS).mean(axis=(1, 3))

        ccov = cov(circle)

        def n_bad(N):
            return int((np.abs(cov(poly_mask(N)) - ccov) > 0.5).sum())

        for N in Ns:
            pm = poly_mask(N)
            pcov = cov(pm)
            sag = R * (1 - math.cos(math.pi / N))
            # raster gap: along rays, find radius where bilinear-interpolated mask crosses 0.5
            fm = pm.astype(float)
            gaps = []
            sector = 2 * np.pi / N
            for a in np.linspace(0, sector, 41):  # one sector suffices (symmetry); includes vertex and mid-edge angles
                rs = np.arange(R - 2 * sag - 1.0, R + 1.0, 1 / 64)
                px = rs * math.cos(a) + W / 2.0
                py = rs * math.sin(a) + W / 2.0
                fx, fy = px * SS - 0.5, py * SS - 0.5
                x0, y0 = np.floor(fx).astype(int), np.floor(fy).astype(int)
                tx, ty = fx - x0, fy - y0
                x0c, y0c = np.clip(x0, 0, M - 2), np.clip(y0, 0, M - 2)
                v = (fm[y0c, x0c] * (1 - tx) * (1 - ty) + fm[y0c, x0c + 1] * tx * (1 - ty) +
                     fm[y0c + 1, x0c] * (1 - tx) * ty + fm[y0c + 1, x0c + 1] * tx * ty)
                idx = np.where(v < 0.5)[0]
                r_edge = rs[idx[0]] if len(idx) else rs[-1]
                gaps.append(R - r_edge)
            rows.append({"H_px": H, "N": N, "sagitta_formula_px": sag,
                         "max_gap_raster_px": float(max(gaps)),
                         "gap_diff_vs_formula_px": float(max(gaps) - sag),
                         "pixels_cov_diff_gt50pct": n_bad(N),
                         "pixels_cov_diff_gt25pct": int((np.abs(pcov - ccov) > 0.25).sum()),
                         "max_cov_diff": float(np.abs(pcov - ccov).max())})
            print("  M7 H=%d N=%d gap=%.3f sag=%.3f" % (H, N, max(gaps), sag), flush=True)
        smallest = next((N for N in scan if n_bad(N) == 0), None)
        rec = {"H_px": H, "smallest_N_no_pixel_gt50pct": smallest}
        for tol in (0.5, 1.0):
            rec["N_min_tol%.1f" % tol] = int(math.floor(math.pi / math.acos(1 - 2 * tol / H))) + 1
        minrows.append(rec)
    return {
        "description": "Orthographic view along the cylinder axis = N-gon inscribed in a circle of diameter H px (vertex at angle 0) vs true circle, canvas H+6 px, 8x8 supersampling per pixel (coverage = fraction of sub-samples inside). max_gap_raster_px = largest radial distance between circle and polygon boundary measured from the polygon's sub-sample raster along rays through one symmetry sector (bilinear 0.5 crossing, 1/64 px steps; resolution limit ~1/16 px); sagitta_formula_px = (H/2)(1-cos(pi/N)). pixels_cov_diff_gt50pct = pixels whose coverage differs by more than 0.5. smallest_N_no_pixel_gt50pct scans N=3..64; N_min = floor(pi/acos(1-2*tol/H))+1.",
        "units": "px; counts",
        "rows": rows,
        "smallest_N": minrows,
    }


# --------------------------------------------------------------------------
# Driver / output
# --------------------------------------------------------------------------
EXPERIMENTS = [("M1", experiment_M1), ("M2", experiment_M2), ("M3", experiment_M3),
               ("M4", experiment_M4), ("M5", None), ("M6", experiment_M6), ("M7", experiment_M7)]


def write_md(out_dir):
    md = ["# Low-poly lab results, round 2 (M1-M7)", "",
          "Auto-generated by lab/lowpoly_lab2.py (Blender %s). Meters unless stated." % bpy.app.version_string, ""]
    for name, _ in EXPERIMENTS:
        p = os.path.join(out_dir, name + ".json")
        if os.path.exists(p):
            with open(p) as f:
                md.append(L.experiment_md(name, json.load(f)))
    path = os.path.join(out_dir, "RESULTS_lowpoly2.md")
    with open(path, "w") as f:
        f.write("\n".join(md))
    return path


def main():
    global OUT_DIR
    OUT_DIR, only = L.parse_args()
    L.OUT_DIR = OUT_DIR
    os.makedirs(OUT_DIR, exist_ok=True)
    files = []
    for name, fn in EXPERIMENTS:
        if only and name != only:
            continue
        t0 = time.time()
        print("%s start" % name, flush=True)
        tmp = os.path.join(OUT_DIR, "_m5_tmp")
        try:
            r = experiment_M5(tmp) if name == "M5" else fn()
            res = L.clean(r)
        except Exception:
            res = {"description": "FAILED", "units": "", "rows": [], "error": traceback.format_exc()}
            print(res["error"], flush=True)
        if name == "M5":
            shutil.rmtree(tmp, ignore_errors=True)
        try:
            L.cleanup()
        except Exception:
            pass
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
