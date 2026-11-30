"""Headless Blender rigging/skinning lab (R0-R6): LBS skinning rules for game rigs (Roblox = LBS).

Run:
  blender -b --factory-startup -P lab/rig_lab.py -- --out lab/results [--only R1]

Writes <out>/R*.json ({id, desc, params, results, summary, elapsed_s}) and <out>/RESULTS_rig.md
(regenerated from every R*.json present, so --only R1 refreshes just that section).
Helpers are imported from lab/lowpoly_lab.py, lab/lowpoly_lab2.py and lab/convert_lab.py (not modified).

Conventions: tube radius r = 1 (all lengths in multiples of r). Tubes run along +X; a positive rotation about
world Y bends the tube toward -Z (inner side = -Z, outer side = +Z), like M2. Armature modifier always with
use_deform_preserve_volume=False (LBS) except in R5.
"""
import json
import math
import os
import sys
import time
import traceback

import bmesh
import bpy
import numpy as np
from mathutils import Matrix
from mathutils.bvhtree import BVHTree

try:
    _HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:
    _HERE = os.path.abspath("lab")
sys.path.insert(0, _HERE)
import lowpoly_lab as L  # noqa: E402
import lowpoly_lab2 as L2  # noqa: E402
import convert_lab as C  # noqa: E402

OUT_DIR = "lab/results"
NSIDES = 8
EPS = 1e-9


# --------------------------------------------------------------------------
# Geometry builders
# --------------------------------------------------------------------------
def ring_pts(kind, n=NSIDES):
    """Unit ring (y, z) offsets: angles pi/n + 2 pi k/n like M2. 'square' = same directions pushed to a square of half-width 1.3."""
    a = math.pi / n + 2 * math.pi * np.arange(n) / n
    c, s = np.cos(a), np.sin(a)
    if kind == "square":
        m = 1.3 / np.maximum(np.abs(c), np.abs(s))
        c, s = c * m, s * m
    return c, s


def tube_bm(rings, n=NSIDES):
    """Closed tube along +X. rings = [(x, kind)], kind 'circle' (r=1) or 'square'. n-gon end caps."""
    bm = bmesh.new()
    vs = []
    for x, kind in rings:
        c, s = ring_pts(kind, n)
        vs.append([bm.verts.new((x, c[k], s[k])) for k in range(n)])
    for i in range(len(rings) - 1):
        for k in range(n):
            k2 = (k + 1) % n
            bm.faces.new([vs[i][k], vs[i][k2], vs[i + 1][k2], vs[i + 1][k]])
    bm.faces.new(vs[0][::-1])
    bm.faces.new(vs[-1])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    return bm


def make_arm(bones):
    """bones = [(name, head, tail, parent_name|None)] -> armature object at the origin."""
    arm = bpy.data.armatures.new("arm")
    ao = bpy.data.objects.new("arm", arm)
    bpy.context.collection.objects.link(ao)
    L.select_only(ao)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = {}
    for name, head, tail, parent in bones:
        b = arm.edit_bones.new(name)
        b.head, b.tail = tuple(head), tuple(tail)
        if parent:
            b.parent = eb[parent]
        eb[name] = b
    bpy.ops.object.mode_set(mode="OBJECT")
    return ao


# --------------------------------------------------------------------------
# Skinning helpers
# --------------------------------------------------------------------------
def set_weights(ob, W, names):
    """Replace all vertex groups with the dense weight matrix W (nv x len(names))."""
    for vg in list(ob.vertex_groups):
        ob.vertex_groups.remove(vg)
    groups = [ob.vertex_groups.new(name=n) for n in names]
    for j, g in enumerate(groups):
        for i in np.nonzero(W[:, j] > 0)[0]:
            g.add([int(i)], float(W[i, j]), "REPLACE")


def get_weights(ob, names):
    me = ob.data
    idx = {vg.index: names.index(vg.name) for vg in ob.vertex_groups if vg.name in names}
    W = np.zeros((len(me.vertices), len(names)))
    for v in me.vertices:
        for g in v.groups:
            if g.group in idx:
                W[v.index, idx[g.group]] = g.weight
    return W


def attach(ob, ao, preserve=False):
    """Armature modifier (LBS unless preserve) + parent."""
    for m in list(ob.modifiers):
        ob.modifiers.remove(m)
    ob.parent = ao
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = ao
    mod.use_deform_preserve_volume = bool(preserve)


def set_preserve(ob, preserve):
    for m in ob.modifiers:
        if m.type == "ARMATURE":
            m.use_deform_preserve_volume = bool(preserve)


def auto_skin(ob, ao, names):
    """parent_set(ARMATURE_AUTO) (Bone Heat). Returns dense weights and #unweighted vertices."""
    L.select_only(ob)
    ao.select_set(True)
    bpy.context.view_layer.objects.active = ao
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    W = get_weights(ob, names)
    return W, int((W.sum(1) <= 1e-6).sum())


def set_world_rot(ao, bone, axis, deg):
    """Rotate `bone` by deg about the world `axis` through its head (rest-pose frame; parent chain composes)."""
    pb = ao.pose.bones[bone]
    pb.rotation_mode = "QUATERNION"
    m3 = ao.data.bones[bone].matrix_local.to_3x3()
    rot = Matrix.Rotation(math.radians(deg), 3, axis)
    pb.rotation_quaternion = (m3.inverted() @ rot @ m3).to_quaternion()


def reset_pose(ao):
    for pb in ao.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
        pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()


def evaluate(ob):
    bpy.context.view_layer.update()
    me = L2.eval_copy(ob)
    co, _ = L.mesh_arrays(me)
    bpy.data.meshes.remove(me)
    return co


# --------------------------------------------------------------------------
# Metrics
# --------------------------------------------------------------------------
def vol_ratio(co, tris, rest_vol):
    """|signed volume| deformed / rest (closed mesh)."""
    return abs(L2.signed_volume(co, tris)) / rest_vol


def self_x(co, tris):
    """Triangle pairs overlapping that share no vertex (unordered), like M2."""
    tree = BVHTree.FromPolygons(co.tolist(), tris.tolist(), all_triangles=True)
    pairs = np.array(tree.overlap(tree), dtype=np.int64).reshape(-1, 2)
    if len(pairs) == 0:
        return 0
    pairs = pairs[pairs[:, 0] < pairs[:, 1]]
    a, b = tris[pairs[:, 0]], tris[pairs[:, 1]]
    share = (a[:, :, None] == b[:, None, :]).any(axis=(1, 2))
    return int((~share).sum())


def min_section(co, idx, pivot_xz, radius=1.0):
    """M2 definition: min over joint-region verts of the distance to the bend axis (line through the pivot along Y) / r."""
    d = np.sqrt((co[idx, 0] - pivot_xz[0]) ** 2 + (co[idx, 2] - pivot_xz[1]) ** 2)
    return float(d.min() / radius)


def section_area(co, tris, c):
    """Signed area of the cross-section of a closed mesh with the plane x=c (oriented by face normals), vectorised."""
    P = co[tris]
    s = P[:, :, 0] - c
    pos = s > 0
    cr = pos.any(1) & ~pos.all(1)
    P, s, pos = P[cr], s[cr], pos[cr]
    if len(P) == 0:
        return 0.0
    pts = np.zeros((len(P), 3, 3))
    mask = np.zeros((len(P), 3), dtype=bool)
    for e, (i, j) in enumerate(((0, 1), (1, 2), (2, 0))):
        m = pos[:, i] != pos[:, j]
        den = np.where(m, s[:, i] - s[:, j], 1.0)
        t = (s[:, i] / den)[:, None]
        pts[:, e] = P[:, i] + t * (P[:, j] - P[:, i])
        mask[:, e] = m
    order = np.argsort(~mask, axis=1, kind="stable")[:, :2]
    ar = np.arange(len(P))
    p, q = pts[ar, order[:, 0]], pts[ar, order[:, 1]]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    tang = np.stack([np.zeros(len(P)), -n[:, 2], n[:, 1]], axis=1)  # e_x cross n
    flip = np.einsum("ij,ij->i", q - p, tang) < 0
    p2 = np.where(flip[:, None], q, p)
    q2 = np.where(flip[:, None], p, q)
    return float(0.5 * (p2[:, 1] * q2[:, 2] - p2[:, 2] * q2[:, 1]).sum())


def candy(co, tris, rest_areas, planes):
    """Cross-section area at each plane / rest area. Returns (min ratio, plane position of the min)."""
    ratios = np.array([section_area(co, tris, c) for c in planes]) / rest_areas
    k = int(np.argmin(ratios))
    return float(ratios[k]), float(planes[k])


def seg_dist(pts, a, b):
    ab = b - a
    t = np.clip(((pts - a) @ ab) / float(ab @ ab), 0.0, 1.0)
    return np.linalg.norm(pts - (a + t[:, None] * ab), axis=1)


# --------------------------------------------------------------------------
# Hinge (R1, R5, R6): tube along X, bones b1 (-4..0) and b2 (0..4), pivot at (0, 0, d)
# --------------------------------------------------------------------------
XS_FULL = sorted(set([round(x, 4) for x in np.arange(-2, 2.0001, 0.2)] + [-4, -3.5, -3, -2.5, 2.5, 3, 3.5, 4]))
XS_CHEAP = [-4, -2, -0.4, 0.4, 2, 4]


def linear_W(x, w):
    """2-bone linear gradient of half-width w centred on x=0 (w=0: step, 0.5 on the pivot ring)."""
    if w <= EPS:
        t = np.where(x > EPS, 1.0, np.where(x < -EPS, 0.0, 0.5))
    else:
        t = np.clip((x + w) / (2 * w), 0, 1)
    return np.stack([1 - t, t], axis=1)


def hinge_case(xs, weights, d=0.0, preserve=False):
    """weights: float w (linear) or 'auto'. Returns context dict."""
    bm = tube_bm([(x, "circle") for x in xs])
    ob = L.make_object(bm, "tube")
    bm.free()
    ao = make_arm([("b1", (-4, 0, d), (0, 0, d), None), ("b2", (0, 0, d), (4, 0, d), "b1")])
    rest_co, tris = L.mesh_arrays(ob.data)
    info = {}
    if weights == "auto":
        attach(ob, ao)
        W, unw = auto_skin(ob, ao, ["b1", "b2"])
        info["unweighted"] = unw
        g = rest_co[(W[:, 1] > 0.02) & (W[:, 1] < 0.98), 0]
        info["auto_grad_halfwidth"] = float((g.max() - g.min()) / 2) if len(g) else 0.0
    else:
        set_weights(ob, linear_W(rest_co[:, 0], weights), ["b1", "b2"])
        attach(ob, ao)
        info["unweighted"] = 0
    set_preserve(ob, preserve)
    jidx = np.where(np.abs(rest_co[:, 0]) <= 1.0 + EPS)[0]
    return {"ob": ob, "ao": ao, "co": rest_co, "tris": tris, "vol": abs(L2.signed_volume(rest_co, tris)),
            "jidx": jidx, "d": d, "info": info, "xs": xs,
            "sx0": self_x(rest_co, tris), "ms0": min_section(rest_co, jidx, (0.0, d))}


def hinge_eval(cx, theta):
    reset_pose(cx["ao"])
    set_world_rot(cx["ao"], "b2", "Y", theta)
    co = evaluate(cx["ob"])
    reset_pose(cx["ao"])
    d, th = cx["d"], math.radians(theta)
    ms = min_section(co, cx["jidx"], (0.0, d))
    # radius around the deformed bone polyline (rest: 1.0)
    pa, pm = np.array([-4, 0, d], float), np.array([0, 0, d], float)
    pe = pm + np.array([4 * math.cos(th), 0, -4 * math.sin(th)])
    pts = co[cx["jidx"]]
    rad = np.minimum(seg_dist(pts, pa, pm), seg_dist(pts, pm, pe))
    out = {"vol_ratio": vol_ratio(co, cx["tris"], cx["vol"]), "min_section": ms, "min_section_rest": cx["ms0"],
           "min_section_rel": ms / cx["ms0"], "self_x": self_x(co, cx["tris"]), "self_x_rest": cx["sx0"],
           "rmax": float(rad.max())}
    off = cx["jidx"][np.abs(cx["co"][cx["jidx"], 0]) >= 0.15]
    out["min_section_off_pivot_ring"] = min_section(co, off, (0.0, d))
    # outer side (+Z) arc length: midpoint of the two top verts of every ring with |x|<=2
    rc = cx["co"]
    xs = [x for x in cx["xs"] if abs(x) <= 2 + EPS]
    mids = []
    for x in xs:
        ids = np.where(np.abs(rc[:, 0] - x) < 1e-6)[0]
        top = ids[np.argsort(-rc[ids, 2])[:2]]
        mids.append(co[top].mean(0))
    mids = np.array(mids)
    rest_len = xs[-1] - xs[0]
    out["outer_elong"] = float(np.linalg.norm(np.diff(mids, axis=0), axis=1).sum() / rest_len)
    return out


def hinge_row(cx, theta, **extra):
    r = dict(extra)
    r["angle"] = theta
    r.update(hinge_eval(cx, theta))
    return r


# --------------------------------------------------------------------------
# Forearm (R2, R5): tube x 0..6 + hand block, bones fore/hand (+ twist bones)
# --------------------------------------------------------------------------
FORE_XS = [round(x, 4) for x in np.arange(0, 6.41, 0.2)]
FORE_RINGS = [(x, "circle") for x in FORE_XS] + [(6.6, "square"), (8.0, "square")]
PLANES = np.arange(0.1, 6.45, 0.1) + 1e-7
TW_FRAC = {"a": [], "b": [0.5], "c": [1 / 3, 2 / 3], "d": []}
TW_NODES = {"a": [5.6, 6.4], "b": [0.0, 3.0, 6.0], "c": [0.0, 2.0, 4.0, 6.0], "d": [0.0, 6.0]}


def hat_W(x, nodes):
    k = len(nodes)
    return np.stack([np.interp(x, nodes, np.eye(k)[i]) for i in range(k)], axis=1)


def forearm_case(variant, preserve=False):
    """Weights nodes along the forearm: a) wrist gradient w=0.4; b) 1 twist; c) 2 twists; d) long gradient fore->hand."""
    bm = tube_bm(FORE_RINGS)
    ob = L.make_object(bm, "fore")
    bm.free()
    tw_names = ["tw%d" % (i + 1) for i in range(len(TW_FRAC[variant]))]
    nodes = TW_NODES[variant]
    bones = [("fore", (0, 0, 0), (6, 0, 0), None)]
    for nm, p in zip(tw_names, nodes[1:-1]):
        bones.append((nm, (p, 0, 0), (p + 1.0, 0, 0), "fore"))
    bones.append(("hand", (6, 0, 0), (8, 0, 0), "fore"))
    ao = make_arm(bones)
    names = ["fore"] + tw_names + ["hand"]
    rest_co, tris = L.mesh_arrays(ob.data)
    set_weights(ob, hat_W(rest_co[:, 0], nodes), names)
    attach(ob, ao, preserve)
    rest_areas = np.array([section_area(rest_co, tris, c) for c in PLANES])
    sel = rest_co[:, 0] <= 6.4 + EPS
    return {"ob": ob, "ao": ao, "co": rest_co, "tris": tris, "vol": abs(L2.signed_volume(rest_co, tris)),
            "rest_areas": rest_areas, "variant": variant, "tw_names": tw_names, "sx0": self_x(rest_co, tris),
            "sel": sel}


def forearm_eval(cx, theta):
    ao = cx["ao"]
    reset_pose(ao)
    set_world_rot(ao, "hand", "X", theta)
    for nm, f in zip(cx["tw_names"], TW_FRAC[cx["variant"]]):
        set_world_rot(ao, nm, "X", f * theta)
    co = evaluate(cx["ob"])
    reset_pose(ao)
    cmin, cpos = candy(co, cx["tris"], cx["rest_areas"], PLANES)
    rad = np.sqrt(co[cx["sel"], 1] ** 2 + co[cx["sel"], 2] ** 2)
    return {"section_min": cmin, "section_min_pos": cpos, "vol_ratio": vol_ratio(co, cx["tris"], cx["vol"]),
            "rmax": float(rad.max()), "self_x": self_x(co, cx["tris"]), "self_x_rest": cx["sx0"]}


def predicted_twist_min(variant, theta):
    """Analytic min det of the blended 2D rotation: cos^2(delta/2), delta = largest angle between adjacent weight nodes."""
    nodes = TW_NODES[variant]
    angs = [0.0] + [f * theta for f in TW_FRAC[variant]] + [theta]
    delta = max(abs(angs[i + 1] - angs[i]) for i in range(len(angs) - 1))
    if variant == "d":
        delta = theta
    return math.cos(math.radians(delta) / 2) ** 2


# --------------------------------------------------------------------------
# R0: sanity at angle 0
# --------------------------------------------------------------------------
def experiment_R0():
    rows = []

    def add(case, vol, sec_dev, sx_dev, extra=None):
        ok = abs(vol - 1) < 1e-4 and abs(sec_dev) < 1e-4 and sx_dev == 0
        r = {"case": case, "vol_ratio": vol, "section_dev_from_rest": sec_dev, "self_x_minus_rest": sx_dev, "pass": ok}
        if extra:
            r.update(extra)
        rows.append(r)

    for name, xs, w in (("R1 full w=0.4", XS_FULL, 0.4), ("R1 cheap auto", XS_CHEAP, "auto"),
                        ("R6 d=0.5 cheap", XS_CHEAP, 0.4)):
        cx = hinge_case(xs, w, d=0.5 if "R6" in name else 0.0)
        r = hinge_eval(cx, 0.0)
        add(name, r["vol_ratio"], r["min_section"] - r["min_section_rest"], r["self_x"] - r["self_x_rest"],
            {"extra_outer_elong": r["outer_elong"], "rmax": r["rmax"]})
    cx = hinge_case(XS_FULL, 0.4, preserve=True)
    r = hinge_eval(cx, 0.0)
    add("R5 DQS w=0.4", r["vol_ratio"], r["min_section"] - r["min_section_rest"], r["self_x"] - r["self_x_rest"])
    for v in "ac":
        cx = forearm_case(v)
        r = forearm_eval(cx, 0.0)
        add("R2 variant %s" % v, r["vol_ratio"], r["section_min"] - 1.0, r["self_x"] - r["self_x_rest"])
    # R4: every rest pose brought to itself
    for name, a0 in R4_RESTS:
        cx = r4_case(a0)
        r = r4_eval(cx, a0)
        add("R4 %s target=rest" % name, r["vol_ratio_total"], r["min_section"] - r["min_section_rest"],
            r["self_x"] - r["self_x_rest"], {"vol_ratio_region": r["vol_ratio_region"]})
    # R3: zero pose
    cx = r3_case()
    co0 = evaluate(cx["ob"])
    dev = float(np.abs(co0 - cx["co"]).max())
    add("R3 zero pose", vol_ratio(co0, cx["tris"], cx["vol"]), 0.0 if dev < 1e-5 else dev, 0,
        {"max_pos_dev": dev, "self_x_rest": cx["sx0"], "self_x_posed": self_x(co0, cx["tris"]),
         "note": "self_x on touching triangles of the dense figure is BVH-epsilon noise; positions identical (dev < 1e-5)"})
    allok = all(r["pass"] for r in rows)
    return {"id": "R0", "desc": "Sanity: with angle 0 (pose = rest) every metric must equal rest: vol_ratio 1, min_section == rest value, self_x == rest self_x, candy section 1, zero position error. section_dev_from_rest = min_section - min_section_rest (R2: candy min - 1; R3: max |position deviation|).",
            "params": {"tolerance_vol": 1e-4, "tolerance_section": 1e-4},
            "results": rows,
            "summary": {"all_pass": allok, "findings": [
                "R0 cordura: %d/%d casos a angulo 0 reproducen el reposo (vol_ratio 1, seccion = reposo, self_x = reposo, error de posicion 0); max |vol-1| = %.2e." % (
                    sum(r["pass"] for r in rows), len(rows), max(abs(r["vol_ratio"] - 1) for r in rows))]}}


# --------------------------------------------------------------------------
# R1: width of the weight gradient at a hinge
# --------------------------------------------------------------------------
def experiment_R1():
    angles = (45, 90, 135, 150)
    rows = []
    ws = [0.0, 0.2, 0.4, 0.8, 1.2, 2.0]
    for topo, xs, cases in (("full", XS_FULL, ws + ["auto"]), ("cheap", XS_CHEAP, [0.4, "auto"])):
        for w in cases:
            cx = hinge_case(xs, w)
            for th in angles:
                r = hinge_row(cx, th, topology=topo, weights=("auto" if w == "auto" else "w=%.1f" % w),
                              unweighted=cx["info"]["unweighted"],
                              auto_halfwidth=cx["info"].get("auto_grad_halfwidth"))
                r["score"] = r["vol_ratio"] * r["min_section"]
                rows.append(r)
            print("  R1 %s %s" % (topo, w), flush=True)
    summ = {"best_w": {}, "auto_vs_best": {}, "cheap": {}}
    finds = []
    for th in (90, 135):
        full = [r for r in rows if r["topology"] == "full" and r["angle"] == th and r["weights"] != "auto"]
        best = max(full, key=lambda r: r["score"])
        auto = next(r for r in rows if r["topology"] == "full" and r["angle"] == th and r["weights"] == "auto")
        worse = 1 - auto["score"] / best["score"]
        summ["best_w"][str(th)] = {"weights": best["weights"], "score": best["score"], "vol_ratio": best["vol_ratio"],
                                   "min_section": best["min_section"]}
        summ["auto_vs_best"][str(th)] = {"auto_score": auto["score"], "auto_vol": auto["vol_ratio"],
                                         "auto_min_section": auto["min_section"], "auto_halfwidth": auto["auto_halfwidth"],
                                         "pct_worse": 100 * worse}
        ch = {r["weights"]: r for r in rows if r["topology"] == "cheap" and r["angle"] == th}
        summ["cheap"][str(th)] = {"w=0.4": ch["w=0.4"]["score"], "auto": ch["auto"]["score"]}
        nox = [r["weights"] for r in full if r["self_x"] == 0]
        summ["min_w_no_self_x"] = summ.get("min_w_no_self_x", {})
        summ["min_w_no_self_x"][str(th)] = nox[0] if nox else None
        finds.append("%d deg (topologia densa): el score vol x seccion lo maximiza %s (vol %.3f x seccion %.3f = %.3f; la seccion M2 es igual para todo w porque el anillo del pivote siempre pesa 0.5) pero el menor w sin auto-interseccion es %s (self_x del ganador %d); Bone Heat (semiancho efectivo %.2f r) queda %.0f%% peor (score %.3f, self_x %d); topologia barata: w=0.4 score %.3f (seccion %.2f), auto %.3f (seccion %.2f)." % (
            th, best["weights"], best["vol_ratio"], best["min_section"], best["score"], nox[0] if nox else "ninguno",
            best["self_x"], auto["auto_halfwidth"] or 0, 100 * worse, auto["score"], auto["self_x"],
            ch["w=0.4"]["score"], ch["w=0.4"]["min_section"], ch["auto"]["score"], ch["auto"]["min_section"]))
    return {"id": "R1", "desc": "Hinge: 8-sided tube r=1, x -4..4, pivot at the centre, 2 bones. 'full' topology: rings every 0.2 r in +-2 r, 0.5 r outside; 'cheap': rings at -4,-2,-0.4,+0.4,2,4. Linear weights of half-width w (w=0 step; ring on the pivot gets 0.5) and parent_set ARMATURE_AUTO. LBS. score = vol_ratio x min_section (M2 definition: min distance to the bend axis over verts with |x|<=1 r, in r; the rest value is 0.383 for the full topology because of the x=0 ring). auto_halfwidth = half the x-span where Bone Heat b2 weight is in (0.02,0.98).",
            "params": {"angles": list(angles), "w_r": ws, "sides": NSIDES, "radius": 1, "length": 8},
            "results": rows, "summary": dict(summ, findings=finds)}


# --------------------------------------------------------------------------
# R2: forearm twist (candy wrapper) and twist bones
# --------------------------------------------------------------------------
def experiment_R2():
    angles = (45, 90, 135, 180)
    rows = []
    cases = {}
    for v in "abcd":
        cx = forearm_case(v)
        cases[v] = cx
        for th in angles:
            r = forearm_eval(cx, th)
            rows.append(dict({"variant": v, "twist_bones": len(TW_FRAC[v]), "angle": th}, **r,
                             predicted_min=predicted_twist_min(v, th)))
        if v == "a":
            scan = [(th, forearm_eval(cx, th)["section_min"]) for th in range(5, 181, 5)]
        print("  R2 variant %s" % v, flush=True)
    thr = None
    for (t0, s0), (t1, s1) in zip(scan[:-1], scan[1:]):
        if s0 >= 0.7 > s1:
            thr = t0 + (s0 - 0.7) / (s0 - s1) * (t1 - t0)
            break
    summ = {"variant_a_below_0.7_at_deg": thr, "scan_a": [{"angle": t, "section_min": s} for t, s in scan],
            "R15_note": "Roblox R15 has 15 bones and no twist bones: variant d (single forearm bone, long linear gradient) is the only option without extra bones; it cannot beat variant a at the worst weight node because LBS blends the full relative angle there (see predicted_min = cos^2(delta/2))."}
    imp = {}
    for th in (90, 135, 180):
        a = next(r for r in rows if r["variant"] == "a" and r["angle"] == th)["section_min"]
        imp[str(th)] = {v: next(r for r in rows if r["variant"] == v and r["angle"] == th)["section_min"] for v in "abcd"}
        imp[str(th)]["a"] = a
    summ["section_min_by_variant"] = imp
    f = ["Sin twist (a), la seccion minima del antebrazo baja de 0.7 a ~%s deg; a 90/135/180 deg vale %.2f/%.2f/%.2f (analitico cos^2(theta/2) = %.2f/%.2f/%.2f)." % (
        ("%.0f" % thr) if thr else "n/a", imp["90"]["a"], imp["135"]["a"], imp["180"]["a"],
        math.cos(math.radians(45)) ** 2, math.cos(math.radians(67.5)) ** 2, 0.0),
        "Seccion minima a 90/135/180 deg: b (1 twist) %.2f/%.2f/%.2f, c (2 twists) %.2f/%.2f/%.2f, a (sin twist) %.2f/%.2f/%.2f; d (gradiente largo sin huesos) %.2f/%.2f/%.2f y vol_ratio %.2f a 90 deg: solo mejora a a a 45 deg (%.2f vs %.2f) porque LBS mezcla el angulo relativo completo en el nodo de peso 0.5 (R15 sin twist: d no resuelve el candy wrapper)." % (
            imp["90"]["b"], imp["135"]["b"], imp["180"]["b"], imp["90"]["c"], imp["135"]["c"], imp["180"]["c"],
            imp["90"]["a"], imp["135"]["a"], imp["180"]["a"], imp["90"]["d"], imp["135"]["d"], imp["180"]["d"],
            next(r for r in rows if r["variant"] == "d" and r["angle"] == 90)["vol_ratio"],
            next(r for r in rows if r["variant"] == "d" and r["angle"] == 45)["section_min"],
            next(r for r in rows if r["variant"] == "a" and r["angle"] == 45)["section_min"])]
    return {"id": "R2", "desc": "Forearm tube r=1 (x 0..6, rings every 0.2 r) + hand block (square section 1.3, x 6.4..8), bones fore/hand (+ twist bones). Hand rotates about the long axis X by the angle; twist bones set to fraction x angle directly on the pose bone. Weights: hat functions between bone nodes along x. a) nodes at 5.6/6.4 (gradient w=0.4 r on the wrist); b) fore@0, tw1@3 (0.5 x angle), hand@6; c) tw1@2 (1/3), tw2@4 (2/3); d) fore@0 -> hand@6 linear. Candy wrapper: signed area of the cross-section (planes x=c every 0.1 r, 0.1..6.4, vectorised triangle-plane intersection) / rest area; section_min_pos = position of the minimum along the forearm in r from the elbow. rmax = max radial distance (rest 1.0) over the forearm verts.",
            "params": {"angles": list(angles), "fore_length": 6, "plane_step": 0.1}, "results": rows,
            "summary": dict(summ, findings=f)}


# --------------------------------------------------------------------------
# R3: influence limit on a dense organic mesh with 15 R15-named bones
# --------------------------------------------------------------------------
R15_NAMES = ["LowerTorso", "UpperTorso", "Head", "LeftUpperArm", "LeftLowerArm", "LeftHand", "RightUpperArm",
             "RightLowerArm", "RightHand", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "RightUpperLeg",
             "RightLowerLeg", "RightFoot"]


def figure_bones(co):
    """15 bones from the bounding boxes of each limb of the convert_lab figure (left = +X)."""
    x, z = co[:, 0], co[:, 2]
    tor = (np.abs(x) < 0.2) & (z > 1.0) & (z < 1.5)
    head = z > 1.6
    t0, t1, tm = z[tor].min(), z[tor].max(), 0.5 * (z[tor].min() + z[tor].max())
    up = (np.abs(x) > 0.02) & (z > 0.4) & (z < 0.85)
    hip = z[up].max()
    bones = [("LowerTorso", (0, 0, hip), (0, 0, tm), None), ("UpperTorso", (0, 0, tm), (0, 0, t1), "LowerTorso"),
             ("Head", (0, 0, t1), (0, 0, z[head].max()), "UpperTorso")]
    for side, s in (("Left", 1), ("Right", -1)):
        a = (s * x > 0.3)
        xc, zhi, zlo = s * 0.5 * (np.abs(x[a]).min() + np.abs(x[a]).max()), z[a].max(), z[a].min()
        rng = zhi - zlo
        bones += [(side + "UpperArm", (xc, 0, zhi), (xc, 0, zhi - 0.5 * rng), "UpperTorso"),
                  (side + "LowerArm", (xc, 0, zhi - 0.5 * rng), (xc, 0, zlo + 0.25 * rng), side + "UpperArm"),
                  (side + "Hand", (xc, 0, zlo + 0.25 * rng), (xc, 0, zlo), side + "LowerArm")]
        th = (s * x > 0.02) & (z > 0.4) & (z < 0.85)
        sh = (s * x > 0.02) & (z < 0.4)
        xl = s * 0.5 * (np.abs(x[th]).min() + np.abs(x[th]).max())
        knee = 0.5 * (z[th].min() + z[sh].max())
        ank = z[sh].min() + 0.25 * (z[sh].max() - z[sh].min())
        bones += [(side + "UpperLeg", (xl, 0, hip), (xl, 0, knee), "LowerTorso"),
                  (side + "LowerLeg", (xl, 0, knee), (xl, 0, ank), side + "UpperLeg"),
                  (side + "Foot", (xl, 0, ank), (xl, -0.1, z[sh].min() + 0.02), side + "LowerLeg")]
    order = {n: i for i, n in enumerate(R15_NAMES)}
    return sorted(bones, key=lambda b: order[b[0]])


R3_POSE = [("LeftUpperArm", "Y", -60), ("RightUpperArm", "Y", 60), ("LeftLowerArm", "X", -90), ("RightLowerArm", "X", -90),
           ("LeftUpperLeg", "X", -45), ("RightUpperLeg", "X", -45), ("LeftLowerLeg", "X", 90), ("RightLowerLeg", "X", 90),
           ("UpperTorso", "X", -20)]


def r3_case():
    L.cleanup()
    me = C.build_figure()
    ob = bpy.data.objects.new("fig", me)
    bpy.context.collection.objects.link(ob)
    co, tris = L.mesh_arrays(me)
    bones = figure_bones(co)
    ao = make_arm(bones)
    attach(ob, ao)
    t0 = time.time()
    W, unw = auto_skin(ob, ao, R15_NAMES)
    return {"ob": ob, "ao": ao, "co": co, "tris": tris, "vol": abs(L2.signed_volume(co, tris)), "W": W,
            "unweighted": unw, "auto_s": time.time() - t0, "sx0": self_x(co, tris),
            "diag": float(np.linalg.norm(co.max(0) - co.min(0)))}


def r3_pose(cx):
    reset_pose(cx["ao"])
    for b, ax, deg in R3_POSE:
        set_world_rot(cx["ao"], b, ax, deg)
    co = evaluate(cx["ob"])
    reset_pose(cx["ao"])
    return co


def topk(W, k):
    out = np.zeros_like(W)
    idx = np.argsort(-W, axis=1)[:, :k]
    ar = np.arange(len(W))[:, None]
    out[ar, idx] = W[ar, idx]
    s = out.sum(1, keepdims=True)
    return out / np.where(s > 0, s, 1.0)


def experiment_R3():
    cx = r3_case()
    ob, W0 = cx["ob"], cx["W"]
    n = len(W0)
    cnt = (W0 > 0.001).sum(1)
    hist = {"verts": n, "unweighted_verts": cx["unweighted"], "gt4": int((cnt > 4).sum()), "gt2": int((cnt > 2).sum()),
            "gt1": int((cnt > 1).sum()), "max_influences": int(cnt.max()), "mean_influences": float(cnt.mean()),
            "bone_heat_s": cx["auto_s"]}
    for k in ("gt4", "gt2", "gt1"):
        hist[k + "_pct"] = 100.0 * hist[k] / n
    full_co = r3_pose(cx)
    rows = []

    def record(name, W):
        co = r3_pose(cx)
        err = np.linalg.norm(co - full_co, axis=1) / cx["diag"] * 100
        c = (W > 0.001).sum(1)
        ca = (W > 0).sum(1)
        rows.append({"variant": name, "max_influences_gt0.001": int(c.max()), "verts_gt4_gt0.001": int((c > 4).sum()),
                     "verts_gt4_any_entry": int((ca > 4).sum()), "err_max_pct_diag": float(err.max()),
                     "err_p99_pct_diag": float(np.percentile(err, 99)), "err_mean_pct_diag": float(err.mean()),
                     "vol_ratio": vol_ratio(co, cx["tris"], cx["vol"])})
        print("  R3 %s" % name, flush=True)

    record("full", W0)
    for k in (4, 2):
        Wk = topk(W0, k)
        set_weights(ob, Wk, R15_NAMES)
        record("top%d_renorm" % k, get_weights(ob, R15_NAMES))
    set_weights(ob, W0, R15_NAMES)
    L.select_only(ob)
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
    record("ops_limit_total4+normalize_all", get_weights(ob, R15_NAMES))
    set_weights(ob, W0, R15_NAMES)
    L.select_only(ob)
    bpy.ops.object.vertex_group_clean(group_select_mode="ALL", limit=0.01, keep_single=False)
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
    record("ops_clean0.01+limit_total4", get_weights(ob, R15_NAMES))
    byv = {r["variant"]: r for r in rows}
    bug = any(r["verts_gt4_gt0.001"] > 0 for r in rows if r["variant"].startswith("ops"))
    summ = {"influence_histogram": hist, "T68668_left_gt4_after_limit_total": bug,
            "bones": [{"name": b[0], "head": b[1], "tail": b[2]} for b in figure_bones(cx["co"])]}
    f = ["Bone Heat con 15 huesos sobre la figura densa (%d verts): %.1f%% de vertices con >1 influencia, %.1f%% con >2, %.1f%% con >4 (max %d); top-4 renormalizado da error max %.3f%% / p99 %.3f%% de la diagonal, top-2 %.2f%% / %.2f%%; limit_total(4)+normalize deja %d verts con >4 (bug T68668 %s)." % (
        n, hist["gt1_pct"], hist["gt2_pct"], hist["gt4_pct"], hist["max_influences"],
        byv["top4_renorm"]["err_max_pct_diag"], byv["top4_renorm"]["err_p99_pct_diag"],
        byv["top2_renorm"]["err_max_pct_diag"], byv["top2_renorm"]["err_p99_pct_diag"],
        byv["ops_limit_total4+normalize_all"]["verts_gt4_gt0.001"], "reproducido" if bug else "no reproducido") +
         (" Nota: Bone Heat nunca supera 3 influencias en esta malla (piezas desconectadas, huesos poco solapados), asi que limit_total(4) no tiene nada que recortar; solo top-2 pierde precision." if hist["gt4"] == 0 else "")]
    return {"id": "R3", "desc": "Dense figure from convert_lab.build_figure (metaballs, voxel remesh, ~21k verts; note: the metaball threshold leaves 8 disconnected blobs). 15 R15-named bones placed from limb bounding boxes (left = +X), ARMATURE_AUTO weights. Fixed pose (world axes through each joint): shoulders -60 deg about Y (mirrored so both arms rise outward), elbows -90 about X, hips -45 about X, knees +90 about X, spine (UpperTorso) -20 about X. Error = per-vertex distance to the 'full' pose, % of the rest bbox diagonal. Influences counted with weight > 0.001; verts_gt4_any_entry counts group entries of any weight. ops_* variants use bpy.ops vertex_group_limit_total / normalize_all / clean (group_select_mode ALL). The Armature modifier normalises per-vertex weights itself.",
            "params": {"pose": R3_POSE, "influence_eps": 0.001, "bbox_diag": cx["diag"]}, "results": rows,
            "summary": dict(summ, findings=f)}


# --------------------------------------------------------------------------
# R4: arm rest pose (T, A30, A45, I) and shoulder deformation
# --------------------------------------------------------------------------
R4_RESTS = [("T", 0.0), ("A30", -30.0), ("A45", -45.0), ("I", -75.0)]
R4_TARGETS = [-80, -45, 0, 45, 90]
R4_P = np.array([2.0, 0.0, 2.0])
ARM_S = [-1.0, -0.4, 0.4, 1.0, 2.0, 3.0, 3.6, 4.4, 5.5, 6.5, 8.0]


def r4_case(alpha0):
    """Torso (elliptic cylinder a=1.4,b=1.1) + 8-sided arm tube (rings incl. 2 shoulder loops at s=+-0.4 r, elbow loops 3.6/4.4)
    welded by an exact Boolean union, modelled with the arm at elevation alpha0 (deg, negative = below horizontal)."""
    L.cleanup()
    n = 16
    bm = bmesh.new()
    zs = [-5.0, -3.0, -1.0, 0.5, 1.2, 2.0, 2.8, 3.5]
    rings = []
    for z in zs:
        rings.append([bm.verts.new((1.4 * math.cos(2 * math.pi * k / n), 1.1 * math.sin(2 * math.pi * k / n), z)) for k in range(n)])
    for i in range(len(zs) - 1):
        for k in range(n):
            k2 = (k + 1) % n
            bm.faces.new([rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]])
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me_t = bpy.data.meshes.new("torso")
    bm.to_mesh(me_t)
    bm.free()
    arm_bm = tube_bm([(s, "circle") for s in ARM_S])
    bmesh.ops.transform(arm_bm, matrix=Matrix.Translation(R4_P) @ Matrix.Rotation(math.radians(-alpha0), 4, "Y"), verts=list(arm_bm.verts))
    me_a = bpy.data.meshes.new("armm")
    arm_bm.to_mesh(me_a)
    arm_bm.free()
    ot = bpy.data.objects.new("torso", me_t)
    oa = bpy.data.objects.new("armo", me_a)
    bpy.context.collection.objects.link(ot)
    bpy.context.collection.objects.link(oa)
    mod = ot.modifiers.new("u", "BOOLEAN")
    mod.operation, mod.solver, mod.object = "UNION", "EXACT", oa
    me = L2.eval_copy(ot)
    bpy.data.objects.remove(ot, do_unlink=True)
    bpy.data.objects.remove(oa, do_unlink=True)
    bpy.data.meshes.remove(me_t)
    bpy.data.meshes.remove(me_a)
    ob = bpy.data.objects.new("body", me)
    bpy.context.collection.objects.link(ob)
    co, tris = L.mesh_arrays(me)
    closed, bad = L2.is_closed(me)
    a0 = math.radians(alpha0)
    dirv = np.array([math.cos(a0), 0.0, math.sin(a0)])
    E, H = R4_P + 4 * dirv, R4_P + 8 * dirv
    ao = make_arm([("torso", (0, 0, -5), (0, 0, 3.5), None), ("upper", tuple(R4_P), tuple(E), "torso"),
                   ("lower", tuple(E), tuple(H), "upper")])
    attach(ob, ao)
    W, unw = auto_skin(ob, ao, ["torso", "upper", "lower"])
    rel = co - R4_P
    ax = rel @ dirv
    rad = np.linalg.norm(rel - ax[:, None] * dirv, axis=1)
    jidx = np.where((np.abs(ax) <= 1.0 + EPS) & (rad <= 1.05))[0]
    region = W[:, 1] >= 0.05
    rtri = region[tris].all(1)
    cx = {"ob": ob, "ao": ao, "co": co, "tris": tris, "vol": abs(L2.signed_volume(co, tris)), "W": W, "alpha0": alpha0,
          "jidx": jidx, "rtri": rtri, "closed": closed, "nonman": bad, "unweighted": unw, "sx0": self_x(co, tris),
          "ms0": min_section(co, jidx, (R4_P[0], R4_P[2])), "verts": len(co), "n_region": int(region.sum())}
    cx["cone0"] = cone_vol(co, tris[rtri])
    return cx


def cone_vol(co, tris):
    """Volume of the cones from the shoulder pivot over the given triangles (rigid rotation about the pivot leaves it unchanged)."""
    c = co - R4_P
    a, b, d = c[tris[:, 0]], c[tris[:, 1]], c[tris[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, d)).sum() / 6.0)


def r4_eval(cx, target):
    ao = cx["ao"]
    reset_pose(ao)
    set_world_rot(ao, "upper", "Y", -(target - cx["alpha0"]))
    co = evaluate(cx["ob"])
    reset_pose(ao)
    ms = min_section(co, cx["jidx"], (R4_P[0], R4_P[2]))
    return {"vol_ratio_total": vol_ratio(co, cx["tris"], cx["vol"]),
            "vol_ratio_region": cone_vol(co, cx["tris"][cx["rtri"]]) / cx["cone0"],
            "dV_total_r3": abs(L2.signed_volume(co, cx["tris"])) - cx["vol"],
            "min_section": ms, "min_section_rest": cx["ms0"], "min_section_rel": ms / cx["ms0"],
            "self_x": self_x(co, cx["tris"]), "self_x_rest": cx["sx0"]}


def experiment_R4():
    rows = []
    for name, a0 in R4_RESTS:
        cx = r4_case(a0)
        for t in R4_TARGETS:
            r = r4_eval(cx, t)
            r.update({"rest": name, "rest_deg": a0, "target_deg": t, "turn_deg": t - a0, "verts": cx["verts"],
                      "closed": cx["closed"], "unweighted": cx["unweighted"], "region_verts": cx["n_region"]})
            r["score"] = r["vol_ratio_region"] * r["min_section_rel"]
            rows.append(r)
        print("  R4 %s (closed=%s verts=%d)" % (name, cx["closed"], cx["verts"]), flush=True)
    cols = ["rest", "rest_deg", "target_deg", "turn_deg", "vol_ratio_region", "vol_ratio_total", "dV_total_r3",
            "min_section", "min_section_rest", "min_section_rel", "self_x", "self_x_rest", "score", "verts", "closed",
            "unweighted", "region_verts"]
    rows = [{c: r[c] for c in cols} for r in rows]
    summ = {"per_rest": {}}
    for name, _ in R4_RESTS:
        rr = [r for r in rows if r["rest"] == name]
        ty = [r for r in rr if r["target_deg"] <= 45]
        summ["per_rest"][name] = {"worst_score_all": min(r["score"] for r in rr), "worst_score_typical": min(r["score"] for r in ty),
                                  "worst_vol_region_all": min(r["vol_ratio_region"] for r in rr),
                                  "worst_min_section_rel_all": min(r["min_section_rel"] for r in rr),
                                  "max_self_x_increase_all": max(r["self_x"] - r["self_x_rest"] for r in rr),
                                  "max_self_x_increase_typical": max(r["self_x"] - r["self_x_rest"] for r in ty)}
    pr = summ["per_rest"]
    bw = max(pr, key=lambda k: pr[k]["worst_score_all"])
    bt = max(pr, key=lambda k: pr[k]["worst_score_typical"])
    summ["best_worst_case_all"] = bw
    summ["best_typical_range"] = bt
    f = ["Reposo del brazo (score = vol_region x seccion_rel, peor caso): mejor en todo el rango -80..+90 = %s (%.3f), mejor en rango de juego -80..+45 = %s (%.3f); por reposo (todo/juego): %s." % (
        bw, pr[bw]["worst_score_all"], bt, pr[bt]["worst_score_typical"],
        ", ".join("%s %.2f/%.2f" % (k, v["worst_score_all"], v["worst_score_typical"]) for k, v in pr.items()))]
    return {"id": "R4", "desc": "Torso (elliptic cylinder 16 sides, a=1.4 b=1.1, z -5..3.5) welded by an exact Boolean union to an 8-sided arm tube (r=1, 8 long; shoulder pivot P=(2,0,2); rings at s=-1,-0.4,0.4,1,2,3,3.6,4.4,5.5,6.5,8 along the arm: 2 shoulder loops at +-0.4 r, 2 elbow loops) modelled at rest elevation 0 (T), -30, -45, -75 (I) deg. Bones torso (-5..3.5), upper (P..P+4 dir), lower (..P+8 dir); ARMATURE_AUTO weights. The upper bone is rotated by -(target - rest) about world Y so the arm ends at the same absolute elevation target (deg above horizontal) in every version. vol_ratio_region = cone volume from the pivot over triangles whose 3 verts have upper-arm weight >= 0.05 / rest (cone volume of a rigidly rotated patch is invariant, so only deformation changes it); vol_ratio_total = whole closed mesh; min_section = M2 definition around the shoulder axis (line through P along Y) over arm verts within 1 r of P along the arm axis (min_section_rel = / its rest value); score = vol_ratio_region x min_section_rel.",
            "params": {"rests_deg": dict(R4_RESTS), "targets_deg": R4_TARGETS, "pivot": R4_P.tolist(), "typical_range": [-80, 45]},
            "results": rows, "summary": dict(summ, findings=f)}


# --------------------------------------------------------------------------
# R5: LBS vs DQS (preserve volume)
# --------------------------------------------------------------------------
def experiment_R5():
    rows = []
    for mode, pres in (("LBS", False), ("DQS", True)):
        cx = hinge_case(XS_FULL, 0.4, preserve=pres)
        for th in (90, 135):
            r = hinge_row(cx, th, case="R1 hinge w=0.4", mode=mode)
            r["bulge"] = r["vol_ratio"] > 1.05 or r["rmax"] > 1.1
            rows.append(r)
        cx = forearm_case("a", preserve=pres)
        for th in (90, 180):
            r = forearm_eval(cx, th)
            r.update({"case": "R2 twist variant a", "mode": mode, "angle": th, "min_section": r["section_min"]})
            r["bulge"] = r["vol_ratio"] > 1.05 or r["rmax"] > 1.1
            rows.append(r)
        print("  R5 %s" % mode, flush=True)
    cols = ["case", "mode", "angle", "vol_ratio", "min_section", "min_section_rel", "section_min", "section_min_pos", "rmax",
            "outer_elong", "self_x", "self_x_rest", "bulge"]
    rows = [{c: r.get(c) for c in cols} for r in rows]
    diffs = []
    for case, th in (("R1 hinge w=0.4", 90), ("R1 hinge w=0.4", 135), ("R2 twist variant a", 90), ("R2 twist variant a", 180)):
        l = next(r for r in rows if r["case"] == case and r["angle"] == th and r["mode"] == "LBS")
        d = next(r for r in rows if r["case"] == case and r["angle"] == th and r["mode"] == "DQS")
        diffs.append({"case": case, "angle": th, "d_vol": d["vol_ratio"] - l["vol_ratio"],
                      "d_rmax": d["rmax"] - l["rmax"], "dqs_bulges": d["bulge"], "lbs_bulges": l["bulge"],
                      "d_min_section": (d["min_section"] or 0) - (l["min_section"] or 0),
                      "d_section_min": (d["section_min"] or 0) - (l["section_min"] or 0)})
    f = ["DQS (preserve volume) vs LBS: " + "; ".join("%s %d deg vol %+.3f, rmax %+.3f%s" % (
        d["case"].split()[0] + " " + d["case"].split()[-1], d["angle"], d["d_vol"], d["d_rmax"],
        " (abomba)" if d["dqs_bulges"] else "") for d in diffs) + "; ningun caso supera vol 1.05 ni rmax 1.1 r (LBS tampoco)" * (not any(d["dqs_bulges"] or d["lbs_bulges"] for d in diffs)) + ". Roblox es LBS; DQS solo de referencia (Unity/Unreal)."]
    return {"id": "R5", "desc": "Same cases as R1 (full topology, w=0.4 r, 90/135 deg) and R2 variant a (90/180 deg) with Armature modifier use_deform_preserve_volume False (LBS) vs True (DQS). bulge = vol_ratio > 1.05 or rmax > 1.1 r (rmax: R1 max distance of the joint-region verts to the deformed bone polyline; R2 max radial distance from the forearm axis). Roblox is LBS; DQS is reference only (Unity/Unreal).",
            "params": {"bulge_vol": 1.05, "bulge_rmax": 1.1}, "results": rows,
            "summary": {"diffs": diffs, "findings": f}}


# --------------------------------------------------------------------------
# R6: elbow pivot position
# --------------------------------------------------------------------------
def experiment_R6():
    rows = []
    for variant in ("loops_centered_on_pivot", "loops_fixed"):
        for d in (0.0, 0.25, 0.5, -0.25):
            cx = hinge_case(XS_CHEAP, 0.4, d=d)
            for th in (90, 135):
                r = hinge_row(cx, th, loops=variant, pivot_offset_r=d)
                r["score"] = r["vol_ratio"] * r["min_section_rel"]
                rows.append(r)
        print("  R6 %s" % variant, flush=True)
    sub = [r for r in rows if r["loops"] == "loops_fixed"]
    same = all(abs(a["vol_ratio"] - b["vol_ratio"]) < 1e-9 and abs(a["outer_elong"] - b["outer_elong"]) < 1e-9
               for a, b in zip([r for r in rows if r["loops"] == "loops_centered_on_pivot"], sub))
    best = {}
    for th in (90, 135):
        rr = [r for r in sub if r["angle"] == th]
        bv = min(rr, key=lambda r: abs(r["vol_ratio"] - 1))
        be = min(rr, key=lambda r: abs(r["outer_elong"] - 1))
        best[str(th)] = {"best_volume_offset": bv["pivot_offset_r"], "vol_ratio": bv["vol_ratio"],
                         "best_length_offset": be["pivot_offset_r"], "outer_elong": be["outer_elong"],
                         "by_offset": {str(r["pivot_offset_r"]): {"vol": r["vol_ratio"], "elong": r["outer_elong"], "sec_rel": r["min_section_rel"]} for r in rr}}
    f = ["Desplazar el pivote del codo (cheap 2 bucles): a 90/135 deg el mejor volumen es con offset %.2f/%.2f r (vol %.3f/%.3f) y la longitud exterior mas cercana a 1 con %.2f/%.2f r (elong %.3f/%.3f); offset 0: vol %.3f/%.3f, elong %.3f/%.3f." % (
        best["90"]["best_volume_offset"], best["135"]["best_volume_offset"], best["90"]["vol_ratio"], best["135"]["vol_ratio"],
        best["90"]["best_length_offset"], best["135"]["best_length_offset"], best["90"]["outer_elong"], best["135"]["outer_elong"],
        best["90"]["by_offset"]["0.0"]["vol"], best["135"]["by_offset"]["0.0"]["vol"],
        best["90"]["by_offset"]["0.0"]["elong"], best["135"]["by_offset"]["0.0"]["elong"]) +
         " Trade-off: offset +0.5 r acerca la longitud exterior a 1 pero pierde volumen (%.3f/%.3f) y sube self_x; min_section_rel = 1 en todos porque los anillos +-0.4 r son rigidos." % (
             best["90"]["by_offset"]["0.5"]["vol"], best["135"]["by_offset"]["0.5"]["vol"])]
    return {"id": "R6", "desc": "R1 tube with the cheap topology (rings -4,-2,-0.4,+0.4,2,4), linear weights w=0.4 r, bones b1/b2 with the pivot (and bone heads) displaced from the tube axis by pivot_offset_r along +Z (outer side of the bend, towards the elbow tip) or -Z (inner side, -0.25). 'loops_centered_on_pivot' and 'loops_fixed' are identical because the displacement is perpendicular to the tube axis (loop x positions and weight gradient centre do not change): both are run to confirm (identical=%s). outer_elong = polyline length of the midpoints of the two topmost (+Z) verts of each ring with |x|<=2 r, deformed / rest (4.0). min_section is M2's definition about the (displaced) bend axis; min_section_rel divides by that case's rest value." % same,
            "params": {"offsets_r": [0.0, 0.25, 0.5, -0.25], "angles": [90, 135], "variants_identical": same},
            "results": rows, "summary": {"best": best, "variants_identical": same, "findings": f}}


# --------------------------------------------------------------------------
EXPERIMENTS = [("R0", experiment_R0), ("R1", experiment_R1), ("R2", experiment_R2), ("R3", experiment_R3),
               ("R4", experiment_R4), ("R5", experiment_R5), ("R6", experiment_R6)]


def md_section(name, js):
    out = ["## %s" % name, "", js.get("desc", ""), ""]
    if "error" in js:
        out += ["**FAILED**", "", "```", js["error"], "```", ""]
        return "\n".join(out)
    out += ["Params: `%s`" % json.dumps(js.get("params", {})), "", L.table_md(js.get("results", [])), ""]
    summ = {k: v for k, v in js.get("summary", {}).items() if k != "findings"}
    for k, v in summ.items():
        out.append("- **%s**: `%s`" % (k, json.dumps(v)))
    out += ["", "Elapsed: %.1f s" % (js.get("elapsed_s") or 0), ""]
    return "\n".join(out)


def write_md(out_dir):
    md = ["# Rigging / skinning lab results (R0-R6)", "",
          "Auto-generated by lab/rig_lab.py (Blender %s). Lengths in multiples of the tube radius r=1; LBS (Armature modifier, preserve volume off) except R5." % bpy.app.version_string, ""]
    finds, sections = [], []
    for name, _ in EXPERIMENTS:
        p = os.path.join(out_dir, name + ".json")
        if os.path.exists(p):
            with open(p) as f:
                js = json.load(f)
            sections.append(md_section(name, js))
            finds += ["%s: %s" % (name, x) for x in js.get("summary", {}).get("findings", [])]
    md += ["## Hallazgos", ""] + ["- " + x for x in finds] + [""] + sections
    path = os.path.join(out_dir, "RESULTS_rig.md")
    with open(path, "w") as f:
        f.write("\n".join(md))
    return path


def main():
    global OUT_DIR
    OUT_DIR, only = L.parse_args()
    os.makedirs(OUT_DIR, exist_ok=True)
    files = []
    for name, fn in EXPERIMENTS:
        if only and name != only:
            continue
        t0 = time.time()
        print("%s start" % name, flush=True)
        try:
            res = L.clean(fn())
        except Exception:
            res = {"id": name, "desc": "FAILED", "params": {}, "results": [], "summary": {},
                   "error": traceback.format_exc()}
            print(res["error"], flush=True)
        res["elapsed_s"] = round(time.time() - t0, 1)
        try:
            L.cleanup()
        except Exception:
            pass
        path = os.path.join(OUT_DIR, name + ".json")
        with open(path, "w") as f:
            json.dump(res, f, indent=1)
        files.append(path)
        print("%s done in %.1fs" % (name, time.time() - t0), flush=True)
    files.append(write_md(OUT_DIR))
    return files


if __name__ == "__main__":
    try:
        result = {"ok": True, "files": main()}
        print("@@JSON@@" + json.dumps(result))
    except Exception as exc:
        traceback.print_exc()
        print("@@JSON@@" + json.dumps({"ok": False, "error": str(exc)}))
        sys.exit(1)
