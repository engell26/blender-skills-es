"""Build and verify all-quad edge-flow patterns (3->1, 3-5 pole pair, 4->2, 5-pole fan, loop end).

Usage: blender -b --factory-startup -P patterns.py -- --demo [--pattern NAME] [--save f.blend]
Each builder returns a fresh bmesh; verify() asserts all-quad + manifold + no flips and
reports REAL valences (poles = interior verts with valence != 4). Boundary verts are assumed
to continue into a regular quad grid outside, so only interior valences are poles.
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402


# ---------------------------------------------------------------- engine
def _bm_from_faces(faces, coords=None, alias=None):
    """faces: tuples of vertex names. alias maps a name to the name it is merged into."""
    alias = alias or {}
    canon = lambda n: alias.get(n, n)  # noqa: E731
    bm = bmesh.new()
    layer = bm.verts.layers.string.new("name")  # create before any vert exists
    verts = {}
    for f in faces:
        for n in map(canon, f):
            if n not in verts:
                co = (coords or {}).get(n, (0.0, 0.0, 0.0))
                verts[n] = bm.verts.new(co)
                verts[n][layer] = n.encode()
    for f in faces:
        bm.faces.new([verts[canon(n)] for n in f])
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    return bm, verts


def _vname(bm, v):
    return v[bm.verts.layers.string.get("name")].decode()


def _boundary_cycle(bm):
    nxt = {}
    for e in bm.edges:
        if len(e.link_faces) == 1:
            nxt.setdefault(e.verts[0], []).append(e.verts[1])
            nxt.setdefault(e.verts[1], []).append(e.verts[0])
    start = next(iter(nxt))
    cyc, prev, cur = [start], None, start
    while True:
        cand = [n for n in nxt[cur] if n is not prev]
        n = cand[0]
        if n is start:
            break
        cyc.append(n)
        prev, cur = cur, n
    return cyc


def _embed_rect(bm, verts, tl, tr, br, bl, w, h):
    """Tutte embedding: corners on a w x h rectangle, side verts evenly spaced, interior harmonic."""
    cyc = _boundary_cycle(bm)
    corners = [verts[n] for n in (tl, tr, br, bl)]
    i0 = cyc.index(corners[0])
    for step in (1, -1):
        order = [cyc[(i0 + step * k) % len(cyc)] for k in range(len(cyc))]
        hits = [v for v in order if v in corners]
        if hits[1] is corners[1]:
            break
    else:
        raise ValueError("corners not in cyclic order")
    pos, idx = {}, [order.index(c) for c in corners] + [len(order)]
    pts = [(0, h), (w, h), (w, 0), (0, 0), (0, h)]
    for k in range(4):
        a, b = idx[k], idx[k + 1]
        for j in range(a, b):
            t = (j - a) / (b - a)
            x = pts[k][0] + (pts[k + 1][0] - pts[k][0]) * t
            y = pts[k][1] + (pts[k + 1][1] - pts[k][1]) * t
            pos[order[j]] = (x, y)
    inner = [v for v in bm.verts if v not in pos]
    ix = {v: i for i, v in enumerate(inner)}
    A, bx_, by_ = np.zeros((len(inner), len(inner))), np.zeros(len(inner)), np.zeros(len(inner))
    for v in inner:
        i = ix[v]
        A[i, i] = len(v.link_edges)
        for e in v.link_edges:
            o = e.other_vert(v)
            if o in ix:
                A[i, ix[o]] -= 1
            else:
                bx_[i] += pos[o][0]
                by_[i] += pos[o][1]
    if inner:
        sx, sy = np.linalg.solve(A, bx_), np.linalg.solve(A, by_)
        for v in inner:
            pos[v] = (sx[ix[v]], sy[ix[v]])
    for v, (x, y) in pos.items():
        v.co = (x, y, 0.0)


def _orient_up(bm):
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    if sum(f.normal.z for f in bm.faces) < 0:
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    bm.normal_update()


def _pole_pair(p):
    """6 quads: one 3-pole (p3) next to one 5-pole (p5). Corners s1 s2 s3 t. Names prefixed by p."""
    n = lambda *a: tuple(p + x for x in a)  # noqa: E731
    return [n("p5", "p3", "w1", "u1"), n("p5", "u1", "s1", "u2"), n("p5", "u2", "s2", "u3"),
            n("p5", "u3", "s3", "u4"), n("p5", "u4", "w2", "p3"), n("p3", "w2", "t", "w1")]


# ---------------------------------------------------------------- patterns
def three_to_one():
    """Plan recipe: top a0..a3 (3 edges) -> bottom b0,b1 (1 edge) with m1,m2. 4 quads."""
    co = {"a0": (0, 2, 0), "a1": (1, 2, 0), "a2": (2, 2, 0), "a3": (3, 2, 0),
          "b0": (0, 0, 0), "b1": (3, 0, 0), "m1": (1, 1, 0), "m2": (2, 1, 0)}
    faces = [("a0", "a1", "m1", "b0"), ("a1", "a2", "m2", "m1"),
             ("a2", "a3", "b1", "m2"), ("m1", "m2", "b1", "b0")]
    bm, _ = _bm_from_faces(faces, co)
    _orient_up(bm)
    return bm


def pole_pair_3_5():
    """Redirect: adjacent 3-pole + 5-pole. Rectangle top 3 / bottom 2 / left 3 / right 2."""
    bm, v = _bm_from_faces(_pole_pair(""))
    _embed_rect(bm, v, "t", "s3", "s2", "s1", 3, 3)
    _orient_up(bm)
    return bm


def reduce_4_to_2():
    """Two stacked pole pairs (+ a 3-quad strip): top 4 edges -> bottom 2 edges."""
    faces = _pole_pair("A.")
    # strip glued on side t,w1,u1,s1 of A: lengthens top (+1) and bottom (+1)
    d = ["A.t", "A.w1", "A.u1", "A.s1"]
    nn = ["n0", "n1", "n2", "n3"]
    faces += [(nn[i], d[i], d[i + 1], nn[i + 1]) for i in range(3)]
    faces += _pole_pair("B.")
    # B top (t,w2,u4,s3) glued to bottom of A+strip (n3,s1,u2,s2)
    alias = {"B.t": "n3", "B.w2": "A.s1", "B.u4": "A.u2", "B.s3": "A.s2"}
    bm, v = _bm_from_faces(faces, alias=alias)
    _embed_rect(bm, v, "n0", "A.s3", "B.s2", "B.s1", 4, 4)
    _orient_up(bm)
    return bm


def five_pole_fan():
    """5 quads around one valence-5 vertex (pentagonal patch, 5 corners)."""
    co = {"c": (0, 0, 0)}
    faces = []
    for i in range(5):
        a, m = math.radians(72 * i), math.radians(72 * i + 36)
        co["u%d" % i] = (math.cos(a), math.sin(a), 0)
        co["s%d" % i] = (1.7 * math.cos(m), 1.7 * math.sin(m), 0)
        faces.append(("c", "u%d" % i, "s%d" % i, "u%d" % ((i + 1) % 5)))
    bm, _ = _bm_from_faces(faces, co)
    _orient_up(bm)
    return bm


def terminate_loop_octagon():
    """8-gon (where a loop ends) inside a ring of 8 quads, then split into 3 quads with 2 chords.
    Returns bm; the 8 inner verts are named i0..i7, chords i0-i3 and i4-i7."""
    co, faces = {}, []
    for k in range(8):
        a = math.radians(45 * k + 22.5)
        co["i%d" % k] = (math.cos(a), math.sin(a), 0)
        co["o%d" % k] = (2.2 * math.cos(a), 2.2 * math.sin(a), 0)
    for k in range(8):
        j = (k + 1) % 8
        faces.append(("i%d" % k, "i%d" % j, "o%d" % j, "o%d" % k))
    faces += [("i0", "i1", "i2", "i3"), ("i0", "i3", "i4", "i7"), ("i4", "i5", "i6", "i7")]
    bm, _ = _bm_from_faces(faces, co)
    _orient_up(bm)
    return bm


def _octagon_before():
    """Same ring, octagon still one 8-gon (for the valence delta)."""
    co, faces = {}, []
    for k in range(8):
        a = math.radians(45 * k + 22.5)
        co["i%d" % k] = (math.cos(a), math.sin(a), 0)
        co["o%d" % k] = (2.2 * math.cos(a), 2.2 * math.sin(a), 0)
    for k in range(8):
        j = (k + 1) % 8
        faces.append(("i%d" % k, "i%d" % j, "o%d" % j, "o%d" % k))
    faces.append(tuple("i%d" % k for k in range(8)))
    bm, _ = _bm_from_faces(faces, co)
    return bm


PATTERNS = {"three_to_one": three_to_one, "pole_pair_3_5": pole_pair_3_5,
            "reduce_4_to_2": reduce_4_to_2, "five_pole_fan": five_pole_fan,
            "terminate_loop_octagon": terminate_loop_octagon}


# ---------------------------------------------------------------- verification
def _signed_area(f):
    p = [v.co for v in f.verts]
    return 0.5 * sum(p[i].x * p[(i + 1) % len(p)].y - p[(i + 1) % len(p)].x * p[i].y
                     for i in range(len(p)))


def verify(name, bm):
    """Assert all-quad, manifold, planar embedding without flips. Return a report dict."""
    ngon = [len(f.verts) for f in bm.faces if len(f.verts) != 4]
    assert not ngon, "%s: non-quad faces %s" % (name, ngon)
    assert all(len(e.link_faces) in (1, 2) for e in bm.edges), "%s: non-manifold edge" % name
    areas = [_signed_area(f) for f in bm.faces]
    assert min(areas) > 1e-9, "%s: flipped/degenerate face (min area %.3g)" % (name, min(areas))
    nm = lambda v: _vname(bm, v)  # noqa: E731
    interior = [v for v in bm.verts if all(len(e.link_faces) == 2 for e in v.link_edges)]
    boundary = [v for v in bm.verts if v not in interior]
    corners = [nm(v) for v in boundary if len(v.link_faces) == 1]
    poles = {nm(v): len(v.link_edges) for v in interior if len(v.link_edges) != 4}
    bad_boundary = [nm(v) for v in boundary if len(v.link_faces) >= 4]
    assert not bad_boundary, "%s: boundary pole(s) %s" % (name, bad_boundary)
    cyc = _boundary_cycle(bm)
    sides = {}
    ci = [i for i, v in enumerate(cyc) if len(v.link_faces) == 1]
    for k in range(len(ci) if len(ci) > 2 else 0):
        a, b = ci[k], ci[(k + 1) % len(ci)]
        sides["%s>%s" % (nm(cyc[a]), nm(cyc[b]))] = (b - a) % len(cyc)
    rep = {"pattern": name, "faces": len(bm.faces), "all_quad": True,
           "interior_valences": {nm(v): len(v.link_edges) for v in interior},
           "poles": poles,
           "valence_hist_interior": _hist(len(v.link_edges) for v in interior),
           "patch_corners": corners, "side_lengths_edges": sides,
           "min_face_area": round(min(areas), 4), "max_face_area": round(max(areas), 4)}
    return rep


def _hist(vals):
    h = {}
    for v in vals:
        h[str(v)] = h.get(str(v), 0) + 1
    return dict(sorted(h.items()))


def _octagon_report():
    before, after = _octagon_before(), terminate_loop_octagon()
    vb = {_vname(before, v): len(v.link_edges) for v in before.verts if _vname(before, v).startswith("i")}
    va = {_vname(after, v): len(v.link_edges) for v in after.verts if _vname(after, v).startswith("i")}
    delta = {k: va[k] - vb[k] for k in vb if va[k] != vb[k]}
    assert sorted(delta) == ["i0", "i3", "i4", "i7"] and all(d == 1 for d in delta.values())
    return {"inner_valence_before": vb, "inner_valence_after": va, "valence_delta": delta}


def run(pattern="all", **_):
    bx.object_mode()
    names = list(PATTERNS) if pattern in (None, "all") else [pattern]
    out, bad = {}, {}
    for n in names:
        if n not in PATTERNS:
            raise ValueError("unknown pattern %r; valid: %s" % (n, list(PATTERNS)))
        bm = PATTERNS[n]()
        try:
            out[n] = verify(n, bm)
            if n == "terminate_loop_octagon":
                out[n].update(_octagon_report())
        except AssertionError as e:
            bad[n] = str(e)
        if bpy.context.scene:
            me = bpy.data.meshes.new(n)
            bm.to_mesh(me)
            ob = bpy.data.objects.new(n, me)
            ob.location.x = 6.0 * names.index(n)
            bpy.context.collection.objects.link(ob)
        bm.free()
    return {"ok": not bad, "patterns": out, "failed": bad}


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--demo", action="store_true", help="build and verify every pattern")
    p.add_argument("--pattern", default="all", help="all or one of: " + ", ".join(PATTERNS))
    p.add_argument("--save", default=None, help="save .blend with the built patterns")
    bx.cli(run, p)
