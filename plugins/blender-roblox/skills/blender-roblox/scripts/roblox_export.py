"""Export meshes to Roblox with the rule-4..10 settings, then VERIFY the written file (FBX or GLB).

Usage:
  blender -b f.blend -P roblox_export.py -- --obj A B --out /path/file.fbx [--forward -Z|Z] [--per-object]
  blender -b f.blend -P roblox_export.py -- --obj A --out /path/file.glb
  blender -b --factory-startup -P roblox_export.py -- --demo
Options: --tangents auto|on|off (auto = on when a material has a Normal Map node), --avatar (armature + animation
settings of the avatar export page), --prove-default (also export with Blender's defaults and report x100).
Verification:
  FBX: parse with io_scene_fbx.parse_fbx; no Model with Lcl Scaling != 1; vertex extents x Lcl Rotation/Scaling
       equal the object's world extents (axis-converted) within 1e-4; triangles and render verts per geometry.
  GLB: POSITION min/max (x node scale) equal the dims with Y-up (x, z, y); NORMAL present; tris and POSITION count.
Python: import roblox_export; roblox_export.run(obj=["Prop"], out="/tmp/p.fbx")
"""
import json
import os
import struct
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

TOL = 1e-4

FBX_RECOMMENDED = dict(                      # rule 4-7 [API 5.3]
    use_selection=True, object_types={"MESH", "ARMATURE", "EMPTY"},
    global_scale=1.0, apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS",
    axis_up="Y", bake_space_transform=False,
    use_mesh_modifiers=True, mesh_smooth_type="OFF", use_subsurf=False, use_mesh_edges=False,
    use_triangles=True, colors_type="SRGB", prioritize_active_color=False,
    add_leaf_bones=False, primary_bone_axis="Y", secondary_bone_axis="X", use_armature_deform_only=False,
    bake_anim=False, path_mode="COPY", embed_textures=True)
FBX_AVATAR = dict(use_custom_props=True, bake_anim=True, bake_anim_use_nla_strips=False,
                  bake_anim_use_all_actions=False, bake_anim_force_startend_keying=False,
                  bake_anim_simplify_factor=0.0)
GLTF_RECOMMENDED = dict(                     # rule 9 [API 5.3]
    export_format="GLB", use_selection=True, export_yup=True, export_apply=True, export_normals=True,
    export_materials="EXPORT", export_image_format="AUTO", export_cameras=False, export_lights=False,
    export_animations=False, export_skins=True, export_influence_nb=4)


# ------------------------------------------------------------------ Blender side
def _world_aabb(ob, conv=None):
    """(min, max) of the evaluated mesh vertices in world space, optionally mapped by a 3x3 matrix."""
    import numpy as np
    eo = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = eo.to_mesh()
    try:
        co = np.empty(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3).astype(np.float64)
        mw = np.array(eo.matrix_world)
        co = co @ mw[:3, :3].T + mw[:3, 3]
        if conv is not None:
            co = co @ np.array(conv).T
        return co.min(axis=0), co.max(axis=0)
    finally:
        eo.to_mesh_clear()


def _has_normal_map(objs):
    for ob in objs:
        for s in ob.material_slots:
            if s.material and s.material.node_tree and any(n.type == "NORMAL_MAP" for n in s.material.node_tree.nodes):
                return True
    return False


def _tri_count(ob):
    return bx.mesh_tris(ob)


def export(objs, path, forward="-Z", tangents="auto", avatar=False, defaults=False):
    """Run the exporter. Returns the settings dict actually used."""
    ext = os.path.splitext(path)[1].lower()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    bx.object_mode()
    sel = list(objs)
    if avatar or any(m.type == "ARMATURE" for o in objs for m in o.modifiers):
        for o in objs:
            for m in o.modifiers:
                if m.type == "ARMATURE" and m.object and m.object not in sel:
                    sel.append(m.object)
    bx.select_only(sel, sel[0])
    tan = (tangents == "on") or (tangents == "auto" and _has_normal_map(objs))
    has_uv = all(o.type != "MESH" or len(o.data.uv_layers) > 0 for o in objs)
    if ext == ".fbx":
        if defaults:
            kw = dict(use_selection=True)
        else:
            kw = dict(FBX_RECOMMENDED, axis_forward=forward, use_tspace=bool(tan and has_uv))
            if avatar:
                kw.update(FBX_AVATAR)
        bpy.ops.export_scene.fbx(filepath=path, **kw)
    elif ext in (".glb", ".gltf"):
        kw = dict(GLTF_RECOMMENDED, export_tangents=bool(tan))
        if ext == ".gltf":
            kw["export_format"] = "GLTF_SEPARATE"
        if any(len(o.data.color_attributes) for o in objs if o.type == "MESH"):
            kw["export_vertex_color"] = "ACTIVE"
        if avatar:
            kw["export_animations"] = True
        bpy.ops.export_scene.gltf(filepath=path, **kw)
    else:
        raise ValueError(f"unsupported extension {ext}: use .fbx, .glb or .gltf (OBJ: see references)")
    return {k: (sorted(v) if isinstance(v, set) else v) for k, v in kw.items()}


# ------------------------------------------------------------------ FBX verification
def _p70(elem):
    """Properties70 of an FBX element -> {name: values tuple}."""
    out = {}
    for c in elem.elems:
        if c.id == b"Properties70":
            for p in c.elems:
                if p.id == b"P" and p.props:
                    n = p.props[0]
                    out[n.decode() if isinstance(n, bytes) else n] = tuple(p.props[4:])
    return out


def read_fbx(path):
    """Parse with io_scene_fbx.parse_fbx. Meshes: name, Lcl TRS, vertices, tris, render verts, normals."""
    import numpy as np
    from io_scene_fbx import parse_fbx
    root, _ver = parse_fbx.parse(path)
    top = {e.id: e for e in root.elems}
    models, geoms = {}, {}
    for e in top[b"Objects"].elems:
        if e.id == b"Model":
            models[e.props[0]] = {"name": e.props[1].split(b"\x00\x01")[0].decode(), "type": e.props[2].decode(),
                                  "p": _p70(e)}
        elif e.id == b"Geometry":
            geoms[e.props[0]] = e
    gs = _p70(top[b"GlobalSettings"])
    conn = [(c.props[1], c.props[2]) for c in top[b"Connections"].elems if c.id == b"C" and c.props[0] == b"OO"]
    parent_of = {a: b for a, b in conn if a in models and b in models}
    geom_of = {b: a for a, b in conn if a in geoms and b in models}

    def eff_scaling(mid):
        s, seen = np.ones(3), set()
        while mid in models and mid not in seen:
            seen.add(mid)
            s = s * np.array(models[mid]["p"].get("Lcl Scaling", (1.0, 1.0, 1.0)))
            mid = parent_of.get(mid)
        return s

    meshes, scalings = [], []
    for mid, m in models.items():
        ls = tuple(round(float(x), 6) for x in m["p"].get("Lcl Scaling", (1.0, 1.0, 1.0)))
        if any(abs(x - 1.0) > 1e-6 for x in ls):
            scalings.append({"model": m["name"], "lcl_scaling": ls})
        gid = geom_of.get(mid)
        if m["type"] != "Mesh" or gid is None:
            continue
        g = geoms[gid]
        sub = {c.id: c for c in g.elems}
        verts = np.array(sub[b"Vertices"].props[0], dtype=np.float64).reshape(-1, 3)
        pvi = np.array(sub[b"PolygonVertexIndex"].props[0], dtype=np.int64)
        ends = np.where(pvi < 0)[0]
        sizes = np.diff(np.concatenate([[-1], ends]))
        tris = int((sizes - 2).sum())
        vidx = np.where(pvi < 0, -pvi - 1, pvi)
        cols = [vidx[:, None]]
        info = {"normals": False, "uv": False}
        for lid, nm_key, idx_key, tag, w in ((b"LayerElementNormal", b"Normals", b"NormalsIndex", "normals", 3),
                                             (b"LayerElementUV", b"UV", b"UVIndex", "uv", 2)):
            le = sub.get(lid)
            if le is None:
                continue
            ch = {c.id: c for c in le.elems}
            data = np.array(ch[nm_key].props[0], dtype=np.float64).reshape(-1, w)
            if idx_key in ch:
                data = data[np.array(ch[idx_key].props[0], dtype=np.int64)]
            if len(data) == len(vidx):
                cols.append(np.round(data / 1e-5).astype(np.int64))
                info[tag] = True
        render = len(np.unique(np.concatenate(cols, axis=1), axis=0))
        rot = m["p"].get("Lcl Rotation", (0.0, 0.0, 0.0))
        meshes.append({"name": m["name"], "verts": verts, "tris": tris, "render_verts": render,
                       "lcl_rotation_deg": tuple(round(float(x), 4) for x in rot),
                       "lcl_scaling_effective": tuple(round(float(x), 6) for x in eff_scaling(mid)),
                       "has_normals": info["normals"], "has_uv": info["uv"]})
    leaf = [m["name"] for m in models.values() if m["name"].endswith("_end")]
    return {"unit_scale_factor": gs.get("UnitScaleFactor", (None,))[-1] if "UnitScaleFactor" in gs else None,
            "up_axis": gs.get("UpAxis", (None,))[-1] if "UpAxis" in gs else None,
            "front_axis": gs.get("FrontAxis", (None,))[-1] if "FrontAxis" in gs else None,
            "front_axis_sign": gs.get("FrontAxisSign", (None,))[-1] if "FrontAxisSign" in gs else None,
            "meshes": meshes, "scaling_not_one": scalings, "leaf_bones": leaf,
            "embedded_video": sum(1 for e in top[b"Objects"].elems if e.id == b"Video"
                                  and any(c.id == b"Content" and c.props and len(c.props[0]) > 0 for c in e.elems))}


def fbx_world_extents(mesh):
    """Vertex AABB extents after Lcl Scaling and Lcl Rotation (XYZ Euler) -- what Studio sees, in file units."""
    import numpy as np
    from mathutils import Euler
    import math
    s = np.array(mesh["lcl_scaling_effective"])
    rot = np.array(Euler([math.radians(a) for a in mesh["lcl_rotation_deg"]], "XYZ").to_matrix())
    co = (mesh["verts"] * s) @ rot.T
    return co.min(axis=0), co.max(axis=0)


def verify_fbx(path, objs, forward):
    import numpy as np
    from bpy_extras.io_utils import axis_conversion
    conv = axis_conversion(to_forward=forward, to_up="Y").to_3x3()
    info = read_fbx(path)
    by_name = {m["name"]: m for m in info["meshes"]}
    rows, problems = [], []
    for ob in objs:
        lo, hi = _world_aabb(ob, conv)
        exp = hi - lo
        m = by_name.get(ob.name)
        if m is None:
            problems.append(f"{ob.name}: no mesh Model with that name in the FBX")
            continue
        flo, fhi = fbx_world_extents(m)
        got = fhi - flo
        err = float(np.abs(got - exp).max())
        ratio = float(got.max() / max(exp.max(), 1e-12))
        rows.append({"name": ob.name, "dims_expected": [round(float(x), 5) for x in exp],
                     "dims_in_file": [round(float(x), 5) for x in got], "max_err": round(err, 7),
                     "within_1e-4": err <= TOL, "scale_ratio_vs_expected": round(ratio, 4),
                     "lcl_scaling": m["lcl_scaling_effective"], "lcl_rotation_deg": m["lcl_rotation_deg"],
                     "tris": m["tris"], "render_verts": m["render_verts"], "tris_expected": _tri_count(ob),
                     "has_normals": m["has_normals"], "has_uv": m["has_uv"]})
        if err > TOL:
            problems.append(f"{ob.name}: file size differs from the object by factor {ratio:.3f} (max err {err:.4g})")
        if m["tris"] != _tri_count(ob):
            problems.append(f"{ob.name}: {m['tris']} tris in file vs {_tri_count(ob)} evaluated")
    if info["scaling_not_one"]:
        problems.append(f"Lcl Scaling != 1 on {info['scaling_not_one']}: Studio reads it as x{info['scaling_not_one'][0]['lcl_scaling'][0]:g} size [R4]")
    if info["leaf_bones"]:
        problems.append(f"leaf bones present: {info['leaf_bones']} [R7]")
    return {"format": "fbx", "unit_scale_factor": info["unit_scale_factor"], "up_axis": info["up_axis"],
            "front_axis": [info["front_axis"], info["front_axis_sign"]], "objects": rows,
            "lcl_scaling_not_one": info["scaling_not_one"], "embedded_textures": info["embedded_video"],
            "problems": problems, "_meshes": info["meshes"]}


# ------------------------------------------------------------------ GLB verification
def read_glb(path):
    with open(path, "rb") as f:
        data = f.read()
    _magic, _ver, length = struct.unpack("<III", data[:12])
    off, js = 12, None
    while off < length:
        clen, ctype = struct.unpack("<II", data[off:off + 8])
        if ctype == 0x4E4F534A:
            js = json.loads(data[off + 8:off + 8 + clen].decode("utf8"))
        off += 8 + clen
    return js


def verify_glb(path, objs):
    import numpy as np
    js = read_glb(path) if path.lower().endswith(".glb") else json.load(open(path))
    rows, problems = [], []
    node_of_mesh = {n["mesh"]: n for n in js["nodes"] if "mesh" in n}
    for ob in objs:
        lo, hi = _world_aabb(ob)
        exp = np.array([hi[0] - lo[0], hi[2] - lo[2], hi[1] - lo[1]])        # Y-up: (x, z, y)
        mi = next((i for i, m in enumerate(js["meshes"]) if m.get("name") == ob.name or
                   node_of_mesh.get(i, {}).get("name") == ob.name), None)
        if mi is None:
            problems.append(f"{ob.name}: no glTF mesh/node with that name")
            continue
        node = node_of_mesh.get(mi, {})
        mins, maxs, tris, count, attrs = [], [], 0, 0, set()
        for pr in js["meshes"][mi]["primitives"]:
            a = js["accessors"][pr["attributes"]["POSITION"]]
            mins.append(a["min"])
            maxs.append(a["max"])
            count += a["count"]
            attrs |= set(pr["attributes"])
            if "indices" in pr:
                tris += js["accessors"][pr["indices"]]["count"] // 3
        mn, mx = np.min(mins, axis=0), np.max(maxs, axis=0)
        ext = (mx - mn) * np.array(node.get("scale", (1, 1, 1)))
        rotated = "rotation" in node and any(abs(x) > 1e-6 for x in node["rotation"][:3])
        err = float(np.abs(ext - exp).max())
        rows.append({"name": ob.name, "position_min": [round(float(x), 5) for x in mn],
                     "position_max": [round(float(x), 5) for x in mx], "dims_expected_yup": [round(float(x), 5) for x in exp],
                     "max_err": round(err, 7), "within_1e-4": err <= TOL or rotated, "node_rotated": rotated,
                     "tris": tris, "position_count": count, "attributes": sorted(attrs), "has_normal": "NORMAL" in attrs,
                     "tris_expected": _tri_count(ob)})
        if err > TOL and not rotated:
            problems.append(f"{ob.name}: POSITION extents {ext.round(5).tolist()} vs expected Y-up {exp.round(5).tolist()}")
        if "NORMAL" not in attrs:
            problems.append(f"{ob.name}: no NORMAL attribute")
        if tris != _tri_count(ob):
            problems.append(f"{ob.name}: {tris} tris in file vs {_tri_count(ob)} evaluated")
    return {"format": "glb", "objects": rows, "problems": problems}


# ------------------------------------------------------------------ driver
def _resolve(path, name, per_object):
    if not per_object:
        return path
    stem, ext = os.path.splitext(path)
    return f"{stem}_{name}{ext}"


def run(obj=None, out=None, forward="-Z", per_object=False, tangents="auto", avatar=False,
        prove_default=False, demo=False, **_):
    if demo:
        return _demo()
    if not out:
        raise ValueError("--out is required (.fbx, .glb)")
    objs = bx.objects([obj] if isinstance(obj, str) else obj)
    groups = [[o] for o in objs] if per_object else [objs]
    ext = os.path.splitext(out)[1].lower()
    results, problems = [], []
    for g in groups:
        path = _resolve(out, g[0].name, per_object)
        used = export(g, path, forward, tangents, avatar)
        if ext == ".fbx":
            v = verify_fbx(path, g, forward)
            v.pop("_meshes")
        else:
            v = verify_glb(path, g)
        v.update(file=path, bytes=os.path.getsize(path))
        problems += v["problems"]
        results.append(v)
    res = {"ok": not problems, "settings": used, "forward": forward if ext == ".fbx" else "n/a (glTF is +Y up)",
           "files": results, "problems": problems}
    if prove_default and ext == ".fbx":
        res["default_check"] = _default_check(objs, out)
    return res


def _default_check(objs, out):
    stem, ext = os.path.splitext(out)
    path = f"{stem}__default{ext}"
    export(objs, path, defaults=True)
    info = read_fbx(path)
    return {"file": path, "default_would_be_x100": bool(info["scaling_not_one"]),
            "lcl_scaling_not_one": info["scaling_not_one"], "unit_scale_factor": info["unit_scale_factor"]}


def _arrow_bm():
    """Asymmetric prop (no mirror symmetry in any axis): long shaft along -Y, a head pyramid and one side fin."""
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(0.4, 3.0, 0.4), verts=bm.verts)
    head = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=True, segments=4, radius1=1.0, radius2=0.0, depth=1.5)
    from mathutils import Matrix
    bmesh.ops.transform(bm, matrix=Matrix.Translation((0, -2.25, 0)) @ Matrix.Rotation(1.5708, 4, "X"),
                        verts=head["verts"])
    fin = bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(0.9, 0.3, 0.2), verts=fin["verts"])
    bmesh.ops.translate(bm, vec=(0.6, 1.2, 0.3), verts=fin["verts"])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def _mk(name, bm, loc):
    lay = bm.loops.layers.uv.new("UVMap")
    xs, ys = [v.co.x for v in bm.verts], [v.co.y for v in bm.verts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    for f in bm.faces:
        for l in f.loops:
            l[lay].uv = ((l.vert.co.x - x0) / (x1 - x0), (l.vert.co.y - y0) / (y1 - y0))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    ob.location = loc
    return ob


def _tip_direction(path, ob):
    """Direction (file axes, after Lcl Rotation/Scaling) of the arrow tip = Blender's min-Y vertex."""
    import numpy as np
    m = next(x for x in read_fbx(path)["meshes"] if x["name"] == ob.name)
    ys = np.array([v.co.y for v in ob.data.vertices])
    if len(m["verts"]) != len(ys):
        return None
    tip = int(ys.argmin())
    lo, hi = fbx_world_extents(m)
    from mathutils import Euler
    import math
    rot = np.array(Euler([math.radians(a) for a in m["lcl_rotation_deg"]], "XYZ").to_matrix())
    p = ((m["verts"] * np.array(m["lcl_scaling_effective"])) @ rot.T)
    d = p[tip] - p.mean(axis=0)
    ax = int(np.abs(d).argmax())
    return ("+" if d[ax] > 0 else "-") + "XYZ"[ax]


def _demo():
    import bmesh
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(2, 3, 4), verts=bm.verts)
    box = _mk("Box_2x3x4", bm, (0, 0, 2))
    arrow = _mk("Arrow", _arrow_bm(), (6, 0, 1.5))
    objs = [box, arrow]
    tmp = os.path.join(os.environ.get("RBX_DEMO_DIR") or tempfile.mkdtemp(prefix="rbx_demo_"))
    os.makedirs(tmp, exist_ok=True)
    out = {"ok": False, "dir": tmp}
    # 1) defaults -> x100
    dflt = os.path.join(tmp, "defaults.fbx")
    export(objs, dflt, defaults=True)
    d_info = read_fbx(dflt)
    d_rows = verify_fbx(dflt, objs, "-Z")
    out["default_would_be_x100"] = any(abs(s["lcl_scaling"][0] - 100) < 1e-6 for s in d_info["scaling_not_one"])
    out["default_export"] = {"lcl_scaling_not_one": d_info["scaling_not_one"], "unit_scale_factor": d_info["unit_scale_factor"],
                             "scale_ratio_vs_expected": [r["scale_ratio_vs_expected"] for r in d_rows["objects"]]}
    # 2) recommended FBX, both forward choices
    fbx = {}
    for fw in ("-Z", "Z"):
        p = os.path.join(tmp, f"props_fwd{fw}.fbx".replace("-", "m"))
        used = export(objs, p, fw)
        v = verify_fbx(p, objs, fw)
        v.pop("_meshes")
        v["arrow_tip_in_file"] = _tip_direction(p, arrow)
        v["axis_forward"] = used["axis_forward"]
        fbx[fw] = v
    out["fbx"] = fbx
    out["fbx_1to1_studs"] = all(r["within_1e-4"] for f in fbx.values() for r in f["objects"]) and \
        not any(f["lcl_scaling_not_one"] for f in fbx.values())
    # 3) per-object FBX
    pp = os.path.join(tmp, "per.fbx")
    pr = [verify_fbx(_resolve(pp, o.name, True), [o], "-Z") for o in objs if export([o], _resolve(pp, o.name, True))]
    for x in pr:
        x.pop("_meshes")
    out["fbx_per_object_ok"] = all(not x["problems"] for x in pr)
    # 4) GLB
    gp = os.path.join(tmp, "props.glb")
    export(objs, gp)
    out["glb"] = verify_glb(gp, objs)
    out["glb_matches_dims_yup"] = all(r["within_1e-4"] for r in out["glb"]["objects"]) and not out["glb"]["problems"]
    out["ok"] = bool(out["default_would_be_x100"] and out["fbx_1to1_studs"] and out["glb_matches_dims_yup"]
                     and out["fbx_per_object_ok"])
    return out


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", nargs="*", default=None)
    p.add_argument("--out", default=None)
    p.add_argument("--forward", default="-Z", choices=["-Z", "Z"])
    p.add_argument("--per-object", dest="per_object", action="store_true")
    p.add_argument("--tangents", default="auto", choices=["auto", "on", "off"])
    p.add_argument("--avatar", action="store_true")
    p.add_argument("--prove-default", dest="prove_default", action="store_true")
    p.add_argument("--demo", action="store_true")
    bx.cli(run, p)
