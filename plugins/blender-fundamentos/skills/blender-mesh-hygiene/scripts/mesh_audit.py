"""Audita higiene de malla (escala, origen, dobles, sueltos, normales, volumen) y arregla lo seguro con --fix.

Uso (siempre sin 3D View):
  blender -b f.blend --factory-startup -P mesh_audit.py -- --obj Name [--fix] [--save out.blend]
  blender -b f.blend --factory-startup -P mesh_audit.py -- --all
  blender -b --factory-startup -P mesh_audit.py -- --demo [--fix]    # malla adversaria creada en el script

Devuelve un JSON con las metricas y `verdict` (lista de avisos, cada uno apunta a la regla de SKILL.md).
--fix solo hace operaciones seguras sobre la malla: merge 1e-4, borrar caras duplicadas (mismo conjunto de
vertices), borrar vertices/aristas sueltos, recalcular normales. NO toca escala/rotacion/origen (eso es
decision tuya: transform_apply / origin_set, reglas 8-11).

--allow-joint-rings (automatico en objetos *_Geo con modificador Armature): en un personaje partido los anillos de junta quedan abiertos a
proposito (game-rigging regla 9). Una arista de borde abierto cuenta como junta si sus dos vertices coinciden (<= 1e-4 x altura del
personaje) con vertices de borde de OTRA pieza de la misma armadura: pasa a una linea INFO ("joint_ring_edges"); las aristas de borde
sin pareja siguen como aviso ("boundary_edges"). Las demos no tienen armadura: sin cambios.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import _bpyx  # noqa: E402

MERGE_DIST = 1e-4        # mesh.remove_doubles threshold [API 5.3]; bmesh.ops usa 0, se pasa explicito
AREA_EPS = 1e-10         # cara degenerada (plan)
EDGE_EPS = 1e-8          # arista de longitud cero (umbral nuestro)
PLANAR_REL = 0.01        # n-gon no plano: distancia al plano > 1 % del tamano de la cara (umbral nuestro)
SCALE_EPS = 1e-4
LIST_CAP = 20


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


# ---------------------------------------------------------------- helpers
def _is_unit(v, eps=SCALE_EPS):
    return all(abs(abs(x) - 1.0) < eps for x in v)


def _rotation_applied(ob):
    if ob.rotation_mode == "QUATERNION":
        q = ob.rotation_quaternion
        return abs(abs(q.w) - 1.0) < 1e-5
    if ob.rotation_mode == "AXIS_ANGLE":
        return abs(ob.rotation_axis_angle[0]) < 1e-5
    return all(abs(a) < 1e-5 for a in ob.rotation_euler)


def _poly_area_normal(face):
    return face.calc_area(), face.normal


def _pt_in_poly_2d(p, poly):
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            if x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                inside = not inside
    return inside


def _coplanar_overlaps(bm, tol=1e-4):
    """Pares de caras con mismo centro (redondeado a `tol`) y misma normal (salvo signo) cuyo centro cae dentro del otro."""
    buckets = {}
    for f in bm.faces:
        if f.calc_area() < AREA_EPS:
            continue
        n = f.normal.copy()
        k = max(range(3), key=lambda i: abs(n[i]))
        if n[k] < 0:
            n.negate()
        c = f.calc_center_median()
        key = (round(c.x / tol), round(c.y / tol), round(c.z / tol),
               round(n.x * 1000) + 0, round(n.y * 1000) + 0, round(n.z * 1000) + 0)
        buckets.setdefault(key, []).append(f)
    pairs = []
    for fs in buckets.values():
        for i in range(len(fs)):
            for j in range(i + 1, len(fs)):
                a, b = fs[i], fs[j]
                n = a.normal
                ax = max(range(3), key=lambda t: abs(n[t]))
                idx = [t for t in range(3) if t != ax]
                poly = [(v.co[idx[0]], v.co[idx[1]]) for v in b.verts]
                c = a.calc_center_median()
                if _pt_in_poly_2d((c[idx[0]], c[idx[1]]), poly):
                    pairs.append((a.index, b.index))
    return pairs


def _same_vertset_faces(bm):
    seen = {}
    dups = []
    for f in bm.faces:
        key = frozenset(v.index for v in f.verts)
        if key in seen:
            dups.append(f.index)
        else:
            seen[key] = f.index
    return dups


def _winding_inconsistent(bm):
    """Aristas con exactamente 2 caras que las recorren en el MISMO sentido (debe ser opuesto) [derivado]."""
    bad = 0
    for e in bm.edges:
        loops = e.link_loops
        if len(loops) != 2:
            continue
        a, b = loops
        da = (a.vert.index, a.link_loop_next.vert.index)
        db = (b.vert.index, b.link_loop_next.vert.index)
        if da == db:
            bad += 1
    return bad


def _signed_volume(bm):
    vol = 0.0
    for f in bm.faces:
        vs = [v.co for v in f.verts]
        for i in range(1, len(vs) - 1):
            vol += vs[0].dot(vs[i].cross(vs[i + 1]))
    return vol / 6.0


def _origin_class(bm):
    vs = [v for v in bm.verts if v.link_edges]  # los sueltos no cuentan para el bbox
    if not vs:
        return "empty", [0.5, 0.5, 0.5]
    mn = [min(v.co[i] for v in vs) for i in range(3)]
    mx = [max(v.co[i] for v in vs) for i in range(3)]
    frac = [(0.0 - mn[i]) / (mx[i] - mn[i]) if mx[i] - mn[i] > 1e-9 else 0.5 for i in range(3)]
    mid = lambda i: abs(frac[i] - 0.5) < 0.05  # noqa: E731
    if mid(0) and mid(1) and abs(frac[2]) < 0.02:
        return "base", frac
    if mid(0) and mid(1) and mid(2):
        return "center", frac
    return "other", frac


# ---------------------------------------------------------------- audit
def audit_bm(bm, ob, joint_rings=False):
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    for i, v in enumerate(bm.verts):
        v.index = i
    for i, f in enumerate(bm.faces):
        f.index = i
    bm.normal_update()

    tris = sum(1 for f in bm.faces if len(f.verts) == 3)
    quads = sum(1 for f in bm.faces if len(f.verts) == 4)
    ngons = len(bm.faces) - tris - quads

    loose_v = [v.index for v in bm.verts if not v.link_edges]
    loose_e = [e.index for e in bm.edges if not e.link_faces]
    boundary = [e.index for e in bm.edges if len(e.link_faces) == 1]
    nonman = [e.index for e in bm.edges if len(e.link_faces) > 2]
    degen_f = [f.index for f in bm.faces if f.calc_area() < AREA_EPS]
    zero_e = [e.index for e in bm.edges if e.calc_length() < EDGE_EPS]

    doubles = bmesh.ops.find_doubles(bm, verts=list(bm.verts), dist=MERGE_DIST)["targetmap"]
    dup_faces = _same_vertset_faces(bm)
    winding = _winding_inconsistent(bm)
    overlaps = _coplanar_overlaps(bm)

    nonplanar = []
    for f in bm.faces:
        if len(f.verts) < 4:
            continue
        area = f.calc_area()
        if area < AREA_EPS:
            continue
        c = f.calc_center_median()
        d = max(abs((v.co - c).dot(f.normal)) for v in f.verts)
        if d / math.sqrt(area) > PLANAR_REL:
            nonplanar.append(f.index)

    jr = joint_ring_edges(ob, force=joint_rings) if boundary else None
    closed = bool(bm.faces) and not boundary and not nonman and not loose_e
    vol = _signed_volume(bm) if bm.faces else 0.0
    det = ob.matrix_world.to_3x3().determinant()
    origin_cls, origin_frac = _origin_class(bm)

    me = ob.data
    attrs = {n: (n in me.attributes) for n in ("sharp_edge", "sharp_face", "crease_edge", "crease_vert")}
    smooth = sum(1 for f in bm.faces if f.smooth)
    sba = any(m.type == "NODES" and (
        (m.node_group and "Smooth by Angle" in m.node_group.name) or "Smooth by Angle" in m.name)
        for m in ob.modifiers)

    scale = tuple(ob.scale)
    rep = {
        "name": ob.name,
        "verts": len(bm.verts), "edges": len(bm.edges), "faces": len(bm.faces),
        "tris": tris, "quads": quads, "ngons": ngons,
        "scale": [round(x, 5) for x in scale],
        "scale_applied": _is_unit(scale) and all(x > 0 for x in scale),
        "negative_scale": any(x < 0 for x in scale) or det < 0,
        "rotation_applied": _rotation_applied(ob),
        "origin": {"class": origin_cls, "bbox_fraction_xyz": [round(x, 3) for x in origin_frac]},
        "articulated": bool(ob.parent is not None or ob.children),
        "doubles_at_1e-4": len(doubles),
        "duplicate_faces_same_verts": len(dup_faces),
        "loose_verts": len(loose_v), "loose_edges": len(loose_e),
        "degenerate_faces": len(degen_f), "zero_length_edges": len(zero_e),
        "nonmanifold_edges": len(nonman), "boundary_edges": len(boundary) - (jr["joint"] if jr else 0),
        "joint_ring_edges": jr["joint"] if jr else 0, "joint_ring_partners": jr["partners"] if jr else [],
        "inconsistent_winding_edges": winding,
        "closed_mesh": closed,
        "signed_volume": round(vol, 6) if closed else None,
        "volume_sign": ("positive" if vol > 0 else "negative" if vol < 0 else "zero") if closed else None,
        "signed_volume_world": round(vol * det, 6) if closed else None,
        "nonplanar_faces": len(nonplanar),
        "coplanar_overlap_pairs": len(overlaps),
        "coplanar_overlap_sample": overlaps[:LIST_CAP],
        "attributes": attrs,
        "shading": {"smooth_faces": smooth, "flat_faces": len(bm.faces) - smooth,
                    "smooth_by_angle_modifier": sba},
        "samples": {"loose_verts": loose_v[:LIST_CAP], "nonmanifold_edges": nonman[:LIST_CAP],
                    "duplicate_faces": dup_faces[:LIST_CAP]},
    }
    rep["verdict"] = verdict(rep)
    rep["notes"] = notes(rep)
    return rep


def notes(r):
    """Hechos que en una pieza articulada (con padre o hijos) suelen ser intencionales."""
    n = []
    if r["articulated"]:
        if r["origin"]["class"] == "other":
            n.append(f"origen en {r['origin']['bbox_fraction_xyz']} del bbox en pieza articulada: "
                     "correcto si es el pivote de la bisagra (regla 11)")
        if not r["rotation_applied"]:
            n.append("rotacion sin aplicar en pieza articulada: es la pose; aplicala solo si la pieza no gira")
    return n


def verdict(r):
    v = []
    if not r["scale_applied"]:
        v.append(f"escala {r['scale']} sin aplicar: transform_apply(scale=True) antes de Bevel/Solidify/fisica/export (regla 9)")
    if r["negative_scale"]:
        v.append("escala negativa: invierte normales; aplica con transform_apply(corrective_flip_normals=True) (regla 8)")
    if not r["rotation_applied"] and not r["articulated"]:
        v.append("rotacion sin aplicar (regla 9)")
    if r["origin"]["class"] == "other" and not r["articulated"]:
        v.append(f"origen fuera de base/centro {r['origin']['bbox_fraction_xyz']}: decide pivote con origin_set (regla 11)")
    if r["doubles_at_1e-4"]:
        v.append(f"{r['doubles_at_1e-4']} vertices dobles a 1e-4: merge (regla 12)")
    if r["duplicate_faces_same_verts"]:
        v.append(f"{r['duplicate_faces_same_verts']} caras duplicadas (mismo conjunto de vertices): borrar (regla 14)")
    if r["loose_verts"] or r["loose_edges"]:
        v.append(f"sueltos: {r['loose_verts']} verts, {r['loose_edges']} aristas sin cara (regla 14)")
    if r["degenerate_faces"] or r["zero_length_edges"]:
        v.append(f"degenerados: {r['degenerate_faces']} caras de area<1e-10, {r['zero_length_edges']} aristas de largo 0: dissolve_degenerate (regla 13)")
    if r["nonmanifold_edges"]:
        v.append(f"{r['nonmanifold_edges']} aristas no-manifold (3+ caras): caras internas o duplicadas (regla 14)")
    if r["joint_ring_edges"]:
        v.append(f"INFO {r['joint_ring_edges']} aristas de anillo de junta abierto a proposito (coinciden con bordes de {r['joint_ring_partners']}): "
                 "correcto en un personaje partido (game-rigging regla 9) (regla 14)")
    if r["boundary_edges"]:
        v.append(f"{r['boundary_edges']} aristas de borde abierto (aceptable solo si la malla es abierta a proposito) (regla 14)")
    if r["inconsistent_winding_edges"]:
        v.append(f"{r['inconsistent_winding_edges']} aristas con winding inconsistente (cara volteada): recalc_face_normals (regla 6-7)")
    if r["volume_sign"] == "negative":
        v.append("volumen firmado negativo: malla cerrada al reves; recalc_face_normals (regla 6-7)")
    if r["nonplanar_faces"]:
        v.append(f"{r['nonplanar_faces']} caras de 4+ lados no planas (>1 % del tamano): triangula o disuelve (regla 14)")
    if r["coplanar_overlap_pairs"]:
        v.append(f"{r['coplanar_overlap_pairs']} pares de caras coplanares superpuestas: z-fighting (regla 14)")
    if r["shading"]["smooth_faces"] and not (r["attributes"]["sharp_edge"] or r["shading"]["smooth_by_angle_modifier"]):
        v.append("shade smooth sin aristas sharp ni Smooth by Angle: las aristas duras saldran manchadas (regla 2)")
    return v


# ---------------------------------------------------------------- fix
def fix_bm(bm):
    """Solo ops seguras. Devuelve conteos de lo hecho."""
    done = {}
    n0 = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=MERGE_DIST)
    done["verts_merged"] = n0 - len(bm.verts)

    for i, f in enumerate(bm.faces):
        f.index = i
    for i, v in enumerate(bm.verts):
        v.index = i
    dups = _same_vertset_faces(bm)
    if dups:
        bm.faces.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[bm.faces[i] for i in dups], context="FACES_ONLY")
    done["duplicate_faces_deleted"] = len(dups)

    if bm.faces:  # una malla solo-alambre se deja tal cual
        loose_e = [e for e in bm.edges if not e.link_faces]
        bmesh.ops.delete(bm, geom=loose_e, context="EDGES")
        loose_v = [v for v in bm.verts if not v.link_edges]
        bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
        done["loose_edges_deleted"] = len(loose_e)
        done["loose_verts_deleted"] = len(loose_v)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    done["normals_recalculated"] = True
    return done


def audit_object(ob, fix=False, joint_rings=False):
    _bpyx.object_mode()
    bpy.context.view_layer.update()  # matrix_world al dia (objetos recien creados)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    try:
        before = audit_bm(bm, ob, joint_rings)
        if not fix:
            return before
        done = fix_bm(bm)
        bm.to_mesh(ob.data)
        ob.data.update()
        after_bm = bmesh.new()
        after_bm.from_mesh(ob.data)
        try:
            after = audit_bm(after_bm, ob, joint_rings)
        finally:
            after_bm.free()
        return {"name": ob.name, "fix_done": done, "before": before, "after": after,
                "note": "escala/rotacion/origen no se tocan con --fix"}
    finally:
        bm.free()


# ---------------------------------------------------------------- demo
def build_demo():
    """Cubo 2x2x2 con: cara duplicada (top), cara volteada (front), vertice suelto, escala (-1,1,1), vertice casi duplicado."""
    co = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
          (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]
    co.append((-1 + 5e-5, -1, -1))         # v8: casi duplicado de v0 (5e-5 < 1e-4)
    co.append((5.0, 5.0, 5.0))             # v9: suelto
    faces = [
        (8, 3, 2, 1),   # abajo, normal -Z (usa v8 en vez de v0)
        (4, 5, 6, 7),   # arriba, +Z
        (4, 5, 6, 7),   # arriba DUPLICADA (mismos vertices)
        (0, 4, 5, 1),   # frente VOLTEADA (normal +Y, hacia adentro; la correcta seria 0,1,5,4)
        (1, 2, 6, 5),   # derecha
        (2, 3, 7, 6),   # atras
        (3, 0, 4, 7),   # izquierda
    ]
    me = bpy.data.meshes.new("AuditDemo")
    me.from_pydata(co, [], faces)
    me.update()
    ob = bpy.data.objects.new("AuditDemo", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.scale = (-1, 1, 1)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    return ob


def _inside_out_cube_check():
    """Cubo cerrado con TODAS las caras al reves: el volumen firmado debe salir negativo."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new("InsideOut")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("InsideOut", me)
    bpy.context.scene.collection.objects.link(ob)
    rep = audit_object(ob)
    bpy.data.objects.remove(ob)
    return {"volume_sign": rep["volume_sign"], "signed_volume": rep["signed_volume"],
            "winding_edges": rep["inconsistent_winding_edges"],
            "flagged": any("volumen firmado negativo" in x for x in rep["verdict"])}


# ---------------------------------------------------------------- run / CLI
def run(obj=None, all=False, demo=False, fix=False, save=None, allow_joint_rings=False):
    if demo:
        ob = build_demo()
        objs = [ob]
    elif obj:
        objs = _bpyx.objects([obj])
    elif all:
        objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    else:
        objs = _bpyx.objects(None)
    res = [audit_object(o, fix=fix, joint_rings=allow_joint_rings) for o in objs]
    out = {"ok": True, "fix": fix, "objects": res}
    if demo:
        out["demo_extra_inside_out_cube"] = _inside_out_cube_check()
    if fix is False:
        out["clean"] = all_clean(res)
    return out


def all_clean(res):
    return all(not [x for x in r["verdict"] if not x.startswith("INFO")] for r in res)


def _main():
    p = _bpyx.parser(__doc__)
    p.add_argument("--obj", default=None)
    p.add_argument("--all", action="store_true")
    p.add_argument("--demo", action="store_true")
    p.add_argument("--fix", action="store_true")
    p.add_argument("--save", default=None)
    p.add_argument("--allow-joint-rings", action="store_true", dest="allow_joint_rings",
                   help="open boundary edges whose vertices coincide with boundary vertices of another piece of the same armature are "
                        "intentional joints (INFO); automatic for objects called *_Geo with an Armature modifier")
    _bpyx.cli(run, p)


if __name__ == "__main__":
    _main()
