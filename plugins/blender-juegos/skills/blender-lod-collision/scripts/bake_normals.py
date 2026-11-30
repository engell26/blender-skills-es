"""Tangent-space normal bake high -> low with Cycles (CPU, few samples) plus a gradient/seam quality report.

Usage:
  blender -b f.blend -P bake_normals.py -- --high High [High2 ...] --low Low [--size 1024] [--extrusion auto|0.02]
        [--margin auto|8] [--margin-type ADJACENT_FACES|EXTEND] [--samples 4] [--green up|down] [--out low_n.png]
  blender -b --factory-startup -P bake_normals.py -- --demo
Setup (lab L5, rule 4): selected-to-active, NORMAL, TANGENT space (MikkTSpace), CPU, adaptive sampling and denoise off,
image Non-Color float, use_cage False. Blender defaults are margin 16, cage_extrusion 0, max_ray_distance 0 (no limit):
- extrusion auto = 1.1 x the largest distance from the high's surface (5000 area-weighted samples + all verts) to the low
  (BVHTree.find_nearest); max_ray_distance = 2 x extrusion (rule of thumb [fuente: Blender manual / Marmoset], not measured);
- margin auto = max(4, size / 128) px (4@512, 8@1024, 16@2048, 32@4096: derived, no primary source);
- --green down bakes Y- (Unreal) by setting normal_g = NEG_Y; the default Y+ is what Blender, Unity and Godot read.
The low's material slots are swapped for a temporary bake material and restored afterwards; the baked image is
bpy.data.images["<low>_normal"] and, with --out, a PNG. Scene render settings are restored.
Warnings (rule 4): the evaluated low has quads/n-gons (triangulate first: Triangulate modifier, same triangulation
exported); sharp edges that are neither seams nor UV-island borders (hard edge without a seam leaves a gradient:
Marmoset, Sidney Eliot); no sharp edges on a mesh whose neighbouring faces differ > 30 deg (all-smooth: expect 20+ deg
gradients and 86-89 deg jumps over edges, lab L5 case a); no UV map; margin < size/128.
Report (as lab L5): face_centre_mean/max_dev_deg = angle between the baked normal and (0,0,1) over texels in the central
60 % of each polygon (quads: s,t in [0.2,0.8]; triangles and fans: barycentric >= 0.1333); seam_*/fold_* = angle between
baked normals 2 texels inside either side of an edge (8 points along 15-85 %), grouped into UV-island borders (seam) and
edges interior to an island (fold). Lab L5 case b (Smooth by Angle 30 + seams on every sharp edge): centre 2.8 deg,
seams 24.8 deg max; case a (all smooth, 1 island): 21.6 deg centre.
Python: import bake_normals; bake_normals.run(high=["High"], low="Low", size=512)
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


def eval_world(ob):
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    me.calc_loop_triangles()
    nv = len(me.vertices)
    co = np.empty(nv * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    tr = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", tr)
    mw = np.array(ob.matrix_world)
    co = co.reshape(nv, 3).astype(np.float64) @ mw[:3, :3].T + mw[:3, 3]
    return me, co, tr.reshape(-1, 3)


def max_distance_high_to_low(high_objs, low_co, low_tr):
    tree = BVHTree.FromPolygons(low_co.tolist(), low_tr.tolist(), all_triangles=True)
    rng = np.random.default_rng(777)
    worst = 0.0
    for ob in high_objs:
        me, co, tr = eval_world(ob)
        bpy.data.meshes.remove(me)
        a, b, c = co[tr[:, 0]], co[tr[:, 1]], co[tr[:, 2]]
        area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        idx = rng.choice(len(tr), size=5000, p=area / area.sum())
        r1, r2 = np.sqrt(rng.random(5000)), rng.random(5000)
        pts = (1 - r1)[:, None] * a[idx] + (r1 * (1 - r2))[:, None] * b[idx] + (r1 * r2)[:, None] * c[idx]
        for p in np.concatenate([pts, co]):
            hit = tree.find_nearest(Vector(p))
            if hit[3] is not None:
                worst = max(worst, hit[3])
    return worst


def _uv_at(loop, v, uvl):
    return loop[uvl].uv if loop.vert == v else loop.link_loop_next[uvl].uv


def edge_audit(me):
    """Counts on the evaluated low: polygons that are not triangles, sharp edges without seam/UV border, all-smooth."""
    bm = bmesh.new()
    bm.from_mesh(me)
    uvl = bm.loops.layers.uv.active
    n_poly = len(bm.faces)
    non_tri = sum(1 for f in bm.faces if len(f.verts) != 3)
    sharp, sharp_no_seam, hard_angle_smooth = 0, 0, 0
    for e in bm.edges:
        lf = list(e.link_loops)
        if len(lf) != 2:
            continue
        uv_border = e.seam
        if uvl is not None and not uv_border:
            v0, v1 = e.verts
            la, lb = lf
            uv_border = not (np.allclose(_uv_at(la, v0, uvl), _uv_at(lb, v0, uvl), atol=1e-6) and
                             np.allclose(_uv_at(la, v1, uvl), _uv_at(lb, v1, uvl), atol=1e-6))
        if not e.smooth:
            sharp += 1
            if not uv_border:
                sharp_no_seam += 1
        elif e.calc_face_angle(0.0) > math.radians(30.0):
            hard_angle_smooth += 1
    bm.free()
    return {"polys": n_poly, "non_triangles": non_tri, "sharp_edges": sharp, "sharp_without_seam": sharp_no_seam,
            "smooth_edges_over_30deg": hard_angle_smooth, "has_uv": uvl is not None}


def decode(px, size, x, y):
    i = np.clip(np.floor(x * size).astype(int), 0, size - 1)
    j = np.clip(np.floor(y * size).astype(int), 0, size - 1)
    n = px[j, i, :3] * 2.0 - 1.0
    return n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)


def analyze(me, px, size):
    """Lab L5 metrics on the baked pixels (size x size x 4, float)."""
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.edges.ensure_lookup_table()
    uvl = bm.loops.layers.uv.active
    devs = []
    for f in bm.faces:
        p = np.array([l[uvl].uv[:] for l in f.loops], dtype=np.float64)
        regions = []
        if len(p) == 4 and abs(np.linalg.det(np.column_stack([p[1] - p[0], p[3] - p[0]]))) > 1e-9:
            regions.append(("quad", p))
        else:
            regions += [("tri", np.array([p[0], p[i], p[i + 1]])) for i in range(1, len(p) - 1)]
        for kind, q in regions:
            x0, x1 = int(max(math.floor(q[:, 0].min() * size), 0)), int(min(math.ceil(q[:, 0].max() * size), size))
            y0, y1 = int(max(math.floor(q[:, 1].min() * size), 0)), int(min(math.ceil(q[:, 1].max() * size), size))
            if x1 <= x0 or y1 <= y0:
                continue
            gx, gy = np.meshgrid((np.arange(x0, x1) + 0.5) / size, (np.arange(y0, y1) + 0.5) / size)
            if kind == "quad":
                M = np.column_stack([q[1] - q[0], q[3] - q[0]])
                d = np.stack([gx - q[0, 0], gy - q[0, 1]], axis=-1) @ np.linalg.inv(M).T
                mask = (d[..., 0] >= 0.2) & (d[..., 0] <= 0.8) & (d[..., 1] >= 0.2) & (d[..., 1] <= 0.8)
            else:
                M = np.column_stack([q[1] - q[0], q[2] - q[0]])
                if abs(np.linalg.det(M)) < 1e-12:
                    continue
                d = np.stack([gx - q[0, 0], gy - q[0, 1]], axis=-1) @ np.linalg.inv(M).T
                l1, l2 = d[..., 0], d[..., 1]
                mask = (l1 >= 0.1333) & (l2 >= 0.1333) & (1 - l1 - l2 >= 0.1333)
            if not mask.any():
                continue
            n = px[y0:y1, x0:x1, :3][mask] * 2.0 - 1.0
            n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
            devs.append(np.degrees(np.arccos(np.clip(n[:, 2], -1, 1))))
    cls = {"seam": [], "fold": []}
    ts = np.linspace(0.15, 0.85, 8)
    off = 2.0 / size
    for e in bm.edges:
        if len(e.link_faces) != 2:
            continue
        side_n, side_uv = [], []
        for f in e.link_faces:
            uv = {l.vert.index: np.array(l[uvl].uv[:]) for l in f.loops}
            a, b = uv[e.verts[0].index], uv[e.verts[1].index]
            cen = np.mean([l[uvl].uv[:] for l in f.loops], axis=0)
            dv = b - a
            nrm = np.array([-dv[1], dv[0]])
            nrm /= max(np.linalg.norm(nrm), 1e-12)
            if nrm @ (cen - a) < 0:
                nrm = -nrm
            pts = a[None, :] + ts[:, None] * dv[None, :] + off * nrm[None, :]
            side_n.append(decode(px, size, pts[:, 0], pts[:, 1]))
            side_uv.append((a, b))
        same = (np.allclose(side_uv[0][0], side_uv[1][0], atol=1e-6) and np.allclose(side_uv[0][1], side_uv[1][1], atol=1e-6)) or \
               (np.allclose(side_uv[0][0], side_uv[1][1], atol=1e-6) and np.allclose(side_uv[0][1], side_uv[1][0], atol=1e-6))
        ang = np.degrees(np.arccos(np.clip((side_n[0] * side_n[1]).sum(axis=1), -1, 1)))
        cls["fold" if same else "seam"].append(ang)
    bm.free()
    dev = np.concatenate(devs) if devs else np.array([0.0])
    out = {"face_centre_mean_dev_deg": round(float(dev.mean()), 3), "face_centre_max_dev_deg": round(float(dev.max()), 3)}
    for k, v in cls.items():
        out["edges_" + k] = len(v)
        out[k + "_max_angle_deg"] = round(float(np.max(v)), 2) if v else None
        out[k + "_mean_angle_deg"] = round(float(np.mean(v)), 2) if v else None
    return out


def run(high=None, low=None, size=1024, extrusion="auto", margin="auto", margin_type="ADJACENT_FACES", samples=4,
        green="up", out=None, demo=False, **_):
    if demo:
        return _demo()
    highs = bx.objects(high if isinstance(high, list) else [high])
    lowob = bx.objects([low])[0]
    size = int(size)
    scn = bpy.context.scene
    bake = scn.render.bake
    saved = dict(engine=scn.render.engine, device=scn.cycles.device, samples=scn.cycles.samples,
                 adaptive=scn.cycles.use_adaptive_sampling, denoise=scn.cycles.use_denoising,
                 sel=bake.use_selected_to_active, ext=bake.cage_extrusion, ray=bake.max_ray_distance,
                 margin=bake.margin, mtype=bake.margin_type, space=bake.normal_space, g=bake.normal_g,
                 cage=bake.use_cage, clear=bake.use_clear)
    lme, lco, ltr = eval_world(lowob)
    bpy.data.meshes.remove(lme)
    need = max_distance_high_to_low(highs, lco, ltr)
    ext = 1.1 * need if str(extrusion) == "auto" else float(extrusion)
    mar = max(4, int(round(size / 128.0))) if str(margin) == "auto" else int(margin)
    res = {"ok": True, "size": size, "max_high_to_low_distance": round(need, 5), "extrusion": round(ext, 5), "extrusion_mode": str(extrusion),
           "max_ray_distance": round(2.0 * ext, 5), "margin_px": mar, "margin_type": margin_type, "samples": int(samples),
           "green": "Y+ (OpenGL)" if green == "up" else "Y- (DirectX/Unreal)", "verdict": []}
    v = res["verdict"]
    ev = bpy.data.meshes.new_from_object(lowob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    audit = edge_audit(ev)
    bpy.data.meshes.remove(ev)
    res["low_audit"] = audit
    if not audit["has_uv"]:
        raise ValueError("the low has no UV map: unwrap it first")
    if audit["non_triangles"]:
        v.append("[regla 4] low has %d non-triangle polygons: triangulate first (Triangulate modifier or Ctrl+T) and export the same triangulation" % audit["non_triangles"])
    if audit["sharp_without_seam"]:
        v.append("[regla 4] %d sharp edge(s) are neither seams nor UV borders: hard edge without a UV split leaves a gradient/artifact" % audit["sharp_without_seam"])
    if audit["sharp_edges"] == 0 and audit["smooth_edges_over_30deg"] > 0:
        v.append("[regla 4] all-smooth low with %d edges > 30 deg: expect 20+ deg gradients and 86-89 deg jumps over edges (lab L5 case a); use Smooth by Angle + seams" % audit["smooth_edges_over_30deg"])
    if ext < need:
        v.append("[regla 4] extrusion %.4f < the largest high-to-low distance %.4f: rays start inside the high and miss it (details drop out); use auto or > %.4f"
                 % (ext, need, need))
    if mar < size / 128.0 - 1e-9:
        v.append("[regla 4] margin %d px < size/128 = %.1f px" % (mar, size / 128.0))
    # swap materials for a temporary bake material
    me = lowob.data
    orig_mats = list(me.materials)
    orig_idx = np.empty(len(me.polygons), dtype=np.int32)
    me.polygons.foreach_get("material_index", orig_idx)
    name = lowob.name + "_normal"
    old_img = bpy.data.images.get(name)
    if old_img is not None:
        bpy.data.images.remove(old_img)
    img = bpy.data.images.new(name, size, size, alpha=False, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    mat = bpy.data.materials.new("_bake_tmp")
    mat.use_nodes = True
    tn = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tn.image = img
    mat.node_tree.nodes.active = tn
    me.materials.clear()
    me.materials.append(mat)
    me.polygons.foreach_set("material_index", np.zeros(len(me.polygons), dtype=np.int32))
    try:
        scn.render.engine = "CYCLES"
        scn.cycles.device = "CPU"
        scn.cycles.samples = int(samples)
        scn.cycles.use_adaptive_sampling = False
        scn.cycles.use_denoising = False
        bake.use_selected_to_active = True
        bake.use_cage = False
        bake.cage_extrusion = ext
        bake.max_ray_distance = 2.0 * ext
        bake.margin = mar
        bake.margin_type = margin_type
        bake.normal_space = "TANGENT"
        bake.normal_g = "POS_Y" if green == "up" else "NEG_Y"
        bake.use_clear = True
        bx.select_only(highs + [lowob], active=lowob)
        bpy.ops.object.bake(type="NORMAL")
        px = np.empty(size * size * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(size, size, 4)
        ev = bpy.data.meshes.new_from_object(lowob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        res["metrics"] = analyze(ev, px, size)
        bpy.data.meshes.remove(ev)
        if out:
            img.filepath_raw = bpy.path.abspath(out)
            img.file_format = "PNG"
            img.save()
            res["png"] = out
        res["image"] = name
        m = res["metrics"]
        v.append("[regla 4] face-centre gradient mean %.1f deg (max %.1f); seam max %s deg, fold max %s deg. Reference lab L5: hard edges + seams 2.8 deg centre; all-smooth 21.6 deg"
                 % (m["face_centre_mean_dev_deg"], m["face_centre_max_dev_deg"], m["seam_max_angle_deg"], m["fold_max_angle_deg"]))
    finally:
        me.materials.clear()
        for mt in orig_mats:
            me.materials.append(mt)
        if orig_mats:
            me.polygons.foreach_set("material_index", orig_idx)
        bpy.data.materials.remove(mat)
        scn.render.engine, scn.cycles.device, scn.cycles.samples = saved["engine"], saved["device"], saved["samples"]
        scn.cycles.use_adaptive_sampling, scn.cycles.use_denoising = saved["adaptive"], saved["denoise"]
        bake.use_selected_to_active, bake.cage_extrusion, bake.max_ray_distance = saved["sel"], saved["ext"], saved["ray"]
        bake.margin, bake.margin_type, bake.normal_space, bake.normal_g = saved["margin"], saved["mtype"], saved["space"], saved["g"]
        bake.use_cage, bake.use_clear = saved["cage"], saved["clear"]
    res["ok"] = not any(s.startswith("[regla 4]") and "face-centre gradient" not in s for s in v)
    return res


# --- demo: the lab L5 cube cases ---------------------------------------------------------------------------
def _cross_tree_edges(bm):
    bm.faces.ensure_lookup_table()
    seen, tree, queue = {0}, set(), [0]
    while queue:
        f = bm.faces[queue.pop(0)]
        for e in f.edges:
            for g in e.link_faces:
                if g.index not in seen:
                    seen.add(g.index)
                    tree.add(e.index)
                    queue.append(g.index)
    return tree


def _edit_op(ob, fn):
    bx.select_only([ob])
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        bpy.ops.mesh.select_all(action="SELECT")
        fn()
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")


def _cube_obj(name):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _demo_low(name, variant, triangulate=False):
    ob = _cube_obj(name)
    me = ob.data
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.uv_layers.new(name="UVMap")
    bx.select_only([ob])
    if variant != "a":
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(30.0))
    bm = bmesh.new()
    bm.from_mesh(me)
    tree = _cross_tree_edges(bm)
    for e in bm.edges:
        e.seam = (not e.smooth) if variant == "b" else (e.index not in tree)
    bm.to_mesh(me)
    bm.free()
    _edit_op(ob, lambda: bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.03))
    if triangulate:
        m = ob.modifiers.new("Tri", "TRIANGULATE")
        m.keep_custom_normals = True
    return ob


def _demo_high():
    ob = _cube_obj("High")
    m = ob.modifiers.new("bevel", "BEVEL")
    m.width, m.segments, m.limit_method = 0.05, 4, "ANGLE"
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    ob.modifiers.clear()
    ob.data = me
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    return ob


def _slim(r):
    keep = ("size", "max_high_to_low_distance", "extrusion", "max_ray_distance", "margin_px", "metrics", "low_audit", "verdict", "ok")
    return {k: r[k] for k in keep if k in r}


def _demo():
    res = {"ok": True, "cases": {}}
    cases = [("a_all_smooth_1_island", "a", False, "auto"), ("b_sharp_seams_6_islands_L5", "b", False, "auto"),
             ("b_sharp_seams_triangulated", "b", True, "auto"), ("c_sharp_no_seams_cross", "c", False, "auto"),
             ("b_extrusion_too_small_0.005", "b", True, 0.005)]
    for label, variant, tri, ext in cases:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        _demo_high()
        _demo_low("Low", variant, tri)
        res["cases"][label] = _slim(run(high=["High"], low="Low", size=256, extrusion=ext, margin="auto", samples=1,
                                        margin_type="EXTEND"))
    return res


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--high", nargs="+", default=None)
    p.add_argument("--low", default=None)
    p.add_argument("--size", type=int, default=1024)
    p.add_argument("--extrusion", default="auto")
    p.add_argument("--margin", default="auto")
    p.add_argument("--margin-type", dest="margin_type", default="ADJACENT_FACES", choices=["ADJACENT_FACES", "EXTEND"])
    p.add_argument("--samples", type=int, default=4)
    p.add_argument("--green", default="up", choices=["up", "down"])
    p.add_argument("--out", default=None)
    p.add_argument("--demo", action="store_true")
    bx.cli(run, p)
