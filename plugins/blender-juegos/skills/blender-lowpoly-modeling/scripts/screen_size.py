"""Screen-size audit: metres per pixel, cylinder sides by pixels, tiny/thin triangles, sub-2px details.

Usage:
  blender -b f.blend -P screen_size.py -- --obj Prop --px 400 [--view front|side|top] [--radius 0.05 0.5]
  blender -b f.blend -P screen_size.py -- --obj Prop --distance 6 --fov 60 --res 1920x1080
  blender -b f.blend -P screen_size.py -- --obj Prop --camera Camera        (perspective from the scene camera)
  blender -b --factory-startup -P screen_size.py -- --demo
Scale: with --px H the objects' joint Z extent spans H px (metres per pixel = Z / H). With --distance D
--fov F (VERTICAL fov, deg) --res WxH: mpp = 2 D tan(F/2) / H_res and H_px = Z / mpp (Simplygon: 1 px in
metres = size / px on screen). With --camera the real projection is used (world_to_camera_view).
Triangle audit (rule 11): every EVALUATED triangle facing the viewer is projected (orthographic from front /
side / top unless --camera); area_px2 = 0.5|cross|; altitude = 2*area / longest edge. Reports % with area < 10 px2
and % with altitude < 10 px (thin), and the 5 worst offenders with their world position. Details (loose parts) whose
largest dimension is < 2 px are listed as candidates for texture / normal map (rule 5). Cylinder sides (rule 6):
for each loose part whose bottom or top vertex ring is circular (Z axis, >= 6 verts) the current N is read and
compared with the N needed for that diameter in px; --radius adds explicit radii (m). Needed N: strict = lab M7
raster table (smallest N with no pixel off by > 50%: 10/16/24/36 at H 20/50/100/200 px, log-interpolated; above
200 px formula tol 0.5 + 4, flagged extrapolated), plus the sagitta formula N = floor(pi/acos(1-2 tol/H)) + 1 at
tol 1 / 2 / 4 px for stylised low poly. N is shown raw and rounded up to a multiple of 4.
Python: import screen_size; screen_size.sides_for(100.0)
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

AREA_MIN_PX2 = 10.0    # [fuente: Android/Arm] keep triangles above 10 px in area
ALT_MIN_PX = 10.0      # smallest dimension (altitude) >= 10 px
DETAIL_MIN_PX = 2.0    # details below 2 px do not change the silhouette
M7 = [(20, 10), (50, 16), (100, 24), (200, 36)]  # [medido: lab M7] H px -> smallest N, no pixel off by > 50%


def n_formula(h_px, tol_px):
    """Sagitta rule: smallest N with (H/2)(1 - cos(pi/N)) < tol (lab E4 / hard-surface rule 18)."""
    c = 1.0 - 2.0 * tol_px / h_px
    if c <= -1.0:
        return 3
    return max(3, int(math.pi // math.acos(c)) + 1)


def sides_for(h_px):
    """Needed cylinder sides for a circle of diameter h_px (see module docstring)."""
    h = max(float(h_px), 1.0)
    if h <= M7[0][0]:
        strict, how = max(n_formula(h, 0.5), 3), "formula tol 0.5 (M7 matches it up to 50 px)"
    elif h <= M7[-1][0]:
        for (h0, n0), (h1, n1) in zip(M7, M7[1:]):
            if h <= h1:
                t = (math.log(h) - math.log(h0)) / (math.log(h1) - math.log(h0))
                strict, how = int(math.ceil(n0 + t * (n1 - n0))), "M7 table, log-interpolated"
                break
    else:
        strict, how = n_formula(h, 0.5) + 4, "EXTRAPOLATED: formula tol 0.5 + 4 (M7 measured 36 vs 32 at 200 px)"
    r4 = lambda n: int(math.ceil(n / 4.0) * 4)  # noqa: E731
    return {"H_px": round(h, 1), "n_strict": strict, "n_strict_x4": r4(strict), "strict_method": how,
            "n_tol1": n_formula(h, 1.0), "n_tol2": n_formula(h, 2.0), "n_tol4": n_formula(h, 4.0),
            "n_tol2_x4": r4(n_formula(h, 2.0))}


def world_mesh(ob):
    """(world co (N,3), tris (T,3), loose-part label per vertex) of the evaluated object."""
    eo = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = eo.to_mesh()
    try:
        me.calc_loop_triangles()
        nv = len(me.vertices)
        co = np.empty(nv * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(nv, 3).astype(np.float64)
        tr = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
        me.loop_triangles.foreach_get("vertices", tr)
        tr = tr.reshape(-1, 3)
    finally:
        eo.to_mesh_clear()
    mw = np.array(ob.matrix_world)
    co = co @ mw[:3, :3].T + mw[:3, 3]
    if np.linalg.det(mw[:3, :3]) < 0:  # mirrored object: restore outward winding
        tr = tr[:, [0, 2, 1]]
    return co, tr, labels(nv, tr)


def labels(nv, tr):
    """Connected-component label per vertex (min-label propagation with pointer jumping)."""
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


def ring_sides(co):
    """Circular vertex ring at the part's z-min or z-max level (Z axis): (n, radius) or None."""
    best = None
    ext = float(np.ptp(co, axis=0).max()) or 1.0
    for z in (co[:, 2].min(), co[:, 2].max()):
        ring = co[np.abs(co[:, 2] - z) < 1e-4 * ext + 1e-7]
        if len(ring) < 7:
            continue
        c = ring[:, :2].mean(axis=0)
        r = np.linalg.norm(ring[:, :2] - c, axis=1)
        ring_r = r[r > 0.5 * r.max()]  # drop a fan-cap centre vertex
        if len(ring_r) >= 6 and ring_r.std() / ring_r.mean() < 0.02:
            if best is None or ring_r.mean() > best[1]:
                best = (int(len(ring_r)), float(ring_r.mean()))
    return best


def project(co, tris, view, s, cam=None, scene=None):
    """-> (xy px (T,3,2), facing mask (T,), pxpm). Orthographic views or the real camera."""
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    n = np.cross(b - a, c - a)
    if cam is not None:
        from bpy_extras.object_utils import world_to_camera_view
        rx = scene.render.resolution_x * scene.render.resolution_percentage / 100.0
        ry = scene.render.resolution_y * scene.render.resolution_percentage / 100.0
        p = np.array([world_to_camera_view(scene, cam, Vector(v)) for v in co])
        xy = np.stack([p[:, 0] * rx, p[:, 1] * ry], axis=1)
        cen = (a + b + c) / 3.0
        facing = (np.einsum("ij,ij->i", n, np.array(cam.matrix_world.translation) - cen) > 1e-12) & \
                 (p[tris, 2] > 0).all(axis=1)
        return xy[tris], facing
    ax_u, ax_v, ax_n, sign = {"front": (0, 2, 1, -1.0), "side": (1, 2, 0, 1.0), "top": (0, 1, 2, 1.0)}[view]
    facing = sign * n[:, ax_n] > 1e-12
    xy = co[:, [ax_u, ax_v]] * s
    return xy[tris], facing


def tri_metrics(xy):
    d1, d2 = xy[:, 1] - xy[:, 0], xy[:, 2] - xy[:, 0]
    area = 0.5 * np.abs(d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0])
    e = np.stack([np.linalg.norm(xy[:, 1] - xy[:, 0], axis=1), np.linalg.norm(xy[:, 2] - xy[:, 1], axis=1),
                  np.linalg.norm(xy[:, 0] - xy[:, 2], axis=1)], axis=1)
    alt = 2.0 * area / np.maximum(e.max(axis=1), 1e-12)
    return area, alt


def run(obj=None, px=None, distance=None, fov=60.0, res="1920x1080", camera=None, view="front", radius=None,
        demo=False, **_):
    if demo:
        return _demo()
    objs = bx.objects(obj or None)
    scene = bpy.context.scene
    data = [(o,) + world_mesh(o) for o in objs]
    allco = np.concatenate([d[1] for d in data])
    zext = float(np.ptp(allco[:, 2]))
    cam = bpy.data.objects[camera] if camera else None
    if cam is not None:
        from bpy_extras.object_utils import world_to_camera_view
        ctr = Vector(allco.mean(axis=0))
        right = cam.matrix_world.to_quaternion() @ Vector((1, 0, 0))
        pa, pb = world_to_camera_view(scene, cam, ctr), world_to_camera_view(scene, cam, ctr + right)
        rx = scene.render.resolution_x * scene.render.resolution_percentage / 100.0
        s = abs(pb.x - pa.x) * rx  # px per metre at the object centre
        mpp = 1.0 / s
        h_px = zext * s
        mode = "camera %s (perspective, px per metre taken at the object centre)" % cam.name
    elif px:
        mpp = zext / float(px)
        s, h_px, mode = 1.0 / mpp, float(px), "--px (joint Z extent = H px)"
    elif distance:
        resx, resy = [float(v) for v in str(res).lower().split("x")]
        mpp = 2.0 * float(distance) * math.tan(math.radians(float(fov)) / 2.0) / resy
        s, h_px, mode = 1.0 / mpp, zext / mpp, "distance %.2f m, vertical fov %.1f deg, %dx%d" % (distance, fov, resx, resy)
    else:
        raise ValueError("give --px H, or --distance D [--fov --res], or --camera NAME")
    out = {"ok": True, "mode": mode, "z_extent_m": round(zext, 4), "H_px": round(h_px, 1),
           "metres_per_pixel": round(mpp, 6), "view": "camera" if cam else view, "verdict": []}
    # triangle audit
    area_l, alt_l, pos_l, name_l, nface = [], [], [], [], 0
    for o, co, tr, lab in data:
        xy, facing = project(co, tr, view, s, cam, scene)
        area, alt = tri_metrics(xy[facing])
        cen = ((co[tr[:, 0]] + co[tr[:, 1]] + co[tr[:, 2]]) / 3.0)[facing]
        area_l.append(area); alt_l.append(alt); pos_l.append(cen); name_l += [o.name] * len(area); nface += len(area)
    area, alt, pos = np.concatenate(area_l), np.concatenate(alt_l), np.concatenate(pos_l)
    small, thin = area < AREA_MIN_PX2, alt < ALT_MIN_PX
    out["triangles_facing"] = int(nface)
    out["pct_area_lt_10px2"] = round(float(small.mean() * 100), 1) if nface else 0.0
    out["pct_altitude_lt_10px"] = round(float(thin.mean() * 100), 1) if nface else 0.0
    bad = np.where(small | thin)[0]
    worst = bad[np.argsort(area[bad])][:5]
    out["worst_triangles"] = [{"object": name_l[i], "world": [round(float(v), 4) for v in pos[i]],
                               "area_px2": round(float(area[i]), 3), "altitude_px": round(float(alt[i]), 3)} for i in worst]
    out["verdict"].append("[regla 11] %.1f%% of facing tris < 10 px2, %.1f%% thin (altitude < 10 px): %s"
                          % (out["pct_area_lt_10px2"], out["pct_altitude_lt_10px"],
                             "OK" if not len(bad) else "WARN: drop the detail, LOD it, or merge thin tris"))
    # loose parts: sub-2px details and cylinder sides
    tiny, cyl = [], []
    for o, co, tr, lab in data:
        used = np.unique(tr)
        for L in np.unique(lab[used]):
            pv = co[(lab == L) & np.isin(np.arange(len(co)), used)]
            size_px = float(np.ptp(pv, axis=0).max() / mpp)
            if size_px < DETAIL_MIN_PX:
                tiny.append({"object": o.name, "world": [round(float(v), 4) for v in pv.mean(axis=0)],
                             "size_px": round(size_px, 2), "verts": int(len(pv))})
            rs = ring_sides(pv)
            if rs:
                n, r = rs
                need = sides_for(2.0 * r / mpp)
                st = "ok_strict" if n >= need["n_strict"] else ("ok_stylised(tol2px)" if n >= need["n_tol2"] else "LOW")
                cyl.append({"object": o.name, "world": [round(float(v), 4) for v in pv.mean(axis=0)], "axis": "Z",
                            "radius_m": round(r, 4), "current_N": n, "status": st, **need})
    for r in (radius or []):
        cyl.append({"object": "(explicit --radius)", "radius_m": float(r), **sides_for(2.0 * float(r) / mpp)})
    out["details_lt_2px"] = tiny
    out["cylinders"] = cyl
    if tiny:
        out["verdict"].append("[regla 5] %d loose part(s) < 2 px: bake them into the normal map / texture" % len(tiny))
    for c in cyl:
        if c.get("status") == "LOW":
            out["verdict"].append("[regla 6] %s N=%d at %.0f px diameter: needs >= %d (strict) or >= %d (stylised, tol 2 px)"
                                  % (c["object"], c["current_N"], c["H_px"], c["n_strict_x4"], c["n_tol2_x4"]))
    return out


def _demo():
    import bmesh
    bpy.ops.wm.read_factory_settings(use_empty=True)

    def add(name, bm, loc=(0, 0, 0)):
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me); bm.free()
        ob = bpy.data.objects.new(name, me)
        ob.location = loc
        bpy.context.scene.collection.objects.link(ob)
        return ob

    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(1, 1, 2), verts=bm.verts)  # body 1 x 1 x 2 m
    add("Body", bm, (0, 0, 1.0))
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=0.003)  # 3 mm bolt = 0.6 px at 400 px / 2 m
    add("Bolt", bm, (0.0, -0.52, 1.0))
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(1.0, 0.003, 0.003), verts=bm.verts)  # 1 m long, 3 mm thin bevel strip
    add("ThinStrip", bm, (0.0, -0.52, 1.5))
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.5, radius2=0.5, depth=1.0)  # 8 sides, 1 m dia = 200 px
    add("Drum8", bm, (2.0, 0, 0.5))
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=36, radius1=0.5, radius2=0.5, depth=1.0)
    add("Drum36", bm, (4.0, 0, 0.5))
    bpy.context.view_layer.update()
    res = run(px=400, view="front")
    # camera path: same prop through a real perspective camera
    cam_d = bpy.data.cameras.new("Cam"); cam_d.lens = 50
    cam = bpy.data.objects.new("Cam", cam_d); bpy.context.scene.collection.objects.link(cam)
    cam.location = (2.0, -9.0, 1.2); cam.rotation_euler = (math.radians(90), 0, 0)
    bpy.context.scene.render.resolution_x, bpy.context.scene.render.resolution_y = 1920, 1080
    bpy.context.view_layer.update()
    res["camera_run"] = {k: v for k, v in run(camera="Cam").items() if k in ("H_px", "metres_per_pixel", "pct_area_lt_10px2", "pct_altitude_lt_10px", "verdict")}
    res["distance_run"] = {k: v for k, v in run(distance=6.0, fov=60, res="1920x1080").items() if k in ("H_px", "metres_per_pixel", "verdict")}
    res["sides_table"] = [sides_for(h) for h in (10, 20, 50, 100, 200, 500)]
    res["demo"] = "Bolt < 2 px listed; ThinStrip (3 mm = 0.6 px wide) gives thin tris; Drum8 (N=8, 200 px) is LOW, Drum36 ok_strict"
    return res


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", nargs="*", default=None)
    p.add_argument("--px", type=float, default=None, help="on-screen height of the objects' Z extent, px")
    p.add_argument("--distance", type=float, default=None)
    p.add_argument("--fov", type=float, default=60.0)
    p.add_argument("--res", default="1920x1080")
    p.add_argument("--camera", default=None)
    p.add_argument("--view", default="front", choices=["front", "side", "top"])
    p.add_argument("--radius", nargs="*", type=float, default=None)
    p.add_argument("--demo", action="store_true")
    bx.cli(run, p)
