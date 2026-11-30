"""Silhouette test: black-on-white renders (front/side/3-4), islands, optional reference IoU.

Usage:
  blender -b f.blend -P silhouette.py -- --obj Body Head --views front,side,34 --out //sil
  blender -b f.blend -P silhouette.py -- --collection Prop --ref ref_front.png --ref-view front
        [--metric fill|contour|both] [--mirror-ref] [--align bbox|centroid|feet]
  blender -b f.blend -P silhouette.py -- --obj Body_Geo ... --armature R15_Rig --pose-json pose.json --ref ref.png
  blender -b --factory-startup -P silhouette.py -- --demo [figure|islands] --out /tmp/sil
Per view: PNG path, silhouette bbox aspect (w/h px), fill fraction (of bbox and of image) and
number of separate islands (>= --min-island px; catches floating parts). Views: front (ortho,
from -Y), side (ortho, from +X), 34 (perspective 50 mm, azimuth 40, elevation 20), framed on the
bbox of the evaluated objects. With --ref (dark subject on light background; --ref-invert for
light-on-dark) the reference mask and the model mask of --ref-view are cropped, scaled to the
same height and centered; --metric fill|contour|both (default both):
 fill    iou and width rows (every 5% of height): diff_rel = (model - ref) / ref width, a row fails when
         |diff_rel| > 0.15 and the gap > 1% of the height. Counts filled pixels per row, so a gap between arm
         and body or an asymmetric reference pose can fire false rows.
 contour symmetric contour distance: for every boundary pixel (outer edge AND holes) of each mask the distance to
         the nearest boundary pixel of the other (exact Euclidean distance transform in numpy; no scipy), pooled;
         mean and p95 in % of the silhouette height. WARN when p95 > 5 % (our threshold [derivado]).
--mirror-ref also compares against the mirrored reference and against the mean of its two symmetric halves
(each half reflected about the best symmetry axis, averaged, kept where >= 0.5) and reports the best
(lowest contour mean; fewest failing rows, then highest iou, when only fill is asked) as "variant": for asymmetric reference poses.
--align (default bbox, the old behaviour) sets the horizontal alignment of model and reference after the height normalisation:
 bbox     both centered by their bounding box (a longer heel shifts the whole figure);
 centroid both aligned on the horizontal centroid of their area;
 feet     both aligned on the horizontal centroid of their base (the lowest 5 % of the rows; the bottom row is already shared by the
          height crop), so a longer heel or a raised arm does not shift the figure.
--pose-json file.json --armature NAME: pose bone rotations {"LeftUpperArm": [x, y, z], ...} in degrees (Euler XYZ, bone-local space) applied
before rendering and restored afterwards (the rest pose is not touched), to compare in the pose of the reference. Needs --armature.
Engine: Workbench (flat light), EEVEE only if Workbench fails; the result says which ("engine").
Python: import silhouette; silhouette.run(obj=["Body"], views="front", ref=...)
"""
import math
import os
import sys
import tempfile

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

ROW_STEP = 0.05
ROW_TOL = 0.15   # [consenso - umbral nuestro, regla 33 de blender-box-modeling]
ROW_ABS = 0.01
CANVAS_H = 200
CONTOUR_P95_WARN = 5.0   # % of the silhouette height [derivado: umbral nuestro]
VIEWS = {"front": ("ortho", Vector((0, -1, 0))), "side": ("ortho", Vector((1, 0, 0))),
         "34": ("persp", Vector((math.sin(math.radians(40)) * math.cos(math.radians(20)),
                                 -math.cos(math.radians(40)) * math.cos(math.radians(20)),
                                 math.sin(math.radians(20)))))}


class _Stash:
    def __init__(self):
        self.items = []

    def set(self, owner, attr, value):
        self.items.append((owner, attr, getattr(owner, attr)))
        setattr(owner, attr, value)

    def restore(self):
        for owner, attr, old in reversed(self.items):
            try:
                setattr(owner, attr, old)
            except Exception:
                pass


# ---------------------------------------------------------------- masks (numpy)
def _load_gray(path):
    import numpy as np
    img = bpy.data.images.load(path)
    try:
        w, h = img.size
        px = np.empty(w * h * img.channels, dtype=np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(h, w, img.channels)
        g = px[..., :3].mean(axis=2) if img.channels >= 3 else px[..., 0]
        return g[::-1]  # top row first; values 0..1
    finally:
        bpy.data.images.remove(img)


def _save_rgb(path, rgb):
    import numpy as np
    h, w, _ = rgb.shape
    img = bpy.data.images.new("sil_tmp", w, h, alpha=False)
    try:
        px = np.ones((h, w, 4), dtype=np.float32)
        px[..., :3] = rgb[::-1]
        img.pixels.foreach_set(px.ravel())
        img.filepath_raw = path
        img.file_format = "PNG"
        img.save()
    finally:
        bpy.data.images.remove(img)


def islands(mask, min_px=20):
    """Areas (px) of 4-connected components >= min_px, largest first (run-based union-find)."""
    import numpy as np
    parent, length = [], []

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    prev = []
    for row in mask:
        d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        starts, ends = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0] - 1
        cur = []
        for s, e in zip(starts, ends):
            i = len(parent)
            parent.append(i)
            length.append(int(e - s + 1))
            cur.append((int(s), int(e), i))
        j = 0
        for s, e, i in cur:
            while j < len(prev) and prev[j][1] < s:
                j += 1
            k = j
            while k < len(prev) and prev[k][0] <= e:
                a, b = find(i), find(prev[k][2])
                if a != b:
                    parent[b] = a
                k += 1
        prev = cur
    areas = {}
    for i in range(len(parent)):
        r = find(i)
        areas[r] = areas.get(r, 0) + length[i]
    return sorted((a for a in areas.values() if a >= min_px), reverse=True)


def _crop(mask):
    import numpy as np
    ys, xs = np.nonzero(mask)
    if not len(ys):
        raise ValueError("empty silhouette")
    return mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


ALIGNS = ("bbox", "centroid", "feet")
FEET_BAND = 0.05      # fraction of the height used as "base" by --align feet


def _normalize(mask, width, align="bbox"):
    """Crop, resize (nearest) to CANVAS_H rows, place on a width-px canvas: centered by bbox, or (centroid/feet) with the
    horizontal centroid of the area / of the base band on the canvas centre."""
    import numpy as np
    m = _crop(mask)
    h, w = m.shape
    nw = max(1, int(round(w * CANVAS_H / h)))
    yi = np.minimum((np.arange(CANVAS_H) * h / CANVAS_H).astype(int), h - 1)
    xi = np.minimum((np.arange(nw) * w / nw).astype(int), w - 1)
    out = np.zeros((CANVAS_H, width), dtype=bool)
    m2 = m[np.ix_(yi, xi)]
    x0 = (width - nw) // 2
    if align != "bbox":
        band = m2[int(CANVAS_H * (1 - FEET_BAND)):] if align == "feet" else m2
        cols = np.nonzero(band)[1]
        if len(cols):
            x0 = width // 2 - int(round(float(cols.mean())))
    lo, hi = max(0, -x0), min(nw, width - x0)
    out[:, x0 + lo:x0 + hi] = m2[:, lo:hi]
    return out


def rows_from(a, b):
    """Per-row width deviation of two normalized masks (same canvas)."""
    rows = []
    step = int(round(ROW_STEP * CANVAS_H))
    for y0 in range(0, CANVAS_H, step):
        wm = float(a[y0:y0 + step].sum(axis=1).mean())
        wr = float(b[y0:y0 + step].sum(axis=1).mean())
        rel = (wm - wr) / wr if wr > 0 else (math.inf if wm > 0 else 0.0)
        fail = abs(rel) > ROW_TOL and abs(wm - wr) / CANVAS_H > ROW_ABS
        rows.append({"h_from_top": round(y0 / CANVAS_H, 3), "diff_rel": round(rel, 3) if
                     math.isfinite(rel) else None, "fail": bool(fail)})
    return rows


def compare(model, ref, align="bbox"):
    """IoU and per-row width deviation of two bool masks (same-height, aligned as `align`)."""
    wid = max(_crop(model).shape[1], _crop(ref).shape[1]) * 3 + 8
    a, b = _normalize(model, wid, align), _normalize(ref, wid, align)
    iou = float((a & b).sum() / max(1, (a | b).sum()))
    return iou, rows_from(a, b), a, b


def boundary(mask):
    """Boundary pixels: set pixels with at least one 4-neighbour unset (image border counts as unset)."""
    import numpy as np
    p = np.pad(mask, 1)
    inner = p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return mask & ~inner


def edt(target):
    """Euclidean distance (px) from every pixel to the nearest True pixel of `target` (exact, numpy only):
    1-D nearest distance along each row, then the lower envelope over rows min_y' (g[y'] + (y - y')^2)."""
    import numpy as np
    h, w = target.shape
    if not target.any():
        return np.full(target.shape, np.inf)
    x = np.arange(w)[None, :]
    left = np.maximum.accumulate(np.where(target, x, -10 ** 7), axis=1)
    right = np.minimum.accumulate(np.where(target, x, 10 ** 7)[:, ::-1], axis=1)[:, ::-1]
    g = np.minimum(x - left, right - x).astype(np.float64) ** 2          # squared horizontal distance per row
    g[g > 1e12] = np.inf
    out = np.full((h, w), np.inf)
    for y in range(h):
        dy2 = ((np.arange(h) - y) ** 2.0)[:, None]
        out[y] = (g + dy2).min(axis=0)
    return np.sqrt(out)


def contour_distance(a, b):
    """Symmetric contour distance of two normalized masks: pooled distances boundary(a)->boundary(b) and
    boundary(b)->boundary(a), as % of the silhouette height (CANVAS_H). Returns dict mean_pct/p95_pct/max_pct."""
    import numpy as np
    ca, cb = boundary(a), boundary(b)
    d = np.concatenate([edt(cb)[ca], edt(ca)[cb]]) / CANVAS_H * 100.0
    if not len(d) or not np.isfinite(d).all():
        return {"mean_pct": None, "p95_pct": None, "max_pct": None}
    return {"mean_pct": round(float(d.mean()), 3), "p95_pct": round(float(np.percentile(d, 95)), 3),
            "max_pct": round(float(d.max()), 3)}


def _recenter(mask, width):
    """Shift a mask horizontally so its bbox is centered on the canvas (no rescale)."""
    import numpy as np
    xs = np.nonzero(mask.any(axis=0))[0]
    out = np.zeros_like(mask)
    shift = (width - 1) // 2 - int((xs.min() + xs.max()) // 2)
    lo, hi = max(0, -shift), min(width, width - shift)
    out[:, lo + shift:hi + shift] = mask[:, lo:hi]
    return out


def _flip_about(mask, axis2):
    """Mirror a mask about the vertical line at column axis2/2 (axis2 = 2 x axis column)."""
    import numpy as np
    w = mask.shape[1]
    src = axis2 - np.arange(w)
    ok = (src >= 0) & (src < w)
    out = np.zeros_like(mask)
    out[:, ok] = mask[:, src[ok]]
    return out


def _best_axis2(mask):
    """2 x the column of the vertical symmetry axis (best IoU of the mask with its own mirror)."""
    import numpy as np
    xs = np.nonzero(mask.any(axis=0))[0]
    c2 = int(xs.min() + xs.max())
    best, best_iou = c2, -1.0
    for d in range(-max(8, (xs.max() - xs.min()) // 3), max(8, (xs.max() - xs.min()) // 3) + 1):
        f = _flip_about(mask, c2 + d)
        iou = (mask & f).sum() / max(1, (mask | f).sum())
        if iou > best_iou:
            best, best_iou = c2 + d, iou
    return best


def ref_variants(b):
    """Reference masks (normalized canvas) for --mirror-ref: as is, mirrored, mean of the two symmetric halves."""
    import numpy as np
    w = b.shape[1]
    ax2 = _best_axis2(b)
    cols = np.arange(w)[None, :] * 2
    left = b & (cols <= ax2)
    right = b & (cols >= ax2)
    half_l = left | _flip_about(left, ax2)
    half_r = right | _flip_about(right, ax2)
    mean = (half_l.astype(np.float32) + half_r.astype(np.float32)) / 2.0 >= 0.5
    xs = np.nonzero(b.any(axis=0))[0]
    return {"ref": b, "mirrored": _flip_about(b, int(xs.min() + xs.max())), "mean_halves": _recenter(mean, w)}


# ---------------------------------------------------------------- rendering
def _bounds(objs):
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objs:
        eo = o.evaluated_get(dg)
        pts += [o.matrix_world @ Vector(c) for c in eo.bound_box]
    return pts


def _render(scene, path):
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    if not os.path.isfile(path):
        raise RuntimeError("render wrote no file")


def _frame(cam, cdata, kind, d, pts):
    """Aim the camera along -d at the bbox of pts and frame it."""
    from bpy_extras.object_utils import world_to_camera_view
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ctr, size = (lo + hi) / 2, max((hi - lo).length, 1e-6)
    rot = (-d).to_track_quat("-Z", "Y")
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = rot
    inv = rot.to_matrix().inverted()
    cs = [inv @ (p - ctr) for p in pts]
    if kind == "ortho":
        cdata.type = "ORTHO"
        ox = (max(c.x for c in cs) + min(c.x for c in cs)) / 2
        oy = (max(c.y for c in cs) + min(c.y for c in cs)) / 2
        wx = max(c.x for c in cs) - min(c.x for c in cs)
        wy = max(c.y for c in cs) - min(c.y for c in cs)
        cdata.ortho_scale = max(wx, wy, 1e-6) * 1.15
        tgt = ctr + rot.to_matrix() @ Vector((ox, oy, 0))
        cam.location = tgt + d * (size * 3 + 1)
        return
    cdata.type = "PERSP"
    cdata.lens = 50.0
    cdata.sensor_width = 36.0
    dist = size
    for _ in range(60):
        cam.location = ctr + d * dist
        bpy.context.view_layer.update()
        vs = [world_to_camera_view(bpy.context.scene, cam, p) for p in pts]
        if all(0.05 < v.x < 0.95 and 0.05 < v.y < 0.95 and v.z > 0 for v in vs):
            return
        dist *= 1.08


def _render_views(objs, views, outdir, res):
    """Render the silhouette PNGs. Returns (paths dict, engine name)."""
    scene = bpy.context.scene
    st = _Stash()
    created = []
    engine = None
    try:
        for o in scene.objects:
            if o not in objs:
                st.set(o, "hide_render", True)
        bpy.context.view_layer.update()
        pts = _bounds(objs)
        st.set(scene.render, "resolution_x", res)
        st.set(scene.render, "resolution_y", res)
        st.set(scene.render, "resolution_percentage", 100)
        st.set(scene.render, "film_transparent", False)
        st.set(scene.render.image_settings, "file_format", "PNG")
        st.set(scene.render.image_settings, "color_mode", "RGB")
        st.set(scene.view_settings, "view_transform", "Standard")
        sh = scene.display.shading
        st.set(sh, "light", "FLAT")
        st.set(sh, "color_type", "OBJECT")
        st.set(sh, "show_cavity", False)
        st.set(sh, "show_object_outline", False)
        if scene.world is None:
            scene.world = bpy.data.worlds.new("sil_world")
            created.append(scene.world)
        st.set(scene.world, "color", (1.0, 1.0, 1.0))
        for o in objs:
            st.set(o, "color", (0.0, 0.0, 0.0, 1.0))
        cdata = bpy.data.cameras.new("sil_cam")
        cdata.clip_start, cdata.clip_end = 0.01, 10000.0
        cam = bpy.data.objects.new("sil_cam", cdata)
        scene.collection.objects.link(cam)
        created += [cam, cdata]
        st.set(scene, "camera", cam)
        paths = {}
        for v in views:
            kind, d = VIEWS[v]
            _frame(cam, cdata, kind, d.normalized(), pts)
            bpy.context.view_layer.update()
            p = os.path.join(outdir, f"sil_{v}.png")
            tried = [engine] if engine else ["BLENDER_WORKBENCH", "BLENDER_EEVEE"]
            for eng in tried:
                try:
                    scene.render.engine = eng
                    _render(scene, p)
                    engine = eng
                    break
                except Exception as e:  # Workbench failed headless -> try the next one
                    err = f"{eng}: {e}"
            else:
                raise RuntimeError("no render engine worked: " + err)
            paths[v] = p
        return paths, engine
    finally:
        st.restore()
        for dblock in created:
            try:
                if isinstance(dblock, bpy.types.Object):
                    bpy.data.objects.remove(dblock, do_unlink=True)
                elif isinstance(dblock, bpy.types.Camera):
                    bpy.data.cameras.remove(dblock)
                elif isinstance(dblock, bpy.types.World):
                    bpy.data.worlds.remove(dblock)
            except ReferenceError:
                pass


class _Posed:
    """Apply {bone: [x, y, z] degrees} as local Euler XYZ rotations on the pose bones; restore the previous pose on exit."""
    def __init__(self, arm, pose):
        self.arm, self.pose, self.saved = arm, pose, []

    def __enter__(self):
        for name, rot in self.pose.items():
            pb = self.arm.pose.bones.get(name)
            if pb is None:
                raise ValueError(f"pose bone not found in {self.arm.name!r}: {name!r}")
            if not (isinstance(rot, (list, tuple)) and len(rot) == 3):
                raise ValueError(f"pose of {name!r} must be [x, y, z] degrees")
            self.saved.append((pb, pb.rotation_mode, tuple(pb.rotation_euler), tuple(pb.rotation_quaternion)))
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = tuple(math.radians(float(a)) for a in rot)
        bpy.context.view_layer.update()
        return self

    def __exit__(self, *exc):
        for pb, mode, eul, quat in reversed(self.saved):
            pb.rotation_mode = mode
            pb.rotation_euler = eul
            pb.rotation_quaternion = quat
        bpy.context.view_layer.update()


def _load_pose(pose_json):
    import json
    if isinstance(pose_json, dict):
        return pose_json
    pp = bpy.path.abspath(pose_json)
    if not os.path.isfile(pp):
        raise ValueError(f"pose json not found: {pose_json!r}")
    with open(pp) as f:
        return json.load(f)


# ---------------------------------------------------------------- demo scenes
def _box(name, size, loc):
    me = bpy.data.meshes.new(name)
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    bpy.context.scene.collection.objects.link(ob)
    return ob


def _clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)


def _demo_figure(head_w):
    _clear()
    return [_box("Body", (0.5, 0.3, 1.0), (0, 0, 0.5)), _box("Head", (head_w, 0.3, 0.3), (0, 0, 1.15))]


# ---------------------------------------------------------------- run
def run(obj=None, collection=None, views="front,side,34", out=None, res=512, ref=None,
        ref_view="front", ref_invert=False, ref_threshold=128, min_island=20, demo=None,
        metric="both", mirror_ref=False, align="bbox", pose_json=None, armature=None, **_):
    import numpy as np
    bx.object_mode()
    res = min(int(res), 1024)
    outdir = bpy.path.abspath(out) if out else (
        os.path.join(os.path.dirname(bpy.data.filepath), "silhouettes") if bpy.data.filepath
        else tempfile.mkdtemp(prefix="sil_"))
    os.makedirs(outdir, exist_ok=True)
    vlist = [v.strip() for v in views.split(",") if v.strip()]
    bad = [v for v in vlist if v not in VIEWS]
    if bad:
        raise ValueError(f"unknown views {bad}; valid: {sorted(VIEWS)}")
    if metric not in ("fill", "contour", "both"):
        raise ValueError("--metric must be fill, contour or both")
    if align not in ALIGNS:
        raise ValueError(f"--align must be one of {list(ALIGNS)}")
    pose = None
    if pose_json:
        if not armature:
            raise ValueError("--pose-json needs --armature")
        pose = _load_pose(pose_json)
        arm_ob = bx.objects([armature], types=("ARMATURE",))[0]
    demo_notes = None
    if demo:
        if demo == "islands":
            _clear()
            objs = [_box("A", (0.4, 0.4, 0.4), (-1.0, 0, 0.2)), _box("B", (0.4, 0.4, 0.4), (1.0, 0, 0.2))]
            demo_notes = "two cubes 2 m apart: front must report 2 islands"
        else:
            objs = _demo_figure(0.18)  # narrow-head figure -> reference
            paths, _e = _render_views(objs, ["front"], outdir, res)
            ref = os.path.join(outdir, "demo_ref_front.png")
            os.replace(paths["front"], ref)
            objs = _demo_figure(0.30)  # model: head 0.30 vs ref 0.18
            ref_view = "front"
            demo_notes = "model head 0.30 wide vs reference 0.18: rows of the head must fail"
    else:
        if collection:
            if collection not in bpy.data.collections:
                raise ValueError(f"collection not found: {collection!r}")
            objs = [o for o in bpy.data.collections[collection].all_objects if o.type == "MESH"]
        else:
            objs = [o for o in bx.objects(obj) if o.type == "MESH"]
        if not objs:
            raise ValueError("no mesh objects")
    if pose:
        with _Posed(arm_ob, pose):
            paths, engine = _render_views(objs, vlist, outdir, res)
    else:
        paths, engine = _render_views(objs, vlist, outdir, res)
    result = {"ok": True, "engine": engine, "res": res, "views": {}, "verdict": []}
    if pose:
        result["pose_json"] = {"armature": armature, "bones": len(pose)}
    if demo_notes:
        result["demo"] = demo_notes
    masks = {}
    for v, p in paths.items():
        m = _load_gray(p) < 0.5
        masks[v] = m
        if not m.any():
            result["views"][v] = {"png": p, "error": "empty silhouette"}
            result["verdict"].append(f"{v}: silueta vacia (nada renderizado)")
            continue
        c = _crop(m)
        isl = islands(m, min_island)
        result["views"][v] = {
            "png": p, "bbox_px": [int(c.shape[1]), int(c.shape[0])],
            "aspect_w_over_h": round(c.shape[1] / c.shape[0], 3),
            "fill_bbox": round(float(c.mean()), 3), "fill_image": round(float(m.mean()), 3),
            "islands": len(isl), "island_px": isl[:8]}
        if len(isl) > 1:
            result["verdict"].append(
                f"{v}: {len(isl)} islas separadas: partes flotantes o piezas sin tocarse (regla 2)")
    if ref:
        if ref_view not in masks:
            raise ValueError(f"--ref-view {ref_view!r} not among rendered views {list(masks)}")
        rp = bpy.path.abspath(ref)
        if not os.path.isfile(rp):
            raise ValueError(f"reference not found: {ref!r}")
        g = _load_gray(rp)
        rmask = (g > ref_threshold / 255.0) if ref_invert else (g < ref_threshold / 255.0)
        iou, rows, a, b = compare(masks[ref_view], rmask, align)
        cands = {"ref": (iou, rows, a, b)}
        if mirror_ref:
            for name, vb in ref_variants(b).items():
                if name != "ref" and vb.any():
                    cands[name] = (float((a & vb).sum() / max(1, (a | vb).sum())), rows_from(a, vb), a, vb)
        want_c, want_f = metric in ("contour", "both"), metric in ("fill", "both")
        table = {}
        for name, (i_, r_, a_, b_) in cands.items():
            table[name] = {"iou": round(i_, 3), "bad_rows": sum(1 for x in r_ if x["fail"])}
            if want_c:
                table[name]["contour"] = contour_distance(a_, b_)
        if mirror_ref and want_c:
            best = min(cands, key=lambda n: table[n]["contour"]["mean_pct"] if table[n]["contour"]["mean_pct"] is not None else 1e9)
        elif mirror_ref:
            best = min(cands, key=lambda n: (table[n]["bad_rows"], -cands[n][0]))
        else:
            best = "ref"
        iou, rows, a, b = cands[best]
        bad_rows = [r for r in rows if r["fail"]]
        ov = np.ones(a.shape + (3,), dtype=np.float32)
        ov[b & ~a] = (1, 0.2, 0.2)   # reference only: red
        ov[a & ~b] = (0.1, 0.8, 0.9)  # model only: cyan
        ov[a & b] = (0.0, 0.0, 0.0)
        for r in bad_rows:
            y = int(r["h_from_top"] * CANVAS_H)
            ov[y:y + 2, :6] = (1, 0.9, 0)
        op = os.path.join(outdir, f"overlay_{ref_view}.png")
        _save_rgb(op, ov)
        result["ref"] = {"view": ref_view, "metric": metric, "iou": round(iou, 3), "rows": rows,
                         "bad_rows": bad_rows, "overlay": op, "align": align,
                         "legend": "negro=ambos, rojo=solo ref, cian=solo modelo"}
        if want_c:
            result["ref"]["contour"] = table[best]["contour"]
        if mirror_ref:
            result["ref"]["variant"] = best
            result["ref"]["variants"] = table
        tag = f" (variante '{best}')" if mirror_ref else ""
        if want_f:
            if bad_rows:
                result["verdict"].append(
                    f"{ref_view}: {len(bad_rows)} filas con >15% de diferencia de ancho (regla 3){tag}")
            if iou < 0.85:
                result["verdict"].append(f"{ref_view}: IoU {iou:.2f} < 0.85{tag}")
        if want_c:
            cd = table[best]["contour"]
            if cd["p95_pct"] is None:
                result["verdict"].append(f"{ref_view}: contorno no medible (mascara vacia)")
            elif cd["p95_pct"] > CONTOUR_P95_WARN:   # [derivado] umbral nuestro: p95 > 5 % de la altura
                result["verdict"].append(
                    f"WARN {ref_view}: distancia de contorno p95 {cd['p95_pct']:.1f}% > {CONTOUR_P95_WARN:g}% de la altura "
                    f"(media {cd['mean_pct']:.1f}%){tag}")
            else:
                result["verdict"].append(
                    f"INFO {ref_view}: contorno p95 {cd['p95_pct']:.1f}% <= {CONTOUR_P95_WARN:g}% (media {cd['mean_pct']:.1f}%){tag}")
    return result


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", nargs="*", default=None, help="object names (default: selected/all)")
    p.add_argument("--collection", default=None)
    p.add_argument("--views", default="front,side,34")
    p.add_argument("--out", default=None)
    p.add_argument("--res", type=int, default=512)
    p.add_argument("--ref", default=None, help="reference silhouette image")
    p.add_argument("--ref-view", dest="ref_view", default="front")
    p.add_argument("--ref-invert", dest="ref_invert", action="store_true",
                   help="reference is light subject on dark background")
    p.add_argument("--ref-threshold", dest="ref_threshold", type=float, default=128)
    p.add_argument("--min-island", dest="min_island", type=int, default=20)
    p.add_argument("--metric", choices=["fill", "contour", "both"], default="both",
                   help="reference comparison: filled rows, contour distance or both (default)")
    p.add_argument("--mirror-ref", dest="mirror_ref", action="store_true",
                   help="also compare with the mirrored reference and the mean of its symmetric halves; report the best")
    p.add_argument("--align", choices=list(ALIGNS), default="bbox",
                   help="horizontal alignment with the reference: bbox (default), centroid of the area, feet = centroid of the base")
    p.add_argument("--pose-json", dest="pose_json", default=None,
                   help="JSON {bone: [x,y,z] degrees, local Euler XYZ} applied while rendering, then restored; needs --armature")
    p.add_argument("--armature", default=None, help="armature object for --pose-json")
    p.add_argument("--demo", nargs="?", const="figure", choices=["figure", "islands"], default=None)
    bx.cli(run, p)
