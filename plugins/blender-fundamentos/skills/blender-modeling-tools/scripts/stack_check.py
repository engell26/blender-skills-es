"""Lint del stack de modificadores: orden peligroso y defaults que casi nunca quieres.

Uso:
  blender -b f.blend --factory-startup -P stack_check.py -- --obj Name
  blender -b f.blend --factory-startup -P stack_check.py -- --all
  blender -b --factory-startup -P stack_check.py -- --demo      # un stack malo (todos los avisos) y uno bueno (limpio)

JSON por objeto: modifiers (resumen), verdict (avisos, cada uno con la regla de SKILL.md), notes (recordatorios
que no cuentan como fallo). "clean" es true solo si ningun objeto tiene verdict.
Orden = indice en ob.modifiers: 0 es el primero que se evalua (arriba en la UI).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy  # noqa: E402
import numpy as np  # noqa: E402

import _bpyx  # noqa: E402

BEVEL_DEFAULT_WIDTH = 0.1          # [API 5.3] modifiers.txt BEVEL width
CREASE_SATURATION = (0.6, 1.0)     # [medido: lab E3b] con quality 3 todo crease en [0.6, 1) da el mismo radio
QUALITY_OK = 10
SCALE_EPS = 1e-4


def _is_sba(m):
    return m.type == "NODES" and (
        (m.node_group is not None and "Smooth by Angle" in m.node_group.name) or "Smooth by Angle" in m.name)


def _summ(m):
    d = {"name": m.name, "type": "SMOOTH_BY_ANGLE" if _is_sba(m) else m.type}
    if m.type == "BEVEL":
        d.update(width=round(m.width, 5), segments=m.segments, limit_method=m.limit_method)
    elif m.type == "SUBSURF":
        d.update(levels=m.levels, render_levels=m.render_levels, quality=m.quality)
    elif m.type == "MIRROR":
        d.update(axes=list(m.use_axis), merge=m.use_mirror_merge, threshold=round(m.merge_threshold, 5))
    elif m.type == "ARRAY":
        d.update(count=m.count, merge=m.use_merge_vertices)
    elif m.type == "WEIGHTED_NORMAL":
        d.update(keep_sharp=m.keep_sharp)
    elif m.type == "SOLIDIFY":
        d.update(thickness=round(m.thickness, 5), offset=m.offset)
    elif m.type == "BOOLEAN":
        d.update(solver=m.solver)
    return d


def _crease_values(me):
    vals = []
    for name in ("crease_edge", "crease_vert"):
        if name in me.attributes:
            a = me.attributes[name]
            arr = np.empty(len(a.data), dtype=np.float32)
            if len(arr):
                a.data.foreach_get("value", arr)
                vals.append(arr)
    return np.concatenate(vals) if vals else np.zeros(0, dtype=np.float32)


def _local_dims(me):
    n = len(me.vertices)
    if not n:
        return (0.0, 0.0, 0.0)
    co = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    return tuple(float(x) for x in (co.max(axis=0) - co.min(axis=0)))


def check_object(ob):
    mods = list(ob.modifiers)
    idx = {i: m for i, m in enumerate(mods)}
    types = [("SMOOTH_BY_ANGLE" if _is_sba(m) else m.type) for m in mods]
    v, notes = [], []

    def first(t):
        return types.index(t) if t in types else None

    def positions(*ts):
        return [i for i, t in enumerate(types) if t in ts]

    # regla 9: Subsurf despues de Boolean/Bevel en el stack, no antes
    subs = positions("SUBSURF")
    if subs:
        later = [i for i in positions("BOOLEAN", "BEVEL") if i > subs[0]]
        if later:
            v.append(f"Subsurf (#{subs[0]}) esta ANTES de {types[later[0]]} (#{later[0]}): Bevel/Boolean sobre "
                     "la malla ya subdividida; pon Subsurf despues (regla 9)")
    # regla 6: Mirror primero
    mi = positions("MIRROR")
    if mi and mi[0] != 0:
        v.append(f"Mirror esta en #{mi[0]}, tras {types[0]}: debe ser el primero del stack (regla 6)")
    # regla 10: Smooth by Angle antes (indice menor) que Weighted Normal
    sba, wn = first("SMOOTH_BY_ANGLE"), first("WEIGHTED_NORMAL")
    if sba is not None and wn is not None and wn < sba:
        pin = " (Smooth by Angle esta fijado al final: desactiva use_pin_to_last y muevelo arriba)" \
            if getattr(mods[sba], "use_pin_to_last", False) else ""
        v.append(f"Weighted Normal (#{wn}) esta ARRIBA de Smooth by Angle (#{sba}): debe ir despues{pin} (regla 10)")
    # reglas 7 y 13: Array sin merge con copias que se tocan
    dims = None
    for i, m in enumerate(mods):
        if m.type != "ARRAY" or m.use_merge_vertices or m.count < 2:
            continue
        touching = False
        if m.use_relative_offset and any(abs(abs(c) - 1.0) < 1e-3 for c in m.relative_offset_displace):
            touching = True
        if m.use_constant_offset and not touching:
            dims = dims or _local_dims(ob.data)
            for c, d in zip(m.constant_offset_displace, dims):
                if d > 0 and abs(abs(c) - d) < 0.01 * d:
                    touching = True
        if touching:
            v.append(f"Array #{i} tiene copias que se tocan y use_merge_vertices=False: quedan costuras; "
                     "activa merge (reglas 7, 13)")
    # regla 13: Bevel con width 0.1 de fabrica
    for i, m in enumerate(mods):
        if m.type == "BEVEL" and m.offset_type in {"OFFSET", "WIDTH", "DEPTH"} \
                and abs(m.width - BEVEL_DEFAULT_WIDTH) < 1e-6:
            v.append(f"Bevel #{i} con width=0.1 m (default): enorme para casi cualquier prop; fija el ancho (regla 13)")
    # regla 13 + medido E3b: crease semi-sharp con quality < 10
    cr = _crease_values(ob.data)
    sat = int(np.count_nonzero((cr >= CREASE_SATURATION[0]) & (cr < CREASE_SATURATION[1])))
    for i, m in enumerate(mods):
        if m.type == "SUBSURF" and m.use_creases and m.quality < QUALITY_OK and sat:
            v.append(f"Subsurf #{i} quality={m.quality} con {sat} crease en [0.6, 1): se saturan al mismo radio; "
                     "sube quality a 10 (regla 13)")
    # regla 15: escala sin aplicar con Bevel/Solidify
    if any(abs(abs(s) - 1.0) > SCALE_EPS for s in ob.scale) and positions("BEVEL", "SOLIDIFY"):
        v.append(f"escala {[round(s, 4) for s in ob.scale]} sin aplicar con {'/'.join(sorted(set(types[i] for i in positions('BEVEL', 'SOLIDIFY'))))}: "
                 "el ancho local se multiplica por la escala; transform_apply(scale=True) (regla 15)")

    if positions("BEVEL") and mi:
        notes.append("Bevel + Mirror: verifica el lado espejado con Mirror activado y desactivado (regla 11)")
    if wn is not None and not mods[wn].keep_sharp:
        notes.append("Weighted Normal con keep_sharp=False (default): activa keep_sharp (regla 13)")
    return {"name": ob.name, "modifiers": [_summ(m) for m in mods], "verdict": v, "notes": notes}


# ---------------------------------------------------------------- demo
def _add_cube(name, scale):
    bpy.ops.mesh.primitive_cube_add(size=2.0)
    ob = bpy.context.active_object
    ob.name = name
    ob.scale = scale
    return ob


def build_demo():
    bad = _add_cube("BadStack", (2.0, 2.0, 2.0))                 # escala sin aplicar
    # crease 0.8 en una arista
    a = bad.data.attributes.new("crease_edge", "FLOAT", "EDGE")
    a.data[0].value = 0.8
    sub = bad.modifiers.new("Subsurf", "SUBSURF")                # quality 3 por defecto
    bad.modifiers.new("Bevel", "BEVEL")                          # width 0.1 de fabrica, DESPUES de Subsurf
    bad.modifiers.new("Mirror", "MIRROR")                        # no es el primero
    arr = bad.modifiers.new("Array", "ARRAY")                    # relative (1,0,0), merge off: copias que se tocan
    arr.count = 3
    bad.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    bpy.context.view_layer.objects.active = bad
    bpy.ops.object.shade_auto_smooth(use_auto_smooth=True, angle=0.5236)   # Smooth by Angle fijado al final

    good = _add_cube("GoodStack", (1.0, 1.0, 1.0))
    good.location.x = 6
    mir = good.modifiers.new("Mirror", "MIRROR")
    mir.use_mirror_merge = True
    ar = good.modifiers.new("Array", "ARRAY")
    ar.count = 3
    ar.use_merge_vertices = True
    bv = good.modifiers.new("Bevel", "BEVEL")
    bv.width = 0.02
    bv.segments = 3
    wn = good.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    wn.keep_sharp = True
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = good
    good.select_set(True)
    bpy.ops.object.shade_auto_smooth(use_auto_smooth=True, angle=0.5236)
    sba = next(m for m in good.modifiers if _is_sba(m))
    sba.use_pin_to_last = False
    bpy.ops.object.modifier_move_to_index(modifier=sba.name, index=len(good.modifiers) - 2)  # justo antes de WN
    return [bad, good]


def _all_clean(res):
    return all(not r["verdict"] for r in res)


def run(obj=None, all=False, demo=False):
    if demo:
        objs = build_demo()
    elif obj:
        objs = _bpyx.objects([obj])
    elif all:
        objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    else:
        objs = _bpyx.objects(None)
    res = [check_object(o) for o in objs]
    return {"ok": True, "clean": _all_clean(res), "objects": res}


def _main():
    p = _bpyx.parser(__doc__)
    p.add_argument("--obj", default=None)
    p.add_argument("--all", action="store_true")
    p.add_argument("--demo", action="store_true")
    _bpyx.cli(run, p)


if __name__ == "__main__":
    _main()
