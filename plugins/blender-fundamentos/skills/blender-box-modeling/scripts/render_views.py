"""Render orthographic Workbench views (front/right/three_quarter) of mesh objects.

Usage:
  blender -b f.blend -P render_views.py -- --out //views --res 512 [--objects Body ...] [--no-wire] [--flat] [--levels viewport|render] [--shading flat|smooth|asis]
Matched camera (replicate a reference frame): --camera ortho|persp, --ortho-scale, --center x,y,z,
--fov (deg), --azimuth/--elevation (deg; 0/0 = front), --distance, --res WxH. Without them: automatic
framing of the object bounds for the chosen views (azimuth/elevation render ONE custom view named
after the first of --views, default "custom").
--levels viewport (default) renders the Subsurf viewport level (render_levels is set to levels
temporarily); --shading flat|smooth forces face shading temporarily (rule 5b: look in Flat).
Writes <out>/<view>.png (solid, studio light, cavity) and, with wire on, <out>/<view>_wire.png:
the base cage (Mirror only, before Subsurf) drawn as dark wire over a translucent (x-ray)
solid. Workbench renders have no overlay, so the cage is a temporary duplicate with a
Wireframe modifier (removed afterwards). Views: front (camera at -Y looking +Y),
right (+X), left (-X), three_quarter (1,-1,0.6).
"""
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

VIEW_DIRS = {  # camera position direction (from the target toward the camera)
    "front": Vector((0, -1, 0)),
    "right": Vector((1, 0, 0)),
    "left": Vector((-1, 0, 0)),
    "three_quarter": Vector((1, -1, 0.6)),
}
SOLID = (0.78, 0.74, 0.68, 1.0)
WIRE = (0.02, 0.02, 0.02, 1.0)


class _Stash:
    """Remember attributes and restore them at the end."""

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


def _bounds(objs):
    pts = []
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        eo = o.evaluated_get(dg)
        pts += [o.matrix_world @ Vector(c) for c in eo.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi, pts


def _render(scene, cam, path):
    scene.camera = cam
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def run(objects=None, out="//views", views="front,right,three_quarter", res=512,
        wire=True, cavity=True, flat=False, levels="viewport", shading="asis", camera=None,
        ortho_scale=None, center=None, fov=None, azimuth=None, elevation=None, distance=None,
        **_):
    if objects:
        missing = [n for n in objects if n not in bpy.data.objects]
        if missing:
            raise ValueError(f"objects not found: {missing}")
    bx.object_mode()
    objs = [o for o in bx.objects(objects) if o.type == "MESH"]
    if not objs:
        raise ValueError("no mesh objects to render")
    if levels not in ("viewport", "render"):
        raise ValueError("levels must be 'viewport' or 'render'")
    if shading not in ("flat", "smooth", "asis"):
        raise ValueError("shading must be 'flat', 'smooth' or 'asis'")
    if camera not in (None, "ortho", "persp"):
        raise ValueError("camera must be 'ortho' or 'persp'")
    if isinstance(center, str):
        try:
            center = [float(c) for c in center.split(",")]
        except ValueError:
            raise ValueError(f"center must be 'x,y,z', got {center!r}") from None
    if center is not None and len(center) != 3:
        raise ValueError("center must have 3 components")
    if fov is not None and not 1 <= float(fov) <= 170:
        raise ValueError("fov must be 1-170 degrees")
    if isinstance(res, str) and "x" in res.lower():
        res_x, res_y = (int(v) for v in res.lower().split("x"))
    else:
        res_x = res_y = int(res)
    custom_dir = azimuth is not None or elevation is not None
    names = [v.strip() for v in (views.split(",") if isinstance(views, str) else views)
             if v.strip()]
    bad = [] if custom_dir else [v for v in names if v not in VIEW_DIRS]
    if bad:
        raise ValueError(f"unknown views {bad}; valid: {sorted(VIEW_DIRS)}")
    outdir = bpy.path.abspath(out)
    os.makedirs(outdir, exist_ok=True)

    scene = bpy.context.scene
    st = _Stash()
    created = []  # datablocks to remove at the end
    shade_backup = []  # (mesh, [use_smooth per polygon])
    try:
        # hide every other object from the render
        for o in scene.objects:
            if o not in objs:
                st.set(o, "hide_render", True)
        if levels == "viewport":  # render what the viewport shows, not Subsurf render_levels
            for o in objs:
                for m in o.modifiers:
                    if m.type == "SUBSURF":
                        st.set(m, "render_levels", m.levels)
        if shading != "asis":
            for o in objs:
                me = o.data
                if any(me is b[0] for b in shade_backup):
                    continue
                old = [p.use_smooth for p in me.polygons]
                shade_backup.append((me, old))
                me.polygons.foreach_set("use_smooth", [shading == "smooth"] * len(old))
                me.update()
        bpy.context.view_layer.update()
        lo, hi, _ = _bounds(objs)
        center_b = (lo + hi) / 2

        # Workbench setup
        st.set(scene.render, "engine", "BLENDER_WORKBENCH")
        st.set(scene.render, "resolution_x", res_x)
        st.set(scene.render, "resolution_y", res_y)
        st.set(scene.render, "resolution_percentage", 100)
        st.set(scene.render, "film_transparent", False)
        st.set(scene.render.image_settings, "file_format", "PNG")
        st.set(scene.view_settings, "view_transform", "Standard")
        sh = scene.display.shading
        st.set(sh, "light", "STUDIO")
        st.set(sh, "color_type", "OBJECT")
        st.set(sh, "show_cavity", bool(cavity))
        st.set(sh, "show_xray", False)
        if scene.world is None:
            scene.world = bpy.data.worlds.new("bm_world")
            created.append(scene.world)
        st.set(scene.world, "color", (0.32, 0.34, 0.38))
        for o in objs:
            st.set(o, "color", SOLID)

        cam_data = bpy.data.cameras.new("bm_cam")
        cam_data.type = "ORTHO"
        cam_data.clip_start = 0.01
        cam_data.clip_end = 1000.0
        cam = bpy.data.objects.new("bm_cam", cam_data)
        scene.collection.objects.link(cam)
        created += [cam, cam_data]
        st.set(scene, "camera", cam)
        if flat:  # silhouette mode: white unlit objects on black (used by compare_ref.py)
            st.set(sh, "light", "FLAT")
            st.set(sh, "show_cavity", False)
            st.set(sh, "show_object_outline", False)
            st.set(scene.world, "color", (0.0, 0.0, 0.0))
            st.set(scene.render, "dither_intensity", 0.0)
            for o in objs:
                st.set(o, "color", (1.0, 1.0, 1.0, 1.0))
            wire = False

        wire_obj = None
        if wire:
            # cage duplicate: base mesh + Mirror (copied settings) + Wireframe, no Subsurf
            wires = []
            for o in objs:
                w = o.copy()
                w.data = o.data.copy()
                w.name = o.name + "_bmwire"
                for m in list(w.modifiers):
                    if m.type != "MIRROR":
                        w.modifiers.remove(m)
                wm = w.modifiers.new("bm_wire", "WIREFRAME")
                wm.thickness = 0.006 * max(hi - lo)
                wm.use_replace = True
                wm.use_even_offset = False
                w.color = WIRE
                scene.collection.objects.link(w)
                wires.append(w)
                created += [w, w.data]
            wire_obj = wires

        paths, wire_paths = [], []
        for v in (names[:1] or ["custom"]) if custom_dir else names:
            if custom_dir:  # azimuth 0 = from -Y (front), 90 = from +X (right); elevation up
                az, el = math.radians(azimuth or 0.0), math.radians(elevation or 0.0)
                d = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el),
                            math.sin(el))).normalized()
            else:
                d = VIEW_DIRS[v].normalized()
            rot = (-d).to_track_quat("-Z", "Y")
            # frame the evaluated bounds in camera space
            inv = rot.to_matrix().inverted()
            _, _, pts = _bounds(objs)
            size = max(hi - lo)
            persp = camera == "persp"
            cam_data.type = "PERSP" if persp else "ORTHO"
            cam.rotation_mode = "QUATERNION"
            cam.rotation_quaternion = rot
            if persp:
                fv = math.radians(float(fov if fov is not None else 40.0))
                cam_data.sensor_width = 36.0
                cam_data.lens = 18.0 / math.tan(fv / 2)
                tgt = Vector(center) if center is not None else center_b
                dist = float(distance) if distance is not None else \
                    (hi - lo).length / 2 / math.sin(fv / 2) * 1.1
                cam.location = tgt + d * dist
            else:
                if center is not None:
                    tgt = Vector(center)
                    cs = [inv @ (p - tgt) for p in pts]
                    auto_scale = 2 * max(max(abs(c.x) for c in cs), max(abs(c.y) for c in cs)) * 1.08
                else:
                    cs = [inv @ (p - center_b) for p in pts]
                    wx = max(c.x for c in cs) - min(c.x for c in cs)
                    wy = max(c.y for c in cs) - min(c.y for c in cs)
                    ox = (max(c.x for c in cs) + min(c.x for c in cs)) / 2
                    oy = (max(c.y for c in cs) + min(c.y for c in cs)) / 2
                    tgt = center_b + rot.to_matrix() @ Vector((ox, oy, 0))
                    auto_scale = max(wx, wy) * 1.15
                cam.location = tgt + d * (float(distance) if distance is not None else size * 3 + 5)
                cam_data.ortho_scale = float(ortho_scale) if ortho_scale is not None else auto_scale
            bpy.context.view_layer.update()

            # solid pass
            if wire_obj:
                for w in wire_obj:
                    w.hide_render = True
            sh.show_xray = False
            p = os.path.join(outdir, f"{v}.png")
            _render(scene, cam, p)
            paths.append(p)

            if wire_obj:
                for w in wire_obj:
                    w.hide_render = False
                sh.show_xray = True
                sh.xray_alpha = 0.35
                pw = os.path.join(outdir, f"{v}_wire.png")
                _render(scene, cam, pw)
                wire_paths.append(pw)
                sh.show_xray = False
        res_d = {"ok": True, "views": paths}
        if wire:
            res_d["wire_views"] = wire_paths
        return res_d
    finally:
        st.restore()
        for me, old in shade_backup:
            me.polygons.foreach_set("use_smooth", old)
            me.update()
        for d in created:
            try:
                if isinstance(d, bpy.types.Object):
                    bpy.data.objects.remove(d, do_unlink=True)
                elif isinstance(d, bpy.types.Mesh):
                    bpy.data.meshes.remove(d)
                elif isinstance(d, bpy.types.Camera):
                    bpy.data.cameras.remove(d)
                elif isinstance(d, bpy.types.World):
                    bpy.data.worlds.remove(d)
            except ReferenceError:
                pass


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--objects", nargs="*", default=None)
    p.add_argument("--out", default="//views")
    p.add_argument("--views", default="front,right,three_quarter")
    p.add_argument("--res", default="512", help="N or WxH")
    p.add_argument("--camera", choices=["ortho", "persp"], default=None)
    p.add_argument("--ortho-scale", dest="ortho_scale", type=float, default=None)
    p.add_argument("--center", default=None, help="camera target x,y,z (default: bounds center)")
    p.add_argument("--fov", type=float, default=None, help="degrees, persp (default 40)")
    p.add_argument("--azimuth", type=float, default=None, help="deg; 0 = front (-Y), 90 = right (+X)")
    p.add_argument("--elevation", type=float, default=None, help="deg above the horizon")
    p.add_argument("--distance", type=float, default=None)
    p.add_argument("--no-wire", dest="wire", action="store_false")
    p.add_argument("--no-cavity", dest="cavity", action="store_false")
    p.add_argument("--levels", default="viewport", choices=["viewport", "render"],
                   help="Subsurf level used: viewport (levels) or render (render_levels)")
    p.add_argument("--shading", default="asis", choices=["flat", "smooth", "asis"])
    p.add_argument("--flat", action="store_true", help="white silhouette on black")
    p.add_argument("--save", default="")
    bx.cli(run, p)
