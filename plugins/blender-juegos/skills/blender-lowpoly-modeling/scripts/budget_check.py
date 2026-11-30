"""Triangle budget check per asset class and platform (evaluated meshes, game units = triangles).

Usage:
  blender -b f.blend -P budget_check.py -- --obj A B --class small|medium|large|character|weapon_fp|building|vehicle \
      --platform mobile|switch|pc|vr|roblox [--complexity simple|medium|complex]
  blender -b f.blend -P budget_check.py -- --all --class medium --platform mobile
  blender -b --factory-startup -P budget_check.py -- --demo
Per object: evaluated triangles (loop_triangles), GPU vertices (lab L1 definition: unique
(vertex, corner normal, UV) over all loops), material slots, verdict against the class cap
(OK / over by X %). Total: triangles, GPU vertices and material slots against the platform frame
budget. The tables are the dicts CLASS_TRIS / CLASS_VERTS / CHAR_TRIS / FRAME below, each with its
source string; the SKILL.md rule number is printed in every verdict line. Epic's table says
"polygons"; we compare it with triangles (a quad = 2 tris, so the check is lenient on quad meshes).
Python: import budget_check; budget_check.run(obj=["Crate"], cls="small", platform="mobile")
"""
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

# --- tables (each value carries its source) --------------------------------------------------------
# Epic Fortnite "FortniteReady assets": LOD0 max polygons by complexity; vertices by size vs player.
CLASS_TRIS = {  # [fuente: Epic Fortnite-ready assets]  (rule 2)
    "small": {"simple": 400, "medium": 700, "complex": 1200},
    "medium": {"simple": 900, "medium": 2000, "complex": 4000},
    "large": {"simple": 2500, "medium": 6000, "complex": 9000},
}
CLASS_VERTS = {"small": 1000, "medium": 3000, "large": 5000}  # [fuente: Epic Fortnite-ready assets]
# building / vehicle: Epic gives examples in vertices (vehicles 1200-9000 LOD0), Azur a mobile skyscraper.
BUILDING_TRIS = {"default": 9000, "mobile": 7000}  # Epic "large complex" / Azur skyscraper LOD0 ~7000
VEHICLE_VERTS = 9000  # [fuente: Epic] vehicle LOD0 examples 1200 / 6000 / 9000 vertices
WEAPON_FP_TRIS = {"ok": 20000, "max": 30000}  # [fuente: 80.lv] AAA first-person weapon target / cap
CHAR_TRIS = {  # [fuente: Unity 4.6, Azur, Overwatch, Hunt, Roblox doc] (rule 3)
    "mobile": (8000, "Azur AAA mobile 5000-8000; Unity 4.6 300-1500 per mesh; Arm 360 (crowd) to 11000 (single)"),
    "switch": (8000, "no official per-asset figure; Epic treats Switch as mobile"),
    "pc": (80000, "Overwatch 30k, Hunt 35-70k, Kratos PS4 80k total"),
    "vr": (8000, "Meta publishes no per-character figure; mobile cap used (Quest is a mobile SoC)"),
    "roblox": (10742, "R15 body total 10,742 tris (head 4,000) [fuente: Roblox doc]"),
}
FRAME = {  # platform: (ok tris, hard tris, ok draw calls, hard draw calls, source)   (rule 1)
    "mobile": (100_000, 210_000, None, None, "Unity <=100k verts; Azur 100-150k; Arm 210k @30fps"),
    "switch": (100_000, 210_000, None, None, "no official figure: mobile numbers (Epic treats Switch as mobile)"),
    "pc": (200_000, 3_000_000, None, None, "Unity: 200k to 3M depending on the GPU"),
    "vr": (750_000, 1_000_000, 500, 1000, "Meta Quest 2 0.75-1M; PC-VR 1-2M tris, 500-1000 draw calls"),
    "roblox": (500_000, 1_000_000, 500, 1000, "Roblox official ceiling 1M / 1000; community-prudent 500k / 500"),
}
GPU_VERT_HARD = 65535  # 16-bit indices [fuente: Android/Arm; Roblox doc]
MAT_LIMIT = {"character": 3}  # [fuente: Unity 4.6, CryEngine]; props: 1 on mobile/switch/roblox


def gpu_verts(me):
    """Lab L1 definition on an (evaluated) mesh: unique (vertex, corner normal 1e-4, uv 1e-5)."""
    nl = len(me.loops)
    if nl == 0:
        return 0
    vi = np.empty(nl, dtype=np.int64)
    me.loops.foreach_get("vertex_index", vi)
    cn = np.empty(nl * 3, dtype=np.float32)
    me.corner_normals.foreach_get("vector", cn)
    cols = [vi[:, None], np.round(cn.reshape(nl, 3).astype(np.float64) / 1e-4).astype(np.int64)]
    uvl = me.uv_layers.active
    if uvl is not None:
        uv = np.empty(nl * 2, dtype=np.float32)
        uvl.uv.foreach_get("vector", uv)
        cols.append(np.round(uv.reshape(nl, 2).astype(np.float64) / 1e-5).astype(np.int64))
    return int(len(np.unique(np.concatenate(cols, axis=1), axis=0)))


def counts(ob):
    eo = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = eo.to_mesh()
    try:
        me.calc_loop_triangles()
        return {"tris": len(me.loop_triangles), "gpu_verts": gpu_verts(me),
                "blender_verts": len(me.vertices),
                "materials": sum(1 for s in ob.material_slots if s.material)}
    finally:
        eo.to_mesh_clear()


def caps(cls, platform, complexity):
    """-> (tris_cap or None, gpu_verts_cap or None, source note)."""
    if cls in CLASS_TRIS:
        return CLASS_TRIS[cls][complexity], CLASS_VERTS[cls], "Epic %s/%s (LOD0 polygons read as tris)" % (cls, complexity)
    if cls == "character":
        cap, note = CHAR_TRIS[platform]
        return cap, None, note
    if cls == "weapon_fp":
        return WEAPON_FP_TRIS["max"], None, ("80.lv: FP weapon target 20k, cap 30k (AAA PC/console); "
                                             "no reliable mobile figure; world weapon ~half")
    if cls == "building":
        return BUILDING_TRIS.get(platform, BUILDING_TRIS["default"]), None, "Epic large/complex 9000; Azur mobile skyscraper ~7000"
    if cls == "vehicle":
        return None, VEHICLE_VERTS, "Epic vehicle LOD0 examples are in vertices (<= 9000); no triangle cap published"
    raise ValueError("unknown class %r" % cls)


def audit_obj(ob, cls, platform, complexity):
    c = counts(ob)
    tcap, vcap, note = caps(cls, platform, complexity)
    rn = {"character": 3, "weapon_fp": 4}.get(cls, 2)  # SKILL.md rule number cited in the verdicts
    out = {"name": ob.name, "class": cls, **c, "gpu_over_tris": round(c["gpu_verts"] / max(c["tris"], 1), 2),
           "tris_cap": tcap, "gpu_verts_cap": vcap, "cap_source": note}
    v = []
    if tcap:
        over = (c["tris"] / tcap - 1.0) * 100.0
        out["tris_over_pct"] = round(over, 1)
        v.append("[regla %d] %s: %s (%d / %d tris)" % (rn, ob.name, "OK" if over <= 0 else "over by %.0f%%" % over,
                                                      c["tris"], tcap))
    if vcap:
        over = (c["gpu_verts"] / vcap - 1.0) * 100.0
        out["gpu_verts_over_pct"] = round(over, 1)
        v.append("[regla %d] %s: GPU verts %s (%d / %d)" % (rn, ob.name, "OK" if over <= 0 else "over by %.0f%%" % over,
                                                           c["gpu_verts"], vcap))
    if c["gpu_verts"] >= GPU_VERT_HARD:
        v.append("[regla 2] %s: ERROR %d GPU verts >= 65,535 (16-bit indices)" % (ob.name, c["gpu_verts"]))
    if out["gpu_over_tris"] > 2.0:
        v.append("[regla 2] %s: WARN GPU/tris %.2f > 2.0 (hard edges / seams / flat shading split vertices)"
                 % (ob.name, out["gpu_over_tris"]))
    one_mat = platform in ("mobile", "switch", "roblox") and cls != "character"
    mlim = MAT_LIMIT.get(cls, 1 if one_mat else None)
    if mlim and c["materials"] > mlim:
        v.append("[regla 1] %s: WARN %d materials > %d (each slot is a draw call)" % (ob.name, c["materials"], mlim))
    out["verdict"] = v
    out["ok"] = not any("over by" in s or "ERROR" in s or "WARN" in s for s in v)
    return out


def run(obj=None, use_all=False, cls="medium", platform="mobile", complexity="medium", demo=False, **_):
    if demo:
        return _demo()
    objs = bx.objects(None if use_all else (obj or None))
    return _report([audit_obj(o, cls, platform, complexity) for o in objs], platform)


def _report(items, platform):
    tt = sum(i["tris"] for i in items)
    tv = sum(i["gpu_verts"] for i in items)
    tm = sum(i["materials"] for i in items)
    okt, hard, okd, hardd, src = FRAME[platform]
    tot = {"tris": tt, "gpu_verts": tv, "material_slots": tm, "platform": platform,
           "frame_ok_tris": okt, "frame_max_tris": hard, "frame_pct_of_ok": round(tt / okt * 100, 2),
           "frame_source": src, "verdict": []}
    if tt > hard:
        tot["verdict"].append("[regla 1] total %d tris > frame max %d on %s" % (tt, hard, platform))
    elif tt > okt:
        tot["verdict"].append("[regla 1] total %d tris > comfortable frame budget %d on %s" % (tt, okt, platform))
    else:
        tot["verdict"].append("[regla 1] total %d tris = %.1f%% of the %d-tri frame budget on %s: OK"
                              % (tt, tt / okt * 100, okt, platform))
    if okd:
        lim = "OK" if tm <= okd else ("over %d" % okd)
        tot["verdict"].append("[regla 1] %d material slots (draw-call proxy) vs %d/%d on %s: %s" % (tm, okd, hardd, platform, lim))
    ok = all(i["ok"] for i in items) and not any("max" in s or "comfortable" in s for s in tot["verdict"])
    return {"ok": ok, "objects": items, "total": tot}


def _mk(name, bm, loc, smooth=True, mats=0):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    bpy.context.scene.collection.objects.link(ob)
    for i in range(mats):
        m = bpy.data.materials.new("%s_m%d" % (name, i))
        me.materials.append(m)
    return ob


def _demo():
    import bmesh
    bpy.ops.wm.read_factory_settings(use_empty=True)
    specs = []
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    specs.append(_mk("Cube12", bm, (0, 0, 0), mats=1))  # 12 tris
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=0.5)
    specs.append(_mk("Sphere960", bm, (2, 0, 0), mats=1))  # 960 tris > small/medium 700
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=5, radius=0.5)
    specs.append(_mk("Ico5120", bm, (4, 0, 0), mats=1))  # 5120 tris
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=6, radius=0.5)  # 20480 tris, flat -> GPU verts 61440
    specs.append(_mk("Ico20480_flat_3mats", bm, (6, 0, 0), smooth=False, mats=3))
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=7, radius=0.5)  # 81920 tris flat -> 245k GPU verts
    specs.append(_mk("Ico81920_flat", bm, (8, 0, 0), smooth=False, mats=1))
    bpy.context.view_layer.update()
    items = [audit_obj(o, "small", "mobile", "medium") for o in specs]
    res = _report(items, "mobile")
    res["demo"] = ("expected tris 12 / 960 / 5120 / 20480 / 81920; small+medium cap 700: Cube12 OK, Sphere960 over by 37%, "
                   "others over; flat Ico: GPU/tris 3.0, GPU verts >= 65,535 on the 81920 one; 3 materials flagged")
    return res


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", nargs="*", default=None)
    p.add_argument("--all", dest="use_all", action="store_true")
    p.add_argument("--class", dest="cls", default="medium",
                   choices=["small", "medium", "large", "character", "weapon_fp", "building", "vehicle"])
    p.add_argument("--platform", default="mobile", choices=list(FRAME))
    p.add_argument("--complexity", default="medium", choices=["simple", "medium", "complex"])
    p.add_argument("--demo", action="store_true")
    bx.cli(run, p)
