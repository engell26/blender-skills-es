"""Shading audit for hard-surface meshes: corner-normal deviation, non-planar n-gons, modifier stack.

Usage:
  blender -b f.blend -P shading_audit.py -- --obj Prop [--min-area-frac 0.5] [--screen-px 1000]
  blender -b --factory-startup -P shading_audit.py -- --demo
Metric (lab E7): on the EVALUATED mesh, for the corners of the big faces (area > min_area_frac of the
largest face) the angle between the corner normal and the true face normal; reports max and p95.
Flat faces should read ~0 deg; a smooth bevelled cube without a fix reads ~29 deg (1 segment).
Also: non-planar n-gons (>= 5 verts; max vertex-to-plane distance / sqrt(area)), and the stack:
Weighted Normal present + keep_sharp, Smooth by Angle (node group) above Weighted Normal, Bevel width
vs the smallest object dimension (warn > 5%) and vs the readable minimum w_min = 2*S/H when
--screen-px H is given (S = largest dimension). Thresholds are ours (audit heuristics, not sources).
Python: import shading_audit; shading_audit.run(obj="Prop", screen_px=1000)
"""
import math
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

DEV_WARN = 5.0        # deg; E7: Weighted Normal gives 4 deg at 10% bevel, 1 seg -> still clean
NONPLANAR_REL = 0.01  # max plane distance / sqrt(area)
BEVEL_MAX_FRAC = 0.05


def corner_deviation(ob, min_area_frac=0.5):
    """(max_deg, p95_deg, n_big_faces, n_polys, n_curved_skipped) on big PLANAR faces (evaluated).

    Faces that belong to a curved surface (cylinder/cone sides) are skipped: there the corner normal
    SHOULD lean by ~180/N deg. See _planar_faces."""
    import numpy as np
    eo = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = eo.to_mesh()
    try:
        npoly, nl = len(me.polygons), len(me.loops)
        if npoly == 0:
            return 0.0, 0.0, 0, 0, 0
        start = np.empty(npoly, dtype=np.int32)
        total = np.empty(npoly, dtype=np.int32)
        me.polygons.foreach_get("loop_start", start)
        me.polygons.foreach_get("loop_total", total)
        cn = np.empty(nl * 3, dtype=np.float32)
        me.corner_normals.foreach_get("vector", cn)
        cn = cn.reshape(nl, 3).astype(np.float64)
        pn = np.empty(npoly * 3, dtype=np.float32)
        me.polygon_normals.foreach_get("vector", pn)
        pn = pn.reshape(npoly, 3).astype(np.float64)
        area = np.empty(npoly, dtype=np.float32)
        me.polygons.foreach_get("area", area)
        big = np.where(area > min_area_frac * area.max())[0]
        big, n_curved = _planar_faces(me, big, pn, area)
        if len(big) == 0:
            return 0.0, 0.0, 0, npoly, n_curved
        devs = []
        for p in big:
            c = cn[start[p]:start[p] + total[p]]
            c = c / np.maximum(np.linalg.norm(c, axis=1)[:, None], 1e-12)
            devs.append(np.degrees(np.arccos(np.clip(c @ pn[p], -1.0, 1.0))))
        d = np.concatenate(devs)
        return float(d.max()), float(np.percentile(d, 95)), int(len(big)), npoly, n_curved
    finally:
        eo.to_mesh_clear()


CURVED_MAX_DEG = 45.0   # dihedral to a similar-size neighbour below this -> face is a facet of a curve
CURVED_MIN_DEG = 0.5    # below this the neighbour is coplanar (same flat region)
CURVED_AREA_RATIO = 0.5


def _planar_faces(me, faces, pn, area):
    """Split candidate faces: drop those with a neighbour of similar area (>= CURVED_AREA_RATIO)
    across an edge at a dihedral in (CURVED_MIN_DEG, CURVED_MAX_DEG) -- facets of a cylinder/cone.
    Bevel strips are narrow (small area), so a bevelled cube face stays in."""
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
    keep = np.array(sorted(cand - curved), dtype=np.int64)
    return keep, len(curved)


def nonplanar_ngons(ob, limit=20):
    """Polygons with >= 5 verts whose max plane distance / sqrt(area) > NONPLANAR_REL (evaluated)."""
    import numpy as np
    eo = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = eo.to_mesh()
    try:
        out, count_quads = [], 0
        co = np.empty(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3).astype(np.float64)
        for p in me.polygons:
            n = len(p.vertices)
            if n < 4:
                continue
            pts = co[list(p.vertices)]
            c = pts.mean(axis=0)
            dist = float(np.abs((pts - c) @ np.array(p.normal)).max())
            rel = dist / math.sqrt(max(p.area, 1e-18))
            if rel > NONPLANAR_REL:
                if n == 4:
                    count_quads += 1
                else:
                    out.append({"face": p.index, "verts": n, "max_dist_rel": round(rel, 4),
                                "center": [round(float(v), 4) for v in (ob.matrix_world @ p.center)]})
        total = len(out)
        return out[:limit], total, count_quads
    finally:
        eo.to_mesh_clear()


def stack_info(ob):
    mods = list(ob.modifiers)
    wn = [i for i, m in enumerate(mods) if m.type == "WEIGHTED_NORMAL"]
    sba = [i for i, m in enumerate(mods)
           if m.type == "NODES" and (m.node_group is not None and
                                     m.node_group.name.startswith("Smooth by Angle")
                                     or m.name.startswith("Smooth by Angle"))]
    bev = [m for m in mods if m.type == "BEVEL"]
    return mods, wn, sba, bev


def audit_obj(ob, min_area_frac=0.5, screen_px=None):
    bpy.context.view_layer.update()
    mx, p95, nbig, npoly, ncurved = corner_deviation(ob, min_area_frac)
    np_list, np_total, np_quads = nonplanar_ngons(ob)
    mods, wn, sba, bev = stack_info(ob)
    dims = ob.dimensions
    smin, smax = min(dims), max(dims)
    me = ob.data
    smooth_frac = (sum(1 for p in me.polygons if p.use_smooth) / len(me.polygons)) if me.polygons else 0
    res = {"object": ob.name, "big_faces": nbig, "curved_faces_skipped": ncurved, "faces_eval": npoly,
           "corner_dev_max_deg": round(mx, 2), "corner_dev_p95_deg": round(p95, 2),
           "base_smooth_face_frac": round(smooth_frac, 3),
           "nonplanar_ngons": {"count": np_total, "listed": np_list, "nonplanar_quads": np_quads},
           "stack": [{"name": m.name, "type": m.type} for m in mods]}
    warn = []
    has_wn = bool(wn)
    keep = all(mods[i].keep_sharp for i in wn) if wn else None
    has_hn = any(b.harden_normals for b in bev)
    res["weighted_normal"] = {"present": has_wn, "keep_sharp": keep, "bevel_harden_normals": has_hn,
                              "smooth_by_angle_present": bool(sba)}
    if mx > DEV_WARN:
        warn.append(f"normales de esquina hasta {mx:.1f} deg fuera de la cara plana (p95 {p95:.1f}): "
                    "gradiente en caras planas; agrega Weighted Normal (FACE_AREA, keep_sharp) o "
                    "Bevel harden_normals (regla 3)")
    if has_wn and not keep:
        warn.append("Weighted Normal con keep_sharp=False: activalo (regla 3)")
    if has_wn and sba and max(sba) > min(wn):
        warn.append("Smooth by Angle esta DEBAJO de Weighted Normal: subelo por encima (regla 3)")
    if np_total:
        warn.append(f"{np_total} n-gons no planares (> {NONPLANAR_REL * 100:.0f}% del tamano): "
                    "triangula o disuelve antes del shading (regla 4)")
    scale = sum(abs(s) for s in ob.scale) / 3 or 1.0
    for b in bev:
        w = b.width * scale if b.offset_type in ("OFFSET", "WIDTH", "DEPTH", "ABSOLUTE") else None
        info = {"modifier": b.name, "width": round(b.width, 5), "segments": b.segments,
                "offset_type": b.offset_type, "width_frac_of_min_dim":
                round(w / smin, 4) if (w is not None and smin > 0) else None}
        if w is not None and smin > 0 and round(w / smin, 4) > BEVEL_MAX_FRAC:
            warn.append(f"Bevel '{b.name}' width {b.width} = {w / smin * 100:.0f}% de la dimension "
                        f"minima (> {BEVEL_MAX_FRAC * 100:.0f}%): usa 2-3 segmentos o reduce (reglas 2-3)")
        if screen_px and w is not None:
            wmin = 2.0 * smax / screen_px
            info["readable_min_width"] = round(wmin, 6)
            if w < wmin:
                warn.append(f"Bevel '{b.name}' width {w:.5f} < minimo legible {wmin:.5f} "
                            f"(2*S/H, H={screen_px}px, regla 2)")
        if abs(b.width - 0.1) < 1e-6 and b.offset_type == "OFFSET":
            warn.append(f"Bevel '{b.name}' conserva width=0.1 por defecto: fijalo explicito (regla 2)")
        res.setdefault("bevels", []).append(info)
    res["verdict"] = warn
    res["ok"] = not warn
    return res


# ---------------------------------------------------------------- demo
def _cube_obj(name, loc, bevel=0.02, segs=1, wn=False, sba=False):
    import bmesh
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    bpy.context.scene.collection.objects.link(ob)
    b = ob.modifiers.new("Bevel", "BEVEL")
    b.width, b.segments, b.limit_method = bevel, segs, "ANGLE"
    if wn:
        w = ob.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
        w.mode, w.keep_sharp = "FACE_AREA", True
    return ob


def _ngon_obj(name, loc):
    import bmesh
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    vs = [bm.verts.new((math.cos(a * math.pi / 3), math.sin(a * math.pi / 3),
                        0.25 if a == 2 else 0.0)) for a in range(6)]
    bm.faces.new(vs)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _demo():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    cases = []
    a = _cube_obj("SmoothNoFix", (0, 0, 0))
    b = _cube_obj("WeightedNormal", (4, 0, 0), wn=True)
    c = _ngon_obj("NonPlanarNgon", (8, 0, 0))
    d = _cube_obj("WideBevel", (12, 0, 0), bevel=0.2, segs=1, wn=True)
    for ob in (a, b, c, d):
        cases.append(audit_obj(ob, 0.5, screen_px=1000))
    # stack order: Weighted Normal first, then Smooth by Angle (wrong order)
    e = _cube_obj("WrongOrder", (16, 0, 0), wn=True)
    bpy.context.view_layer.objects.active = e
    for o in bpy.context.view_layer.objects:
        o.select_set(o == e)
    bpy.ops.object.shade_auto_smooth(angle=0.5236)
    cases.append(audit_obj(e, 0.5))
    f = _cube_obj("RightOrder", (20, 0, 0), wn=True)
    bpy.context.view_layer.objects.active = f
    for o in bpy.context.view_layer.objects:
        o.select_set(o == f)
    bpy.ops.object.shade_auto_smooth(angle=0.5236)
    f.modifiers[-1].use_pin_to_last = False  # shade_auto_smooth pins it last
    f.modifiers.move(len(f.modifiers) - 1, 1)  # Smooth by Angle above Weighted Normal
    cases.append(audit_obj(f, 0.5))
    # 16-sided cylinder, Smooth by Angle 30: the sides lean 11.25 deg by design -> skipped, not flagged
    import bmesh
    me = bpy.data.meshes.new("SmoothCylinder")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.5, radius2=0.5, depth=4.0)
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    g = bpy.data.objects.new("SmoothCylinder", me)
    g.location = (24, 0, 0)
    bpy.context.scene.collection.objects.link(g)
    bpy.context.view_layer.objects.active = g
    for o in bpy.context.view_layer.objects:
        o.select_set(o == g)
    bpy.ops.object.shade_smooth_by_angle(angle=0.5236)  # caps sharp, sides smooth
    cases.append(audit_obj(g, 0.5))
    return cases


def run(obj=None, min_area_frac=0.5, screen_px=None, demo=False, **_):
    if demo:
        cases = _demo()
        return {"ok": True, "demo": "SmoothNoFix ~29 deg flagged; WeightedNormal clean; "
                "NonPlanarNgon flagged; WideBevel (10%) flagged width; WrongOrder: SbA after WN; RightOrder: SbA moved above WN; "
                "SmoothCylinder (by angle): 16 curved sides skipped, caps clean",
                "cases": cases}
    objs = bx.objects([obj] if isinstance(obj, str) else obj)
    outs = [audit_obj(o, min_area_frac, screen_px) for o in objs]
    return {"ok": all(o["ok"] for o in outs), "objects": outs}


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", nargs="*", default=None)
    p.add_argument("--min-area-frac", dest="min_area_frac", type=float, default=0.5)
    p.add_argument("--screen-px", dest="screen_px", type=float, default=None)
    p.add_argument("--demo", action="store_true")
    bx.cli(run, p)
