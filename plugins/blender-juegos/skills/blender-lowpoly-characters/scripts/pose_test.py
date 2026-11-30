"""Pose test: bend bones and measure volume, joint cross-section and self-intersections.

Usage: blender -b f.blend -P pose_test.py -- --obj Body --armature Arm [--bones forearm.L shin.R] [--angles 90 135]
       blender -b f.blend -P pose_test.py -- --obj Head_Geo UpperTorso_Geo ... [--armature Arm] [--include-rigid] [--closed-limb]
       blender -b f.blend -P pose_test.py -- --armature Arm      (every mesh with an Armature modifier on Arm)
       blender -b --factory-startup -P pose_test.py -- --demo [trend|adversarial|r15]
Several objects are joined (evaluated, world space; temp arrays only, the scene is untouched), joint vertices merged
by distance (1e-5 x diagonal) for the topology tests, weights matched by vertex-group NAME.
Method (lab M2): each listed bone is rotated by +angle (every other pose bone at rest).
 axis_source "bone"  (bone axis within 30 deg of head -> main child): rotation about the bone's local X (the limb
                     bends towards the bone's local +Z; inner side = verts with rest local z > 0).
 axis_source "child" (vertical R15-style bones: the limb axis is head -> main child head): the test turn is
                     PERPENDICULAR to the limb, about the WORLD X axis (elbow/knee flexion), built in pose space
                     (Rl = B^-1 R B) so the result is the limb flexion whatever the bone roll. Both directions are
                     measured (+angle and -angle, "direction" forward = tip towards -Y / back); the verdict reads the
                     natural one (arms forward, legs back; ball joints: both).
 "r" everywhere below = the radius of the CHILD limb (the tested bone: forearm for the elbow, shin for the knee)
                  at the joint, not of the parent segment (JSON: radius_m, r_is).
 volume_ratio   = |signed volume| posed / rest over the connected mesh component(s) that carry weight
                  on the bone (volume_mode "components"). A one-piece body dilutes this number: trust cross_section there.
                  Split characters (pieces with OPEN joint rings, game-rigging rule 9) have no closed component: the mode
                  switches to "closed_limb" by itself (--closed-limb forces it): the limb region (faces whose dominant group is
                  the bone, its descendants and, for hinges, its parent; closed rigid accessories left out) is cut from the welded pieces, every cut hole is filled
                  with a fan to the loop centre (as limb_volume.py) and the closed volume is measured at rest and posed.
 cross_section  = min over joint-region verts (|axial| <= r, radial <= 2 r; widened to 2.5 r when no ring lies within +-r) of the distance to the bend
                  axis (line through the bone head along the bend axis) divided by r; the region only holds verts whose
                  DOMINANT weight is the tested bone or its parent (not neighbours hanging beside it);
                  "_inner" only the verts on the inner side (the verdict uses it: odd-sided rings put a vertex on the axis, distance 0 at rest); "_rest" is the same number at rest.
                  Rigid pieces (connected components whose verts all have a single bone with weight >= 0.99: welded accessories)
                  are EXCLUDED by default from the region, the volume and the limb faces (--include-rigid turns it off;
                  --exclude-rigid is accepted and is the default; if EVERY piece carrying the bone is rigid, as in Roblox R15 rigid parts,
                  nothing is excluded for that bone and the first row says so). Without it a rigid shoulder pad dropped the elbow section to 0.25.
 self_intersect_new_pairs = triangle pairs that overlap (sharing no vertex, merged joint verts count as shared) in the pose and not at rest.
 rigid_error_m  = max distance of verts with weight 1 on the bone to the rigid expectation (validates
                  the rotation). Restores every pose bone afterwards.
Verdicts cite SKILL.md rule 3 (hinge) / 4 (shoulder, hip).
"""
import math
import os
import re
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402
import char_budget as cb  # noqa: E402  (gather/weld/limb_axis shared with the budget audit; also builds --demo r15)

VOL_MIN = 0.9          # plan rule 3 / M2
CROSS_MIN = 0.3        # [derivado: M2 1-loop and 3-loop = 0.27 collapse; 2 loops = 0.47]
RX_HINGE = re.compile(r"forearm|lowerarm|lower_arm|shin|calf|lowerleg|lower_leg|elbow|knee")
RX_BALL = re.compile(r"upperarm|upper_arm|shoulder|thigh|upperleg|upper_leg|hip")


def evaluated_arrays(obs):
    """Posed (current pose) evaluated meshes of `obs` joined in world space -> cb.gather dict."""
    return cb.gather(obs, rest=False)


components = cb.components


def signed_volume(co, tris):
    a, b, c = co[tris[:, 0]], co[tris[:, 1]], co[tris[:, 2]]
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)


def overlap_pairs(co, tris, rep=None):
    """Overlapping triangle pairs that share no vertex; `rep` maps vertices to merged ids (welded joints = shared)."""
    tree = BVHTree.FromPolygons(co.tolist(), tris.tolist(), all_triangles=True)
    rt = tris if rep is None else rep[tris]
    ts = [set(t) for t in rt.tolist()]
    return {(i, j) for i, j in tree.overlap(tree) if i < j and not (ts[i] & ts[j])}


class PoseState:
    """Save every pose bone transform, reset to rest, restore on exit."""
    def __init__(self, ao):
        self.ao = ao
        self.saved = {}

    def __enter__(self):
        for pb in self.ao.pose.bones:
            self.saved[pb.name] = (pb.rotation_mode, tuple(pb.location), tuple(pb.rotation_quaternion),
                                   tuple(pb.rotation_euler), tuple(pb.scale))
            pb.rotation_mode = "XYZ"
            pb.location = (0, 0, 0)
            pb.rotation_euler = (0, 0, 0)
            pb.rotation_quaternion = (1, 0, 0, 0)
            pb.scale = (1, 1, 1)
        return self

    def __exit__(self, *a):
        for pb in self.ao.pose.bones:
            m, loc, q, e, sc = self.saved[pb.name]
            pb.location, pb.rotation_quaternion, pb.rotation_euler, pb.scale = loc, q, e, sc
            pb.rotation_mode = m
        bpy.context.view_layer.update()


RX_ARM_HINGE = re.compile(r"forearm|lowerarm|lower_arm|elbow")


def _set_rotation(pb, mode, th_rad, B3, A3, xw):
    """Pose-space rotation of `pb` by th_rad about the world axis xw through the bone head (all else at rest).
    Pose matrix = matrix_local @ Rl with Rl = B^-1 (A^-1 R_world A) B (B = bone rest 3x3 in armature space,
    A = armature world 3x3)."""
    if mode == "bone":
        pb.rotation_euler = (th_rad, 0, 0)
        return
    R = Matrix.Rotation(th_rad, 3, Vector(xw))
    Rl = B3.inverted() @ A3.inverted() @ R @ A3 @ B3
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = Rl.to_quaternion()


def limb_bone_names(ao, bone, hinge, names):
    """Bones whose faces make the limb region of `bone`: the bone, all its descendants and, for hinges (elbow, knee), its parent."""
    out, stack = set(), [bone]
    while stack:
        b = stack.pop()
        out.add(b.name)
        stack.extend(b.children)
    if hinge and bone.parent is not None:
        out.add(bone.parent.name)
    return [n for n in names if n in out]


def limb_region_tris(tris, W, names, limb_names, rep, rigid_v=None):
    """Triangles (welded vertex ids) whose dominant group (largest summed weight over the 3 corners) is in limb_names,
    without triangles that touch the vertices flagged in rigid_v (closed rigid accessories)."""
    idx = [names.index(n) for n in limb_names]
    if not idx:
        return np.zeros((0, 3), dtype=np.int64)
    tw = W[tris[:, 0]] + W[tris[:, 1]] + W[tris[:, 2]]
    own = (tw.sum(axis=1) > 0) & np.isin(np.argmax(tw, axis=1), idx)
    if rigid_v is not None:
        own &= ~rigid_v[tris].any(axis=1)
    t = rep[tris[own]]
    return t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]


def closed_volume(co, T, rep):
    """Signed volume of the triangle region T (welded ids) closed with a fan per open loop (cut holes), the fan centre being the
    mean of the loop vertices of the CURRENT positions `co` (as limb_volume.py)."""
    directed = {(int(a), int(b)) for t in T for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0]))}
    bnd = [(a, b) for a, b in directed if (b, a) not in directed]
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b in bnd:
        parent[find(a)] = find(b)
    loops = {}
    for a, b in bnd:
        loops.setdefault(find(a), set()).update((a, b))
    centre = {k: co[list(v)].mean(axis=0) for k, v in loops.items()}
    extra_co = [centre[k] for k in loops]
    cid = {k: len(co) + i for i, k in enumerate(loops)}
    fan = np.array([(b, a, cid[find(a)]) for a, b in bnd], dtype=np.int64).reshape(-1, 3)
    allco = np.vstack([co] + [np.array(extra_co).reshape(-1, 3)]) if extra_co else co
    return signed_volume(allco, np.vstack([T, fan]))


def measure(obs, ao, bone_name, angles, exclude_rigid=True, closed_limb=False):
    """Rows (one per angle, and per direction for vertical bones) for one bone. Rest pose is restored afterwards."""
    if bone_name not in ao.data.bones:
        raise KeyError("bone not found: %s" % bone_name)
    bone = ao.data.bones[bone_name]
    pb = ao.pose.bones[bone_name]
    rows = []
    with PoseState(ao):
        rest = evaluated_arrays(obs)
        co0, tris, W, names = rest["co"], rest["tris"], rest["W"], rest["names"]
        if bone_name not in names:
            raise KeyError("no object has a vertex group '%s'" % bone_name)
        gi = names.index(bone_name)
        pgi = names.index(bone.parent.name) if (bone.parent and bone.parent.name in names) else None
        rep = cb.weld_rep(co0) if len(obs) > 1 else np.arange(len(co0))
        mwa = ao.matrix_world
        head = np.array(mwa @ bone.head_local)
        a_w, L, src, _ang = cb.limb_axis(ao, bone)
        B3 = bone.matrix_local.to_3x3()
        A3 = mwa.to_3x3().normalized()
        if src == "bone":
            R3 = (mwa.to_3x3() @ B3)
            xw, yw, zw = (np.array(R3.col[i]).astype(float) for i in range(3))
            xw, yw, zw = (v / np.linalg.norm(v) for v in (xw, yw, zw))
            dirs = [(1, None, True)]
        else:
            yw = a_w
            xw = np.array([1.0, 0.0, 0.0])
            xw = xw - (xw @ yw) * yw
            if np.linalg.norm(xw) < 1e-6:
                xw = np.array([0.0, 1.0, 0.0]) - (yw[1]) * yw
            xw = xw / np.linalg.norm(xw)
            zw = np.cross(xw, yw)
            lname = bone_name.lower().replace(".", "_")
            hinge = bool(RX_HINGE.search(lname))
            arm_h = bool(RX_ARM_HINGE.search(lname))
            dirs = []
            for sgn in (1, -1):
                fwd = (zw[1] * sgn) < 0          # tip moves towards -Y (Roblox/Blender front)
                dirs.append((sgn, "forward" if fwd else "back", (not hinge) or (fwd == arm_h)))
        rel0 = co0 - head
        lx0, ly0, lz0 = rel0 @ xw, rel0 @ yw, rel0 @ zw
        radial0 = np.sqrt(lx0 ** 2 + lz0 ** 2)
        own = np.where(W[:, gi] > 0)[0]
        near = own[np.abs(ly0[own] - 0.5 * L) <= 0.25 * L]
        pool = near if len(near) >= 3 else own
        if len(pool) < 3:
            raise ValueError("bone '%s' has no weighted verts" % bone_name)
        r = float(np.median(radial0[pool]))
        # only verts whose dominant weight is this bone or its parent (not neighbours hanging beside it)
        dom = np.where(W.sum(axis=1) > 0, np.argmax(W, axis=1), -1)
        allowed = (dom == gi) | ((dom == pgi) if pgi is not None else False)
        lab = components(len(co0), rest["edges"])          # per-piece connectivity (unmerged)
        rigid_n = 0
        rigid_skipped = False
        rigid_v = np.zeros(len(co0), dtype=bool)
        if exclude_rigid:
            rigid_v = cb.rigid_vertex_mask(len(co0), rest["edges"], W)
            if (~rigid_v[own]).sum() < 3:
                # every piece that carries this bone is rigid (Roblox R15 rigid parts): nothing left to measure, keep them
                rigid_v[:] = False
                exclude_rigid = False
                rigid_skipped = True
            rigid_n = int(rigid_v.sum())
            allowed &= ~rigid_v
        window = 1.0
        region = np.where((np.abs(ly0) <= r) & (radial0 <= 2.0 * r) & allowed)[0]
        if len(region) < 3:   # no loop at the pivot: widen to the nearest rings (value no longer comparable with +-r)
            window = 2.5
            region = np.where((np.abs(ly0) <= window * r) & (radial0 <= 2.0 * r) & allowed)[0]
        if len(region) == 0:
            raise ValueError("no joint-region verts for '%s'%s" % (bone_name, " (all rigid pieces excluded)" if exclude_rigid else ""))
        d0 = np.sqrt(ly0 ** 2 + lz0 ** 2)
        # volume scope: components with weight on this bone (rigid ones excluded unless --include-rigid)
        comp_ids = np.unique(lab[own[~rigid_v[own]]])
        tri_in = np.isin(lab[tris[:, 0]], comp_ids)
        edge_in = np.isin(lab[rest["edges"][:, 0]], comp_ids)
        closed = bool(len(comp_ids)) and bool((rest["edge_faces"][edge_in] == 2).all())
        # pieces with open joint rings (split character): close the limb region instead (limb_volume style)
        use_cl = bool(closed_limb) or not closed
        limb_names = limb_bone_names(ao, bone, bool(RX_HINGE.search(bone_name.lower().replace(".", "_"))), names)
        limb_tris = None
        if use_cl:
            # rigid components that are closed on their own are accessories (dropped from the limb volume); open rigid pieces
            # (a hand split off at the wrist ring) are part of the limb surface and stay, otherwise the cut would add a fake hole
            opn = np.zeros(lab.max() + 1, dtype=bool)
            opn[lab[rest["edges"][rest["edge_faces"] != 2, 0]]] = True
            acc_v = (rigid_v & ~opn[lab]) if exclude_rigid else None
            limb_tris = limb_region_tris(tris, W, names, limb_names, rep, acc_v)
            vol0 = abs(closed_volume(co0, limb_tris, rep)) if len(limb_tris) else 0.0
            closed = vol0 > 0
        else:
            vol0 = abs(signed_volume(co0, tris[tri_in])) if closed else None
        pairs0 = overlap_pairs(co0, tris, rep)
        rigid = np.where(W[:, gi] >= 0.999)[0]
        orig_mode = pb.rotation_mode
        pb.rotation_mode = "XYZ"
        for th in angles:
            for sgn, label, natural in dirs:
                ang = math.radians(th * sgn)
                _set_rotation(pb, src, ang, B3, A3, xw)
                ev = evaluated_arrays(obs)
                co = ev["co"]
                rel = co - head
                ly, lz = rel @ yw, rel @ zw
                d = np.sqrt(ly ** 2 + lz ** 2)
                inner = region[(lz0[region] > 1e-9) if sgn > 0 else (lz0[region] < -1e-9)]
                if closed and use_cl:
                    vol = abs(closed_volume(co, limb_tris, rep))
                else:
                    vol = abs(signed_volume(co, tris[tri_in])) if closed else None
                pairs = overlap_pairs(co, tris, rep) - pairs0
                rot = np.array(Matrix.Rotation(ang, 3, Vector(xw)))
                exp = head + (co0[rigid] - head) @ rot.T if len(rigid) else None
                err = float(np.linalg.norm(co[rigid] - exp, axis=1).max()) if len(rigid) else None
                row = {"bone": bone_name, "angle_deg": th,
                       "volume_ratio": round(vol / vol0, 4) if closed and vol0 else None,
                       "cross_section_over_r": round(float(d[region].min() / r), 4),
                       "cross_section_inner_over_r": round(float(d[inner].min() / r), 4) if len(inner) else None,
                       "cross_section_rest_over_r": round(float(d0[region].min() / r), 4),
                       "self_intersect_new_pairs": len(pairs),
                       "rigid_error_m": round(err, 6) if err is not None else None,
                       "radius_m": round(r, 4), "r_is": "radius of the CHILD limb (bone %s) at the joint" % bone_name,
                       "region_window_r": window,
                       "volume_scope_tris_pct": round(float(100.0 * (len(limb_tris) if use_cl else tri_in.sum()) / len(tris)), 1),
                       "volume_mode": "closed_limb" if use_cl else "components",
                       "axis_source": src}
                if label:
                    row.update({"direction": label, "natural": natural})
                rows.append(row)
        pb.rotation_euler = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.rotation_mode = orig_mode
    if exclude_rigid and rows:
        rows[0]["rigid_verts_excluded"] = rigid_n
    if rigid_skipped and rows:
        rows[0]["rigid_exclusion_skipped"] = "every piece carrying '%s' is rigid: not excluded" % bone_name
    return rows


def verdict_for(rows):
    """WARN lines for the 90-degree rows (only the natural flexion direction of vertical-bone hinges)."""
    out = []
    for row in rows:
        if row["angle_deg"] != 90 or not row.get("natural", True):
            continue
        b = row["bone"] + (" [%s]" % row["direction"] if "direction" in row else "")
        v, n = row["volume_ratio"], row["self_intersect_new_pairs"]
        c = row["cross_section_inner_over_r"]
        if c is None:
            c = row["cross_section_over_r"]
        rule = 4 if RX_BALL.search(b.lower().replace(".", "_")) else 3  # shoulder/hip = 4, anything else = hinge
        if v is not None and v < VOL_MIN:
            out.append("WARN [regla %d] '%s' a 90 grados: volumen %.3f < %g (pierde mas de 10%%): mas bucles o pivote mejor puesto"
                       % (rule, b, v, VOL_MIN))
        if c < CROSS_MIN and row.get("region_window_r", 1.0) <= 1.0:
            out.append("WARN [regla %d] '%s' a 90 grados: seccion %.2f r < %g (pellizco en la cara interior): "
                       "2 bucles a +-0.4 r del pivote (M2: 0.47 r) en vez de 1 o 3 (0.27 r)" % (rule, b, c, CROSS_MIN))
        if n > 0:
            out.append("WARN [regla %d] '%s' a 90 grados: %d pares de triangulos se auto-intersectan (M2: 8-12 con 2-3 bucles, "
                       "0 con 1); acepta si volumen y seccion pasan, o revisa los pesos" % (rule, b, n))
    return out


# ----------------------------------------------------------------------------- demo (lab M2 tube)
RAD, JOINT = 0.05, 0.3


def build_tube(n, joint_xs):
    xs = sorted([0.0, 0.1, 0.2] + list(joint_xs) + [0.4, 0.5, 0.6])
    bm = bmesh.new()
    vs = []
    for x in xs:
        vs.append([bm.verts.new((x, RAD * math.cos(math.pi / n + 2 * math.pi * k / n),
                                 RAD * math.sin(math.pi / n + 2 * math.pi * k / n))) for k in range(n)])
    for i in range(len(xs) - 1):
        for k in range(n):
            k2 = (k + 1) % n
            bm.faces.new([vs[i][k], vs[i][k2], vs[i + 1][k2], vs[i + 1][k]])
    bm.faces.new(vs[0][::-1])
    bm.faces.new(vs[-1])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new("tube")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("tube", me)
    bpy.context.collection.objects.link(ob)
    return ob


def make_armature():
    arm = bpy.data.armatures.new("arm")
    ao = bpy.data.objects.new("arm", arm)
    bpy.context.collection.objects.link(ao)
    bx.select_only([ao])
    bpy.ops.object.mode_set(mode="EDIT")
    b1 = arm.edit_bones.new("b1")
    b1.head, b1.tail = (0, 0, 0), (JOINT, 0, 0)
    b2 = arm.edit_bones.new("b2")
    b2.head, b2.tail = (JOINT, 0, 0), (2 * JOINT, 0, 0)
    b2.parent = b1
    b2.use_connect = True
    bpy.ops.object.mode_set(mode="OBJECT")
    return ao


def skin(ob, ao):
    """Automatic weights (as in lab M2); linear +-0.1 m fallback. Returns the method used."""
    try:
        bx.select_only([ob, ao], active=ao)
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")
        tot = np.array([sum(g.weight for g in v.groups) for v in ob.data.vertices])
        if len(ob.vertex_groups) == 2 and (tot > 1e-6).all():
            return "ARMATURE_AUTO"
        raise RuntimeError("auto weights left unweighted verts")
    except Exception as exc:
        for vg in list(ob.vertex_groups):
            ob.vertex_groups.remove(vg)
        g1, g2 = ob.vertex_groups.new(name="b1"), ob.vertex_groups.new(name="b2")
        for v in ob.data.vertices:
            t = min(max((v.co.x - (JOINT - 0.1)) / 0.2, 0.0), 1.0)
            if 1 - t > 0:
                g1.add([v.index], 1 - t, "REPLACE")
            if t > 0:
                g2.add([v.index], t, "REPLACE")
        ob.parent = ao
        for m in list(ob.modifiers):
            ob.modifiers.remove(m)
        ob.modifiers.new("Armature", "ARMATURE").object = ao
        return "linear_fallback(%s)" % str(exc)[:60]


def demo_configs(kind):
    cfg = {"1loop": [0.3], "2loops_pm0.4r": [0.3 - 0.4 * RAD, 0.3 + 0.4 * RAD]}
    if kind == "adversarial":
        cfg = {"0loops": [], **cfg, "3loops": [0.3 - 0.5 * RAD, 0.3, 0.3 + 0.5 * RAD]}
    return cfg


def run_demo(kind, angles, n=8):
    results = {}
    for name, jx in demo_configs(kind).items():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        ob = build_tube(n, jx)
        ao = make_armature()
        method = skin(ob, ao)
        results[name] = {"weights": method, "verts": len(ob.data.vertices),
                         "rows": measure([ob], ao, "b2", angles)}
    return results


def _bones_default(ao, names):
    return [b.name for b in ao.data.bones
            if (RX_HINGE.search(b.name.lower().replace(".", "_")) or RX_BALL.search(b.name.lower().replace(".", "_")))
            and b.name in names][:8]


def measure_many(obs, ao, bones, angles, exclude_rigid=True, closed_limb=False):
    rows, skipped = [], {}
    for b in bones:
        try:
            rows += measure(obs, ao, b, angles, exclude_rigid, closed_limb)
        except (ValueError, KeyError) as exc:
            skipped[b] = str(exc)
    if not rows:
        raise ValueError("no bone could be measured: %s" % skipped)
    return rows, skipped


def run(obj=None, armature=None, bones=None, angles=None, demo=None, exclude_rigid=True, closed_limb=False, include_rigid=False, **_):
    if include_rigid:
        exclude_rigid = False
    angles = [float(a) if not float(a).is_integer() else int(a) for a in (angles or [90, 135])]
    bx.object_mode()
    if demo == "r15":
        obs, ao = cb.build_r15()
        names = {vg.name for o in obs for vg in o.vertex_groups}
        rows, skipped = measure_many(obs, ao, bones or _bones_default(ao, names), angles, exclude_rigid, closed_limb)
        verdict = verdict_for(rows)
        elbow = [r_ for r_ in rows if r_["bone"] == "LeftLowerArm" and r_["angle_deg"] == 90 and r_.get("natural")]
        cs = elbow[0]["cross_section_inner_over_r"] if elbow else None
        ok = cs is not None and cs >= CROSS_MIN
        return {"ok": ok, "demo": "r15", "objects_n": len(obs), "armature": ao.name,
                "elbow_cross_section_inner_90": cs, "expected": ">= %g" % CROSS_MIN, "rows": rows,
                "skipped": skipped, "verdict": verdict}
    if demo:
        res = run_demo(demo, angles)
        verdict, flat = [], {}
        for name, r in res.items():
            for line in verdict_for(r["rows"]):
                verdict.append("[%s] %s" % (name, line))
            flat[name] = {a["angle_deg"]: (a["volume_ratio"], a["cross_section_over_r"]) for a in r["rows"]}
        out = {"ok": True, "configs": res, "verdict": verdict}
        if "1loop" in flat and "2loops_pm0.4r" in flat:
            ok = all(flat["2loops_pm0.4r"][a][0] > flat["1loop"][a][0] and flat["2loops_pm0.4r"][a][1] > flat["1loop"][a][1]
                     for a in flat["1loop"])
            out["trend_2loops_beat_1loop"] = ok
            out["ok"] = ok
            verdict.append("%s [regla 3] 2 bucles vs 1: volumen y seccion %s (M2: 0.954/0.47 vs 0.916/0.27 a 90 grados)"
                           % ("INFO" if ok else "ERROR", "mejoran" if ok else "NO mejoran"))
        return out
    obs, ao = cb.resolve_objects(obj, armature)
    if ao is None:
        raise ValueError("no armature: pass --armature (or an --obj with an Armature modifier)")
    names = {vg.name for o in obs for vg in o.vertex_groups}
    if not bones:
        bones = _bones_default(ao, names)
        if not bones:
            raise ValueError("no hinge bones found by name; pass --bones")
    rows, skipped = measure_many(obs, ao, bones, angles, exclude_rigid, closed_limb)
    verdict = verdict_for(rows)
    out = {"ok": True, "object": obs[0].name if len(obs) == 1 else [o.name for o in obs], "objects_n": len(obs),
           "armature": ao.name, "r_note": "r = radius of the child limb (the tested bone) at the joint",
           "rows": rows, "verdict": verdict}
    if skipped:
        out["skipped"] = skipped
    return out


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", nargs="*", default=None)
    p.add_argument("--armature", default=None)
    p.add_argument("--bones", nargs="*", default=None)
    p.add_argument("--angles", nargs="*", default=None)
    p.add_argument("--exclude-rigid", action="store_true", dest="exclude_rigid", default=True,
                   help="default: pieces that cannot deform are excluded (kept for compatibility)")
    p.add_argument("--include-rigid", action="store_true", dest="include_rigid", help="turn the rigid-piece exclusion off")
    p.add_argument("--closed-limb", action="store_true", dest="closed_limb",
                   help="measure the volume of the limb region with its cut holes filled (automatic when the pieces are open)")
    p.add_argument("--demo", nargs="?", const="trend", choices=["trend", "adversarial", "r15"])
    bx.cli(run, p)
