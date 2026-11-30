"""Character budget audit: tris per vertex group / part, limb sides, joint loops, influences per vertex.

Usage: blender -b f.blend -P char_budget.py -- --obj Body [--armature Arm] [--tier ps1|crowd|mobile|hero|modern|r15]
       blender -b f.blend -P char_budget.py -- --obj Head_Geo UpperTorso_Geo ... [--armature Arm]   (multi-piece character)
       blender -b f.blend -P char_budget.py -- --armature Arm            (every mesh with an Armature modifier on Arm)
       blender -b --factory-startup -P char_budget.py -- --demo [clean|bad|r15] [--tier crowd]
Reads the evaluated meshes with Armature modifiers switched off (rest pose), in world space. With several
objects they are joined into ONE temporary arrays-mesh (scene untouched) and the coincident joint vertices
are merged by distance (1e-5 x bbox diagonal) before measuring sides and loops; weights are matched by
vertex-group NAME. Triangles and influences are counted on the unmerged pieces. Triangles come from
loop_triangles. A triangle belongs to the vertex group with the largest summed weight over its 3
corners.
Limb axis: the bone axis (tail - head) unless it differs by > 30 deg from head -> head of its main child
(only child, else the farthest one); then the child axis is used (Roblox R15 bones all point to +Z).
JSON per_bone[...]["axis_source"] = "bone"|"child". Limb sides = edges whose both verts belong to the bone and
that cross the plane perpendicular to the axis at its midpoint (approximation: a tube gives its side count;
a torso with caps may differ by 1). Rigid components (connected pieces whose verts all have ONE bone with weight >= 0.99: welded
accessories) are left out of the sides, the loops and the radius (unless every piece of that bone is rigid), and only the components whose
crossing points close a ring AROUND the axis count as sides (spikes, pads and half rings do not). Joint loops = vertex RINGS of the bone and its parent: connected
components of the edges that run across the limb (|along axis| <= |lateral|), each fitted with a PCA plane
(tilt reported). Two rings are distinct when their centres are >= 0.15 r apart along the limb axis; counted
when the centre lies within +-r of the bone head (r = median radius at mid-bone). Tilted loops (bisector of a
bent elbow) are therefore not fused.
Verdict lines are ERROR/WARN/INFO and cite the rule number of SKILL.md.
"""
import math
import os
import re
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

# rule 1 caps (tris) per tier. [fuente: personajes-estilo-kits: Android, Unity PS1, itch, Tuts+ Kila/Ninja]
TIER_MAX = {"ps1": 800, "crowd": 360, "mobile": 3000, "hero": 5000, "modern": None, "r15": 10742}
# rule 8 [consenso]: head + hands share
HEAD_HANDS_MAX_PCT = 40.0
MAX_INFLUENCES = 4          # rule 9 [fuente: Roblox modeling specs; Unity mobile default]
ROOT_NAMES = {"root", "humanoidrootpart"}
RX_HAND = re.compile(r"hand|finger|thumb|mitt")
RX_HEAD = re.compile(r"head")
RX_ARM = re.compile(r"arm|shoulder|clav|elbow")
RX_LEG = re.compile(r"leg|thigh|shin|calf|foot|toe|knee")
RX_LOWER = re.compile(r"forearm|lowerarm|lower_arm|shin|calf|lowerleg|lower_leg")
RX_HINGE = re.compile(r"forearm|lowerarm|lower_arm|shin|calf|lowerleg|lower_leg|elbow|knee")


def part_of(name):
    n = re.sub(r"[^a-z]", "", name.lower().replace("_", ""))
    if RX_HAND.search(n):
        return "hands"
    if RX_HEAD.search(n):
        return "head"
    if RX_ARM.search(n):
        return "arms"
    if RX_LEG.search(n):
        return "legs"
    return "torso"


def eval_mesh(ob, rest=True):
    """Evaluated mesh copy -> new Mesh datablock (caller removes it). rest=True: Armature modifiers off."""
    mods = [m for m in ob.modifiers if m.type == "ARMATURE" and m.show_viewport] if rest else []
    for m in mods:
        m.show_viewport = False
    try:
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    finally:
        for m in mods:
            m.show_viewport = True
    me.calc_loop_triangles()
    return me


def mesh_arrays(me, mw):
    nv = len(me.vertices)
    co = np.empty(nv * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(nv, 3).astype(np.float64)
    co = co @ np.array(mw.to_3x3()).T + np.array(mw.translation)
    nt = len(me.loop_triangles)
    tris = np.empty(nt * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", tris)
    ne = len(me.edges)
    ed = np.empty(ne * 2, dtype=np.int64)
    me.edges.foreach_get("vertices", ed)
    return co, tris.reshape(nt, 3), ed.reshape(ne, 2)


def components(nv, edges):
    """Connected-component label per vertex (label propagation)."""
    lab = np.arange(nv)
    while True:
        m = np.minimum(lab[edges[:, 0]], lab[edges[:, 1]])
        new = lab.copy()
        np.minimum.at(new, edges[:, 0], m)
        np.minimum.at(new, edges[:, 1], m)
        new = new[new]
        if (new == lab).all():
            return lab
        lab = new


def gather(obs, rest=True):
    """Join the evaluated meshes of `obs` (world space) into plain arrays; temporary meshes are removed.
    Weights are matched by vertex-group NAME (union of the names, first-seen order).
    Returns dict: co, tris, edges, edge_faces, W, names, piece (object index per vertex)."""
    names = []
    for ob in obs:
        for vg in ob.vertex_groups:
            if vg.name not in names:
                names.append(vg.name)
    col = {n: i for i, n in enumerate(names)}
    cos, trs, eds, efs, Ws, pcs = [], [], [], [], [], []
    off = 0
    for k, ob in enumerate(obs):
        me = eval_mesh(ob, rest)
        try:
            co, tris, ed = mesh_arrays(me, ob.matrix_world)
            lo = np.empty(len(me.loops), dtype=np.int64)
            me.loops.foreach_get("edge_index", lo)
            ef = np.bincount(lo, minlength=len(me.edges))
            W = np.zeros((len(co), max(len(names), 1)), dtype=np.float32)
            gname = [vg.name for vg in ob.vertex_groups]
            for v in me.vertices:
                for g in v.groups:
                    if g.group < len(gname):
                        W[v.index, col[gname[g.group]]] = g.weight
        finally:
            bpy.data.meshes.remove(me)
        cos.append(co)
        trs.append(tris + off)
        eds.append(ed + off)
        efs.append(ef)
        Ws.append(W[:, :len(names)])
        pcs.append(np.full(len(co), k, dtype=np.int64))
        off += len(co)
    return {"co": np.concatenate(cos), "tris": np.concatenate(trs), "edges": np.concatenate(eds),
            "edge_faces": np.concatenate(efs), "W": np.concatenate(Ws), "names": names, "piece": np.concatenate(pcs)}


def rigid_vertex_mask(co_n, edges, W, eps=0.99):
    """Vertices of rigid components: connected components (of the UNMERGED pieces) whose every vertex has a single bone
    with weight >= eps (accessories welded into a piece: they cannot deform). co_n = number of vertices, W = (n, groups)."""
    lab = components(co_n, edges)
    top = np.argmax(W, axis=1) if W.shape[1] else np.zeros(co_n, dtype=np.int64)
    d99 = np.where((W.max(axis=1) >= eps) if W.shape[1] else np.zeros(co_n, dtype=bool), top, -1)
    mn = np.full(co_n, 10 ** 9)
    mx = np.full(co_n, -1)
    np.minimum.at(mn, lab, d99)
    np.maximum.at(mx, lab, d99)
    return (mn[lab] == mx[lab]) & (mn[lab] >= 0)


def weld_rep(co, rel=1e-5):
    """Representative vertex index for every vertex after merging by distance (rel x bbox diagonal)."""
    n = len(co)
    rep = np.arange(n)
    if n < 2:
        return rep
    diag = float(np.linalg.norm(co.max(axis=0) - co.min(axis=0)))
    bm = bmesh.new()
    try:
        for c in co:
            bm.verts.new(c)
        bm.verts.index_update()
        res = bmesh.ops.find_doubles(bm, verts=list(bm.verts), dist=rel * max(diag, 1e-12))
        for v, t in res["targetmap"].items():
            rep[v.index] = t.index
    finally:
        bm.free()
    return rep


def compact_merged(co, ed, rep):
    """Drop merged-away vertices: (kept original indices, coords, deduplicated edges) in the merged numbering."""
    keep = np.where(rep == np.arange(len(co)))[0]
    newid = -np.ones(len(co), dtype=np.int64)
    newid[keep] = np.arange(len(keep))
    e = newid[rep[ed]]
    e = e[e[:, 0] != e[:, 1]]
    e = np.unique(np.sort(e, axis=1), axis=0) if len(e) else e
    return keep, co[keep], e


def limb_axis(ao, bone):
    """(unit axis in world space, length, source 'bone'|'child', angle_deg between the two).
    Bone axis unless it differs by > 30 deg from head -> head of the main child (the only child, else the farthest)."""
    mw = ao.matrix_world
    head = np.array(mw @ bone.head_local)
    tail = np.array(mw @ bone.tail_local)
    v = tail - head
    lb = float(np.linalg.norm(v))
    kids = list(bone.children)
    if kids:
        ch = max(kids, key=lambda c: float(np.linalg.norm(np.array(mw @ c.head_local) - head)))
        w = np.array(mw @ ch.head_local) - head
        lc = float(np.linalg.norm(w))
        if lb > 1e-9 and lc > 1e-9:
            ang = math.degrees(math.acos(max(-1.0, min(1.0, float(v @ w) / (lb * lc)))))
            if ang > 30.0:
                return w / lc, lc, "child", ang
            return v / lb, lb, "bone", ang
    return (v / lb if lb > 1e-9 else v), lb, "bone", 0.0


def resolve_objects(obj=None, armature=None):
    """--obj A B C and/or --armature Arm -> (mesh objects, armature object or None).
    Only --armature: every mesh with an Armature modifier pointing to it."""
    names = [obj] if isinstance(obj, str) else list(obj or [])
    ao = bx.objects([armature], types=("ARMATURE",))[0] if armature else None
    if names:
        obs = bx.objects(names)
        if ao is None:
            for ob in obs:
                for m in ob.modifiers:
                    if m.type == "ARMATURE" and m.object:
                        ao = m.object
                        break
                if ao is not None:
                    break
    elif ao is not None:
        obs = [o for o in bpy.data.objects if o.type == "MESH" and any(m.type == "ARMATURE" and m.object == ao for m in o.modifiers)]
        obs.sort(key=lambda o: o.name)
        if not obs:
            raise ValueError("no mesh has an Armature modifier pointing to '%s'" % ao.name)
    else:
        raise ValueError("pass --obj NAME [NAME ...] and/or --armature NAME, or --demo")
    return obs, ao


PLANAR_TOL = 0.02     # PCA: smallest/largest eigenvalue of a ring (thickness^2 / diameter^2) [derivado]
RING_SEP = 0.15      # rings closer than this many r along the limb axis are ONE loop [derivado: M2 gap]


def axial_clusters(s, gap):
    """Cluster axial positions (chain gap): list of index arrays, sorted by position."""
    if len(s) == 0:
        return []
    order = np.argsort(s)
    out, cur = [], [order[0]]
    for i in order[1:]:
        if s[i] - s[cur[-1]] > gap:
            out.append(np.array(cur))
            cur = [i]
        else:
            cur.append(i)
    out.append(np.array(cur))
    return out


def plane_rings(co, ed, cand, head, a, r):
    """Vertex rings among the candidate vertices (bool mask). A ring = connected component (>= 3 verts) of the
    edges that run AROUND the limb: azimuthal (arc >= 0.7 x lateral, so meridian/longitudinal edges are out)
    and flat (|along a| <= 0.6 x lateral: valid for planes tilted up to ~30 deg, i.e. elbow bends up to ~60 deg).
    Each ring is fitted with a PCA plane. Returns [(axial centre of the ring, n verts, tilt_deg of the plane vs
    the axis)] sorted by centre; rings whose centres are < RING_SEP*r apart along the axis are merged into one."""
    u = np.cross(a, [0.0, 0.0, 1.0] if abs(a[2]) < 0.9 else [1.0, 0.0, 0.0])
    u /= np.linalg.norm(u)
    v = np.cross(a, u)
    rel = co - head
    s_ax = rel @ a
    px, py = rel @ u, rel @ v
    rad = np.hypot(px, py)
    th = np.arctan2(py, px)
    e0, e1 = ed[:, 0], ed[:, 1]
    d = co[e1] - co[e0]
    along = np.abs(s_ax[e1] - s_ax[e0])
    lateral = np.linalg.norm(d - np.outer(d @ a, a), axis=1)
    dth = np.abs((th[e1] - th[e0] + math.pi) % (2 * math.pi) - math.pi)
    arc = 0.5 * (rad[e0] + rad[e1]) * dth
    ok = cand[e0] & cand[e1] & (rad[e0] > 0.05 * r) & (rad[e1] > 0.05 * r)
    sel = ok & (arc >= 0.7 * lateral) & (along <= 0.6 * lateral)
    if not sel.any():
        return [], np.zeros(0, dtype=np.int64)
    lab = components(len(co), ed[sel])
    used = np.unique(ed[sel])
    deg = np.bincount(ed[sel].ravel(), minlength=len(co))
    rings, covered = [], []
    for lb in np.unique(lab[used]):
        vs = used[lab[used] == lb]
        if len(vs) < 3 or deg[vs].min() < 2:        # a ring is closed: every vertex has 2 ring edges
            continue
        pts = co[vs]
        c = pts.mean(axis=0)
        w, vec = np.linalg.eigh(np.cov((pts - c).T))
        if w[0] > PLANAR_TOL * max(w[2], 1e-18):      # not a flat loop (e.g. a sphere cut by the wrong axis)
            continue
        tilt = math.degrees(math.acos(min(1.0, abs(float(vec[:, 0] @ a)))))
        rings.append((float((c - head) @ a), int(len(vs)), tilt))
        covered.append(vs)
    rings.sort()
    out = []
    for c, n, t in rings:
        if out and c - out[-1][0] < RING_SEP * r:
            pc, pn, pt = out[-1]
            out[-1] = ((pc * pn + c * n) / (pn + n), pn + n, t if n > pn else pt)
        else:
            out.append((c, n, t))
    return out, (np.concatenate(covered) if covered else np.zeros(0, dtype=np.int64))


def find_rings(co, ed, cand, head, a, r):
    """Loops (rings) of the candidate vertices along the limb axis `a`: [(axial centre, n verts, tilt_deg)].
    1) Plane rings (plane_rings: closed edge loops, PCA plane fitted): tilted loops (bisector of a bent elbow) stay
       separate. Two rings are distinct when their centres are >= RING_SEP*r apart along the axis.
    2) Candidate verts that belong to no plane ring (blobs, fans, loose verts) are clustered by axial
       coordinate (gap RING_SEP*r, >= 3 verts) and added unless a ring centre is within RING_SEP*r."""
    rings, covered = plane_rings(co, ed, cand, head, a, r)
    rest = np.setdiff1d(np.where(cand)[0], covered)
    s_ax = (co[rest] - head) @ a
    for cl in axial_clusters(s_ax, RING_SEP * r):
        if len(cl) >= 3:
            c = float(s_ax[cl].mean())
            if all(abs(c - rc) >= RING_SEP * r for rc, _, _ in rings):
                rings.append((c, int(len(cl)), 0.0))
    return sorted(rings)


def ring_sides(co, ed, s_all, mid, head, a):
    """Limb sides: edges of the bone's own vertices (ed) that cross the plane at s = mid, counted only in the connected components
    whose crossing points form a CLOSED ring around the limb axis (the axis point of that plane lies inside: largest angular gap
    < 180 deg). Accessories (spikes, pads, half rings) are skipped. With several qualifying components the one with most crossings wins.
    -> number of sides (0 when nothing encircles the axis)."""
    if len(ed) == 0:
        return 0
    s0, s1 = s_all[ed[:, 0]] - mid, s_all[ed[:, 1]] - mid
    cr = (s0 <= 0) != (s1 <= 0)
    if not cr.any():
        return 0
    e = ed[cr]
    t = s0[cr] / (s0[cr] - s1[cr])
    pts = co[e[:, 0]] + t[:, None] * (co[e[:, 1]] - co[e[:, 0]])
    lab = components(len(co), ed)[e[:, 0]]
    ctr = head + a * mid
    u = np.cross(a, [0.0, 0.0, 1.0] if abs(a[2]) < 0.9 else [1.0, 0.0, 0.0])
    u /= np.linalg.norm(u)
    v = np.cross(a, u)
    rel = pts - ctr
    th = np.arctan2(rel @ v, rel @ u)
    best = 0
    for lb in np.unique(lab):
        ang = np.sort(th[lab == lb])
        if len(ang) < 3:
            continue
        gap = float(np.diff(np.append(ang, ang[0] + 2 * math.pi)).max())
        if gap < math.pi:
            best = max(best, int(len(ang)))
    return best


def bone_metrics(co, ed, dom, gi, pgi, head, a, L):
    """co/ed/dom: merged arrays (dom = dominant group per vertex, -1 for rigid accessory vertices). a = unit limb axis (world), L = limb length."""
    if L < 1e-9:
        return None
    own = np.where(dom == gi)[0]
    if len(own) < 4:
        return None
    s_all = (co - head) @ a
    rad_all = np.linalg.norm((co - head) - np.outer(s_all, a), axis=1)
    mid = 0.5 * L
    near_mid = own[np.abs(s_all[own] - mid) <= 0.25 * L]
    pool = near_mid if len(near_mid) >= 3 else own
    r = float(np.median(rad_all[pool]))
    both = (dom[ed[:, 0]] == gi) & (dom[ed[:, 1]] == gi)
    ea = s_all[ed[both, 0]] <= mid
    eb = s_all[ed[both, 1]] <= mid
    sides = ring_sides(co, ed[both], s_all, mid, head, a)
    res = {"length_m": L, "radius_m": r, "sides_mid": sides, "joint_loops": None}
    if pgi is not None and r > 1e-9:
        cand = ((dom == gi) | (dom == pgi)) & (rad_all <= 2.0 * r) & (np.abs(s_all) <= 3.0 * r)
        rings = find_rings(co, ed, cand, head, a, r)
        near = [(c, n, t) for c, n, t in rings if abs(c) <= r]
        res["joint_loops"] = len(near)
        res["joint_rings"] = [{"axial_over_r": round(c / r, 3), "verts": n, "tilt_deg": round(t, 1)} for c, n, t in near]
    return res


def audit(obs, arm_ob=None, tier=None):
    G = gather(obs, rest=True)
    co_o, tris, ed_o, W, names = G["co"], G["tris"], G["edges"], G["W"], G["names"]
    if len(obs) > 1:
        rep = weld_rep(co_o)
        keep, co, ed = compact_merged(co_o, ed_o, rep)
    else:
        keep, co, ed = np.arange(len(co_o)), co_o, ed_o
    bones = {}
    if arm_ob is not None:
        for b in arm_ob.data.bones:
            bones[b.name] = (b, np.array(arm_ob.matrix_world @ b.head_local), np.array(arm_ob.matrix_world @ b.tail_local))
        use_idx = [i for i, n in enumerate(names) if n in bones]
    else:
        use_idx = list(range(len(names)))
    ntri = len(tris)
    verdict = []
    if not use_idx:
        verdict.append("WARN [regla 8] sin grupos de vertices de hueso: no se puede repartir por parte")
        return {"ok": True, "tris": ntri, "verdict": verdict}
    Wu = W[:, use_idx]
    wsum = Wu.sum(axis=1)
    dom = np.where(wsum > 0, np.array(use_idx)[np.argmax(Wu, axis=1)], -1)
    tri_w = Wu[tris[:, 0]] + Wu[tris[:, 1]] + Wu[tris[:, 2]]
    tri_owner = np.where(tri_w.sum(axis=1) > 0, np.array(use_idx)[np.argmax(tri_w, axis=1)], -1)

    per_group, parts = {}, {"head": 0, "hands": 0, "arms": 0, "legs": 0, "torso": 0, "unweighted": 0}
    for gi in use_idx:
        n = int((tri_owner == gi).sum())
        if n:
            per_group[names[gi]] = n
            parts[part_of(names[gi])] += n
    parts["unweighted"] = int((tri_owner == -1).sum())
    pct = {k: round(100.0 * v / ntri, 1) for k, v in parts.items()}
    head_hands = pct["head"] + pct["hands"]

    # rule 1: tier
    if ntri < 300:
        tier_lbl = "bajo PS1 (<300)"
    elif ntri <= 800:
        tier_lbl = "retro PS1 (300-800)"
    elif ntri < 1000:
        tier_lbl = "zona gris PS1/movil (800-1000)"
    elif ntri <= 3000:
        tier_lbl = "movil/estilizado (1000-3000)"
    elif ntri <= 5000:
        tier_lbl = "heroe movil (hasta 5000)"
    elif ntri < 10000:
        tier_lbl = "sin tier en las fuentes (5000-10000)"
    else:
        tier_lbl = "moderno con normal map (>=10000)"
    if tier:
        cap = TIER_MAX[tier]
        if cap is not None and ntri > cap:
            verdict.append("WARN [regla 1] %d tris > %d del tier '%s' (+%.0f%%)" % (ntri, cap, tier, 100.0 * (ntri - cap) / cap))
        elif cap is None and ntri < 10000:
            verdict.append("INFO [regla 1] tier 'modern' pide >= 10000 tris con normal map; hay %d" % ntri)
        else:
            verdict.append("INFO [regla 1] %d tris dentro del tier '%s'" % (ntri, tier))
    # rule 8
    if head_hands > HEAD_HANDS_MAX_PCT:
        verdict.append("WARN [regla 8] cabeza + manos = %.1f%% de los tris (> %g%%): sube solo si el estilo lo pide "
                       "(dato debil: %s)" % (head_hands, HEAD_HANDS_MAX_PCT, "las fuentes se contradicen"))
    dom_m = dom[keep]
    # rigid components (welded accessories) must not count sides or loops; a bone whose pieces are ALL rigid (R15 rigid parts) keeps them
    rigid_m = rigid_vertex_mask(len(co_o), ed_o, W)[keep]
    dom_nr = np.where(rigid_m, -1, dom_m)
    # per bone
    per_bone = {}
    hands = {}
    for gi in use_idx:
        nm = names[gi]
        if nm in per_group and part_of(nm) == "hands":
            hands[nm] = per_group[nm]
        if arm_ob is None or nm not in bones:
            continue
        b, head, _tail = bones[nm]
        axis, alen, src, ang = limb_axis(arm_ob, b)
        pgi = names.index(b.parent.name) if (b.parent and b.parent.name in names) else None
        if pgi is not None and pgi not in use_idx:
            pgi = None
        dom_use = dom_nr if (dom_nr == gi).sum() >= 4 else dom_m
        m = bone_metrics(co, ed, dom_use, gi, pgi, head, axis, alen)
        if m is None:
            continue
        nrig = int(((dom_m == gi) & rigid_m).sum()) if dom_use is dom_nr else 0
        if nrig:
            m["rigid_excluded_verts"] = nrig
        m["axis_source"] = src
        m["axis_vs_bone_deg"] = ang
        m["tris"] = per_group.get(nm, 0)
        m["tris_pct"] = round(100.0 * m["tris"] / ntri, 1)
        per_bone[nm] = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in m.items()}
        pt = part_of(nm)
        if pt in ("arms", "legs"):
            if m["sides_mid"] % 2:
                verdict.append("WARN [regla 2] '%s' tiene %d lados (impar): usa par para que el espejo caiga en aristas [consenso]"
                               % (nm, m["sides_mid"]))
            lower = bool(RX_LOWER.search(nm.lower().replace("_", "")))
            if lower and ntri < 800 and m["sides_mid"] > 6:
                verdict.append("WARN [regla 2] '%s' %d lados con %d tris totales: antebrazo/pantorrilla a 6 (o 4) bajo 800 tris"
                               % (nm, m["sides_mid"], ntri))
            elif m["sides_mid"] > 8:
                verdict.append("WARN [regla 2] '%s' %d lados: 8 basta en brazos y piernas a ~1200 tris" % (nm, m["sides_mid"]))
        if RX_HINGE.search(nm.lower().replace("_", "")) and m["joint_loops"] is not None:
            jl = m["joint_loops"]
            if jl < 2:
                verdict.append("WARN [regla 3] '%s': %d bucle(s) en la bisagra (< 2): colapsa al doblar; "
                               "pon 2 bucles a +-0.4 r del pivote" % (nm, jl))
            elif jl < 3 and ntri >= 1000:
                verdict.append("INFO [regla 3] '%s': %d bucles con %d tris; las fuentes piden 3 desde 1000 tris, "
                               "lo medido (M2) da 2 como mejor seccion" % (nm, jl, ntri))
    # rule 5 hands
    if hands:
        mx = max(hands.values())
        if ntri < 2000 and mx > 250:
            verdict.append("WARN [regla 5] mano de %d tris con %d tris totales (< 2k): mitón+pulgar son 150-250 por mano" % (mx, ntri))
    # rule 9 influences
    infl = (Wu > 0).sum(axis=1)
    over = int((infl > MAX_INFLUENCES).sum())
    root_idx = [i for i in use_idx if names[i].lower() in ROOT_NAMES]
    root_w = int(((W[:, root_idx] > 0).any(axis=1)).sum()) if root_idx else 0
    if over:
        verdict.append("ERROR [regla 9] %d vertice(s) con > %d influencias (max %d): limita y normaliza"
                       % (over, MAX_INFLUENCES, int(infl.max())))
    if root_w:
        verdict.append("ERROR [regla 9] %d vertice(s) con peso en el hueso Root: quita esos pesos" % root_w)
    nowt = int((wsum <= 0).sum())
    if nowt:
        verdict.append("WARN [regla 9] %d vertice(s) sin ningun peso" % nowt)
    errors = [v for v in verdict if v.startswith("ERROR")]
    return {"ok": not errors, "tris": ntri, "tier": tier_lbl, "parts_pct": pct, "head_hands_pct": round(head_hands, 1),
            "tris_per_group": per_group, "hands_tris": hands, "per_bone": per_bone,
            "influences": {"max": int(infl.max()), "verts_over_%d" % MAX_INFLUENCES: over, "verts_with_root_weight": root_w,
                           "verts_unweighted": nowt},
            "note": "reparto por parte: dato debil (fuentes contradictorias); mide tus propios modelos", "verdict": verdict}


# ----------------------------------------------------------------------------- demo figure
def _frame(a):
    a = a.normalized()
    t = Vector((0, 0, 1)) if abs(a.z) < 0.9 else Vector((1, 0, 0))
    u = a.cross(t).normalized()
    return u, a.cross(u).normalized()


def _tube(bm, wts, p0, p1, radius, n, ts, chain):
    """Tube from p0 to p1 with rings at fractions ts (+ngon caps). chain=[(bone, t_joint_start)...]:
    bone[0] from t=0; bone[i] from t_joint. Weights blend linearly +-0.06*len around each joint."""
    p0, p1 = Vector(p0), Vector(p1)
    ax = p1 - p0
    u, v = _frame(ax)
    rings = []
    for t in ts:
        c = p0 + ax * t
        ring = []
        for k in range(n):
            ang = math.pi / n + 2 * math.pi * k / n
            ring.append(bm.verts.new(c + radius * (math.cos(ang) * u + math.sin(ang) * v)))
        rings.append(ring)
        w = {}
        k = sum(1 for _, tj in chain[1:] if t >= tj - 1e-9)
        w[chain[k][0]] = 1.0
        for j, (_, tj) in enumerate(chain[1:], start=0):
            band = 0.06
            if abs(t - tj) < band:
                x = (t - tj + band) / (2 * band)
                w = {chain[j][0]: 1 - x, chain[j + 1][0]: x}
        for vv in ring:
            wts[vv] = dict(w)
    for i in range(len(rings) - 1):
        for k in range(n):
            k2 = (k + 1) % n
            bm.faces.new([rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]])
    bm.faces.new(rings[0][::-1])
    bm.faces.new(rings[-1])


def _blob(bm, wts, centre, radius, u, v, bone):
    r = bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=radius,
                                  matrix=Matrix.Translation(centre))
    for vv in r["verts"]:
        wts[vv] = {bone: 1.0}


def build_figure(bad=False, elbow_loops=2):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bm = bmesh.new()
    wts = {}
    # elbow ring fractions on a limb whose joint is at t=0.5 and length 0.45 m: +-0.4 r / length
    def joint_ts(r, L, loops):
        off = 0.4 * r / L
        return {1: [0.5], 2: [0.5 - off, 0.5 + off], 3: [0.5 - off, 0.5, 0.5 + off]}[loops]
    n_arm = 7 if bad else 8
    for sgn, side in ((1, "L"), (-1, "R")):
        # arms along +-X at z=1.4: shoulder x=0.2, elbow 0.425, wrist 0.65
        ts = [0.0, 0.1, 0.2, 0.3] + joint_ts(0.045, 0.45, 1 if bad else elbow_loops) + [0.7, 0.8, 0.9, 1.0]
        _tube(bm, wts, (sgn * 0.2, 0, 1.4), (sgn * 0.65, 0, 1.4), 0.045, n_arm if side == "L" else 8, ts,
              [("UpperArm." + side, 0), ("LowerArm." + side, 0.5)])
        if bad:
            _blob(bm, wts, (sgn * 0.7, 0, 1.4), 0.05, 16, 10, "Hand." + side)
        else:
            r = bmesh.ops.create_cube(bm, size=0.09, matrix=Matrix.Translation((sgn * 0.7, 0, 1.4)))
            for vv in r["verts"]:
                wts[vv] = {"Hand." + side: 1.0}
        # legs: hip z=0.9 -> floor, knee at t=0.5
        ts = [0.0, 0.1, 0.2, 0.3] + joint_ts(0.06, 0.9, 1 if bad else elbow_loops) + [0.7, 0.8, 0.9, 1.0]
        _tube(bm, wts, (sgn * 0.09, 0, 0.9), (sgn * 0.09, 0, 0.0), 0.06, 12 if bad else 8, ts,
              [("UpperLeg." + side, 0), ("LowerLeg." + side, 0.5)])
    _tube(bm, wts, (0, 0, 0.9), (0, 0, 1.45), 0.17, 8, [0.0, 0.5, 1.0], [("Spine", 0)])
    _blob(bm, wts, (0, 0, 1.6), 0.11, 16 if bad else 12, 12 if bad else 8, "Head")
    bm.verts.index_update()
    me = bpy.data.meshes.new("Body")
    bm.to_mesh(me)
    ob = bpy.data.objects.new("Body", me)
    bpy.context.collection.objects.link(ob)
    wlist = {i: wts[v] for v, i in ((v, v.index) for v in bm.verts)}
    bm.free()
    for bn in ("Spine", "Head", "UpperArm.L", "LowerArm.L", "Hand.L", "UpperArm.R", "LowerArm.R", "Hand.R",
               "UpperLeg.L", "LowerLeg.L", "UpperLeg.R", "LowerLeg.R", "Root"):
        ob.vertex_groups.new(name=bn)
    for i, w in wlist.items():
        for bn, val in w.items():
            if val > 0:
                ob.vertex_groups[bn].add([i], val, "REPLACE")
    if bad:  # 5 influences on a few verts + weight on Root
        for i in range(3):
            for bn in ("Spine", "Head", "UpperArm.L", "UpperArm.R", "UpperLeg.L"):
                ob.vertex_groups[bn].add([i], 0.2, "REPLACE")
        ob.vertex_groups["Root"].add([5, 6], 0.3, "REPLACE")
    arm = bpy.data.armatures.new("Arm")
    ao = bpy.data.objects.new("Arm", arm)
    bpy.context.collection.objects.link(ao)
    bx.select_only([ao])
    bpy.ops.object.mode_set(mode="EDIT")
    spec = {"Root": ((0, 0, 0), (0, 0, 0.1), None), "Spine": ((0, 0, 0.9), (0, 0, 1.45), "Root"),
            "Head": ((0, 0, 1.45), (0, 0, 1.7), "Spine")}
    for sgn, s in ((1, "L"), (-1, "R")):
        spec["UpperArm." + s] = ((sgn * 0.2, 0, 1.4), (sgn * 0.425, 0, 1.4), "Spine")
        spec["LowerArm." + s] = ((sgn * 0.425, 0, 1.4), (sgn * 0.65, 0, 1.4), "UpperArm." + s)
        spec["Hand." + s] = ((sgn * 0.65, 0, 1.4), (sgn * 0.75, 0, 1.4), "LowerArm." + s)
        spec["UpperLeg." + s] = ((sgn * 0.09, 0, 0.9), (sgn * 0.09, 0, 0.45), "Spine")
        spec["LowerLeg." + s] = ((sgn * 0.09, 0, 0.45), (sgn * 0.09, 0, 0.0), "UpperLeg." + s)
    for bn, (h, t, par) in spec.items():
        eb = arm.edit_bones.new(bn)
        eb.head, eb.tail = h, t
        if par:
            eb.parent = arm.edit_bones[par]
    bpy.ops.object.mode_set(mode="OBJECT")
    ob.parent = ao
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = ao
    return ob, ao


# ----------------------------------------------------------------------------- demo r15
def _r15_piece(name, rings, radius, n=8):
    """Closed tube object `<name>_Geo`, rigid on vertex group `name`. rings = [(centre, plane normal)] in order;
    each ring vertex sits on the plane (so loops can be tilted), caps are n-gons."""
    cs = [Vector(c) for c, _ in rings]
    ax = (cs[-1] - cs[0]).normalized()
    u, v = _frame(ax)
    bm = bmesh.new()
    vs = []
    for c, nrm in zip(cs, (Vector(nn).normalized() for _, nn in rings)):
        ring = []
        for k in range(n):
            ang = math.pi / n + 2 * math.pi * k / n
            p = c + radius * (math.cos(ang) * u + math.sin(ang) * v)
            p = p - ax * ((p - c).dot(nrm) / ax.dot(nrm))      # slide along the axis onto the ring plane
            ring.append(bm.verts.new(p))
        vs.append(ring)
    for i in range(len(vs) - 1):
        for k in range(n):
            k2 = (k + 1) % n
            bm.faces.new([vs[i][k], vs[i][k2], vs[i + 1][k2], vs[i + 1][k]])
    bm.faces.new(vs[0][::-1])
    bm.faces.new(vs[-1])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new(name + "_Geo")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name + "_Geo", me)
    bpy.context.collection.objects.link(ob)
    vg = ob.vertex_groups.new(name=name)
    vg.add(list(range(len(me.vertices))), 1.0, "REPLACE")
    return ob


def build_r15(bend_deg=30.0):
    """Minimal 15-piece humanoid tube-figure (R15 names). Every bone points to +Z (roll 0) whatever the limb does;
    the elbows are bent `bend_deg` forward (-Y) at rest; the joint rings are in the BISECTOR plane (tilted) and
    the arm/leg pieces meet there (coincident vertices). Elbow/knee: joint ring + one support loop on the lower piece."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    Z = Vector((0, 0, 1))
    obs, heads = [], {}
    heads["HumanoidRootNode"] = Vector((0, 0, 0.9))
    obs.append(_r15_piece("LowerTorso", [((0, 0, 0.9), Z), ((0, 0, 1.0), Z), ((0, 0, 1.1), Z)], 0.17))
    heads["LowerTorso"] = Vector((0, 0, 0.9))
    obs.append(_r15_piece("UpperTorso", [((0, 0, 1.1), Z), ((0, 0, 1.28), Z), ((0, 0, 1.45), Z)], 0.17))
    heads["UpperTorso"] = Vector((0, 0, 1.1))
    obs.append(_r15_piece("Head", [((0, 0, 1.5), Z), ((0, 0, 1.6), Z), ((0, 0, 1.7), Z)], 0.11))
    heads["Head"] = Vector((0, 0, 1.5))
    th = math.radians(bend_deg)
    a1 = Vector((0, 0, -1))
    a2 = Vector((0, -math.sin(th), -math.cos(th)))
    bis = (a1 + a2).normalized()

    def chain(side, x, top, l1, r, l2, l3, up_name, lo_name, end_name, a2v, sup_r=0.35, end_len=0.1):
        sh = Vector((x, 0, top))
        e = sh + a1 * l1
        w = e + a2v * l2
        bis_ = (a1 + a2v).normalized()
        obs.append(_r15_piece(up_name, [(sh, a1), (sh + a1 * l1 * 0.5, a1), (e, bis_)], r))
        obs.append(_r15_piece(lo_name, [(e, bis_), (e + a2v * (sup_r * r), bis_), (e + a2v * (0.5 * l2 + 0.5 * sup_r * r), a2v),
                                        (w, a2v)], r))
        obs.append(_r15_piece(end_name, [(w, a2v), (w + a2v * (0.5 * end_len), a2v), (w + a2v * end_len, a2v)], r * 1.05))
        heads[up_name], heads[lo_name], heads[end_name] = sh, e, w

    for side, sgn in (("Left", 1), ("Right", -1)):
        chain(side, sgn * 0.25, 1.4, 0.4, 0.045, 0.35, 0.1, side + "UpperArm", side + "LowerArm", side + "Hand", a2)
        chain(side, sgn * 0.1, 0.9, 0.45, 0.06, 0.37, 0.1, side + "UpperLeg", side + "LowerLeg", side + "Foot", a1)
    arm = bpy.data.armatures.new("Rig")
    ao = bpy.data.objects.new("Rig", arm)
    bpy.context.collection.objects.link(ao)
    bx.select_only([ao])
    bpy.ops.object.mode_set(mode="EDIT")
    parent = {"LowerTorso": "HumanoidRootNode", "UpperTorso": "LowerTorso", "Head": "UpperTorso"}
    for side in ("Left", "Right"):
        parent.update({side + "UpperArm": "UpperTorso", side + "LowerArm": side + "UpperArm", side + "Hand": side + "LowerArm",
                       side + "UpperLeg": "LowerTorso", side + "LowerLeg": side + "UpperLeg", side + "Foot": side + "LowerLeg"})
    eb = {}
    for bn in ["HumanoidRootNode"] + list(parent):
        e = arm.edit_bones.new(bn)
        e.head = heads[bn]
        e.tail = heads[bn] + Vector((0, 0, 0.1))        # every bone vertical, roll 0 (Roblox rig habit)
        eb[bn] = e
    for bn, par in parent.items():
        eb[bn].parent = eb[par]
    bpy.ops.object.mode_set(mode="OBJECT")
    for ob in obs:
        ob.parent = ao
        ob.modifiers.new("Armature", "ARMATURE").object = ao
    return obs, ao


def run(obj=None, armature=None, tier=None, demo=None, **_):
    bx.object_mode()
    if demo == "r15":
        obs, ao = build_r15()
    elif demo:
        ob, ao = build_figure(bad=(demo == "bad"))
        obs = [ob]
    else:
        obs, ao = resolve_objects(obj, armature)
    res = audit(obs, ao, tier)
    res["object"] = obs[0].name if len(obs) == 1 else [o.name for o in obs]
    res["objects_n"] = len(obs)
    res["armature"] = ao.name if ao else None
    if demo == "r15":
        jl = {b: res["per_bone"].get(b, {}).get("joint_loops") for b in ("LeftLowerArm", "RightLowerArm")}
        src = {b: res["per_bone"].get(b, {}).get("axis_source") for b in ("LeftLowerArm", "RightLowerArm")}
        res["demo_expect"] = {"joint_loops_elbows_expected": 2, "joint_loops_elbows": jl, "axis_source_elbows": src}
        if any(v != 2 for v in jl.values()) or any(v != "child" for v in src.values()):
            res["ok"] = False
            res["verdict"].append("ERROR [demo r15] se esperaban 2 bucles y axis_source=child en los codos: %s %s" % (jl, src))
    return res


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", nargs="*", default=None)
    p.add_argument("--armature", default=None)
    p.add_argument("--tier", default=None, choices=sorted(TIER_MAX))
    p.add_argument("--demo", nargs="?", const="clean", choices=["clean", "bad", "r15"])
    bx.cli(run, p)
