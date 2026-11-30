"""Export meshes with an engine preset (unity | unreal | godot | gltf), re-read the file and report dims, axes,
vertex counts and naming problems.

Usage:
  blender -b f.blend -P export_check.py -- --obj A B --engine unity|unreal|godot|gltf --out /path/file.(fbx|glb)
  blender -b --factory-startup -P export_check.py -- --demo
Presets: unity/unreal -> FBX; godot/gltf -> GLB. File extension must match (.fbx for unity/unreal, .glb otherwise).
Verification:
  FBX: parse_fbx; effective size in METRES = vertex extents x Lcl Rotation/Scaling x UnitScaleFactor/100, compared with
       the object's world extents mapped by the export axes (1e-4); Lcl Scaling != 1 is reported; axes from GlobalSettings.
  GLB: POSITION min/max (x node scale) vs dims with Y-up (x, z, y) in metres; NORMAL, TANGENT, tris, POSITION count.
  Names: UCX_/UBX_/USP_/UCP_<Mesh>_NN must match an exported render mesh (unreal); _LODn needs _LOD0 (unity);
         Godot suffixes must be lowercase (-col -convcol -colonly -convcolonly -noimp).
Python: import export_check; export_check.run(obj=["Prop"], engine="unity", out="/tmp/p.fbx")
"""
import json
import math
import os
import re
import struct
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

TOL = 1e-4

FBX_PRESET = dict(                       # unity / unreal [API 5.3] (see references/motores.md for the conflicts)
    use_selection=True, object_types={"MESH", "ARMATURE", "EMPTY"},
    global_scale=1.0, apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS",
    axis_forward="-Z", axis_up="Y", bake_space_transform=False,
    use_mesh_modifiers=True, mesh_smooth_type="OFF", use_subsurf=False, use_mesh_edges=False,
    use_triangles=True, colors_type="SRGB", add_leaf_bones=False, bake_anim=False)
GLTF_PRESET = dict(
    export_format="GLB", use_selection=True, export_yup=True, export_apply=True, export_normals=True,
    export_materials="EXPORT", export_image_format="AUTO", export_cameras=False, export_lights=False,
    export_animations=False)
ENGINES = {"unity": "fbx", "unreal": "fbx", "godot": "glb", "gltf": "glb"}
UE_COLL = re.compile(r"^(UCX|UBX|USP|UCP)_(.+)_(\d+)$")
UNITY_LOD = re.compile(r"^(.+)_LOD(\d+)$")
GODOT_SUFFIX = ("-col", "-convcol", "-colonly", "-convcolonly", "-noimp", "-occ", "-occonly")


def check_names(names, engine):
    """Naming problems for an engine, from the exported object names. Pure function (no bpy)."""
    problems = []
    nameset = set(names)
    if engine == "unreal":
        for n in names:
            m = UE_COLL.match(n)
            if m:
                if m.group(2) not in nameset:
                    problems.append(f"{n}: collision mesh without a render mesh named '{m.group(2)}' in this export (names must match)")
            elif n.upper().startswith(("UCX", "UBX", "USP", "UCP")):
                problems.append(f"{n}: collision prefix must be UCX_/UBX_/USP_/UCP_<RenderMesh>_NN (e.g. UCX_Rock_00)")
    elif engine == "unity":
        lods = {}
        for n in names:
            m = UNITY_LOD.match(n)
            if m:
                lods.setdefault(m.group(1), set()).add(int(m.group(2)))
        for base, ids in lods.items():
            if 0 not in ids:
                problems.append(f"{base}: has LOD{sorted(ids)} but no {base}_LOD0")
            if sorted(ids) != list(range(max(ids) + 1)):
                problems.append(f"{base}: LOD indices {sorted(ids)} are not consecutive from 0")
    elif engine in ("godot", "gltf"):
        for n in names:
            low = n.lower()
            for suf in GODOT_SUFFIX:
                if low.endswith(suf) and not n.endswith(suf):
                    problems.append(f"{n}: use lowercase '{suf}' (the docs disagree on case sensitivity)")
    for n in names:
        if re.search(r"[^\w.\-]", n):
            problems.append(f"{n}: characters outside letters, digits, _ . - (spaces break lookups in some importers)")
    return problems


def _world_aabb(ob, conv=None):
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


def export(objs, path, engine):
    kind = ENGINES[engine]
    ext = os.path.splitext(path)[1].lower()
    if (kind == "fbx") != (ext == ".fbx") or (kind == "glb" and ext != ".glb"):
        raise ValueError(f"engine {engine} exports .{kind}; got {ext}")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    bx.object_mode()
    bx.select_only(list(objs), objs[0])
    has_uv = all(len(o.data.uv_layers) > 0 for o in objs if o.type == "MESH")
    if kind == "fbx":
        kw = dict(FBX_PRESET, use_tspace=has_uv)
        bpy.ops.export_scene.fbx(filepath=path, **kw)
    else:
        kw = dict(GLTF_PRESET, export_tangents=has_uv)
        if any(len(o.data.color_attributes) for o in objs if o.type == "MESH"):
            kw["export_vertex_color"] = "ACTIVE"
        bpy.ops.export_scene.gltf(filepath=path, **kw)
    return {k: (sorted(v) if isinstance(v, set) else v) for k, v in kw.items()}


# ------------------------------------------------------------------ FBX / GLB readers (copied from blender-roblox/roblox_export.py)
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




def verify_fbx(path, objs):
    import numpy as np
    from bpy_extras.io_utils import axis_conversion
    conv = axis_conversion(to_forward=FBX_PRESET["axis_forward"], to_up=FBX_PRESET["axis_up"]).to_3x3()
    info = read_fbx(path)
    usf = info["unit_scale_factor"] or 1.0
    by = {m["name"]: m for m in info["meshes"]}
    rows, problems = [], []
    for ob in objs:
        lo, hi = _world_aabb(ob, conv)
        exp = hi - lo
        m = by.get(ob.name)
        if m is None:
            problems.append(f"{ob.name}: no mesh Model with that name in the FBX")
            continue
        flo, fhi = fbx_world_extents(m)
        got_m = (fhi - flo) * usf / 100.0
        err = float(np.abs(got_m - exp).max())
        rows.append({"name": ob.name, "dims_expected_m": [round(float(x), 5) for x in exp],
                     "dims_in_file_m": [round(float(x), 5) for x in got_m], "dims_cm": [round(float(x) * 100, 3) for x in got_m],
                     "max_err_m": round(err, 7), "within_1e-4": err <= TOL, "lcl_scaling": m["lcl_scaling_effective"],
                     "lcl_rotation_deg": m["lcl_rotation_deg"], "tris": m["tris"], "render_verts": m["render_verts"],
                     "has_normals": m["has_normals"], "has_uv": m["has_uv"]})
        if err > TOL:
            problems.append(f"{ob.name}: size in file differs from the object (max err {err:.4g} m)")
    if info["scaling_not_one"]:
        problems.append(f"Lcl Scaling != 1 on {[s['model'] for s in info['scaling_not_one']]}: importers show a scale-100 root (R11)")
    if info["leaf_bones"]:
        problems.append(f"leaf bones present: {info['leaf_bones']}")
    return {"format": "fbx", "unit_scale_factor": usf, "up_axis": [info["up_axis"], 1], "front_axis": [info["front_axis"], info["front_axis_sign"]],
            "objects": rows, "problems": problems}


def verify_glb(path, objs):
    import numpy as np
    js = read_glb(path)
    node_of_mesh = {n["mesh"]: n for n in js["nodes"] if "mesh" in n}
    rows, problems = [], []
    for ob in objs:
        lo, hi = _world_aabb(ob)
        exp = np.array([hi[0] - lo[0], hi[2] - lo[2], hi[1] - lo[1]])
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
            tris += js["accessors"][pr["indices"]]["count"] // 3 if "indices" in pr else 0
        mn, mx = np.min(mins, axis=0), np.max(maxs, axis=0)
        ext = (mx - mn) * np.array(node.get("scale", (1, 1, 1)))
        err = float(np.abs(ext - exp).max())
        rows.append({"name": ob.name, "dims_expected_yup_m": [round(float(x), 5) for x in exp],
                     "position_min": [round(float(x), 5) for x in mn], "position_max": [round(float(x), 5) for x in mx],
                     "max_err_m": round(err, 7), "within_1e-4": err <= TOL, "tris": tris, "position_count": count,
                     "attributes": sorted(attrs)})
        if err > TOL:
            problems.append(f"{ob.name}: POSITION extents differ from the object (max err {err:.4g} m)")
        if "NORMAL" not in attrs:
            problems.append(f"{ob.name}: no NORMAL attribute")
        if len(ob.data.uv_layers) and "TANGENT" not in attrs:
            problems.append(f"{ob.name}: has UV but no TANGENT exported")
    return {"format": "glb", "objects": rows, "problems": problems}


def run(obj=None, engine="gltf", out=None, demo=False, **_):
    if demo:
        return _demo()
    if engine not in ENGINES:
        raise ValueError(f"engine must be one of {sorted(ENGINES)}")
    if not out:
        raise ValueError("--out is required")
    objs = bx.objects([obj] if isinstance(obj, str) else obj)
    used = export(objs, out, engine)
    names = [o.name for o in objs]
    v = verify_fbx(out, objs) if ENGINES[engine] == "fbx" else verify_glb(out, objs)
    naming = check_names(names, engine)
    problems = v["problems"] + naming
    return {"ok": not problems, "engine": engine, "file": out, "bytes": os.path.getsize(out), "settings": used,
            "verify": v, "naming_problems": naming, "problems": problems}


# ------------------------------------------------------------------ demo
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


def _arrow_bm():
    import bmesh
    from mathutils import Matrix
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(0.4, 3.0, 0.4), verts=bm.verts)
    head = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=True, segments=4, radius1=1.0, radius2=0.0, depth=1.5)
    bmesh.ops.transform(bm, matrix=Matrix.Translation((0, -2.25, 0)) @ Matrix.Rotation(1.5708, 4, "X"), verts=head["verts"])
    fin = bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(0.9, 0.3, 0.2), verts=fin["verts"])
    bmesh.ops.translate(bm, vec=(0.6, 1.2, 0.3), verts=fin["verts"])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


def _demo():
    import bmesh
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(2, 3, 4), verts=bm.verts)
    box = _mk("Box", bm, (0, 0, 2))
    arrow = _mk("Arrow", _arrow_bm(), (6, 0, 1.5))
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(2, 3, 4), verts=bm.verts)
    coll = _mk("UBX_Box_00", bm, (0, 0, 2))
    tmp = os.environ.get("GM_DEMO_DIR") or tempfile.mkdtemp(prefix="gm_demo_")
    os.makedirs(tmp, exist_ok=True)
    out = {"dir": tmp, "engines": {}}
    allok = True
    for eng, objs in (("unity", [box, arrow]), ("unreal", [box, arrow, coll]), ("godot", [box, arrow]), ("gltf", [box, arrow])):
        path = os.path.join(tmp, f"props_{eng}.{ENGINES[eng]}")
        r = run(obj=[o.name for o in objs], engine=eng, out=path)
        v = r["verify"]
        tip = None
        if ENGINES[eng] == "glb":
            a = next(x for x in v["objects"] if x["name"] == "Arrow")
            tip = "+Z" if a["position_max"][2] > abs(a["position_min"][2]) else "-Z"
        else:
            m = next(x for x in read_fbx(path)["meshes"] if x["name"] == "Arrow")
            import numpy as np
            from mathutils import Euler
            rot = np.array(Euler([math.radians(a) for a in m["lcl_rotation_deg"]], "XYZ").to_matrix())
            ys = np.array([vv.co.y for vv in arrow.data.vertices])
            p = (m["verts"] * np.array(m["lcl_scaling_effective"])) @ rot.T
            d = p[int(ys.argmin())] - p.mean(axis=0)
            ax = int(np.abs(d).argmax())
            tip = ("+" if d[ax] > 0 else "-") + "XYZ"[ax]
        out["engines"][eng] = {"ok": r["ok"], "file": os.path.basename(path), "objects": v["objects"],
                               "unit_scale_factor": v.get("unit_scale_factor"), "front_axis": v.get("front_axis"),
                               "arrow_tip_in_file": tip, "problems": r["problems"]}
        allok = allok and r["ok"]
    # naming adversarial, real export: a collision mesh whose render mesh is not in the export
    ghost = bpy.data.objects.new("UCX_Ghost_00", coll.data)
    bpy.context.collection.objects.link(ghost)
    r = run(obj=["Box", "UCX_Ghost_00"], engine="unreal", out=os.path.join(tmp, "ghost_unreal.fbx"))
    out["unreal_ghost_collision"] = {"ok": r["ok"], "naming_problems": r["naming_problems"]}
    # naming adversarial (pure function)
    adv = {"unreal": ["Rock", "UCX_Rock_00", "UCX_Ghost_00", "UBX_Wall_01", "UXX_Bad"],
           "unity": ["Tree_LOD1", "Tree_LOD3", "Hut_LOD0", "Hut_LOD1"],
           "godot": ["Floor-COL", "Wall-colonly", "Door-Convcol", "Lamp-noimp", "My Prop"]}
    out["naming_adversarial"] = {e: check_names(n, e) for e, n in adv.items()}
    out["naming_fires"] = all(out["naming_adversarial"].values()) and not out["unreal_ghost_collision"]["ok"]
    out["ok"] = bool(allok and out["naming_fires"])
    return out


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", nargs="*", default=None)
    p.add_argument("--engine", default="gltf", choices=sorted(ENGINES))
    p.add_argument("--out", default=None)
    p.add_argument("--demo", action="store_true")
    bx.cli(run, p)
