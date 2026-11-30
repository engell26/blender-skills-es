"""Build a Roblox R15 armature on a humanoid mesh, skin it for low poly (rigid rings) and optionally split it into 15 <Bone>_Geo pieces.

Usage:
  blender -b f.blend -P r15_rig.py -- --mesh Body [--joints-json j.json | --from-empties | --guess]
        [--bone-axis vertical|limb] [--weights rigid|gradient|auto] [--blend-width 0.4] [--split] [--cap] [--apply]
  blender -b --factory-startup -P r15_rig.py -- --demo
Python: import r15_rig; r15_rig.run(mesh="Body", joints_json={...}, weights="rigid", blend_width=0.4, split=True)

SKELETON (Roblox R15 doc): Root > HumanoidRootNode > LowerTorso > UpperTorso > Head; UpperTorso > {Left,Right}UpperArm > LowerArm > Hand;
LowerTorso > {Left,Right}UpperLeg > LowerLeg > Foot. Meshes are named <Bone>_Geo (15, none for Root/HumanoidRootNode).
The character faces -Y in Blender, so Left = +X.

1 JOINTS (bone heads, world space). Preference order: joints_json (dict name -> [x,y,z], or JSON string / file path; `joints` is the same
  dict) > empties named like the joints (from_empties) > guess. Names: LowerTorso (hip centre), UpperTorso (waist), Head (neck),
  Left/RightUpperArm (shoulder), LowerArm (elbow), Hand (wrist), UpperLeg (hip), LowerLeg (knee), Foot (ankle); optional tips HeadTop,
  Left/RightHandTip, Left/RightToe. A missing side is mirrored in X about the centre. Missing tips: HeadTop = mesh z max, HandTip = wrist +
  0.4 x forearm, Toe = ankle 0.1 H forward (-Y) (the extension of the shin would go under the floor).
  GUESS (humanoid in A/T/I; z as fraction of the height H above z_min): ankle 0.05, knee 0.28, hip 0.52, waist 0.60, shoulder 0.81, neck 0.855;
  hips at x=+-0.06 H, shoulders at +-0.12 H; arm segments 0.19/0.16/0.08 H; arm angle below the horizontal = acos((W/2 - 0.12 H)/(0.43 H)) with W
  the bbox width (T when the arms span the bbox, I when W is the body width); toe 0.09 H forward. Always INFO [regla 4]: review the pivots.
  Root = (cx, cy, 0) when the character stands on z = 0 (z_min within +-5 % of the height of 0), else (cx, cy, z_min) with an INFO; HumanoidRootNode = head of LowerTorso. Whether Studio wants Root somewhere else
  cannot be checked here: verify the import in Studio.
2 ORIENTATION. vertical (default, the one verified in Studio): every bone head->+Z, roll 0, length 0.1 H. limb: tail at the child head
  (hands/head/feet use their tips), roll aligning local X with world X (flexion of elbow and knee about X; bones parallel to X fall back to
  Z up). Scale 1, no object rotation, use_deform True except Root and HumanoidRootNode.
3 WEIGHTS. rigid: each vertex goes to ONE bone, then a linear gradient of half-width blend_width x r (r = local radius, 85th-percentile distance of the
  vertices of the bone to its segment) is laid around the chain pivots waist/elbow/wrist/knee (lab R1: with 2 loops at +-0.4 r the rigid rings
  w <= 0.4 r give section 0.55 vs 0.41-0.47 of Bone Heat; at blend 0 the ring on a pivot gets 0.5/0.5). Neck, shoulders, hips and ankles stay
  a hard cut (separate parts in R15). gradient: same with blend_width 1.2 by default and ALL joints blended (dense meshes; the smallest w
  without self-intersection at 90 deg in the lab). auto: parent_set ARMATURE_AUTO. Always afterwards: none in Root/HumanoidRootNode, top-4
  renormalised (numpy, not vertex_group_limit_total), sum 1.
  ASSIGNMENT HEURISTIC (rigid/gradient). Segment of a bone = head -> head of the child (tip). (a) Central chain (hip->neck axis n): vertices
  with (v-neck).n >= 0 -> Head, (v-waist).n >= 0 -> UpperTorso, else LowerTorso (horizontal planes for an upright body). (b) Limbs claim vertices
  first: a vertex is claimed by the limb segment that minimises d/r among the VALID segments: slab 0 <= t < L along the segment (the first
  segment of a limb accepts t >= -0.5 r, the last one has no end; a child segment is valid only once the parent is past its end plane (t_parent > L_parent), so the
  joint plane is perpendicular to the parent and the heel under the ankle goes to the child) and d <= 1.25 r (capsule of the limb, 'inside the limb cylinder'; 2.0 r for hand/foot, which are not round). Arms are
  also gated by the distance to the body axis (>= 0.6 x the shoulder offset) so the chest never goes to the arm. (c) Radii are iterated 6
  times (r starts at 0.15 L with k=4, then the 85th percentile of d of the claimed vertices: a tube gives r, a box foot its half-width). Not claimed -> the torso rule of (a).
4 SPLIT (split=True): every face goes to the dominant bone of its vertices (sum of weights; ties go to the parent). The vertices of the
  frontier are duplicated in both pieces with IDENTICAL position and weights (they stay welded when deformed). A piece is capped only with
  cap=True and only if the source was closed: each boundary loop is filled with an n-gon triangulated (inside the body). UVs and materials
  are copied; every piece is parented to the armature, has an Armature modifier and the source is hidden and renamed <name>_source (it keeps
  the weights).
5 OUTPUT: JSON with joints, bones (head/tail/roll), pieces and tris, weight statistics and verdict (ERROR|WARN|INFO [regla N] text).
  apply=True saves the .blend (needs a path on disk).
"""
import json
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, kdtree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bpyx as bx  # noqa: E402

ARM_NAME = "R15_Rig"
HIER = [("Root", None), ("HumanoidRootNode", "Root"), ("LowerTorso", "HumanoidRootNode"),
        ("UpperTorso", "LowerTorso"), ("Head", "UpperTorso")]
for _s in ("Left", "Right"):
    HIER += [(_s + "UpperArm", "UpperTorso"), (_s + "LowerArm", _s + "UpperArm"), (_s + "Hand", _s + "LowerArm"),
             (_s + "UpperLeg", "LowerTorso"), (_s + "LowerLeg", _s + "UpperLeg"), (_s + "Foot", _s + "LowerLeg")]
PARENT = dict(HIER)
ALL_BONES = [n for n, _ in HIER]
SKIN = ALL_BONES[2:]                      # the 15 deform bones
SKIN_IDX = {n: i for i, n in enumerate(SKIN)}
NONDEFORM = ("Root", "HumanoidRootNode")
END = {"LowerTorso": "UpperTorso", "UpperTorso": "Head", "Head": "HeadTop"}
for _s in ("Left", "Right"):
    END.update({_s + "UpperArm": _s + "LowerArm", _s + "LowerArm": _s + "Hand", _s + "Hand": _s + "HandTip",
                _s + "UpperLeg": _s + "LowerLeg", _s + "LowerLeg": _s + "Foot", _s + "Foot": _s + "Toe"})
TIPS = ["HeadTop", "LeftHandTip", "RightHandTip", "LeftToe", "RightToe"]
CHAINS = [[s + "UpperArm", s + "LowerArm", s + "Hand"] for s in ("Left", "Right")] + \
         [[s + "UpperLeg", s + "LowerLeg", s + "Foot"] for s in ("Left", "Right")]
# joints (parent, child) that get the gradient in rigid mode: chain joints inside a continuous tube
RIGID_BLEND = {("LowerTorso", "UpperTorso")} | {(s + a, s + b) for s in ("Left", "Right")
                                                 for a, b in (("UpperArm", "LowerArm"), ("LowerArm", "Hand"),
                                                              ("UpperLeg", "LowerLeg"))}
K_CLAIM = 1.25
GAP_TOL = 0.02        # of H: radius used to pair open joint rings for the ROM gap measure


def mirror_name(n):
    return n.replace("Left", "@").replace("Right", "Left").replace("@", "Right") if ("Left" in n or "Right" in n) else n


def unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v


# --------------------------------------------------------------------------- mesh helpers
def world_verts(ob):
    me = ob.data
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    M = np.array(ob.matrix_world)
    return co @ M[:3, :3].T + M[:3, 3]


def mesh_faces(me):
    return [tuple(p.vertices) for p in me.polygons]


def boundary_edges(faces):
    """Undirected edges used by exactly one face -> array (k,2)."""
    e = []
    for f in faces:
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]
            e.append((a, b) if a < b else (b, a))
    if not e:
        return np.zeros((0, 2), dtype=np.int64)
    e = np.array(e, dtype=np.int64)
    u, c = np.unique(e, axis=0, return_counts=True)
    return u[c == 1]


def weights_matrix(ob):
    """(n, 17) weights by ALL_BONES column (every vertex-group entry, even 0) + list of foreign group names."""
    me = ob.data
    M = np.zeros((len(me.vertices), len(ALL_BONES)))
    col = {}
    foreign = set()
    names = [g.name for g in ob.vertex_groups]
    for gi, nm in enumerate(names):
        if nm in ALL_BONES:
            col[gi] = ALL_BONES.index(nm)
        else:
            foreign.add(nm)
    for v in me.vertices:
        for g in v.groups:
            c = col.get(g.group)
            if c is not None:
                M[v.index, c] += g.weight
    return M, sorted(foreign)


def set_weights(ob, W, cols=SKIN):
    """Write W (n, len(cols)) into vertex groups named cols (drops existing groups of those names)."""
    for nm in list(cols):
        g = ob.vertex_groups.get(nm)
        if g:
            ob.vertex_groups.remove(g)
    for j, nm in enumerate(cols):
        w = W[:, j]
        idx = np.nonzero(w > 1e-6)[0]
        if len(idx) == 0:
            continue
        vg = ob.vertex_groups.new(name=nm)
        for i in idx:
            vg.add([int(i)], float(w[i]), "REPLACE")


def limit_normalize(W, k=4):
    """Top-k per vertex renormalised to sum 1 (numpy; no vertex_group_limit_total)."""
    W = np.clip(W, 0.0, None).copy()
    W[W < 1e-5] = 0.0
    if W.shape[1] > k:
        idx = np.argpartition(-W, k - 1, axis=1)[:, :k]
        keep = np.zeros_like(W, dtype=bool)
        np.put_along_axis(keep, idx, True, axis=1)
        W[~keep] = 0.0
    s = W.sum(1, keepdims=True)
    s[s < 1e-12] = 1.0
    return W / s


# --------------------------------------------------------------------------- joints
def parse_joints(j):
    if j is None:
        return {}
    if isinstance(j, str):
        j = json.load(open(j)) if os.path.isfile(j) else json.loads(j)
    return {k: np.asarray(v, dtype=float) for k, v in dict(j).items()}


def guess_joints(V):
    """Humanoid joints from fractions of the bbox (see module docstring)."""
    mn, mx = V.min(0), V.max(0)
    H = mx[2] - mn[2]
    cx, cy = (mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2
    z = lambda f: mn[2] + f * H  # noqa: E731
    J = {"LowerTorso": np.array([cx, cy, z(0.52)]), "UpperTorso": np.array([cx, cy, z(0.60)]),
         "Head": np.array([cx, cy, z(0.855)])}
    reach = np.clip((((mx[0] - mn[0]) / 2) - 0.12 * H) / (0.43 * H), 0.0, 1.0)
    ang = math.acos(reach)
    for sgn, s in ((1, "Left"), (-1, "Right")):
        S = np.array([cx + sgn * 0.12 * H, cy, z(0.81)])
        d = np.array([sgn * math.cos(ang), 0.0, -math.sin(ang)])
        J[s + "UpperArm"] = S
        J[s + "LowerArm"] = S + 0.19 * H * d
        J[s + "Hand"] = S + 0.35 * H * d
        J[s + "HandTip"] = S + 0.43 * H * d
        J[s + "UpperLeg"] = np.array([cx + sgn * 0.06 * H, cy, z(0.52)])
        J[s + "LowerLeg"] = np.array([cx + sgn * 0.06 * H, cy, z(0.28)])
        J[s + "Foot"] = np.array([cx + sgn * 0.06 * H, cy, z(0.05)])
        J[s + "Toe"] = np.array([cx + sgn * 0.06 * H, cy - 0.09 * H, z(0.02)])
    return J


def empties_joints():
    out = {}
    bpy.context.view_layer.update()
    for n in SKIN + TIPS:
        o = bpy.data.objects.get(n)
        if o is not None and o.type == "EMPTY":
            out[n] = np.array(o.matrix_world.translation, dtype=float)
    return out


def resolve_joints(V, joints, joints_json, from_empties, guess):
    """Returns (J, H, floor, centre, notes). Sources are merged in order of preference; a missing side is mirrored."""
    J, src = {}, {}
    for label, d in (("json", {**parse_joints(joints), **parse_joints(joints_json)}),
                     ("empties", empties_joints() if from_empties else {}),
                     ("guess", guess_joints(V) if guess else {})):
        for k, v in d.items():
            if k not in J:
                J[k] = v
                src[k] = label
    pairs = [(J[n][0] + J[mirror_name(n)][0]) / 2 for n in J if n.startswith("Left") and mirror_name(n) in J]
    cx = float(np.mean(pairs)) if pairs else float((V[:, 0].min() + V[:, 0].max()) / 2)
    for n in SKIN + TIPS:
        m = mirror_name(n)
        if n not in J and m != n and m in J:
            J[n] = np.array([2 * cx - J[m][0], J[m][1], J[m][2]])
            src[n] = "mirror"
    missing = [n for n in SKIN if n not in J]
    if missing:
        raise ValueError(f"faltan articulaciones {missing}: pasa joints_json, from_empties o guess")
    zmin, zmax = float(V[:, 2].min()), float(V[:, 2].max())
    H = zmax - zmin
    est = []
    if "HeadTop" not in J:
        J["HeadTop"] = np.array([J["Head"][0], J["Head"][1], zmax]); est.append("HeadTop")
    for s in ("Left", "Right"):
        if s + "HandTip" not in J:
            J[s + "HandTip"] = J[s + "Hand"] + 0.4 * (J[s + "Hand"] - J[s + "LowerArm"]); est.append(s + "HandTip")
        if s + "Toe" not in J:
            J[s + "Toe"] = J[s + "Foot"] + np.array([0.0, -0.1 * H, 0.0]); est.append(s + "Toe")
    cy = float((V[:, 1].min() + V[:, 1].max()) / 2)
    on_floor = abs(zmin) <= 0.05 * H
    root_z = 0.0 if on_floor else zmin
    return J, H, root_z, (cx, cy), {"source": src, "tips_estimated": est, "root_on_world_floor": on_floor, "z_min": zmin}


# --------------------------------------------------------------------------- armature
def make_armature(J, H, floor, centre, bone_axis, collection):
    old = bpy.data.objects.get(ARM_NAME)
    if old is not None:
        bpy.data.objects.remove(old)
    ad = bpy.data.armatures.new(ARM_NAME)
    arm = bpy.data.objects.new(ARM_NAME, ad)
    collection.objects.link(arm)
    bx.object_mode()
    bx.select_only([arm])
    bpy.ops.object.mode_set(mode="EDIT")
    heads = {"Root": np.array([centre[0], centre[1], floor]), "HumanoidRootNode": J["LowerTorso"].copy()}
    heads.update({n: J[n] for n in SKIN})
    eps = 1e-4 * H
    rolls = {}
    ebs = ad.edit_bones
    for name, parent in HIER:
        h = heads[name]
        t = h + np.array([0.0, 0.0, 0.1 * H])
        if bone_axis == "limb":
            if name == "Root":
                t = heads["HumanoidRootNode"]
            elif name != "HumanoidRootNode":
                t = J[END[name]]
            if np.linalg.norm(t - h) < eps:
                t = h + np.array([0.0, 0.0, 0.1 * H])
        eb = ebs.new(name)
        eb.head, eb.tail = Vector(h), Vector(t)
        if bone_axis == "limb":
            d = unit(t - h)
            ax = np.cross([1.0, 0.0, 0.0], d)
            if np.linalg.norm(ax) < 1e-3:
                ax = np.array([0.0, 0.0, 1.0])
            eb.align_roll(Vector(ax))
        else:
            eb.roll = 0.0
        eb.use_deform = name not in NONDEFORM
        if parent:
            eb.parent = ebs[parent]
            eb.use_connect = False
        rolls[name] = eb.roll
    bpy.ops.object.mode_set(mode="OBJECT")
    info = []
    for name in ALL_BONES:
        b = ad.bones[name]
        info.append({"name": name, "parent": PARENT[name], "head": bx.r(b.head_local), "tail": bx.r(b.tail_local),
                     "roll_deg": round(math.degrees(rolls[name]), 3), "deform": b.use_deform,
                     "x_axis": bx.r(b.matrix_local.to_3x3() @ Vector((1, 0, 0)))})
    return arm, info


# --------------------------------------------------------------------------- weights
def segments(J):
    return {b: (np.asarray(J[b], float), np.asarray(J[END[b]], float)) for b in SKIN}


def _seg_coords(V, p, q):
    L = float(np.linalg.norm(q - p))
    u = (q - p) / max(L, 1e-12)
    w = V - p
    t = w @ u
    d = np.linalg.norm(w - np.clip(t, 0, L)[:, None] * u, axis=1)
    return t, d, L, u


def assign_primary(V, seg, H, ties=None):
    """One bone per vertex (index into SKIN) + radius per bone (see module docstring, WEIGHTS).
    Symmetry: a vertex on the mirror plane (|x - cx| < 1e-5 H) valid for BOTH mirror limbs with the same cost goes to their common parent
    bone (LowerTorso / UpperTorso); when there is no common parent it stays with one of them and `ties` (dict vertex -> (bone_a, bone_b),
    SKIN indices) asks compute_weights for a 0.5/0.5 split."""
    n = len(V)
    hip, waist, neck = seg["LowerTorso"][0], seg["UpperTorso"][0], seg["Head"][0]
    nax = unit(neck - hip)
    base = np.where((V - neck) @ nax >= 0, SKIN_IDX["Head"],
                    np.where((V - waist) @ nax >= 0, SKIN_IDX["UpperTorso"], SKIN_IDX["LowerTorso"]))
    rel = V - hip
    axd = np.linalg.norm(rel - np.outer(rel @ nax, nax), axis=1)
    Ls = {b: float(np.linalg.norm(seg[b][1] - seg[b][0])) for b in SKIN}
    r = {b: max(0.15 * Ls[b], 1e-3 * H) for b in SKIN}
    eps = 1e-4 * H
    prim = base.copy()
    cx = 0.5 * (seg["LeftUpperLeg"][0][0] + seg["RightUpperLeg"][0][0])
    centred = np.abs(V[:, 0] - cx) < 1e-5 * H
    for it in range(6):
        k = 4.0 if it == 0 else K_CLAIM
        best = np.full(n, np.inf)
        claim = np.full(n, -1)
        costs = {}
        for chain in CHAINS:
            sh_off = np.linalg.norm((seg[chain[0]][0] - hip) - ((seg[chain[0]][0] - hip) @ nax) * nax)
            tprev, Lprev = None, None
            for i, b in enumerate(chain):
                t, d, L, _ = _seg_coords(V, *seg[b])
                if i == 0:
                    ok = t >= -0.75 * r[b]
                    if "Arm" in b:
                        ok &= axd >= 0.6 * sh_off
                else:
                    ok = tprev > Lprev + eps
                if i < len(chain) - 1:
                    ok &= t < L + eps
                ok &= d <= (k * 1.6 if i == len(chain) - 1 else k) * r[b]
                cost = np.where(ok, d / r[b], np.inf)
                costs[b] = cost
                upd = cost < best
                best[upd], claim[upd] = cost[upd], SKIN_IDX[b]
                tprev, Lprev = t, L
        prim = np.where(claim >= 0, claim, base)
        tie_now = {}
        for i in np.where(centred & (claim >= 0))[0]:
            b = SKIN[claim[i]]
            mb = mirror_name(b)
            if mb == b or mb not in costs:
                continue
            ca, cm = costs[b][i], costs[mb][i]
            if not np.isfinite(cm) or abs(ca - cm) > 1e-3 * max(ca, 1e-9):
                continue
            if PARENT[b] == PARENT[mb] and PARENT[b] in SKIN_IDX:
                prim[i] = SKIN_IDX[PARENT[b]]
            else:
                tie_now[int(i)] = (SKIN_IDX[b], SKIN_IDX[mb])
        if ties is not None:
            ties.clear()
            ties.update(tie_now)
        for b in SKIN:
            m = prim == SKIN_IDX[b]
            if m.sum() < 3:
                continue
            t, d, L, _ = _seg_coords(V[m], *seg[b])
            inside = (t >= 0) & (t <= L) if b not in ("LowerTorso", "UpperTorso", "Head", "LeftHand", "RightHand", "LeftFoot", "RightFoot") else np.ones(len(t), bool)
            if inside.sum() >= 3:
                r[b] = max(float(np.percentile(d[inside], 85)), 1e-3 * H)
    return prim, r


def compute_weights(V, J, H, mode, blend_width):
    """(W (n,15), diagnostics) for rigid/gradient."""
    seg = segments(J)
    ties = {}
    prim, r = assign_primary(V, seg, H, ties)
    n = len(V)
    W = np.zeros((n, len(SKIN)))
    W[np.arange(n), prim] = 1.0
    if mode == "gradient" and blend_width <= 0:
        blend_width = 1.2
    eps = 1e-6 * H
    nblend = 0
    for cb in SKIN:
        pb = PARENT[cb]
        if pb in NONDEFORM:
            continue
        if mode == "rigid" and (pb, cb) not in RIGID_BLEND:
            continue
        P = seg[cb][0]
        up, uc = unit(seg[pb][1] - seg[pb][0]), unit(seg[cb][1] - seg[cb][0])
        torso_parent = pb in ("LowerTorso", "UpperTorso")
        a = uc if torso_parent else unit(up + uc)
        r_ref = max(r[pb], r[cb]) if (cb in ("UpperTorso", "Head")) else r[cb]
        rel = V - P
        s = rel @ a
        rad = np.linalg.norm(rel - np.outer(s, a), axis=1)
        h = blend_width * min(r[pb], r[cb]) if not torso_parent else blend_width * r_ref
        if cb in ("LeftUpperArm", "RightUpperArm", "LeftUpperLeg", "RightUpperLeg", "Head"):
            h = blend_width * r[cb]
        m = ((prim == SKIN_IDX[pb]) | (prim == SKIN_IDX[cb])) & (rad <= 1.5 * r_ref)
        if h > eps:
            m &= np.abs(s) < h
            wc = np.clip(0.5 + s / (2 * h), 0, 1)
        else:
            m &= np.abs(s) <= eps
            wc = np.full(n, 0.5)
        W[m, :] = 0.0
        W[m, SKIN_IDX[pb]] = 1 - wc[m]
        W[m, SKIN_IDX[cb]] = wc[m]
        nblend += int(m.sum())
    for i, (a, b) in ties.items():          # on the mirror plane, no common parent: shared 0.5/0.5 between the two mirror bones
        W[i, :] = 0.0
        W[i, a] = W[i, b] = 0.5
    return W, {"radius": {b: round(float(r[b]), 5) for b in SKIN}, "blended_verts": nblend, "blend_width": blend_width, "mirror_ties": len(ties),
               "primary": prim}


def weight_stats(objs):
    mx, unw, bad_sum, root_w, gt4 = 0, 0, 0, 0, 0
    for ob in objs:
        M, _ = weights_matrix(ob)
        inf = (M > 0.001).sum(1)
        mx = max(mx, int(inf.max()) if len(inf) else 0)
        gt4 += int((inf > 4).sum())
        unw += int((M.sum(1) <= 1e-9).sum())
        s = M.sum(1)
        bad_sum += int((np.abs(s - 1.0) > 1e-3).sum() - (s <= 1e-9).sum())
        root_w += int((M[:, :2] > 1e-6).any(1).sum())
    return {"max_influences": mx, "verts_gt4": gt4, "verts_unweighted": unw, "verts_sum_off": bad_sum, "verts_root_weight": root_w}


# --------------------------------------------------------------------------- split
def _fill_caps(me):
    bm = bmesh.new()
    bm.from_mesh(me)
    be = [e for e in bm.edges if len(e.link_faces) == 1]
    seen, comps = set(), []
    for e in be:
        if e.index in seen:
            continue
        stack, comp = [e], []
        seen.add(e.index)
        while stack:
            x = stack.pop()
            comp.append(x)
            for v in x.verts:
                for y in v.link_edges:
                    if len(y.link_faces) == 1 and y.index not in seen:
                        seen.add(y.index)
                        stack.append(y)
        comps.append(comp)
    nfill = 0
    for comp in comps:
        res = bmesh.ops.holes_fill(bm, edges=comp, sides=len(comp))
        fs = res["faces"]
        if fs:
            bmesh.ops.triangulate(bm, faces=fs)
            nfill += 1
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    return nfill


def split_mesh(src, arm, W, cap):
    """Split src into <Bone>_Geo objects. W (n,15) are the (already limited) weights of src vertices."""
    me = src.data
    faces = mesh_faces(me)
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    src_closed = len(boundary_edges(faces)) == 0
    dom = []
    for f in faces:                      # dominant bone; ties (within 1e-6) go to the lowest index = the parent
        sc = W[list(f)].sum(0)
        dom.append(int(np.nonzero(sc >= sc.max() - 1e-6)[0][0]))
    dom = np.array(dom)
    mat_idx = [p.material_index for p in me.polygons]
    smooth = [p.use_smooth for p in me.polygons]
    uvs = {}
    for uv in me.uv_layers:
        a = np.empty(len(me.loops) * 2)
        uv.data.foreach_get("vector", a)
        uvs[uv.name] = a.reshape(-1, 2)
    loop_start = [p.loop_start for p in me.polygons]
    coll = src.users_collection[0] if src.users_collection else bpy.context.scene.collection
    pieces, info = [], {}
    M = src.matrix_world.copy()
    for bi, bone in enumerate(SKIN):
        fi = np.nonzero(dom == bi)[0]
        if len(fi) == 0:
            continue
        used = sorted({v for i in fi for v in faces[i]})
        remap = {v: k for k, v in enumerate(used)}
        pme = bpy.data.meshes.new(bone + "_Geo")
        pme.from_pydata([tuple(co[v]) for v in used], [], [[remap[v] for v in faces[i]] for i in fi])
        for m in me.materials:
            pme.materials.append(m)
        pme.polygons.foreach_set("material_index", [mat_idx[i] for i in fi])
        try:
            pme.polygons.foreach_set("use_smooth", [smooth[i] for i in fi])
        except Exception:
            pass
        for nm, arr in uvs.items():
            lid = [loop_start[i] + k for i in fi for k in range(len(faces[i]))]
            layer = pme.uv_layers.new(name=nm)
            layer.data.foreach_set("vector", arr[lid].ravel())
        capped = 0
        if cap and src_closed and len(boundary_edges(mesh_faces(pme))) > 0:
            capped = _fill_caps(pme)
        pme.update()
        ob = bpy.data.objects.new(bone + "_Geo", pme)
        coll.objects.link(ob)
        ob.matrix_world = M
        ob.parent = arm
        ob.matrix_parent_inverse = arm.matrix_world.inverted()
        md = ob.modifiers.new("Armature", "ARMATURE")
        md.object = arm
        Wp = W[used]
        cols = [j for j in range(len(SKIN)) if (Wp[:, j] > 1e-6).any()]
        for j in cols:
            vg = ob.vertex_groups.new(name=SKIN[j])
            for k in np.nonzero(Wp[:, j] > 1e-6)[0]:
                vg.add([int(k)], float(Wp[k, j]), "REPLACE")
        pme.calc_loop_triangles()
        pieces.append(ob)
        info[bone] = {"object": ob.name, "verts": len(pme.vertices), "tris": len(pme.loop_triangles), "caps": capped}
    for md in [m for m in src.modifiers if m.type == "ARMATURE"]:
        src.modifiers.remove(md)
    src.name = src.name + "_source"
    src.hide_set(True)
    src.hide_render = True
    return pieces, info, src_closed


# --------------------------------------------------------------------------- joints between pieces (shared with rig_audit)
def joint_report(pieces, H, tol_rel=1e-4):
    """Open joint rings between *_Geo pieces: coincident boundary vertices (<= tol_rel x H) of different pieces.
    Returns dict: pairs {(A,B): {rings, matched, wdiff}}, unpaired {piece: n}, near (list for the ROM gap), boundary counts."""
    tol = tol_rel * H
    data = {}
    for ob in pieces:
        nm = ob.name[:-4] if ob.name.endswith("_Geo") else ob.name
        faces = mesh_faces(ob.data)
        be = boundary_edges(faces)
        bv = sorted(set(be.ravel().tolist()))
        Wm, _ = weights_matrix(ob)
        data[nm] = {"ob": ob, "V": world_verts(ob), "be": be, "bv": bv, "W": Wm}
    ent = [(nm, v) for nm, d in data.items() for v in d["bv"]]
    out = {"pairs": {}, "unpaired": {}, "boundary": {nm: len(d["bv"]) for nm, d in data.items()}, "near": [], "pieces": data}
    if not ent:
        return out
    kd = kdtree.KDTree(len(ent))
    for i, (nm, v) in enumerate(ent):
        kd.insert(Vector(data[nm]["V"][v]), i)
    kd.balance()
    match = {}
    for i, (nm, v) in enumerate(ent):
        p = Vector(data[nm]["V"][v])
        best = None
        for (_, j, dist) in kd.find_range(p, GAP_TOL * H):
            nm2, v2 = ent[j]
            if nm2 == nm:
                continue
            if best is None or dist < best[1]:
                best = (j, dist)
            if dist <= tol:
                match.setdefault((nm, nm2), []).append((v, v2))
        if best is not None:
            out["near"].append((nm, v, ent[best[0]][0], ent[best[0]][1]))
    paired = {}
    for (a, b), lst in match.items():
        paired.setdefault(a, set()).update(v for v, _ in lst)
    for nm, d in data.items():
        out["unpaired"][nm] = len(set(d["bv"]) - paired.get(nm, set()))
    for (a, b), lst in match.items():
        if a > b:
            continue
        pa = {v for v, _ in lst}
        parent = {v: v for v in pa}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        for e0, e1 in data[a]["be"]:
            if e0 in pa and e1 in pa:
                parent[find(int(e0))] = find(int(e1))
        rings = len({find(v) for v in pa})
        wd = max(float(np.abs(data[a]["W"][v] - data[b]["W"][v2]).max()) for v, v2 in lst)
        out["pairs"][(a, b)] = {"rings": rings, "matched": len(lst), "wdiff": wd}
    return out


def arm_angle_deg(J):
    """Mean angle of shoulder->wrist below the horizontal (deg; > 0 hanging)."""
    angs = []
    for s in ("Left", "Right"):
        v = np.asarray(J[s + "Hand"]) - np.asarray(J[s + "UpperArm"])
        angs.append(math.degrees(math.atan2(-v[2], math.hypot(v[0], v[1]))))
    return float(np.mean(angs))


def classify_rest(ang):
    if ang < 15:
        return "T"
    if ang <= 55:
        return "A"
    return "I" if ang > 60 else "A/I"


# --------------------------------------------------------------------------- run
def _resolve_mesh(mesh):
    if isinstance(mesh, bpy.types.Object):
        return mesh
    if mesh:
        if mesh not in bpy.data.objects:
            raise KeyError(f"objeto no encontrado: {mesh}")
        return bpy.data.objects[mesh]
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    sel = [o for o in meshes if o.select_get()]
    if len(sel) == 1:
        return sel[0]
    if len(meshes) == 1:
        return meshes[0]
    raise ValueError("indica mesh=<nombre>: hay varias mallas y ninguna sola seleccionada")


def run(mesh=None, joints=None, joints_json=None, from_empties=False, guess=False, bone_axis="vertical",
        weights="rigid", blend_width=0.0, split=False, apply=False, demo=None, cap=False):
    if demo is not None:
        return _demo(demo if isinstance(demo, str) else "clean")
    if bone_axis not in ("vertical", "limb"):
        raise ValueError("bone_axis debe ser vertical o limb")
    if weights not in ("rigid", "gradient", "auto"):
        raise ValueError("weights debe ser rigid, gradient o auto")
    bx.object_mode()
    src = _resolve_mesh(mesh)
    V = world_verts(src)
    J, H, floor, centre, notes = resolve_joints(V, joints, joints_json, from_empties, guess)
    coll = src.users_collection[0] if src.users_collection else bpy.context.scene.collection
    arm, binfo = make_armature(J, H, floor, centre, bone_axis, coll)
    verdict = []
    out = {"ok": True, "mesh": src.name, "armature": arm.name, "height": round(H, 5), "bone_axis": bone_axis, "weights": weights,
           "joints": {k: bx.r(v) for k, v in J.items()}, "joint_sources": notes["source"], "bones": binfo}
    if guess and any(v == "guess" for v in notes["source"].values()):
        verdict.append("INFO [regla 4] pivotes estimados por fracciones del bounding box: revisa los pivotes (codos, rodillas, hombros) "
                       "antes de confiar en las deformaciones")
    if notes["tips_estimated"]:
        verdict.append("INFO [regla 2] puntas estimadas: %s" % ", ".join(notes["tips_estimated"]))
    ang = arm_angle_deg(J)
    rest = classify_rest(ang)
    out["rest_pose"] = {"arm_angle_deg": round(ang, 1), "class": rest}
    verdict.append("%s [regla 3] reposo %s: brazo %.1f deg bajo la horizontal%s" % (
        "WARN" if rest == "I" else "INFO", rest, ang, " (I deforma peor: usa A30 o T)" if rest == "I" else ""))
    verdict.append("INFO [regla 2] orientacion %s: escala 1, sin rotacion de objeto, use_deform False en Root y HumanoidRootNode" % bone_axis)
    if notes["root_on_world_floor"]:
        verdict.append("INFO [regla 10] Root en (%.3f, %.3f, 0) = suelo del mundo (el personaje apoya en z = 0, z_min %.4f); comprueba en Studio el import" %
                       (centre[0], centre[1], notes["z_min"]))
    else:
        verdict.append("INFO [regla 10] Root en (%.3f, %.3f, %.3f) = z_min de la malla (el personaje NO apoya en z = 0, fuera de +-5%% de la altura); "
                       "comprueba en Studio el import" % (centre[0], centre[1], floor))

    # weights
    diag = {}
    if weights == "auto":
        bx.select_only([src, arm], active=arm)
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")
        M, _ = weights_matrix(src)
        W = limit_normalize(M[:, 2:])
    else:
        W, diag = compute_weights(V, J, H, weights, blend_width)
        W = limit_normalize(W)
    set_weights(src, W)
    for nm in NONDEFORM:
        g = src.vertex_groups.get(nm)
        if g:
            src.vertex_groups.remove(g)
    if weights != "auto":
        src.parent = arm
        src.matrix_parent_inverse = arm.matrix_world.inverted()
        if not any(m.type == "ARMATURE" and m.object == arm for m in src.modifiers):
            md = src.modifiers.new("Armature", "ARMATURE")
            md.object = arm
    out["weight_diag"] = {k: v for k, v in diag.items() if k != "primary"}
    out["_primary"] = diag.get("primary")
    verdict.append("INFO [regla 5] pesos %s%s: %s" % (weights, " blend_width=%s" % diag.get("blend_width") if diag else "",
                   "top-4 renormalizado, ninguno en Root/HumanoidRootNode"))

    objs = [src]
    pieces_info = {}
    if split:
        pieces, pieces_info, closed = split_mesh(src, arm, W, cap)
        objs = pieces
        out["source"] = src.name
        out["source_closed"] = closed
        if len(pieces) < 15:
            miss = [b for b in SKIN if b not in pieces_info]
            verdict.append("ERROR [regla 1] solo %d de 15 piezas: faltan %s (ningun triangulo domina en ese hueso)" % (len(pieces), miss))
        else:
            verdict.append("INFO [regla 1] 15 piezas <Hueso>_Geo emparentadas a %s con modificador Armature" % arm.name)
        if cap and not closed:
            verdict.append("INFO [regla 9] cap ignorado: la malla original no estaba cerrada")
        jr = joint_report(pieces, H)
        rings = {"%s|%s" % k: v["rings"] for k, v in jr["pairs"].items()}
        unp = {k: v for k, v in jr["unpaired"].items() if v}
        out["joint_rings"] = rings
        out["joint_unpaired"] = unp
        out["joint_wdiff_max"] = max([v["wdiff"] for v in jr["pairs"].values()] or [0.0])
        if unp:
            verdict.append("ERROR [regla 9] vertices de borde sin pareja: %s" % unp)
        if out["joint_wdiff_max"] > 1e-6:
            verdict.append("ERROR [regla 9] pesos distintos entre vertices de junta emparejados (max %.2e)" % out["joint_wdiff_max"])
        verdict.append("INFO [regla 9] %d pares de piezas comparten anillo (%d anillos); vertices de borde %d, sin pareja %d, "
                       "diferencia de pesos max %.1e" % (len(rings), sum(rings.values()), sum(jr["boundary"].values()),
                                                        sum(unp.values()), out["joint_wdiff_max"]))
    out["pieces"] = pieces_info if split else {src.name: {"tris": bx.mesh_tris(src, evaluated=False)}}
    out["tris_total"] = sum(v["tris"] for v in out["pieces"].values())
    st = weight_stats(objs)
    out["weight_stats"] = st
    if st["max_influences"] > 4:
        verdict.append("ERROR [regla 6] %d vertices con mas de 4 influencias" % st["verts_gt4"])
    if st["verts_unweighted"]:
        verdict.append("ERROR [regla 6] %d vertices sin peso" % st["verts_unweighted"])
    if st["verts_sum_off"]:
        verdict.append("ERROR [regla 6] %d vertices con suma de pesos fuera de [0.999, 1.001]" % st["verts_sum_off"])
    if st["verts_root_weight"]:
        verdict.append("ERROR [regla 6] %d vertices con peso en Root/HumanoidRootNode" % st["verts_root_weight"])
    verdict.append("INFO [regla 6] pesos: max %d influencias, %d sin peso, %d con suma fuera de rango" %
                   (st["max_influences"], st["verts_unweighted"], st["verts_sum_off"]))
    if apply:
        if bpy.data.filepath:
            bpy.ops.wm.save_mainfile()
            out["saved"] = bpy.data.filepath
        else:
            verdict.append("WARN [regla 10] apply: el .blend no tiene ruta en disco, no se guardo (usa --save)")
    out["verdict"] = verdict
    out["ok"] = not any(v.startswith("ERROR") for v in verdict)
    return out


# --------------------------------------------------------------------------- demo figure
def _tube(P, labels, centre, u, rings, radii, lab, n=8, octagon=None):
    """Append rings of a straight tube. rings: distances along u; lab: bone index per ring. Returns (ring_starts)."""
    u = unit(np.asarray(u, float))
    ref = np.array([0.0, 1.0, 0.0]) if abs(u[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    e1 = unit(np.cross(u, ref))
    e2 = np.cross(u, e1)
    f, starts = [], []
    for k, s in enumerate(rings):
        c = np.asarray(centre, float) + s * u
        starts.append(len(P))
        for i in range(n):
            a = 2 * math.pi * i / n + math.pi / n
            if octagon is None:
                off = radii[k] * (math.cos(a) * e1 + math.sin(a) * e2)
            else:
                A, B, C = octagon
                pts = [(A, -(B - C)), (A, B - C), (A - C, B), (-(A - C), B), (-A, B - C), (-A, -(B - C)), (-(A - C), -B), (A - C, -B)]
                off = pts[i][0] * e1 + pts[i][1] * e2
            P.append(c + off)
            labels.append(lab[k])
    for k in range(len(rings) - 1):
        for i in range(n):
            a0, a1 = starts[k] + i, starts[k] + (i + 1) % n
            b0, b1 = starts[k + 1] + i, starts[k + 1] + (i + 1) % n
            f.append([a0, a1, b1, b0])
    f.append([starts[0] + i for i in range(n)][::-1])
    f.append([starts[-1] + i for i in range(n)])
    return f


def _fill(a, b, step):
    k = max(1, int(round((b - a) / step)))
    return list(np.linspace(a, b, k + 1))


def build_demo(arm_deg=30.0, ring_step=0.045):
    """Humanoid of 8-sided tubes (H=1.8, faces -Y, left=+X) as ONE closed mesh object, with the ground-truth bone per vertex."""
    H = 1.8
    d_l = 0.4 * 0.04
    P, lab, F = [], [], []
    J = {"LowerTorso": (0, 0, 0.92), "UpperTorso": (0, 0, 1.10), "Head": (0, 0, 1.52), "HeadTop": (0, 0, 1.80)}
    ix = SKIN_IDX
    # trunk
    ks = _fill(0.0, 0.18 - d_l, ring_step) + _fill(0.18 + d_l, 0.58, ring_step)
    zs = [0.92 + k for k in ks]
    F += _tube_faces(P, lab, (0, 0, 0), (0, 0, 1), zs, None,
                     [ix["LowerTorso"] if z < 1.10 else ix["UpperTorso"] for z in zs], octagon=(0.15, 0.09, 0.035))
    for sgn, side in ((1, "Left"), (-1, "Right")):
        a = math.radians(arm_deg)
        d = np.array([sgn * math.cos(a), 0.0, -math.sin(a)])
        S = np.array([sgn * 0.19, 0.0, 1.44])
        e, w, tip = 0.30, 0.57, 0.69
        ks = _fill(-0.02, e - d_l, ring_step) + _fill(e + d_l, w - d_l, ring_step) + _fill(w + d_l, tip, ring_step)
        labs = [ix[side + "UpperArm"] if s < e else ix[side + "LowerArm"] if s < w else ix[side + "Hand"] for s in ks]
        F += _tube_faces(P, lab, S, d, ks, [0.04] * len(ks), labs)
        J.update({side + "UpperArm": S, side + "LowerArm": S + e * d, side + "Hand": S + w * d, side + "HandTip": S + tip * d})
        # leg
        H0 = np.array([sgn * 0.08, 0.0, 0.92])
        kn, an = 0.42, 0.825
        d_l2 = 0.4 * 0.05
        ks = _fill(0.0, kn - d_l2, ring_step) + _fill(kn + d_l2, an, ring_step)
        labs = [ix[side + "UpperLeg"] if s < kn else ix[side + "LowerLeg"] for s in ks]
        F += _tube_faces(P, lab, H0, (0, 0, -1), ks, [0.055 if s < kn else 0.045 for s in ks], labs)
        J.update({side + "UpperLeg": H0, side + "LowerLeg": H0 + np.array([0, 0, -kn]), side + "Foot": H0 + np.array([0, 0, -0.825]),
                  side + "Toe": np.array([sgn * 0.08, -0.20, 0.045])})
        # foot box
        base = len(P)
        cx_, cy_, cz_ = sgn * 0.08, -0.075, 0.045
        for dx in (-0.05, 0.05):
            for dy in (-0.125, 0.125):
                for dz in (-0.045, 0.045):
                    P.append(np.array([cx_ + dx, cy_ + dy, cz_ + dz]))
                    lab.append(ix[side + "Foot"])
        F += [[base + i for i in q] for q in ([0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3])]
    # head: cube subdivided once
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(0.26, 0.26, 0.26), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0, 0, 1.67), verts=bm.verts)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=1, use_grid_fill=True)
    base = len(P)
    for v in bm.verts:
        P.append(np.array(v.co))
        lab.append(ix["Head"])
    F += [[base + v.index for v in f.verts] for f in bm.faces]
    bm.free()
    me = bpy.data.meshes.new("Humanoid")
    me.from_pydata([tuple(p) for p in P], [], F)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    mat = bpy.data.materials.new("Skin")
    me.materials.append(mat)
    ob = bpy.data.objects.new("Humanoid", me)
    bpy.context.scene.collection.objects.link(ob)
    return ob, {k: list(map(float, v)) for k, v in J.items()}, np.array(lab), H


def _tube_faces(P, lab, centre, u, rings, radii, labs, octagon=None):
    return _tube(P, lab, centre, u, rings, radii if radii is not None else [0] * len(rings), labs, octagon=octagon)


def _demo(kind="clean", arm_deg=30.0, bone_axis="vertical", ring_step=0.045, **kw):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ob, J, labels, H = build_demo(arm_deg, ring_step)
    ob.data.calc_loop_triangles()
    tris_src = len(ob.data.loop_triangles)
    res = run(mesh=ob, joints=J, bone_axis=bone_axis, weights="rigid", blend_width=0.4, split=True, **kw)
    src = bpy.data.objects[res["source"]]
    M, _ = weights_matrix(src)
    pred = np.argmax(M[:, 2:], axis=1)
    acc = float((pred == labels).mean() * 100)
    wrong = {}
    for i in np.nonzero(pred != labels)[0]:
        k = "%s->%s" % (SKIN[labels[i]], SKIN[pred[i]])
        wrong[k] = wrong.get(k, 0) + 1
    res.pop("_primary", None)
    res["demo"] = {"kind": kind, "arm_deg": arm_deg, "tris_source": tris_src, "verts_source": len(labels),
                   "weight_accuracy_pct": round(acc, 2), "misassigned_by_label": wrong,
                   "expect": "no ERROR, 15 pieces, paired joints",
                   "expectation_met": bool(res["ok"] and len(res["pieces"]) == 15 and not res["joint_unpaired"])}
    return res


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--mesh", default=None)
    p.add_argument("--joints-json", dest="joints_json", default=None, help="JSON string or file path")
    p.add_argument("--from-empties", dest="from_empties", action="store_true")
    p.add_argument("--guess", action="store_true")
    p.add_argument("--bone-axis", dest="bone_axis", default="vertical", choices=["vertical", "limb"])
    p.add_argument("--weights", default="rigid", choices=["rigid", "gradient", "auto"])
    p.add_argument("--blend-width", dest="blend_width", type=float, default=0.0)
    p.add_argument("--split", action="store_true")
    p.add_argument("--cap", action="store_true")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--demo", nargs="?", const="clean", choices=["clean"], default=None)
    bx.cli(run, p)
