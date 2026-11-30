"""Wrappers bmesh con parametros explicitos y validacion del resultado (no confies en los defaults de bmesh.ops).

Uso como libreria (dentro de Blender):
  import safe_ops as so
  r = so.bevel_edges(bm, edges, width=0.02, segments=2, profile=0.5)   # dict con ok / conteos / geometria
Cada wrapper lanza `SafeOpError` (ValueError) con un mensaje claro si el resultado esta vacio o si crea aristas
no-manifold (3+ caras) que antes no habia. Autotest de todos los wrappers, sin .blend:
  blender -b --factory-startup -P safe_ops.py -- --demo
Los wrappers NO llaman a bpy.ops y no necesitan modo edicion: trabajan sobre un BMesh que tu creas/liberas.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmesh  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import _bpyx  # noqa: E402


class SafeOpError(ValueError):
    pass


def _nm(bm):
    """Aristas con 3+ caras (no-manifold de verdad)."""
    return sum(1 for e in bm.edges if len(e.link_faces) > 2)


def _boundary(bm):
    return sum(1 for e in bm.edges if len(e.link_faces) == 1)


def _need(items, what):
    items = list(items)
    if not items:
        raise SafeOpError(f"{what}: la lista de entrada esta vacia")
    return items


def _verify(bm, op, nm_before, created, allow_new_nonmanifold=False):
    if created is not None and len(created) == 0:
        raise SafeOpError(f"{op}: no genero geometria (resultado vacio); revisa la seleccion y los parametros")
    nm_after = _nm(bm)
    if nm_after > nm_before and not allow_new_nonmanifold:
        raise SafeOpError(f"{op}: creo {nm_after - nm_before} aristas no-manifold nuevas (3+ caras)")
    return nm_after


# ------------------------------------------------------------------ wrappers
def bevel_edges(bm, edges, width, segments=2, profile=0.5):
    """Bisel de ARISTAS (bmesh usa VERTICES por defecto). clamp_overlap=True, loop_slide=True como el modificador."""
    edges = _need(edges, "bevel_edges")
    if width <= 0:
        raise SafeOpError(f"bevel_edges: width debe ser > 0 (recibido {width})")
    if segments < 1:
        raise SafeOpError(f"bevel_edges: segments debe ser >= 1 (recibido {segments})")
    nm0 = _nm(bm)
    res = bmesh.ops.bevel(
        bm, geom=edges, offset=width, offset_type='OFFSET', profile_type='SUPERELLIPSE',
        segments=segments, profile=profile, affect='EDGES', clamp_overlap=True, material=-1,
        loop_slide=True, mark_seam=False, mark_sharp=False, harden_normals=False,
        face_strength_mode='NONE', miter_outer='SHARP', miter_inner='SHARP', spread=0.0,
        vmesh_method='ADJ')
    _verify(bm, "bevel_edges", nm0, res["faces"])
    return {"ok": True, "op": "bevel_edges", "new_faces": len(res["faces"]), "faces": res["faces"]}


def inset(bm, faces, thickness, depth=0.0, individual=False):
    """Inset con use_even_offset=True (como bpy.ops; bmesh usa False). Devuelve las caras interiores y las del aro."""
    faces = _need(faces, "inset")
    if thickness <= 0:
        raise SafeOpError(f"inset: thickness debe ser > 0 (recibido {thickness})")
    nm0 = _nm(bm)
    if individual:
        res = bmesh.ops.inset_individual(bm, faces=faces, thickness=thickness, depth=depth,
                                         use_even_offset=True, use_interpolate=True, use_relative_offset=False)
    else:
        res = bmesh.ops.inset_region(bm, faces=faces, faces_exclude=[], use_boundary=True,
                                     use_even_offset=True, use_interpolate=True, use_relative_offset=False,
                                     use_edge_rail=False, thickness=thickness, depth=depth, use_outset=False)
    rim = res["faces"]
    _verify(bm, "inset", nm0, rim)
    inner = [f for f in faces if f.is_valid]
    return {"ok": True, "op": "inset", "rim_faces": len(rim), "inner_faces": len(inner),
            "faces": inner, "rim": rim}


def extrude_faces(bm, faces, offset_along_normal):
    """Extruye una region de caras, la mueve `offset` a lo largo de la normal media, borra las caras originales
    (que extrude_face_region deja dentro como caras internas) y recalcula normales."""
    faces = _need(faces, "extrude_faces")
    normal = Vector((0, 0, 0))
    for f in faces:
        normal += f.normal
    if normal.length < 1e-9:
        raise SafeOpError("extrude_faces: las normales de la region se anulan (region no convexa o cerrada); "
                          "extruye por partes simples")
    normal.normalize()
    nm0 = _nm(bm)
    res = bmesh.ops.extrude_face_region(bm, geom=faces, edges_exclude=set(), use_keep_orig=False,
                                        use_normal_flip=False, use_normal_from_adjacent=False,
                                        use_dissolve_ortho_edges=False, use_select_history=False,
                                        skip_input_flip=False)
    new_geom = res["geom"]
    new_verts = [g for g in new_geom if isinstance(g, bmesh.types.BMVert)]
    new_faces = [g for g in new_geom if isinstance(g, bmesh.types.BMFace)]
    bmesh.ops.translate(bm, vec=normal * offset_along_normal, space=Matrix(), verts=new_verts)
    originals = [f for f in faces if f.is_valid]
    bmesh.ops.delete(bm, geom=originals, context='FACES_ONLY')
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    _verify(bm, "extrude_faces", nm0, new_faces)
    return {"ok": True, "op": "extrude_faces", "new_faces": len(new_faces),
            "originals_deleted": len(originals), "faces": new_faces}


def spin_profile(bm, profile_verts, axis, angle=2 * math.pi, steps=32, center=(0.0, 0.0, 0.0)):
    """Torno: gira un perfil (vertices + las aristas entre ellos). use_merge=True suelda la costura en 360 grados."""
    verts = _need(profile_verts, "spin_profile")
    if len(verts) < 2:
        raise SafeOpError("spin_profile: el perfil necesita al menos 2 vertices")
    if steps < 3:
        raise SafeOpError(f"spin_profile: steps debe ser >= 3 (recibido {steps})")
    axis = Vector(axis)
    if axis.length < 1e-9:
        raise SafeOpError("spin_profile: el eje es cero")
    vset = set(verts)
    edges = [e for e in bm.edges if e.verts[0] in vset and e.verts[1] in vset]
    if not edges:
        raise SafeOpError("spin_profile: no hay aristas entre los vertices del perfil (une el perfil con aristas)")
    nm0 = _nm(bm)
    f0 = len(bm.faces)
    bmesh.ops.spin(bm, geom=verts + edges, cent=Vector(center), axis=axis.normalized(), dvec=Vector((0, 0, 0)),
                   angle=angle, space=Matrix(), steps=steps, use_merge=True, use_normal_flip=False,
                   use_duplicate=False)
    created = list(bm.faces)[f0:]
    _verify(bm, "spin_profile", nm0, created)
    return {"ok": True, "op": "spin_profile", "new_faces": len(created), "verts_total": len(bm.verts)}


def merge_doubles(bm, dist=1e-4, verts=None):
    """remove_doubles con dist=1e-4 (bmesh usa 0 y no fusiona nada)."""
    if dist <= 0:
        raise SafeOpError(f"merge_doubles: dist debe ser > 0 (recibido {dist}); con 0 no fusiona nada")
    verts = list(bm.verts) if verts is None else list(verts)
    n0 = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=verts, use_connected=False, dist=dist)
    return {"ok": True, "op": "merge_doubles", "merged": n0 - len(bm.verts), "verts": len(bm.verts)}


def limited_dissolve(bm, angle_deg=5.0):
    """dissolve_limit con angulo explicito (bmesh usa 0 y no disuelve nada; bpy.ops usa 5 grados)."""
    if angle_deg <= 0:
        raise SafeOpError(f"limited_dissolve: angle_deg debe ser > 0 (recibido {angle_deg}); con 0 no disuelve nada")
    n0 = len(bm.faces)
    bmesh.ops.dissolve_limit(bm, angle_limit=math.radians(angle_deg), use_dissolve_boundaries=False,
                             verts=list(bm.verts), edges=list(bm.edges), delimit={'NORMAL'})
    return {"ok": True, "op": "limited_dissolve", "faces_before": n0, "faces_after": len(bm.faces)}


def bridge(bm, loop_a, loop_b):
    """bridge_loops entre dos bucles de aristas. Rechaza bucles con distinto numero de aristas (bmesh los une
    torcidos y sin avisar)."""
    a = _need(loop_a, "bridge (loop_a)")
    b = _need(loop_b, "bridge (loop_b)")
    if len(a) != len(b):
        raise SafeOpError(
            f"bridge: los bucles tienen distinto numero de aristas ({len(a)} vs {len(b)}). bmesh los uniria "
            f"torcidos sin error. Iguala la cuenta antes (subdivide o disuelve) y vuelve a llamar.")
    nm0 = _nm(bm)
    res = bmesh.ops.bridge_loops(bm, edges=a + b, use_pairs=False, use_cyclic=False, use_merge=False,
                                 merge_factor=0.0, twist_offset=0)
    _verify(bm, "bridge", nm0, res["faces"])
    return {"ok": True, "op": "bridge", "new_faces": len(res["faces"]), "faces": res["faces"]}


def cap_ring_ngon(bm, boundary_edges, inset=0.5):
    """Receta de tapa E6: aro de quads inset (escala `inset` desde el centro) + n-gon central.
    Reduce ~2.5x el error de la tapa bajo Subsurf frente a un n-gon directo. NO es todo-quads.
    `boundary_edges`: un solo lazo cerrado de aristas con una unica cara adyacente (borde abierto de un cilindro)."""
    edges = _need(boundary_edges, "cap_ring_ngon")
    if not (0.0 < inset < 1.0):
        raise SafeOpError(f"cap_ring_ngon: inset debe estar en (0,1) (recibido {inset})")
    nxt = {}
    for e in edges:
        if len(e.link_faces) != 1:
            raise SafeOpError("cap_ring_ngon: cada arista del lazo debe tener exactamente 1 cara adyacente "
                              f"(arista {e.index} tiene {len(e.link_faces)})")
        loop = e.link_loops[0]
        a, b = loop.vert, loop.link_loop_next.vert
        if a in nxt:
            raise SafeOpError("cap_ring_ngon: los bordes no forman un unico lazo (vertice con dos salidas)")
        nxt[a] = b
    start = next(iter(nxt))
    order, cur = [start], nxt[start]
    while cur is not start:
        if cur not in nxt or len(order) > len(nxt):
            raise SafeOpError("cap_ring_ngon: los bordes no forman un lazo cerrado")
        order.append(cur)
        cur = nxt[cur]
    if len(order) != len(nxt):
        raise SafeOpError("cap_ring_ngon: hay mas de un lazo en la entrada; pasa un lazo por llamada")
    if len(order) < 3:
        raise SafeOpError("cap_ring_ngon: el lazo necesita al menos 3 vertices")
    centre = sum((v.co for v in order), Vector((0, 0, 0))) / len(order)
    nm0 = _nm(bm)
    ring = [bm.verts.new(centre + (v.co - centre) * inset) for v in order]
    n = len(order)
    quads = []
    for i in range(n):
        a, b = order[i], order[(i + 1) % n]
        ra, rb = ring[i], ring[(i + 1) % n]
        quads.append(bm.faces.new((b, a, ra, rb)))      # recorre la arista del borde b->a: opuesta a la cara lateral
    cap = bm.faces.new(list(reversed(ring)))
    _verify(bm, "cap_ring_ngon", nm0, quads + [cap])
    return {"ok": True, "op": "cap_ring_ngon", "ring_quads": len(quads), "cap_ngon_verts": len(cap.verts),
            "cap_face": cap, "faces": quads + [cap]}


# ------------------------------------------------------------------ demo / autotests
def _cube(size=2.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=size)
    return bm


def _open_cylinder(n=16):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, cap_tris=False, segments=n, radius1=1.0, radius2=1.0, depth=2.0,
                          calc_uvs=False)
    return bm


def _ring(bm, z, n, rad):
    vs = [bm.verts.new((rad * math.cos(2 * math.pi * i / n), rad * math.sin(2 * math.pi * i / n), z))
          for i in range(n)]
    return [bm.edges.new((vs[i], vs[(i + 1) % n])) for i in range(n)]


def _closed_manifold(bm):
    return bool(bm.faces) and all(len(e.link_faces) == 2 for e in bm.edges)


def _volume(bm):
    vol = 0.0
    for f in bm.faces:
        vs = [v.co for v in f.verts]
        for i in range(1, len(vs) - 1):
            vol += vs[0].dot(vs[i].cross(vs[i + 1]))
    return vol / 6.0


def _test(name, fn):
    try:
        detail = fn()
        return {"name": name, "pass": True, "detail": detail}
    except Exception as e:  # noqa: BLE001
        return {"name": name, "pass": False, "error": f"{type(e).__name__}: {e}"}


def _t_bevel():
    bm = _cube()
    r = bevel_edges(bm, list(bm.edges), width=0.1, segments=2)
    assert len(bm.faces) > 6, "no bisela"
    assert _closed_manifold(bm), "malla no cerrada tras bisel"
    # trampa: bmesh.ops.bevel sin affect biselaba VERTICES (14 caras en un cubo)
    bm2 = _cube()
    bmesh.ops.bevel(bm2, geom=list(bm2.edges), offset=0.1)
    out = {"faces": len(bm.faces), "faces_raw_default_affect_vertices": len(bm2.faces)}
    try:
        bevel_edges(_cube(), [], 0.1)
        raise AssertionError("debio rechazar lista vacia")
    except SafeOpError as e:
        out["empty_input_error"] = str(e)
    bm.free()
    bm2.free()
    return out


def _t_inset():
    bm = _cube()
    top = [f for f in bm.faces if f.normal.z > 0.9]
    r = inset(bm, top, thickness=0.2, depth=-0.1)
    assert len(bm.faces) == 10 and r["rim_faces"] == 4 and r["inner_faces"] == 1, (len(bm.faces), r["rim_faces"])
    assert _closed_manifold(bm)
    bm.free()
    bm = _cube()
    r2 = inset(bm, list(bm.faces), thickness=0.1, individual=True)
    assert len(bm.faces) == 6 + 6 * 4, len(bm.faces)
    bm.free()
    return {"region_faces": 10, "individual_faces": 30}


def _t_extrude():
    bm = _cube()
    top = [f for f in bm.faces if f.normal.z > 0.9]
    r = extrude_faces(bm, top, 1.0)
    assert len(bm.faces) == 10, len(bm.faces)
    assert _closed_manifold(bm), "quedaron caras internas o aristas abiertas"
    vol = _volume(bm)
    assert abs(vol - 12.0) < 1e-6, vol            # 2x2x2 + 2x2x1
    # trampa: sin borrar la original quedan caras internas
    bm2 = _cube()
    top2 = [f for f in bm2.faces if f.normal.z > 0.9]
    bmesh.ops.extrude_face_region(bm2, geom=top2)
    raw_nm = _nm(bm2)
    assert raw_nm > 0
    out = {"faces": 10, "volume": round(vol, 6), "originals_deleted": r["originals_deleted"],
           "raw_extrude_nonmanifold_edges": raw_nm, "raw_extrude_faces": len(bm2.faces)}
    bm.free()
    bm2.free()
    return out


def _t_spin():
    bm = bmesh.new()
    vs = [bm.verts.new(c) for c in [(1, 0, 0), (1, 0, 1), (0.5, 0, 1)]]
    bm.edges.new((vs[0], vs[1]))
    bm.edges.new((vs[1], vs[2]))
    r = spin_profile(bm, vs, axis=(0, 0, 1), angle=2 * math.pi, steps=32)
    dbl = len(bmesh.ops.find_doubles(bm, verts=list(bm.verts), dist=1e-4)["targetmap"])
    assert len(bm.verts) == 96 and len(bm.faces) == 64 and dbl == 0, (len(bm.verts), len(bm.faces), dbl)
    # trampa: bmesh.ops.spin sin steps ni merge
    bm2 = bmesh.new()
    v2 = [bm2.verts.new(c) for c in [(1, 0, 0), (1, 0, 1), (0.5, 0, 1)]]
    e2 = [bm2.edges.new((v2[0], v2[1])), bm2.edges.new((v2[1], v2[2]))]
    bmesh.ops.spin(bm2, geom=v2 + e2, cent=(0, 0, 0), axis=(0, 0, 1), angle=2 * math.pi)
    out = {"verts": len(bm.verts), "faces": len(bm.faces), "doubles_left": dbl,
           "raw_default_faces": len(bm2.faces)}
    bm.free()
    bm2.free()
    return out


def _t_merge():
    bm = bmesh.new()
    bm.verts.new((0, 0, 0))
    bm.verts.new((5e-5, 0, 0))
    bm.verts.new((1, 0, 0))
    raw = bmesh.new()
    raw.verts.new((0, 0, 0))
    raw.verts.new((5e-5, 0, 0))
    bmesh.ops.remove_doubles(raw, verts=list(raw.verts))      # dist=0 por defecto
    r = merge_doubles(bm)
    assert r["merged"] == 1 and len(raw.verts) == 2, (r, len(raw.verts))
    try:
        merge_doubles(bm, dist=0)
        raise AssertionError("debio rechazar dist=0")
    except SafeOpError:
        pass
    out = {"merged": r["merged"], "raw_default_merged": 0}
    bm.free()
    raw.free()
    return out


def _t_dissolve():
    def grid():
        b = bmesh.new()
        bmesh.ops.create_grid(b, x_segments=3, y_segments=3, size=1.0)
        return b
    raw = grid()
    bmesh.ops.dissolve_limit(raw, angle_limit=0.0, verts=list(raw.verts), edges=list(raw.edges))
    bm = grid()
    r = limited_dissolve(bm, 5.0)
    assert len(raw.faces) == 9 and len(bm.faces) == 1, (len(raw.faces), len(bm.faces))
    out = {"raw_angle0_faces": len(raw.faces), "wrapper_5deg_faces": len(bm.faces)}
    raw.free()
    bm.free()
    return out


def _t_bridge():
    bm = bmesh.new()
    a = _ring(bm, 0.0, 16, 1.0)
    b = _ring(bm, 1.0, 16, 1.0)
    r = bridge(bm, a, b)
    assert r["new_faces"] == 16 and _nm(bm) == 0 and _boundary(bm) == 32, (r["new_faces"], _nm(bm), _boundary(bm))
    out = {"equal_loops_faces": r["new_faces"]}
    bm2 = bmesh.new()
    a2 = _ring(bm2, 0.0, 16, 1.0)
    b2 = _ring(bm2, 1.0, 8, 1.0)
    try:
        bridge(bm2, a2, b2)
        raise AssertionError("debio rechazar bucles desiguales")
    except SafeOpError as e:
        out["unequal_error"] = str(e)
    bm3 = bmesh.new()
    a3 = _ring(bm3, 0.0, 16, 1.0)
    b3 = _ring(bm3, 1.0, 8, 1.0)
    raw = bmesh.ops.bridge_loops(bm3, edges=a3 + b3)
    out["raw_unequal_faces_silent"] = len(raw["faces"])
    for b_ in (bm, bm2, bm3):
        b_.free()
    return out


def _t_cap():
    bm = _open_cylinder(16)
    assert _boundary(bm) == 32
    top = [e for e in bm.edges if len(e.link_faces) == 1 and all(v.co.z > 0 for v in e.verts)]
    assert len(top) == 16
    r = cap_ring_ngon(bm, top, inset=0.5)
    cap = r["cap_face"]
    ring_r = max(math.hypot(v.co.x, v.co.y) for v in cap.verts)
    bm.normal_update()
    quads_up = all(f.normal.z > 0.99 for f in r["faces"])
    assert r["ring_quads"] == 16 and r["cap_ngon_verts"] == 16, r
    assert abs(ring_r - 0.5) < 1e-6 and quads_up, (ring_r, quads_up)
    assert _boundary(bm) == 16, _boundary(bm)           # queda abierta solo la base
    # consistencia de winding con la cara lateral
    bad = sum(1 for e in bm.edges if len(e.link_loops) == 2 and
              (e.link_loops[0].vert, e.link_loops[0].link_loop_next.vert) ==
              (e.link_loops[1].vert, e.link_loops[1].link_loop_next.vert))
    assert bad == 0, bad
    # trampa: grid_fill sobre un unico lazo cerrado devuelve 0 caras en 5.3
    bm2 = _open_cylinder(16)
    top2 = [e for e in bm2.edges if len(e.link_faces) == 1 and all(v.co.z > 0 for v in e.verts)]
    gf = bmesh.ops.grid_fill(bm2, edges=top2)
    out = {"ring_quads": r["ring_quads"], "cap_ngon_verts": r["cap_ngon_verts"], "ring_radius": round(ring_r, 4),
           "boundary_edges_after": 16, "winding_bad_edges": bad, "grid_fill_single_loop_faces": len(gf["faces"])}
    try:
        cap_ring_ngon(_open_cylinder(16), [], 0.5)
        raise AssertionError("debio rechazar entrada vacia")
    except SafeOpError:
        pass
    bm.free()
    bm2.free()
    return out


def run(demo=False):
    if not demo:
        return {"ok": True, "info": "libreria: importa safe_ops; usa --demo para el autotest"}
    tests = [
        _test("bevel_edges", _t_bevel), _test("inset", _t_inset), _test("extrude_faces", _t_extrude),
        _test("spin_profile", _t_spin), _test("merge_doubles", _t_merge), _test("limited_dissolve", _t_dissolve),
        _test("bridge", _t_bridge), _test("cap_ring_ngon", _t_cap),
    ]
    return {"ok": all(t["pass"] for t in tests), "tests": tests}


def _main():
    p = _bpyx.parser(__doc__)
    p.add_argument("--demo", action="store_true")
    _bpyx.cli(run, p)


if __name__ == "__main__":
    _main()
