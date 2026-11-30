"""Real-scale check: evaluated dimensions in m, applied scale, units, deviation vs an expected size.

Usage:
  blender -b f.blend -P dims_check.py -- --obj Door --expect door
  blender -b f.blend -P dims_check.py -- --obj Body --expect person --head-obj Head
  blender -b f.blend -P dims_check.py -- --obj Box --expect custom:0.5,0.5,1.2 [--tol 0.05]
  blender -b --factory-startup -P dims_check.py -- --demo
--expect door|seat|table|counter use the reference ranges of rule 5 (height Z; door also width =
the larger horizontal side). custom:W,D,H compares X,Y,Z with --tol (default 5%). person needs
--head-obj and reports height / head height (idealized 8, average ~7.5; 0.4 head-count tolerance).
Dimensions are of the EVALUATED object in world space (modifiers + object scale).
Warnings: object scale != 1 or negative (apply it), rotation not applied, scene unit scale != 1
(1 BU is then not 1 m), sizes that look like cm/mm modelled as m (ratio ~100 or ~1000).
Python: import dims_check; dims_check.run(obj="Door", expect="door")
"""
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

# name -> {axis: (lo, hi)} in meters; "w" = larger horizontal side, "h" = Z.
TABLE = {"door": {"h": (2.03, 2.04), "w": (0.81, 0.82)},  # [fuente: bobvila; A&D AU]
         "seat": {"h": (0.40, 0.45)},                      # [fuente: studiomatrx]
         "table": {"h": (0.72, 0.75)},                     # [fuente: studiomatrx]
         "counter": {"h": (0.85, 0.92)}}                   # [fuente: studiomatrx]


def world_dims(ob):
    """Evaluated world-space bbox size (x, y, z) in scene units."""
    eo = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    pts = [ob.matrix_world @ Vector(c) for c in eo.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return hi - lo


def _dev(val, lo, hi):
    """Signed % outside [lo, hi] (0 inside)."""
    if val < lo:
        return round((val - lo) / lo * 100, 2)
    if val > hi:
        return round((val - hi) / hi * 100, 2)
    return 0.0


def check_obj(ob, expect=None, head_obj=None, tol=0.05):
    bpy.context.view_layer.update()
    us = bpy.context.scene.unit_settings
    d = world_dims(ob)
    m = us.scale_length  # 1 BU = scale_length m
    dm = [v * m for v in d]
    sc = list(ob.scale)
    rot = [math.degrees(a) for a in ob.rotation_euler]
    res = {"object": ob.name, "dims_m": bx.r(Vector(dm)), "scale": bx.r(Vector(sc)),
           "scale_applied": all(abs(s - 1) < 1e-6 for s in sc),
           "rotation_deg": bx.r(Vector(rot)),
           "units": {"system": us.system, "scale_length": us.scale_length,
                     "length_unit": us.length_unit}}
    warn = []
    if any(s < 0 for s in sc):
        warn.append("escala negativa: voltea normales; aplicala con corrective_flip_normals (regla 5)")
    elif not res["scale_applied"]:
        warn.append(f"escala sin aplicar {bx.r(Vector(sc))}: Bevel, Solidify y fisica la usan (regla 5)")
    if any(abs(a) > 1e-4 for a in rot) and expect == "door":
        warn.append("rotacion distinta de 0: el ancho se toma como el lado horizontal mayor")
    if abs(m - 1.0) > 1e-9:
        warn.append(f"Unit Scale = {m}: 1 BU no es 1 m (regla 5: usa 1.0)")
    mx = max(dm)
    if mx > 200:
        warn.append(f"mayor dimension {mx:.1f} m: parece modelado en cm/mm como m")
    elif 0 < mx < 0.01:
        warn.append(f"mayor dimension {mx * 1000:.2f} mm: parece escala 100x-1000x demasiado chica")
    if expect in TABLE:
        spec, items = TABLE[expect], {}
        vals = {"h": dm[2], "w": max(dm[0], dm[1])}
        for k, (lo, hi) in spec.items():
            dv = _dev(vals[k], lo, hi)
            items[{"h": "height", "w": "width"}[k]] = {"value_m": round(vals[k], 4),
                                                       "expected_m": [lo, hi], "dev_pct": dv}
            if dv:
                warn.append(f"{expect} {'alto' if k == 'h' else 'ancho'}: {vals[k]:.3f} m fuera de "
                            f"[{lo}, {hi}] ({dv:+.1f}%)")
            ratio = vals[k] / ((lo + hi) / 2)
            for f in (100, 1000, 0.01, 0.001):
                if dv and abs(ratio / f - 1) < 0.15:
                    warn.append(f"el valor es ~{f}x lo esperado: posible error de unidades (cm/mm)")
        res["expect"] = {"name": expect, **items}
    elif expect and expect.startswith("custom:"):
        try:
            w, dd, h = (float(v) for v in expect[7:].split(","))
        except ValueError:
            raise ValueError("custom expects custom:W,D,H in meters") from None
        items = {}
        for ax, val, exp in zip("xyz", dm, (w, dd, h)):
            dv = round((val - exp) / exp * 100, 2) if exp else None
            items[ax] = {"value_m": round(val, 4), "expected_m": exp, "dev_pct": dv}
            if dv is not None and abs(dv) > tol * 100:
                warn.append(f"{ax}: {val:.3f} m vs {exp} m ({dv:+.1f}%, tol {tol * 100:.0f}%)")
        res["expect"] = {"name": "custom", **items}
    elif expect == "person":
        if head_obj is None:
            warn.append("person: falta --head-obj para calcular cabezas")
        else:
            hh = world_dims(head_obj)[2] * m
            heads = dm[2] / hh if hh > 0 else None
            res["expect"] = {"name": "person", "height_m": round(dm[2], 4),
                             "head_height_m": round(hh, 4),
                             "heads": round(heads, 2) if heads else None,
                             "canon": "8 idealizado, ~7.5 promedio [fuente: Loomis/Richer via Proko]"}
            if heads and not (7.1 <= heads <= 8.4):
                warn.append(f"person: {heads:.2f} cabezas fuera de 7.1-8.4; si es cartoon/chibi mide "
                            "la cuenta en la referencia (regla 6)")
    elif expect:
        raise ValueError(f"unknown --expect {expect!r}: door|seat|table|counter|person|custom:W,D,H")
    res["verdict"] = warn
    res["ok"] = not warn
    return res


def _demo():
    import bmesh
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)

    def box(name, size, loc, scale=(1, 1, 1)):
        me = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        ob.location, ob.scale = loc, scale
        bpy.context.scene.collection.objects.link(ob)
        return ob
    good = box("DoorOk", (0.81, 0.04, 2.03), (0, 0, 1.0))
    # modelled 100x too small and "fixed" with an unapplied scale of 100: dims look right,
    # scale is not applied (the adversarial case).
    bad = box("DoorBadScale", (0.0081, 0.0004, 0.0203), (2, 0, 1.0), scale=(100, 100, 100))
    cm = box("DoorInCm", (81, 4, 203), (4, 0, 0))
    body = box("Body", (0.5, 0.3, 1.8), (6, 0, 0.9))
    head = box("Head", (0.2, 0.2, 0.225), (6, 0, 1.69))
    return [check_obj(good, "door"), check_obj(bad, "door"), check_obj(cm, "door"),
            check_obj(body, "person", head)]


def run(obj=None, expect=None, head_obj=None, tol=0.05, demo=False, **_):
    if demo:
        cases = _demo()
        return {"ok": True, "demo": "DoorOk clean; DoorBadScale unapplied scale; "
                "DoorInCm wrong units; Body 8 heads", "cases": cases}
    objs = bx.objects([obj] if isinstance(obj, str) else obj, types=("MESH", "CURVE", "EMPTY"))
    head = bpy.data.objects[head_obj] if head_obj else None
    if head_obj and head is None:
        raise KeyError(f"head object not found: {head_obj}")
    outs = [check_obj(o, expect, head, tol) for o in objs]
    return {"ok": all(o["ok"] for o in outs), "objects": outs}


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", nargs="*", default=None)
    p.add_argument("--expect", default=None)
    p.add_argument("--head-obj", dest="head_obj", default=None)
    p.add_argument("--tol", type=float, default=0.05)
    p.add_argument("--demo", action="store_true")
    bx.cli(run, p)
