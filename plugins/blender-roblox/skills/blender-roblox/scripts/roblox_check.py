"""Pre-export audit of meshes for Roblox (limits, units, materials, UV, skinning), on the EVALUATED mesh.

Usage:
  blender -b f.blend -P roblox_check.py -- --obj A B ... [--ugc] [--avatar]
  blender -b f.blend -P roblox_check.py -- --all [--ugc] [--avatar]
  blender -b f.blend -P roblox_check.py -- --obj Head_Geo UpperTorso_Geo ... --avatar [--allow-joint-rings]
  blender -b --factory-startup -P roblox_check.py -- --demo
Every verdict line is "[R<n>] ERROR|WARN|INFO <object>: text"; R<n> is the rule number in SKILL.md.
--allow-joint-rings (automatic for objects called *_Geo with an Armature modifier): a boundary edge is a joint ring when both its vertices
coincide (<= 1e-4 x character height) with boundary vertices of ANOTHER piece of the same armature (a split character leaves them open,
game-rigging rule 9): reported as INFO [R14]; boundary edges without a partner stay as the R14 WARN.
GPU verts = unique (vertex, corner normal 1e-4, UV per layer 1e-5, corner colour) -- lab L1 definition.
Python: import roblox_check; roblox_check.run(obj=["Prop"], ugc=False, avatar=False)
"""
import math
import os
import sys
import warnings

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

TRI_WARN, TRI_ERR = 10_000, 20_000          # R11
GPU_MAX = 65_535                             # R12
DIM_MAX, DIM_MIN = 2048.0, 0.05              # R13
NAME_MAX = 50                                # R15
TEX_WARN, TEX_ERR, TEX_UGC = 1024, 4096, 2048   # R18
UGC_ACC_TRIS = 4000                          # R28
MAX_INFL = 4                                 # R27
ROOT_NAMES = {"root", "humanoidrootpart"}    # R27
SCENE_PRUDENT, SCENE_CEIL = 500_000, 1_000_000   # R23
UV_TOL = 1e-4
# R27: tris budgets of a platform body (character-bodies/specifications)
AVATAR_BUDGET = {"Head": 4000, "Torso": 1750, "Arm": 1248, "Leg": 1248}
AVATAR_TOTAL = 10_742
R15_GEO = ["UpperTorso", "LowerTorso", "LeftUpperArm", "LeftLowerArm", "LeftHand", "RightUpperArm",
           "RightLowerArm", "RightHand", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "RightUpperLeg",
           "RightLowerLeg", "RightFoot", "Head"]


# ---------------------------------------------------------------- joint rings (intentional open rings of a split character)
JOINT_TOL_REL = 1e-4     # of the character height (game-rigging rule 9)


def _armature_of(ob):
    for m in ob.modifiers:
        if m.type == "ARMATURE" and m.object is not None:
            return m.object
    return None


def _boundary_world(ob, evaluated=False):
    """(world coords (n,3) of the vertices, boundary edges (k,2) = edges with exactly 1 face) of a mesh object."""
    import numpy as np
    eo = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()) if evaluated else ob
    me = eo.to_mesh() if evaluated else ob.data
    try:
        n, ne = len(me.vertices), len(me.edges)
        co = np.empty(n * 3)
        me.vertices.foreach_get("co", co)
        ed = np.empty(ne * 2, dtype=np.int64)
        me.edges.foreach_get("vertices", ed)
        lo = np.empty(len(me.loops), dtype=np.int64)
        me.loops.foreach_get("edge_index", lo)
    finally:
        if evaluated:
            eo.to_mesh_clear()
    M = np.array(ob.matrix_world)
    return co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3], ed.reshape(-1, 2)[np.bincount(lo, minlength=ne) == 1]


def joint_ring_edges(ob, evaluated=False, force=False):
    """Boundary edges of `ob` that are intentional joint rings: both vertices coincide (<= 1e-4 x character height) with boundary
    vertices of ANOTHER piece of the same armature. Active when `force` (--allow-joint-rings) or when the object is called *_Geo and
    has an Armature modifier. -> None when inactive, else {"joint": n, "unpaired": n, "partners": [piece names]}."""
    import numpy as np
    from mathutils import kdtree
    arm = _armature_of(ob)
    if not force and not (ob.name.endswith("_Geo") and arm is not None):
        return None
    V, be = _boundary_world(ob, evaluated)
    others = [o for o in bpy.data.objects if o is not ob and o.type == "MESH" and arm is not None and _armature_of(o) is arm]
    pts, names, allz = [], [], [V[:, 2]]
    for o in others:
        Vo, bo = _boundary_world(o, evaluated)
        allz.append(Vo[:, 2])
        if len(bo):
            bv = np.unique(bo.ravel())
            pts.append(Vo[bv])
            names += [o.name] * len(bv)
    if len(be) == 0:
        return {"joint": 0, "unpaired": 0, "partners": []}
    H = float(max(z.max() for z in allz) - min(z.min() for z in allz))
    tol = JOINT_TOL_REL * H
    if not pts:
        return {"joint": 0, "unpaired": int(len(be)), "partners": []}
    P = np.concatenate(pts)
    kd = kdtree.KDTree(len(P))
    for i, p in enumerate(P):
        kd.insert(p.tolist(), i)
    kd.balance()
    hit = {}
    for v in np.unique(be.ravel()):
        _, j, d = kd.find(V[v].tolist())
        hit[int(v)] = names[j] if d <= tol else None
    joint = [(a, b) for a, b in be.tolist() if hit[a] and hit[b]]
    return {"joint": len(joint), "unpaired": int(len(be) - len(joint)),
            "partners": sorted({hit[a] for a, b in joint} | {hit[b] for a, b in joint})}


def _arr(coll, attr, n, width, dtype="float32"):
    import numpy as np
    a = np.empty(n * width, dtype=dtype)
    coll.foreach_get(attr, a)
    return a.reshape(n, width) if width > 1 else a


def eval_stats(ob):
    """Geometry numbers of the evaluated mesh (triangles, GPU verts, n-gons, UV, edges, volume)."""
    import bmesh
    import numpy as np
    eo = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = eo.to_mesh()
    try:
        me.calc_loop_triangles()
        nv, nl, npoly = len(me.vertices), len(me.loops), len(me.polygons)
        out = {"verts": nv, "tris": len(me.loop_triangles), "polys": npoly,
               "dims": [round(v, 4) for v in eo.dimensions]}
        if nl == 0:
            out.update(gpu_verts=0, ngons=0, uv_layers=0, uv_out=0, boundary_edges=0,
                       nonmanifold_edges=0, signed_volume=None, closed=False, colors=[])
            return out
        vi = _arr(me.loops, "vertex_index", nl, 1, "int32").astype(np.int64)
        cn = _arr(me.corner_normals, "vector", nl, 3).astype(np.float64)
        cols = [vi[:, None], np.round(cn / 1e-4).astype(np.int64)]
        uv_out = 0
        for layer in me.uv_layers:
            uv = _arr(layer.uv, "vector", nl, 2).astype(np.float64)
            cols.append(np.round(uv / 1e-5).astype(np.int64))
            uv_out += int(((uv < -UV_TOL) | (uv > 1 + UV_TOL)).any(axis=1).sum())
        colors = []
        for ca in me.color_attributes:
            colors.append({"name": ca.name, "domain": ca.domain, "type": ca.data_type})
            if ca.domain == "CORNER":
                c = _arr(ca.data, "color", nl, 4).astype(np.float64)
                cols.append(np.round(c * 512).astype(np.int64))
        gpu = len(np.unique(np.concatenate(cols, axis=1), axis=0))
        ls = _arr(me.polygons, "loop_start", npoly, 1, "int32")
        lt = _arr(me.polygons, "loop_total", npoly, 1, "int32")
        bm = bmesh.new()
        bm.from_mesh(me)
        boundary = sum(1 for e in bm.edges if len(e.link_faces) == 1)
        nonman = sum(1 for e in bm.edges if len(e.link_faces) > 2)
        bm.free()
        closed = boundary == 0 and nonman == 0 and nv > 0
        co = _arr(me.vertices, "co", nv, 3).astype(np.float64)
        vol = None
        if closed:
            t = _arr(me.loop_triangles, "vertices", len(me.loop_triangles), 3, "int32")
            a, b, c = co[t[:, 0]], co[t[:, 1]], co[t[:, 2]]
            vol = float((a * np.cross(b, c)).sum() / 6.0)
        out.update(gpu_verts=gpu, ngons=int((lt > 4).sum()), uv_layers=len(me.uv_layers), uv_out=uv_out,
                   boundary_edges=boundary, nonmanifold_edges=nonman, signed_volume=vol, closed=closed,
                   colors=colors)
        return out
    finally:
        eo.to_mesh_clear()


def image_info(ob):
    """Image textures reachable from the material slots: size and normal-map colour space."""
    seen, out = set(), []
    for slot in ob.material_slots:
        mat = slot.material
        if not mat or not mat.node_tree:
            continue
        for n in mat.node_tree.nodes:
            if n.type != "TEX_IMAGE" or not n.image or n.image.name in seen:
                continue
            seen.add(n.image.name)
            is_normal = any(l.to_node.type == "NORMAL_MAP" for o in n.outputs for l in o.links)
            out.append({"name": n.image.name, "size": list(n.image.size),
                        "colorspace": n.image.colorspace_settings.name, "is_normal_map": is_normal})
    return out


def skin_info(ob):
    """Max influences (weight > 0) per vertex and vertices weighted to a Root bone; None if not skinned."""
    arm = next((m for m in ob.modifiers if m.type == "ARMATURE"), None)
    if arm is None:
        return None
    names = {g.index: g.name for g in ob.vertex_groups}
    root_idx = {i for i, n in names.items() if n.lower() in ROOT_NAMES}
    maxn, root_v = 0, 0
    for v in ob.data.vertices:
        w = [g for g in v.groups if g.weight > 0.0]
        maxn = max(maxn, len(w))
        if any(g.group in root_idx for g in w):
            root_v += 1
    return {"max_influences": maxn, "verts_on_root": root_v, "armature": arm.object.name if arm.object else None}


def audit_obj(ob, ugc=False, joint_rings=False):
    st = eval_stats(ob)
    jr = joint_ring_edges(ob, evaluated=True, force=joint_rings) if st["boundary_edges"] else None
    if jr:
        st["joint_ring_edges"] = jr["joint"]
        st["boundary_edges"] -= jr["joint"]
    v = []

    def add(rule, level, text):
        v.append(f"[R{rule}] {level} {ob.name}: {text}")

    tris = st["tris"]
    if tris > TRI_ERR:
        add(11, "ERROR", f"{tris} tris > {TRI_ERR}: Studio decimates by itself; reduce first")
    elif tris > TRI_WARN:
        add(11, "WARN", f"{tris} tris > {TRI_WARN} (limit {TRI_ERR})")
    if st["gpu_verts"] > GPU_MAX:
        add(12, "ERROR", f"{st['gpu_verts']} GPU verts > {GPU_MAX} (hard edges, seams and flat shading split verts)")
    st["gpu_over_tris"] = round(st["gpu_verts"] / max(tris, 1), 3)
    d = st["dims"]
    if max(d) > DIM_MAX:
        add(13, "ERROR", f"dims {d} > {DIM_MAX:g} studs on an axis: Studio scales it down")
    if min(d) < DIM_MIN and min(d) >= 0:
        add(13, "WARN", f"min dim {min(d)} < {DIM_MIN}: physics treats it as {DIM_MIN} (flat cards are fine without collision)")
    loc, rot, scl = ob.matrix_world.decompose()
    st["scale"] = [round(x, 4) for x in scl]
    st["rotation_deg"] = [round(math.degrees(x), 3) for x in rot.to_euler()]
    st["det"] = round(ob.matrix_world.to_3x3().determinant(), 4)
    if any(abs(x - 1.0) > 1e-4 for x in scl):
        add(3, "ERROR", f"scale {st['scale']} not applied (Ctrl+A > All Transforms)")
    if any(abs(a) > 1e-3 for a in st["rotation_deg"]):
        add(3, "WARN", f"rotation {st['rotation_deg']} deg not applied")
    if st["det"] <= 0:
        add(3, "ERROR", "negative scale (det <= 0): faces flip; apply scale")
    st["material_slots"] = len(ob.material_slots)
    if st["material_slots"] > 1:
        add(14, "ERROR", f"{st['material_slots']} material slots: Roblox allows 1 per mesh; split by material (P > By Material)")
    if st["uv_layers"] > 1:
        add(14, "ERROR", f"{st['uv_layers']} UV maps: keep exactly 1")
    elif st["uv_layers"] == 0:
        add(14, "WARN", "no UV map: needed for any texture (fine for a vertex-colour palette)")
    if st["uv_out"]:
        add(14, "ERROR", f"{st['uv_out']} corners with UV outside 0..1 (tol {UV_TOL:g})")
    if st["ngons"]:
        add(14, "ERROR", f"{st['ngons']} n-gons (>4 sides): triangulate or use use_triangles=True in the export")
    if jr and jr["joint"]:
        add(14, "INFO", f"{jr['joint']} boundary edges are joint rings left open on purpose (they coincide with {jr['partners']}): "
                        "correct in a split character (game-rigging rule 9)")
    if st["boundary_edges"] or st["nonmanifold_edges"]:
        add(14, "WARN", f"not watertight: {st['boundary_edges']} boundary and {st['nonmanifold_edges']} non-manifold edges")
    vol = st["signed_volume"]
    if vol is not None and vol < 0:
        add(14, "ERROR", f"signed volume {vol:.4f} < 0: normals point inward (Shift+N)")
    nl = len(ob.name)
    if nl > NAME_MAX:
        add(15, "ERROR", f"name has {nl} chars > {NAME_MAX} (Studio truncates it and Reimport loses the match)")
    for ca in st["colors"]:
        if ca["domain"] != "POINT":
            add(21, "WARN", f"colour attribute '{ca['name']}' domain {ca['domain']}: the doc asks Vertex (POINT); CORNER splits GPU verts")
        if ca["type"] not in ("FLOAT_COLOR", "BYTE_COLOR"):
            add(21, "WARN", f"colour attribute '{ca['name']}' type {ca['type']}: use Color")
    if st["colors"]:
        lvl = "ERROR" if ugc else "INFO"
        add(21, lvl, "has vertex colour: set MeshPart.Color = 255,255,255 in Studio" + ("; UGC validation rejects vertex colours" if ugc else ""))
    st["images"] = image_info(ob)
    for im in st["images"]:
        s = max(im["size"])
        if s > TEX_ERR:
            add(18, "ERROR", f"image {im['name']} {im['size']} > {TEX_ERR}")
        elif ugc and s > TEX_UGC:
            add(28, "ERROR", f"image {im['name']} {im['size']} > {TEX_UGC} (UGC limit)")
        elif s > TEX_WARN:
            add(18, "WARN", f"image {im['name']} {im['size']} > {TEX_WARN}: prefer 1024")
        if im["is_normal_map"] and im["colorspace"] != "Non-Color":
            add(19, "WARN", f"normal map {im['name']} colour space {im['colorspace']}: set Non-Color")
    st["skin"] = skin_info(ob)
    if st["skin"]:
        if st["skin"]["max_influences"] > MAX_INFL:
            add(27, "ERROR", f"{st['skin']['max_influences']} influences per vertex > {MAX_INFL}")
        if st["skin"]["verts_on_root"]:
            add(27, "ERROR", f"{st['skin']['verts_on_root']} verts weighted to a Root bone: Root carries no weights")
    if ugc and tris > UGC_ACC_TRIS:
        add(28, "ERROR", f"{tris} tris > {UGC_ACC_TRIS} (accessory limit)")
    return {"name": ob.name, **st, "verdict": v}


def audit_avatar(results):
    """R27: R15 body budget by name. Groups: Head, Torso (Upper+Lower), each Arm, each Leg."""
    v, groups, total = [], {}, 0
    names = {r["name"].replace("_Geo", "") for r in results}
    for r in results:
        n = r["name"].replace("_Geo", "")
        total += r["tris"]
        if n == "Head":
            key = "Head"
        elif "Torso" in n:
            key = "Torso"
        elif "Arm" in n or "Hand" in n:
            key = ("Left" if n.startswith("Left") else "Right") + "Arm"
        elif "Leg" in n or "Foot" in n:
            key = ("Left" if n.startswith("Left") else "Right") + "Leg"
        else:
            v.append(f"[R27] WARN {r['name']}: not one of the 15 R15 *_Geo names")
            continue
        groups[key] = groups.get(key, 0) + r["tris"]
    for k, t in groups.items():
        lim = AVATAR_BUDGET["Arm" if k.endswith("Arm") else "Leg" if k.endswith("Leg") else k]
        if t > lim:
            v.append(f"[R27] ERROR avatar: {k} {t} tris > {lim}")
    if total > AVATAR_TOTAL:
        v.append(f"[R27] ERROR avatar: total {total} tris > {AVATAR_TOTAL}")
    missing = [g for g in R15_GEO if g not in names]
    if missing:
        v.append(f"[R27] WARN avatar: missing R15 parts {missing}")
    return {"groups_tris": groups, "total_tris": total, "missing": missing, "verdict": v}


def scene_totals():
    tris = draw = 0
    for o in bpy.context.scene.objects:
        if o.type == "MESH" and o.visible_get():
            tris += bx.mesh_tris(o)
            draw += max(len(o.material_slots), 1)
    v = []
    if tris > SCENE_CEIL:
        v.append(f"[R23] ERROR scene: {tris} tris > {SCENE_CEIL} (official ceiling)")
    elif tris > SCENE_PRUDENT:
        v.append(f"[R23] WARN scene: {tris} tris > {SCENE_PRUDENT} (prudent target; ceiling {SCENE_CEIL})")
    else:
        v.append(f"[R23] INFO scene: {tris} tris, ~{draw} material slots (prudent target {SCENE_PRUDENT} tris / 500 draw calls)")
    return {"tris": tris, "material_slots": draw, "verdict": v}


def check(objs, ugc=False, avatar=False, joint_rings=False):
    res = [audit_obj(o, ugc, joint_rings) for o in objs]
    verdict = []
    seen = {}
    for r in res:
        seen.setdefault(r["name"][:NAME_MAX].lower(), []).append(r["name"])
    for k, names in seen.items():
        if len(set(names)) > 1:
            verdict.append(f"[R15] ERROR names collide (case-insensitive, after truncating to {NAME_MAX}): {sorted(set(names))}")
    if ugc and len(res) > 1:
        verdict.append("[R28] WARN --ugc: an accessory is ONE mesh; got %d objects" % len(res))
    out = {"objects": res}
    if avatar:
        out["avatar"] = audit_avatar(res)
        verdict += out["avatar"]["verdict"]
    out["scene"] = scene_totals()
    for r in res:
        verdict += r["verdict"]
    verdict += out["scene"]["verdict"]
    out["verdict"] = verdict
    out["ok"] = not any(" ERROR " in x for x in verdict)
    return out


# ---------------------------------------------------------------- demo
def _link(ob):
    bpy.context.collection.objects.link(ob)
    return ob


def _mk(name, bm, loc=(0, 0, 0), uv=True, uv_off=0.0, smooth=False):
    """bmesh -> object; planar-projected UV (inside 0..1 plus uv_off) when uv."""
    import bmesh
    if uv:
        lay = bm.loops.layers.uv.new("UVMap")
        xs = [v.co.x for v in bm.verts]
        ys = [v.co.y for v in bm.verts]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        for f in bm.faces:
            for l in f.loops:
                l[lay].uv = ((l.vert.co.x - x0) / max(x1 - x0, 1e-9) + uv_off,
                             (l.vert.co.y - y0) / max(y1 - y0, 1e-9))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set("use_smooth", [bool(smooth)] * len(me.polygons))
    ob = _link(bpy.data.objects.new(name, me))
    ob.location = loc
    return ob


def _box(sx, sy, sz):
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
    return bm


def _mat(name, image=None):
    m = bpy.data.materials.new(name)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        m.use_nodes = True
    if image:
        n = m.node_tree.nodes.new("ShaderNodeTexImage")
        n.image = image
    return m


def _clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _demo_clean():
    _clear()
    ob = _mk("CleanBox", _box(2, 3, 4), (0, 0, 2))
    ob.data.materials.append(_mat("m"))
    return check([ob])


def _demo_adversarial():
    import bmesh
    _clear()
    objs = []
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=160, v_segments=80, radius=3.0)
    import random
    rnd = random.Random(1)
    for vv in bm.verts:                      # jitter: non-planar quads, so every flat triangle keeps its own normal
        vv.co += Vector((rnd.uniform(-.02, .02), rnd.uniform(-.02, .02), rnd.uniform(-.02, .02)))
    bmesh.ops.triangulate(bm, faces=bm.faces)
    objs.append(_mk("Big25k", bm))                                    # R11 (25k tris) + R12 (flat tris: 3 GPU verts each)
    sc = _mk("ScaledMulti", _box(1, 1, 1), (10, 0, 0), uv_off=1.5)  # R3 scale, R14 3 mats, UV out
    sc.scale = (2, 2, 2)
    for i in range(3):
        sc.data.materials.append(_mat(f"mat{i}"))
    sc.data.uv_layers.new(name="UV2")                                # R14 2 UV maps
    objs.append(sc)
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, radius=1.0, segments=8)
    bm2 = _box(1, 1, 1)
    bmesh.ops.create_cone(bm2, cap_ends=True, cap_tris=False, segments=8, radius1=1, radius2=1, depth=2)
    bm.free()
    ng = _mk("NgonOpenInverted", bm2, (20, 0, 0))                     # R14 n-gons
    objs.append(ng)
    me = bpy.data.meshes.new("x" * 60)                                 # R15 60-char name, open mesh
    bmo = bmesh.new()
    bmesh.ops.create_grid(bmo, x_segments=2, y_segments=2, size=1500.0)   # 3000 studs wide: R13
    bmo.to_mesh(me)
    bmo.free()
    long = _link(bpy.data.objects.new("L" * 60, me))
    long.location = (30, 0, 0)
    objs.append(long)
    inv = _mk("Inverted", _box(1, 1, 1), (40, 0, 0))                   # R14 inward normals
    ibm = bmesh.new()
    ibm.from_mesh(inv.data)
    bmesh.ops.reverse_faces(ibm, faces=ibm.faces)
    ibm.to_mesh(inv.data)
    ibm.free()
    objs.append(inv)
    objs.append(_mk("inverted", _box(1, 1, 1), (45, 0, 0)))            # R15 case-insensitive collision
    img = bpy.data.images.new("tex2048", 2048, 2048)
    nm = bpy.data.images.new("nrm", 64, 64)
    nm.colorspace_settings.name = "sRGB"
    tm = _mat("textured", img)
    nt = tm.node_tree
    nn = nt.nodes.new("ShaderNodeTexImage")
    nn.image = nm
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(nn.outputs["Color"], nmap.inputs["Color"])
    tx = _mk("Textured2048", _box(1, 1, 1), (50, 0, 0))
    tx.data.materials.append(tm)
    ca = tx.data.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")  # R21 corner colour
    objs.append(tx)
    sk = _mk("Skinned5", _box(1, 1, 3), (60, 0, 0))
    arm = bpy.data.armatures.new("A")
    ao = _link(bpy.data.objects.new("A", arm))
    bpy.context.view_layer.objects.active = ao
    bpy.ops.object.mode_set(mode="EDIT")
    for i in range(6):
        b = arm.edit_bones.new("Root" if i == 5 else f"b{i}")
        b.head, b.tail = (60, 0, i * 0.5), (60, 0, i * 0.5 + 0.4)
    bpy.ops.object.mode_set(mode="OBJECT")
    for i in range(6):
        g = sk.vertex_groups.new(name="Root" if i == 5 else f"b{i}")
        g.add([0, 1], 0.1, "REPLACE")                                  # 6 groups > 0 on verts 0,1
    mod = sk.modifiers.new("Armature", "ARMATURE")
    mod.object = ao
    objs.append(sk)
    return check(objs, ugc=True)


def _demo_avatar():
    _clear()
    objs = []
    for n in ("Head", "UpperTorso", "LeftUpperArm_Geo"):
        import bmesh
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=34, radius=1.0)   # ~4k tris each
        objs.append(_mk(n, bm))
    return check(objs, avatar=True)


def _trim(res):
    """Compact view for the demo JSON."""
    return {"ok": res["ok"], "scene": res["scene"]["tris"],
            "objects": [{k: o[k] for k in ("name", "tris", "gpu_verts", "gpu_over_tris", "dims", "material_slots",
                                           "uv_layers", "ngons")} for o in res["objects"]],
            "verdict": res["verdict"]}


def run(obj=None, all=False, ugc=False, avatar=False, demo=False, allow_joint_rings=False, **_):
    if demo:
        clean, adv, av = _demo_clean(), _demo_adversarial(), _demo_avatar()
        rules = sorted({int(x[2:x.index("]")]) for x in adv["verdict"] + av["verdict"]})
        return {"ok": clean["ok"] and not adv["ok"],
                "demo": "clean must be ok; adversarial must fire R3,R11,R12,R13,R14,R15,R18,R19,R21,R23(info),R27,R28; avatar R27",
                "rules_fired": rules, "clean": _trim(clean), "adversarial": _trim(adv), "avatar": _trim(av)}
    if all:
        objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.visible_get()]
    else:
        objs = bx.objects([obj] if isinstance(obj, str) else obj)
    return check(objs, ugc, avatar, allow_joint_rings)


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", nargs="*", default=None)
    p.add_argument("--all", action="store_true")
    p.add_argument("--ugc", action="store_true")
    p.add_argument("--avatar", action="store_true")
    p.add_argument("--allow-joint-rings", action="store_true", dest="allow_joint_rings",
                   help="boundary edges coinciding with boundary vertices of another piece of the same armature are intentional joints (INFO)")
    p.add_argument("--demo", action="store_true")
    bx.cli(run, p)
