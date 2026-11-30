"""Colour noise and value structure of a palette-coloured model (SKILL.md rules 9 and 10).

Usage: blender -b f.blend -P color_noise.py -- [--obj A B ...] [--exclude F7F8FA 39B8EE ...] [--island-max 3]
       blender -b --factory-startup -P color_noise.py -- --demo clean|noisy
Python: import color_noise; color_noise.run(obj=["Body_Geo"], exclude=["F7F8FA"], island_max=3)
No --obj: selected meshes, else every visible mesh. Nothing is modified.
Colour of a face = texel of the material's image at the UV centroid of the face (nearest; the atlas of palette_atlas.py), or the
Principled Base Color of the material when it has no image. All objects are joined in world space (rest pose, no modifiers) and the
vertices welded (1e-5 x diagonal), so faces of neighbouring pieces that share a joint ring are neighbours. Faces whose colour is in
--exclude (hex RRGGBB, +-6 per channel: eyes, nose, scars...) are left out of numerators and denominators but still count as neighbours.
Polygons as stored (quads stay quads). Two faces are in the same patch when they share an edge and have the same colour.
Output:
  isolated_pct       % of the faces whose colour is shared by NO edge neighbour (patch of 1 face)
  small_islands_pct  % of the faces in patches of <= island_max faces (default 3)
  islands            number of patches (same-colour, edge-connected; excluded colours left out)
  colors             colours used (distinct 8-bit sRGB)
  value_groups       number of value groups: colours sorted by L* (CIE Lab, D65) from light to dark; a new group starts when a
                     colour is >= 15 L* darker than the FIRST (lightest) colour of the current group (bins of 15 L*; a chain of
                     consecutive gaps would fuse a continuous palette into one group); value_group_detail = [{L_mean (weighted by area), area_pct, colors}] light to dark
Verdict (ERROR|WARN|INFO [regla N]): WARN [regla 9] small_islands_pct > 1 %; INFO [regla 10] value groups and WARN when fewer than 3
groups hold >= 10 % of the area each.
--demo clean|noisy: two subdivided cubes coloured with the atlas (palette_atlas.py): "Masas" in three masses, "Ruido" with loose faces;
the result is the measurement of the one named by the argument (clean = Masas, noisy = Ruido) plus both in demo_both.
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _bpyx as bx  # noqa: E402

SMALL_WARN_PCT = 1.0       # rule 9
VALUE_STEP = 15.0          # rule 10: L* separation between value groups
VALUE_MIN_AREA_PCT = 10.0  # rule 10: area of each of the 3 masses
VALUE_MIN_GROUPS = 3
HEX_TOL = 6                # per channel, 8-bit


def hexrgb(h):
    h = str(h).strip().lstrip("#")
    if len(h) != 6:
        raise ValueError("hex colour must be RRGGBB: %r" % h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lin2srgb(c):
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def lstar(rgb8):
    """CIE L* (D65) of an 8-bit sRGB colour."""
    c = np.asarray(rgb8, dtype=np.float64) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    y = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    f = y ** (1 / 3) if y > 216 / 24389 else (24389 / 27 * y + 16) / 116
    return float(116 * f - 16)


def mat_source(m):
    """(image pixels HxWx4 or None, base colour rgb 0-255)."""
    img, base = None, (128, 128, 128)
    if m is None:
        return None, base
    if m.node_tree:
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                img = n.image
            if n.type == "BSDF_PRINCIPLED":
                c = n.inputs["Base Color"].default_value
                base = tuple(int(round(lin2srgb(c[i]) * 255)) for i in range(3))
    else:
        base = tuple(int(round(lin2srgb(m.diffuse_color[i]) * 255)) for i in range(3))
    if img is not None:
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        return px.reshape(h, w, 4), base
    return None, base


def face_data(obs):
    """Join the objects (rest pose, world space) -> (bmesh, colours per face, areas per face)."""
    bm = bmesh.new()
    cols, areas = [], []
    srcs = {}
    for ob in obs:
        tmp = bmesh.new()
        tmp.from_mesh(ob.data)
        tmp.transform(ob.matrix_world)
        uvl = tmp.loops.layers.uv.active
        for f in tmp.faces:
            m = ob.material_slots[f.material_index].material if f.material_index < len(ob.material_slots) else None
            if m not in srcs:
                srcs[m] = mat_source(m)
            px, base = srcs[m]
            if px is not None and uvl is not None:
                u = sum(l[uvl].uv.x for l in f.loops) / len(f.loops)
                v = sum(l[uvl].uv.y for l in f.loops) / len(f.loops)
                h, w, _ = px.shape
                x = min(max(int(u * w), 0), w - 1)
                y = min(max(int(v * h), 0), h - 1)
                c = tuple(int(round(float(px[y, x, i]) * 255)) for i in range(3))   # byte images are stored sRGB
            else:
                c = base
            cols.append(c)
            areas.append(f.calc_area())
        me = bpy.data.meshes.new("_tmp_color_noise")
        tmp.to_mesh(me)
        tmp.free()
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    return bm, cols, np.array(areas)


def measure(obs, exclude=(), island_max=3):
    """Metrics dict (no verdict) for the joined objects."""
    bm, cols, areas = face_data(obs)
    try:
        nf = len(cols)
        if nf == 0:
            raise ValueError("no faces")
        co = np.array([v.co for v in bm.verts])
        diag = float(np.linalg.norm(co.max(0) - co.min(0)))
        rep = np.arange(len(co))
        for v, t in bmesh.ops.find_doubles(bm, verts=list(bm.verts), dist=1e-5 * max(diag, 1e-12))["targetmap"].items():
            rep[v.index] = t.index
        edge_faces, face_edges = {}, []
        for f in bm.faces:
            vs = [int(rep[v.index]) for v in f.verts]
            ks = []
            for a, b in zip(vs, vs[1:] + vs[:1]):
                if a == b:
                    continue
                k = (a, b) if a < b else (b, a)
                ks.append(k)
                edge_faces.setdefault(k, []).append(f.index)
            face_edges.append(ks)
    finally:
        bm.free()
    excl = [hexrgb(h) for h in (exclude or [])]
    isx = [any(all(abs(c[i] - e[i]) <= HEX_TOL for i in range(3)) for e in excl) for c in cols]
    n_eval = nf - sum(isx)
    iso_by, small_by = {}, {}
    n_iso = 0
    for i in range(nf):
        if isx[i]:
            continue
        if not any(g != i and cols[g] == cols[i] for k in face_edges[i] for g in edge_faces[k]):
            n_iso += 1
            iso_by["%02X%02X%02X" % cols[i]] = iso_by.get("%02X%02X%02X" % cols[i], 0) + 1
    lab = list(range(nf))

    def find(x):
        while lab[x] != x:
            lab[x] = lab[lab[x]]
            x = lab[x]
        return x
    for fs in edge_faces.values():
        for a in fs:
            for b in fs:
                if a < b and cols[a] == cols[b]:
                    ra, rb = find(a), find(b)
                    if ra != rb:
                        lab[ra] = rb
    size = {}
    for i in range(nf):
        size[find(i)] = size.get(find(i), 0) + 1
    n_small = 0
    for i in range(nf):
        if not isx[i] and size[find(i)] <= island_max:
            n_small += 1
            k = "%02X%02X%02X" % cols[i]
            small_by[k] = small_by.get(k, 0) + 1
    islands = len({find(i) for i in range(nf) if not isx[i]})
    # value groups: colours (excluded ones left out) sorted by L*, new group at a gap >= VALUE_STEP
    area_by = {}
    for i in range(nf):
        if not isx[i]:
            area_by[cols[i]] = area_by.get(cols[i], 0.0) + float(areas[i])
    tot = sum(area_by.values()) or 1.0
    items = sorted(((lstar(c), c, a) for c, a in area_by.items()), reverse=True)     # light to dark
    groups = []
    for L, c, a in items:
        if groups and groups[-1]["_first"] - L < VALUE_STEP:
            g = groups[-1]
        else:
            g = {"_first": L, "_w": 0.0, "_lw": 0.0, "area": 0.0, "colors": []}
            groups.append(g)
        g["_w"] += a
        g["_lw"] += L * a
        g["area"] += a
        g["colors"].append("%02X%02X%02X" % c)
    detail = [{"L_mean": round(g["_lw"] / max(g["_w"], 1e-12), 1), "area_pct": round(100.0 * g["area"] / tot, 1),
               "colors": len(g["colors"])} for g in groups]
    pct = lambda n: round(100.0 * n / max(n_eval, 1), 2)     # noqa: E731
    return {"faces": nf, "faces_evaluated": n_eval, "excluded": nf - n_eval, "isolated": n_iso, "isolated_pct": pct(n_iso),
            "small_islands_pct": pct(n_small), "island_max": island_max, "islands": islands,
            "colors": len(set(cols)), "value_groups": len(groups), "value_group_detail": detail,
            "isolated_by_color": dict(sorted(iso_by.items(), key=lambda kv: -kv[1])),
            "small_by_color": dict(sorted(small_by.items(), key=lambda kv: -kv[1]))}


def verdict_for(m):
    v = []
    if m["small_islands_pct"] > SMALL_WARN_PCT:
        v.append("WARN [regla 9] %.2f %% de las caras en manchas de <= %d caras (> %g %%; aisladas %.2f %%): funde las manchas sueltas "
                 "con el color vecino salvo los detalles a proposito (usa --exclude)" % (m["small_islands_pct"], m["island_max"],
                                                                                     SMALL_WARN_PCT, m["isolated_pct"]))
    else:
        v.append("INFO [regla 9] %.2f %% de las caras en manchas de <= %d caras (<= %g %%; aisladas %.2f %%)"
                 % (m["small_islands_pct"], m["island_max"], SMALL_WARN_PCT, m["isolated_pct"]))
    det = m["value_group_detail"]
    v.append("INFO [regla 10] %d grupos de valor (bandas de %g L*): %s" % (
        m["value_groups"], VALUE_STEP, "; ".join("L* %.0f = %.0f %% del area" % (g["L_mean"], g["area_pct"]) for g in det)))
    big = [g for g in det if g["area_pct"] >= VALUE_MIN_AREA_PCT]
    if len(big) < VALUE_MIN_GROUPS:
        v.append("WARN [regla 10] solo %d grupos de valor con >= %g %% del area (< %d): separa claro, medio y oscuro por >= %g de L*"
                 % (len(big), VALUE_MIN_AREA_PCT, VALUE_MIN_GROUPS, VALUE_STEP))
    return v


def _mat(name, rgb):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    pr = bx.node(m.node_tree, "BSDF_PRINCIPLED")
    pr.inputs["Base Color"].default_value = (*rgb, 1.0)
    return m


def _cube(name, loc, mats, noisy):
    """Cube subdivided 3 cuts (96 quads): top light, bottom dark, sides mid; noisy adds loose faces and two small blotches."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=2.0)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)
    bm.faces.ensure_lookup_table()
    for f in bm.faces:
        n = f.normal
        f.material_index = 0 if n.z > 0.5 else 2 if n.z < -0.5 else 1
    if noisy:
        side = [f for f in bm.faces if f.material_index == 1]
        rng = np.random.default_rng(3)
        pick = []
        for i in rng.permutation(len(side)):
            f = side[int(i)]
            if all(g not in pick and all(h not in pick for e in g.edges for h in e.link_faces) for g in [f]):
                pick.append(f)
            if len(pick) >= 10:
                break
        for j, f in enumerate(pick):
            f.material_index = 3 if j % 2 == 0 else 4
        a = pick[0]
        nb = [g for e in a.edges for g in e.link_faces if g is not a and g.material_index == 1]
        if nb:
            for g in nb[:1]:
                g.material_index = 3            # a 2-face blotch
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    ob.location = loc
    bpy.context.scene.collection.objects.link(ob)
    for m in mats:
        me.materials.append(m)
    return ob


def build_demo():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = [_mat("claro", (0.9, 0.9, 0.9)), _mat("medio", (0.05, 0.2, 0.6)), _mat("oscuro", (0.01, 0.02, 0.1)),
            _mat("amarillo", (0.9, 0.7, 0.05)), _mat("rojo", (0.7, 0.05, 0.05))]
    a = _cube("Masas", (-3, 0, 0), mats, False)
    b = _cube("Ruido", (3, 0, 0), mats, True)
    import palette_atlas as pa
    pa.run(obj=[a.name, b.name], cell=4, cols=8)
    return a, b


def run(obj=None, objects=None, exclude=None, island_max=3, demo=None, **_):
    bx.object_mode()
    island_max = int(island_max)
    if island_max < 1:
        raise ValueError("island_max must be >= 1")
    if demo:
        if demo not in ("clean", "noisy"):
            raise ValueError("--demo must be clean or noisy")
        a, b = build_demo()
        both = {"clean": measure([a], island_max=island_max), "noisy": measure([b], island_max=island_max)}
        m = both[demo]
        m["objects"] = [(a if demo == "clean" else b).name]
        m["demo_both"] = {k: {"isolated_pct": d["isolated_pct"], "small_islands_pct": d["small_islands_pct"],
                              "value_groups": d["value_groups"]} for k, d in both.items()}
        m["verdict"] = verdict_for(m)
        warn = any(x.startswith("WARN [regla 9]") for x in m["verdict"])
        m["demo_expect"] = "clean: no WARN regla 9 and 3 value masses; noisy: WARN regla 9"
        m["ok"] = (warn == (demo == "noisy")) and (demo == "noisy" or m["value_groups"] >= 3)
        return m
    obs = [o for o in bx.objects(obj or objects) if o.type == "MESH"]
    if not obs:
        raise ValueError("no mesh objects")
    m = measure(obs, exclude, island_max)
    m["objects"] = [o.name for o in obs]
    m["verdict"] = verdict_for(m)
    m["ok"] = True
    return m


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", nargs="*", default=None)
    p.add_argument("--exclude", nargs="*", default=None, help="hex colours (RRGGBB) of deliberate details: eyes, nose, scars")
    p.add_argument("--island-max", dest="island_max", type=int, default=3)
    p.add_argument("--demo", nargs="?", const="clean", choices=["clean", "noisy"], default=None)
    bx.cli(run, p)
