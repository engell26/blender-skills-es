"""Audit a rigged game character (Roblox R15 first): names, hierarchy, scale, weights, rest pose, pivots, joints between pieces, symmetry and a range-of-motion (ROM) test.

Usage:
  blender -b f.blend -P rig_audit.py -- [--armature R15_Rig] [--meshes A B ...] [--no-roblox] [--no-rom]
  blender -b --factory-startup -P rig_audit.py -- --demo clean|bad
Python: import rig_audit; rig_audit.run(armature="R15_Rig", rom=True)
No meshes given: every mesh with an Armature modifier that targets the armature. Nothing is modified: the ROM poses are set on the pose
bones and the pose is restored at the end.

STATIC (verdict lines ERROR|WARN|INFO [regla N]):
 R1  the 15 bone names, the exact hierarchy (Root > HumanoidRootNode > ...), <Bone>_Geo meshes parented to the armature. A file whose
     armature OBJECT is called Root and has no Root bone (HumanoidRootNode without parent) is accepted with an INFO.
 R6  object scale 1, no object rotation, pose-bone scale 1, <= 4 influences with w > 0.001, sum 1 +- 1e-3, no unweighted vertex, nothing in
     Root / HumanoidRootNode, use_deform only on the 15 bones.
 R2  bone orientation (vertical / limb / other) and the alignment of the local X axis with the world X (INFO only).
 R3  rest pose from shoulder->wrist: T < 15 deg, A 15-55 (the number is reported), I > 60 (WARN). Lab R4 recommendation (INFO): A30 when the
     game leaves the arms hanging (Roblox), T when there is a lot of arm above the head.
 R4  offset of the elbow and knee pivots from the centre of the mesh section there, in multiples of r (INFO; WARN if > 0.5 r). Lab R6: a
     pivot 0.25 r on the inner side of the bend keeps the most volume, 0.5 r on the outer side keeps the outer length.
 R9  joints between pieces: boundary vertices of two *_Geo pieces that coincide (<= 1e-4 x height) = a joint ring. Reports rings, boundary
     vertices without a partner (ERROR) and the maximum weight difference between partners (ERROR if > 1e-3).
 R5  symmetry: weight difference between vertices mirrored in X (WARN if > 0.01).
ROM (rom=True): absolute poses as in lab R4, world-space rotations so the result does not depend on the bone orientation (vertical or limb):
 arms elevated to -80, -45, 0, +45, +90 deg above the horizontal (about Y, frontal plane); elbows 90, 135 (about X, forearm forward); hips 45,
 90 forward and knees 90, 120 (about X); spine 20 forward; wrists twisted 45, 90 about the forearm axis. Per pose: maximum gap between
 joint-ring partners after deforming, in % of the height (ERROR [regla 9] > 0.1 %), and the volume ratio of the body (the union of the pieces
 when it is closed, else the sum of signed volumes; WARN [regla 5] < 0.85, lab worst case was 0.89). A wrist twist > 60 deg gives
 WARN [regla 7]: R15 has no twist bones and the section of the forearm at the wrist falls to cos^2(theta/2) (lab R2).
Each ROM pose rotates a bone about its pivot: P_new = G P_cur with G the world rotation about the posed head; the basis is
 inv(rest_local) inv(P_parent) P_new, set directly in matrix_basis (no dependence on the bone roll or direction).
--demo clean: the r15_rig demo + full audit, must have no ERROR and orientation_invariance ok (the same figure with limb bones gives the
 same deformed positions, +-1e-4, in every ROM pose). --demo bad: injects (a) weight in Root, (b) 5 influences, (c) a joint ring moved 0.01 H
 in one piece, (d) rest pose I; every fault must give its ERROR/WARN with the right rule.
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bpyx as bx  # noqa: E402
import r15_rig as rr  # noqa: E402

GAP_ERR_PCT = 0.1
VOL_WARN = 0.85
TWIST_WARN_DEG = 60
INFL_EPS = 0.001
SYM_WARN = 0.01


# --------------------------------------------------------------------------- helpers
def _find_armature(a):
    if isinstance(a, bpy.types.Object):
        return a
    if a:
        if a not in bpy.data.objects:
            raise KeyError(f"armadura no encontrada: {a}")
        return bpy.data.objects[a]
    arms = [o for o in bpy.context.scene.objects if o.type == "ARMATURE"]
    for o in arms:
        if "LowerTorso" in o.data.bones:
            return o
    if arms:
        return arms[0]
    raise ValueError("no hay armadura en la escena")


def _find_meshes(arm, meshes):
    if meshes:
        out = []
        for m in meshes:
            ob = m if isinstance(m, bpy.types.Object) else bpy.data.objects.get(m)
            if ob is None:
                raise KeyError(f"malla no encontrada: {m}")
            out.append(ob)
        return out
    return [o for o in bpy.context.scene.objects if o.type == "MESH"
            and any(md.type == "ARMATURE" and md.object == arm for md in o.modifiers)]


def _rest_heads(arm):
    M = np.array(arm.matrix_world)
    out = {}
    for b in arm.data.bones:
        h = M @ np.append(np.array(b.head_local), 1.0)
        t = M @ np.append(np.array(b.tail_local), 1.0)
        out[b.name] = (h[:3], t[:3])
    return out


def _piece_name(ob):
    return ob.name[:-4] if ob.name.endswith("_Geo") else ob.name


def _tris(me):
    me.calc_loop_triangles()
    a = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", a)
    return a.reshape(-1, 3)


def _signed_volume(P, T):
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def _closed(T):
    e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), axis=1)
    _, c = np.unique(e, axis=0, return_counts=True)
    return bool((c == 2).all())


class VolumeModel:
    """Volume of the body from the pieces: sum of closed pieces, else welded union if closed, else signed sum."""

    def __init__(self, pieces, rest_pos, H):
        self.names = [_piece_name(o) for o in pieces]
        self.tris = [_tris(o.data) for o in pieces]
        self.closed = [_closed(t) for t in self.tris]
        self.off = np.cumsum([0] + [len(p) for p in rest_pos])
        self.mode = "pieces_closed"
        if not all(self.closed):
            allp = np.concatenate(rest_pos)
            key = np.round(allp / (1e-6 * H)).astype(np.int64)
            _, self.inv = np.unique(key, axis=0, return_inverse=True)
            self.inv = self.inv.ravel()
            self.U = np.concatenate([t + o for t, o in zip(self.tris, self.off[:-1])])
            self.U = self.inv[self.U]
            self.nu = int(self.inv.max()) + 1
            self.mode = "union" if _closed(self.U) else "signed_sum_open"
        self.rest = self.volume(rest_pos)

    def volume(self, pos):
        if self.mode == "union":
            allp = np.concatenate(pos)
            acc = np.zeros((self.nu, 3))
            cnt = np.zeros(self.nu)
            np.add.at(acc, self.inv, allp)
            np.add.at(cnt, self.inv, 1)
            return _signed_volume(acc / cnt[:, None], self.U)
        return sum(_signed_volume(p, t) for p, t in zip(pos, self.tris))


def _eval_positions(pieces):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    out = []
    for ob in pieces:
        eo = ob.evaluated_get(dg)
        me = eo.to_mesh()
        try:
            a = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("co", a)
        finally:
            eo.to_mesh_clear()
        M = np.array(eo.matrix_world)
        a = a.reshape(-1, 3)
        out.append(a @ M[:3, :3].T + M[:3, 3])
    return out


# --------------------------------------------------------------------------- pose engine (world-space rotations)
def _rot_about(axis, ang, pivot):
    axis = rr.unit(np.asarray(axis, float))
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    R = np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * (K @ K)
    G = np.eye(4)
    G[:3, :3] = R
    G[:3, 3] = pivot - R @ pivot
    return G


def set_pose(arm, ops):
    """ops: {bone: [(axis_world, angle_rad), ...]}; every other bone stays at rest. Rotations are about the posed head of the bone."""
    Mo = np.array(arm.matrix_world)
    Mi = np.linalg.inv(Mo)
    bones = arm.data.bones
    order, seen = [], set()

    def visit(b):
        if b.name in seen:
            return
        if b.parent:
            visit(b.parent)
        seen.add(b.name)
        order.append(b)
    for b in bones:
        visit(b)
    Rb = {b.name: np.array(b.matrix_local) for b in bones}
    Pnew = {}
    for b in order:
        Pp = Pnew[b.parent.name] if b.parent else np.eye(4)
        Rl = np.linalg.inv(Rb[b.parent.name]) @ Rb[b.name] if b.parent else Rb[b.name]
        Pcur = Pp @ Rl
        Pn = Pcur
        for axis, ang in ops.get(b.name, []):
            ax = Mi[:3, :3] @ np.asarray(axis, float)          # world axis -> armature space
            Pn = _rot_about(ax, ang, Pn[:3, 3]) @ Pn
        Pnew[b.name] = Pn
        arm.pose.bones[b.name].matrix_basis = Matrix((np.linalg.inv(Rl) @ np.linalg.inv(Pp) @ Pn).tolist())
    bpy.context.view_layer.update()


def rom_poses(heads, cx):
    """List of (name, ops, meta). Absolute arm elevations; flexions relative to the rest pose."""
    X, Y = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)
    poses = []
    for tgt in (-80, -45, 0, 45, 90):
        ops = {}
        for s in ("Left", "Right"):
            out = 1.0 if heads[s + "UpperArm"][0][0] - cx >= 0 else -1.0
            v = heads[s + "LowerArm"][0] - heads[s + "UpperArm"][0]
            elev = math.degrees(math.atan2(v[2], out * v[0]))
            ops[s + "UpperArm"] = [(Y, -out * math.radians(tgt - elev))]
        poses.append(("arms %+d" % tgt, ops, {}))
    for th in (90, 135):
        poses.append(("elbow %d" % th, {s + "LowerArm": [(X, -math.radians(th))] for s in ("Left", "Right")}, {}))
    for th in (45, 90):
        poses.append(("hip %d" % th, {s + "UpperLeg": [(X, -math.radians(th))] for s in ("Left", "Right")}, {}))
    for th in (90, 120):
        poses.append(("knee %d" % th, {s + "LowerLeg": [(X, math.radians(th))] for s in ("Left", "Right")}, {}))
    poses.append(("spine 20", {"UpperTorso": [(X, -math.radians(20))]}, {}))
    for th in (45, 90):
        ops = {}
        for s in ("Left", "Right"):
            ops[s + "Hand"] = [(rr.unit(heads[s + "Hand"][0] - heads[s + "LowerArm"][0]), math.radians(th))]
        poses.append(("wrist twist %d" % th, ops, {"twist": th}))
    return poses


def run_rom(arm, pieces, H, jr, keep=False):
    heads = _rest_heads(arm)
    cx = float(np.mean([heads["LeftUpperArm"][0][0], heads["RightUpperArm"][0][0]]))
    saved = {pb.name: pb.matrix_basis.copy() for pb in arm.pose.bones}
    results, positions = [], {}
    try:
        set_pose(arm, {})
        rest_pos = _eval_positions(pieces)
        vm = VolumeModel(pieces, rest_pos, H)
        names = [_piece_name(o) for o in pieces]
        idx = {n: i for i, n in enumerate(names)}
        near = [(idx[a], va, idx[b], vb) for a, va, b, vb in jr["near"] if a in idx and b in idx]
        for name, ops, meta in [("rest", {}, {})] + rom_poses(heads, cx):
            set_pose(arm, ops)
            pos = _eval_positions(pieces)
            gap = max([float(np.linalg.norm(pos[a][va] - pos[b][vb])) for a, va, b, vb in near] or [0.0]) / H * 100
            res = {"pose": name, "gap_pct": round(gap, 4), "vol_ratio": round(vm.volume(pos) / vm.rest, 4)}
            if meta.get("twist"):
                res["twist_section_pred"] = round(math.cos(math.radians(meta["twist"]) / 2) ** 2, 3)
            results.append(res)
            if keep:
                positions[name] = np.concatenate(pos)
    finally:
        for pb in arm.pose.bones:
            pb.matrix_basis = saved[pb.name]
        bpy.context.view_layer.update()
    return results, vm.mode, positions


# --------------------------------------------------------------------------- static checks
def rigid_vertex_mask(ob):
    """True for the vertices of rigid components: connected pieces of the mesh whose every vertex has ONE bone with weight >= 0.99
    (accessories welded into a piece). The body of a piece blends at its joints, so it is never rigid."""
    me = ob.data
    n = len(me.vertices)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for e in me.edges:
        ra, rb = find(e.vertices[0]), find(e.vertices[1])
        if ra != rb:
            parent[ra] = rb
    lab = np.array([find(i) for i in range(n)], dtype=np.int64)
    top_g = np.full(n, -1, dtype=np.int64)
    top_w = np.zeros(n)
    for v in me.vertices:
        for g in v.groups:
            if g.weight > top_w[v.index]:
                top_w[v.index], top_g[v.index] = g.weight, g.group
    rigid = np.zeros(n, dtype=bool)
    for c in np.unique(lab):
        m = lab == c
        if (top_w[m] >= 0.99).all() and len(set(top_g[m].tolist())) == 1:
            rigid[m] = True
    return rigid


def _flat_rings(V, a, P, tol):
    """Complete flat rings of V along axis a: vertices within tol of one plane s=(V-P).a, >= 6 of them, surrounding their centre
    (largest angular gap <= 100 deg). -> list of (s, centre(3), mean radius) sorted by s."""
    s = (V - P) @ a
    ref = np.array([0.0, 1.0, 0.0]) if abs(a[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    e1 = rr.unit(np.cross(a, ref))
    e2 = np.cross(a, e1)
    rings, left = [], np.ones(len(V), dtype=bool)
    while left.sum() >= 6:
        idx = np.where(left)[0]
        sl = s[idx]
        cnt = (np.abs(sl[:, None] - sl[None, :]) <= tol).sum(1)
        k = int(np.argmax(cnt))
        if cnt[k] < 6:
            break
        g = idx[np.abs(sl - sl[k]) <= tol]
        left[g] = False
        Q = V[g]
        c = Q.mean(0)
        d = Q - c
        ang = np.sort(np.arctan2(d @ e2, d @ e1))
        gaps = np.diff(np.append(ang, ang[0] + 2 * math.pi))
        rad = np.linalg.norm(d - np.outer(d @ a, a), axis=1)
        if gaps.max() > math.radians(100) or rad.mean() < 1e-9:
            continue
        rings.append((float(s[g].mean()), c, float(rad.mean())))
    rings.sort(key=lambda r: r[0])
    return rings


def _section_offset(P, A, B, V, signed_axis, tol=None):
    """Offset of pivot P from the centre of the mesh section there, in r (r = mean radius of the joint rings). V = vertices of the member
    pieces WITHOUT rigid components. The section is taken from the nearest complete flat ring on each side of the pivot plane (normal to the
    bend bisector); the ring centres are interpolated linearly at the plane. -> (norm_r, signed_r, r) or None when there is no ring on a side."""
    a1, a2 = rr.unit(P - A), rr.unit(B - P)
    a = rr.unit(a1 + a2)
    if np.linalg.norm(a) < 1e-9:
        a = a2
    Lmin = min(np.linalg.norm(P - A), np.linalg.norm(B - P))
    tol = tol if tol is not None else 0.004 * Lmin
    if len(V) < 6:
        return None
    rings = [r for r in _flat_rings(V, a, P, tol) if abs(r[0]) <= Lmin]
    neg = [r for r in rings if r[0] <= 0]
    pos = [r for r in rings if r[0] > 0]
    if not neg or not pos:
        return None
    r0, r1 = max(neg, key=lambda r: r[0]), min(pos, key=lambda r: r[0])
    t = (0.0 - r0[0]) / (r1[0] - r0[0])
    c = r0[1] + (r1[1] - r0[1]) * t
    r = (r0[2] + r1[2]) / 2
    off = P - c
    off = off - (off @ a) * a
    return float(np.linalg.norm(off) / r), float(off @ signed_axis / r), float(r)


def _check_symmetry(data, cx, H):
    import mathutils.kdtree as kdt
    perm = [rr.ALL_BONES.index(rr.mirror_name(n)) for n in rr.ALL_BONES]
    mx, matched, unmatched, tot = 0.0, 0, 0, 0
    for nm, d in data.items():
        m = rr.mirror_name(nm)
        if m not in data:
            continue
        B = data[m]
        kd = kdt.KDTree(len(B["V"]))
        for i, p in enumerate(B["V"]):
            kd.insert(Vector(p), i)
        kd.balance()
        for i, p in enumerate(d["V"]):
            q = Vector((2 * cx - p[0], p[1], p[2]))
            _, j, dist = kd.find(q)
            tot += 1
            if dist > 1e-3 * H:
                unmatched += 1
                continue
            matched += 1
            mx = max(mx, float(np.abs(d["W"][i] - B["W"][j][perm]).max()))
    return {"max_wdiff": round(mx, 5), "matched": matched, "unmatched": unmatched, "total": tot}


def run(armature=None, meshes=None, roblox=True, rom=True, demo=None, _keep=False):
    if demo is not None:
        return _demo(demo if isinstance(demo, str) else "clean")
    bx.object_mode()
    arm = _find_armature(armature)
    pieces = _find_meshes(arm, meshes)
    if not pieces:
        raise ValueError("no hay mallas con modificador Armature hacia %s" % arm.name)
    v = []
    out = {"ok": True, "armature": arm.name, "meshes": len(pieces)}
    bones = {b.name: b for b in arm.data.bones}
    heads = _rest_heads(arm)
    allV = np.concatenate([rr.world_verts(o) for o in pieces])
    H = float(allV[:, 2].max() - allV[:, 2].min())
    cx = float((allV[:, 0].max() + allV[:, 0].min()) / 2)
    out["height"] = round(H, 4)

    # ---- R1 names, hierarchy, pieces
    if roblox:
        missing = [n for n in rr.SKIN if n not in bones]
        if missing:
            v.append("ERROR [regla 1] faltan huesos R15: %s" % missing)
        has_root = "Root" in bones
        if not has_root:
            if arm.name == "Root":
                v.append("INFO [regla 1] no hay hueso Root: el objeto armadura se llama Root y HumanoidRootNode no tiene padre (aceptado)")
            else:
                v.append("ERROR [regla 1] falta el hueso Root (y el objeto armadura no se llama Root)")
        elif bones["Root"].parent:
            v.append("ERROR [regla 1] Root debe ser raiz: tiene padre %s" % bones["Root"].parent.name)
        if "HumanoidRootNode" not in bones:
            v.append("ERROR [regla 1] falta HumanoidRootNode")
        for n in rr.SKIN + (["HumanoidRootNode"] if "HumanoidRootNode" in bones else []):
            if n not in bones:
                continue
            exp = rr.PARENT[n]
            got = bones[n].parent.name if bones[n].parent else None
            if n == "HumanoidRootNode" and not has_root:
                exp = None
            if got != exp:
                v.append("ERROR [regla 1] padre de %s es %s, debe ser %s" % (n, got, exp))
        extra = [n for n in bones if n not in rr.ALL_BONES]
        if extra:
            v.append("WARN [regla 1] huesos fuera del esqueleto R15: %s" % extra)
        names = {_piece_name(o) for o in pieces if o.name.endswith("_Geo")}
        miss_geo = [n for n in rr.SKIN if n not in names]
        if miss_geo:
            v.append("ERROR [regla 1] faltan mallas <Hueso>_Geo: %s" % miss_geo)
        bad_geo = [o.name for o in pieces if not o.name.endswith("_Geo") or _piece_name(o) not in rr.SKIN]
        if bad_geo:
            v.append("WARN [regla 1] mallas con nombre fuera de <Hueso>_Geo: %s" % bad_geo)
        bad_par = [o.name for o in pieces if o.parent != arm]
        if bad_par:
            v.append("ERROR [regla 1] mallas no emparentadas a la armadura %s: %s" % (arm.name, bad_par))
        if not miss_geo and not extra and not bad_geo and not bad_par:
            v.append("INFO [regla 1] 15 huesos R15, jerarquia correcta y 15 mallas <Hueso>_Geo emparentadas a %s" % arm.name)

    # ---- R6 transforms, deform flags, weights
    for o in [arm] + list(pieces):
        sc = np.array(o.matrix_world.to_scale())
        eu = o.matrix_world.to_euler()
        if np.abs(sc - 1).max() > 1e-4:
            v.append("ERROR [regla 6] escala de %s = (%.3f, %.3f, %.3f): aplica la escala (Ctrl+A)" % ((o.name,) + tuple(sc)))
        if max(abs(eu.x), abs(eu.y), abs(eu.z)) > 1e-4:
            v.append("ERROR [regla 6] rotacion de objeto en %s (%.1f, %.1f, %.1f deg): aplica la rotacion" %
                     ((o.name,) + tuple(math.degrees(a) for a in eu)))
    bad_ps = [pb.name for pb in arm.pose.bones if np.abs(np.array(pb.scale) - 1).max() > 1e-4]
    if bad_ps:
        v.append("ERROR [regla 6] huesos con escala de pose distinta de 1: %s" % bad_ps)
    dirty = [pb.name for pb in arm.pose.bones if np.abs(np.array(pb.matrix_basis) - np.eye(4)).max() > 1e-5]
    if dirty:
        v.append("WARN [regla 3] la armadura no esta en reposo (%d huesos con pose); las comprobaciones estaticas usan la malla sin pose" % len(dirty))
    if roblox:
        bad_def = [n for n, b in bones.items() if (n in rr.NONDEFORM) == b.use_deform and n in rr.ALL_BONES]
        if bad_def:
            v.append("WARN [regla 6] use_deform incorrecto (Root/HumanoidRootNode False, el resto True): %s" % bad_def)
    gt4 = unw = badsum = rootw = 0
    ex4 = exr = None
    foreign = set()
    maxinf = 0
    multi = 0
    nverts = 0
    for o in pieces:
        M, fg = rr.weights_matrix(o)
        foreign.update(fg)
        inf = (M > INFL_EPS).sum(1)
        s = M.sum(1)
        maxinf = max(maxinf, int(inf.max()))
        n4 = int((inf > 4).sum())
        if n4 and ex4 is None:
            ex4 = "%s v%d" % (o.name, int(np.argmax(inf)))
        gt4 += n4
        unw += int((s <= 1e-9).sum())
        badsum += int((np.abs(s - 1) > 1e-3).sum() - (s <= 1e-9).sum())
        rw = (M[:, :2] > 1e-6).any(1)
        if rw.any() and exr is None:
            exr = "%s v%d" % (o.name, int(np.argmax(rw)))
        rootw += int(rw.sum())
        multi += int((inf > 1).sum())
        nverts += len(M)
    out["weights"] = {"verts": nverts, "max_influences": maxinf, "verts_gt4": gt4, "unweighted": unw, "sum_off": badsum,
                      "root_weight": rootw, "multi_influence_pct": round(100 * multi / max(nverts, 1), 2)}
    if gt4:
        v.append("ERROR [regla 6] %d vertices con mas de 4 influencias (peso > %.3f), p.ej. %s" % (gt4, INFL_EPS, ex4))
    if unw:
        v.append("ERROR [regla 6] %d vertices sin peso" % unw)
    if badsum:
        v.append("ERROR [regla 6] %d vertices con suma de pesos fuera de 1 +- 1e-3" % badsum)
    if rootw:
        v.append("ERROR [regla 6] %d vertices con peso en Root/HumanoidRootNode, p.ej. %s" % (rootw, exr))
    if foreign:
        v.append("WARN [regla 6] grupos de vertices que no son huesos R15: %s" % sorted(foreign))
    if not (gt4 or unw or badsum or rootw):
        v.append("INFO [regla 6] pesos: max %d influencias, 0 sin peso, suma 1, nada en Root/HumanoidRootNode" % maxinf)
    v.append("INFO [regla 5] %.1f %% de los vertices con mas de 1 influencia (low poly rigido: pocos, solo anillos de junta)" %
             out["weights"]["multi_influence_pct"])

    if roblox and all(n in bones for n in rr.SKIN):
        # ---- R2 orientation
        vert = limb = other = 0
        for n in rr.SKIN:
            h, t = heads[n]
            d = rr.unit(t - h)
            kid = [c for c in rr.SKIN if rr.PARENT[c] == n]
            if d[2] > 0.99999:
                vert += 1
            elif kid and min(np.linalg.norm(t - heads[c][0]) for c in kid) < 1e-4 * H:
                limb += 1
            elif rr.END[n] in ("HeadTop",) or rr.END[n].endswith(("HandTip", "Toe")):
                limb += 1
            else:
                other += 1
        kind = "vertical" if vert >= 14 else "miembro" if limb >= 10 and other == 0 else "mixta/otra"
        xs = {n: round(float(np.array(bones[n].matrix_local.to_3x3() @ Vector((1, 0, 0)))[0]), 3)
              for n in ("LeftLowerArm", "LeftLowerLeg")}
        out["orientation"] = {"kind": kind, "vertical": vert, "limb": limb, "other": other, "local_x_dot_world_x": xs}
        v.append("INFO [regla 2] orientacion %s (%d verticales, %d de miembro, %d otras); X local . X mundial: codo %s, rodilla %s" %
                 (kind, vert, limb, other, xs["LeftLowerArm"], xs["LeftLowerLeg"]))
        # ---- R3 rest pose
        J = {n: heads[n][0] for n in rr.SKIN}
        ang = rr.arm_angle_deg(J)
        cls = rr.classify_rest(ang)
        out["rest_pose"] = {"arm_angle_deg": round(ang, 1), "class": cls}
        if cls == "I":
            v.append("WARN [regla 3] reposo I: brazo %.1f deg bajo la horizontal (> 60): el hombro y el codo deforman peor (lab R4, I peor caso 0.18); "
                     "usa A30 si el juego deja los brazos colgando, T si hay mucho brazo por encima de la cabeza" % ang)
        else:
            v.append("INFO [regla 3] reposo %s: brazo %.1f deg bajo la horizontal; recomendacion del lab: A30 si el juego deja los brazos "
                     "colgando (Roblox), T si hay mucho brazo por encima de la cabeza" % (cls, ang))
        # ---- R4 pivots
        by = {_piece_name(o): rr.world_verts(o)[~rigid_vertex_mask(o)] for o in pieces}
        piv = {}
        for s in ("Left", "Right"):
            for pb, cb, nxt, ax in ((s + "UpperArm", s + "LowerArm", s + "Hand", 1.0), (s + "UpperLeg", s + "LowerLeg", s + "Foot", -1.0)):
                if pb in by and cb in by:
                    Vp = np.concatenate([by[pb], by[cb]])
                    res = _section_offset(heads[cb][0], heads[pb][0], heads[nxt][0], Vp, np.array([0.0, ax, 0.0]))
                    if res is None:
                        piv[cb] = None
                        v.append("INFO [regla 4] pivote %s: no medible (no hay un anillo plano completo a cada lado del pivote en las piezas del miembro)" % cb)
                        continue
                    nr, sg, r_ = res
                    piv[cb] = {"offset_r": round(nr, 3), "outer_r": round(sg, 3), "r": round(r_, 4)}
        out["pivots"] = piv
        for n, d in piv.items():
            if d is None:
                continue
            lvl = "WARN" if d["offset_r"] > 0.5 else "INFO"
            v.append("%s [regla 4] pivote %s a %.2f r del centro de la seccion (r=%.4f; %+.2f r hacia el lado exterior del doblez)%s" %
                     (lvl, n, d["offset_r"], d["r"], d["outer_r"], ": reubica el pivote" if lvl == "WARN" else ""))

        # ---- R9 joints between pieces
        jr = rr.joint_report(pieces, H)
        rings = {"%s|%s" % k: d["rings"] for k, d in jr["pairs"].items()}
        unp = {k: n for k, n in jr["unpaired"].items() if n}
        wd = max([d["wdiff"] for d in jr["pairs"].values()] or [0.0])
        out["joints"] = {"pairs": len(rings), "rings": sum(rings.values()), "boundary_verts": sum(jr["boundary"].values()),
                         "unpaired": unp, "wdiff_max": wd, "rings_by_pair": rings}
        if unp:
            v.append("ERROR [regla 9] vertices de borde sin pareja (la junta se abre al deformar): %s" % unp)
        if wd > 1e-3:
            v.append("ERROR [regla 9] diferencia de pesos entre vertices de junta emparejados %.4f > 0.001" % wd)
        v.append("INFO [regla 9] %d pares de piezas comparten anillo (%d anillos), %d vertices de borde, %d sin pareja, "
                 "diferencia de pesos max %.1e" % (len(rings), sum(rings.values()), sum(jr["boundary"].values()), sum(unp.values()), wd))
        if not jr["boundary"] or not sum(jr["boundary"].values()):
            v.append("INFO [regla 9] ninguna pieza tiene borde abierto (piezas tapadas o independientes): no hay anillos compartidos que medir")

        # ---- symmetry
        sym = _check_symmetry(jr["pieces"], cx, H)
        out["symmetry"] = sym
        if sym["matched"] == 0:
            v.append("INFO [regla 5] simetria: ningun vertice tiene espejo en X (malla asimetrica)")
        elif sym["max_wdiff"] > SYM_WARN:
            v.append("WARN [regla 5] simetria: diferencia de pesos max %.3f entre vertices espejo (%d de %d con espejo)" %
                     (sym["max_wdiff"], sym["matched"], sym["total"]))
        else:
            v.append("INFO [regla 5] simetria: diferencia de pesos max %.4f en %d vertices espejo (%d sin espejo)" %
                     (sym["max_wdiff"], sym["matched"], sym["unmatched"]))

        # ---- ROM
        if rom:
            res, mode, pos = run_rom(arm, pieces, H, jr, keep=_keep)
            out["rom"] = res
            out["rom_volume_mode"] = mode
            if _keep:
                out["_positions"] = pos
            g = max(res, key=lambda d: d["gap_pct"])
            vmin = min(res, key=lambda d: d["vol_ratio"])
            vmax = max(res, key=lambda d: d["vol_ratio"])
            bad_g = [d["pose"] for d in res if d["gap_pct"] > GAP_ERR_PCT]
            if bad_g:
                v.append("ERROR [regla 9] hueco en las juntas > %.1f %% de la altura en %d poses (max %.3f %% en '%s')" %
                         (GAP_ERR_PCT, len(bad_g), g["gap_pct"], g["pose"]))
            elif not jr["near"]:
                v.append("INFO [regla 11] ROM %d poses: no hay anillos abiertos entre piezas, el hueco en juntas no se puede medir "
                         "(piezas cerradas o independientes: se solapan o se separan segun la pose)" % (len(res) - 1))
            else:
                v.append("INFO [regla 11] ROM %d poses: hueco max en juntas %.4f %% de la altura (limite %.1f %%)" %
                         (len(res) - 1, g["gap_pct"], GAP_ERR_PCT))
            if abs(res[0]["vol_ratio"] - 1) > 1e-4:
                v.append("WARN [regla 11] el reposo no reproduce el volumen (%.4f): revisa la medida" % res[0]["vol_ratio"])
            if vmin["vol_ratio"] < VOL_WARN:
                v.append("WARN [regla 5] vol_ratio %.3f en '%s' < %.2f: el volumen se pierde (lab: peor caso 0.89)" %
                         (vmin["vol_ratio"], vmin["pose"], VOL_WARN))
            v.append("INFO [regla 11] vol_ratio del cuerpo (%s) entre %.3f ('%s') y %.3f ('%s')" %
                     (mode, vmin["vol_ratio"], vmin["pose"], vmax["vol_ratio"], vmax["pose"]))
            tw = [d for d in res if "twist_section_pred" in d and int(d["pose"].split()[-1]) > TWIST_WARN_DEG]
            if tw:
                t = tw[-1]
                v.append("WARN [regla 7] torsion de muneca %s deg > %d: R15 no tiene huesos twist; la seccion del antebrazo en la muneca "
                         "cae a cos^2(theta/2) = %.2f (lab R2); limita la torsion en el juego" %
                         (t["pose"].split()[-1], TWIST_WARN_DEG, t["twist_section_pred"]))
    out["verdict"] = v
    out["ok"] = not any(x.startswith("ERROR") for x in v)
    return out


# --------------------------------------------------------------------------- demo
def _inject(arm, H):
    done = {}
    bpy.context.view_layer.update()
    ob = bpy.data.objects["Head_Geo"]
    v0 = 5
    hv = ob.vertex_groups.get("Head")
    hv.add([v0], 0.7, "REPLACE")
    ob.vertex_groups.new(name="Root").add([v0], 0.3, "REPLACE")
    done["a"] = "Head_Geo v5: Head 0.7 + Root 0.3"
    ob = bpy.data.objects["UpperTorso_Geo"]
    bvt = set(rr.boundary_edges(rr.mesh_faces(ob.data)).ravel().tolist())
    v3 = next(i for i in range(len(ob.data.vertices)) if i not in bvt)
    for nm in ("UpperTorso", "LowerTorso", "Head", "LeftUpperArm", "RightUpperArm"):
        g = ob.vertex_groups.get(nm) or ob.vertex_groups.new(name=nm)
        g.add([v3], 0.2, "REPLACE")
    done["b"] = "UpperTorso_Geo v%d (not on a joint ring): 5 groups at 0.2" % v3
    ob = bpy.data.objects["LeftLowerArm_Geo"]
    elbow = np.array(arm.data.bones["LeftLowerArm"].head_local)
    faces = rr.mesh_faces(ob.data)
    bv = set(rr.boundary_edges(faces).ravel().tolist())
    moved = 0
    for i in bv:
        if np.linalg.norm(np.array(ob.data.vertices[i].co) - elbow) < 0.08:
            ob.data.vertices[i].co.z += 0.01 * H
            moved += 1
    ob.data.update()
    done["c"] = "LeftLowerArm_Geo: %d elbow-ring vertices moved %.4f in Z" % (moved, 0.01 * H)
    return done


def _has(v, level, rule, text=""):
    return any(x.startswith("%s [regla %d]" % (level, rule)) and text in x for x in v)


def _demo(kind):
    bad = kind == "bad"
    r = rr._demo(kind=kind, arm_deg=70.0 if bad else 30.0, bone_axis="vertical")
    arm = bpy.data.objects[rr.ARM_NAME]
    H = r["height"]
    inj = _inject(arm, H) if bad else {}
    res = run(armature=arm, rom=True, _keep=not bad)
    v = res["verdict"]
    res["rig"] = {"tris": r["tris_total"], "pieces": len(r["pieces"]), "weight_accuracy_pct": r["demo"]["weight_accuracy_pct"],
                  "rig_verdict_errors": [x for x in r["verdict"] if x.startswith("ERROR")]}
    if bad:
        chk = {"a_root_weight": _has(v, "ERROR", 6, "Root/HumanoidRootNode"), "b_5_influences": _has(v, "ERROR", 6, "mas de 4 influencias"),
               "c_joint_moved": _has(v, "ERROR", 9, "sin pareja"), "c_rom_gap": _has(v, "ERROR", 9, "hueco"),
               "d_rest_I": _has(v, "WARN", 3, "reposo I")}
        res["demo"] = {"kind": "bad", "injected": inj, "checks": chk, "expect": "each fault gives its ERROR/WARN with the right rule",
                       "expectation_met": bool(all(chk.values()) and not res["ok"])}
    else:
        posA = res.pop("_positions")
        # same figure with limb-oriented bones
        rr._demo(kind="clean", arm_deg=30.0, bone_axis="limb")
        arm2 = bpy.data.objects[rr.ARM_NAME]
        resB = run(armature=arm2, rom=True, _keep=True)
        posB = resB.pop("_positions")
        dev = {k: float(np.abs(posA[k] - posB[k]).max()) for k in posA}
        mx = max(dev.values())
        inv = {"ok": bool(mx <= 1e-4), "max_dev": mx, "worst_pose": max(dev, key=dev.get), "poses": len(dev),
               "orientation_B": resB["orientation"]["kind"], "orientation_A": res["orientation"]["kind"]}
        res["orientation_invariance"] = inv
        if not inv["ok"]:
            v.append("ERROR [regla 2] orientation_invariance: las posiciones deformadas dependen de la orientacion del hueso (max %.2e)" % mx)
            res["ok"] = False
        else:
            v.append("INFO [regla 2] orientation_invariance ok: vertical vs miembro dan las mismas posiciones deformadas (max %.1e, %d poses)" %
                     (mx, len(dev)))
        res["demo"] = {"kind": "clean", "expect": "no ERROR and orientation_invariance ok", "expectation_met": bool(res["ok"] and inv["ok"])}
    return res


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--armature", default=None)
    p.add_argument("--meshes", nargs="*", default=None)
    p.add_argument("--no-roblox", dest="roblox", action="store_false")
    p.add_argument("--no-rom", dest="rom", action="store_false")
    p.add_argument("--demo", nargs="?", const="clean", choices=["clean", "bad"], default=None)
    bx.cli(run, p)
