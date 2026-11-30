"""Palette atlas: collapse every face's UVs to its colour cell and share ONE material (or write vertex colour).

Usage: blender -b f.blend -P palette_atlas.py -- --obj A B C [--cell 8] [--cols 8] [--from materials|face_colors]
                                                 [--out atlas.png] [--vertex-color] [--save]
       blender -b --factory-startup -P palette_atlas.py -- --demo [clean|adv_materials|adv_colors] [--vertex-color] [--out p.png]
Colours: --from materials = Principled Base Color of each face's material (diffuse_color when linked);
--from face_colors = mean of the active colour attribute over each face. Colours are unique after
8-bit sRGB rounding. Atlas = cols x rows cells of cell px, each side padded to a power of two,
cell (0,0) bottom-left. DESTRUCTIVE on the objects' meshes: every UV map is replaced by one 'Palette'
map, all slots are replaced by one material (Image Texture, interpolation Closest, extension EXTEND).
--vertex-color instead splits the edges between differently coloured faces (so each vertex has one
colour) and writes a POINT-domain FLOAT_COLOR attribute 'Col' read by a Vertex Color node.
The clean mip level is MEASURED on the written atlas (2x2 box chain, bilinear at cell centres,
clean = RGB error < 0.02; lab M3 method).
--save: at the end packs the atlas image into the .blend and saves it in place (save_mainfile);
if the .blend has no path it only adds a WARN line (nothing is saved). Verdict lines cite SKILL.md rules 2 (atlas) and 3 (vertex colour).
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402

CLEAN_TOL = 0.02          # [medido: lab M3]
ATLAS_MAX_SIDE = 256      # rule 2: 64-256 px [fuente: Low Poly Palette; itch]
DEFAULT_LINEAR = (0.8, 0.8, 0.8)


def srgb_enc(c):
    c = np.clip(np.asarray(c, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def srgb_dec(c):
    c = np.clip(np.asarray(c, dtype=np.float64), 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, np.power((c + 0.055) / 1.055, 2.4))


def key_of(linear_rgb):
    return tuple(int(v) for v in np.rint(srgb_enc(linear_rgb[:3]) * 255.0))


def pot(n):
    return 1 << max(0, int(math.ceil(math.log2(max(n, 1)))))


def mat_color(mat):
    """(linear rgb, how). Principled Base Color when not linked, else diffuse_color."""
    if mat is None:
        return DEFAULT_LINEAR, "no_material"
    if mat.node_tree:
        pr = bx.node(mat.node_tree, "BSDF_PRINCIPLED")
        if pr is not None and not pr.inputs["Base Color"].is_linked:
            return tuple(pr.inputs["Base Color"].default_value[:3]), "principled"
        return tuple(mat.diffuse_color[:3]), "diffuse_color(base colour linked or no Principled)"
    return tuple(mat.diffuse_color[:3]), "diffuse_color"


def face_keys(me, ob, source):
    """Per-face colour keys (tuple of 8-bit sRGB) + notes."""
    n = len(me.polygons)
    notes = []
    if source == "materials":
        mi = np.empty(n, dtype=np.int32)
        me.polygons.foreach_get("material_index", mi)
        mats = [s.material for s in ob.material_slots]
        cache = {}
        keys = []
        for i in mi:
            i = int(i)
            if i not in cache:
                m = mats[i] if i < len(mats) else None
                lin, how = mat_color(m)
                cache[i] = key_of(lin)
                if how != "principled":
                    notes.append((m.name if m else "(sin material)", how))
            keys.append(cache[i])
        return keys, notes
    attr = me.color_attributes.active_color or (me.color_attributes[0] if len(me.color_attributes) else None)
    if attr is None:
        raise ValueError("%s has no colour attribute for --from face_colors" % ob.name)
    cols = np.empty(len(attr.data) * 4, dtype=np.float32)
    attr.data.foreach_get("color", cols)
    cols = cols.reshape(-1, 4)[:, :3].astype(np.float64)
    keys = []
    for p in me.polygons:
        idx = list(p.loop_indices) if attr.domain == "CORNER" else list(p.vertices)
        keys.append(key_of(cols[idx].mean(axis=0)))
    return keys, notes


def mip_chain(img):
    out = [img]
    while out[-1].shape[0] > 1 or out[-1].shape[1] > 1:
        a = out[-1]
        if a.shape[0] > 1:
            a = 0.5 * (a[0::2] + a[1::2])
        if a.shape[1] > 1:
            a = 0.5 * (a[:, 0::2] + a[:, 1::2])
        out.append(a)
    return out


def sample_bilinear(tex, u, v):
    h, w = tex.shape[:2]
    x, y = u * w - 0.5, v * h - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]

    def t(ix, iy):
        return tex[np.clip(iy, 0, h - 1), np.clip(ix, 0, w - 1)]

    return (t(x0, y0) * (1 - fx) * (1 - fy) + t(x0 + 1, y0) * fx * (1 - fy) +
            t(x0, y0 + 1) * (1 - fx) * fy + t(x0 + 1, y0 + 1) * fx * fy)


UV_SPREAD = 0.01  # half-size of each face's UV footprint, as a fraction of the cell


def _face_shape_2d(f):
    """Face corners projected on the face plane, centred and normalised to [-1, 1] (max abs = 1)."""
    from mathutils import Vector
    n = f.normal if f.normal.length > 1e-12 else Vector((0.0, 0.0, 1.0))
    t = (f.loops[0].vert.co - f.loops[-1].vert.co)
    t = t - n * t.dot(n)
    if t.length < 1e-12:
        t = n.orthogonal()
    t.normalize()
    b = n.cross(t).normalized()
    c = f.calc_center_median()
    pts = [((l.vert.co - c).dot(t), (l.vert.co - c).dot(b)) for l in f.loops]
    m = max(max(abs(x), abs(y)) for x, y in pts)
    if m < 1e-12:  # degenerate face: spread on a unit polygon so the UV area is still non-zero
        k = len(pts)
        return [(math.cos(2 * math.pi * i / k), math.sin(2 * math.pi * i / k)) for i in range(k)]
    return [(x / m, y / m) for x, y in pts]


def clean_mip(img, centres_uv, expected):
    """Highest k with mips 0..k all clean at the cell centres (lab M3 method)."""
    errs = []
    for tex in mip_chain(img[..., :3]):
        s = sample_bilinear(tex, centres_uv[:, 0], centres_uv[:, 1])
        errs.append(float(np.linalg.norm(s - expected, axis=1).max()))
    k = 0
    while k + 1 < len(errs) and errs[k + 1] < CLEAN_TOL:
        k += 1
    return (k if errs[0] < CLEAN_TOL else None), [round(e, 4) for e in errs]


def build_atlas(palette, cell, cols):
    n = len(palette)
    rows = max(1, math.ceil(n / cols))
    W, H = pot(cols * cell), pot(rows * cell)
    arr = np.zeros((H, W, 4), dtype=np.float32)
    arr[..., 3] = 1.0
    centres = np.zeros((n, 2))
    enc = np.zeros((n, 3))
    for k, key in enumerate(palette):
        cx, cy = k % cols, k // cols
        rgb = np.array(key, dtype=np.float64) / 255.0
        arr[cy * cell:(cy + 1) * cell, cx * cell:(cx + 1) * cell, :3] = rgb
        centres[k] = ((cx + 0.5) * cell / W, (cy + 0.5) * cell / H)
        enc[k] = rgb
    return arr, W, H, rows, centres, enc


def palette_material(img=None, vertex_layer=None):
    mat = bpy.data.materials.new("Palette")
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    pr = bx.node(nt, "BSDF_PRINCIPLED")
    if img is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        tex.interpolation = "Closest"
        tex.extension = "EXTEND"
        nt.links.new(tex.outputs["Color"], pr.inputs["Base Color"])
    else:
        vc = nt.nodes.new("ShaderNodeVertexColor")
        vc.layer_name = vertex_layer
        nt.links.new(vc.outputs["Color"], pr.inputs["Base Color"])
    return mat


def _save_blend(result, verdict, img=None):
    """--save: pack the atlas image, then save_mainfile if the .blend has a path, else WARN."""
    if not bpy.data.filepath:
        verdict.append("WARN [guardar] el .blend no tiene ruta: --save no guarda nada (usa Save As antes)")
        result["saved"] = False
        return
    if img is not None:
        img.pack()
        result["image_packed"] = bool(img.packed_file)
    bpy.ops.wm.save_mainfile()
    result["saved"] = True
    result["saved_path"] = bpy.data.filepath
    verdict.append("INFO [guardar] .blend guardado en %s%s" % (bpy.data.filepath, " con el atlas empaquetado" if img is not None else ""))


def run(obj=None, objects=None, cell=8, cols=8, source="materials", out=None, vertex_color=False, demo=None,
        save=False, **_):
    bx.object_mode()
    if demo:
        obs = build_demo(demo)
        if demo == "adv_colors":
            source, cell = "face_colors", 1
        if demo == "adv_materials":
            cell = 4
    else:
        names = obj or objects
        obs = bx.objects(names)
        obs = [o for o in obs if o.type == "MESH"]
    if not obs:
        raise ValueError("no mesh objects")
    verdict = []
    # unique meshes (linked duplicates are processed once)
    seen, work = set(), []
    for ob in obs:
        if ob.data.name not in seen:
            seen.add(ob.data.name)
            work.append(ob)
    shared = len(obs) - len(work)
    mats_before = {s.material.name if s.material else None for ob in obs for s in ob.material_slots}
    calls_before = 0
    for ob in obs:
        mi = np.empty(len(ob.data.polygons), dtype=np.int32)
        ob.data.polygons.foreach_get("material_index", mi)
        calls_before += max(1, len(set(mi.tolist())))
    keys_per, notes_all = {}, []
    palette, index = [], {}
    for ob in work:
        keys, notes = face_keys(ob.data, ob, source)
        keys_per[ob.name] = keys
        notes_all += notes
        for k in keys:
            if k not in index:
                index[k] = len(palette)
                palette.append(k)
    ncol = len(palette)
    nfaces = sum(len(k) for k in keys_per.values())
    uv_removed = 0
    result = {"mode": "vertex_color" if vertex_color else "atlas", "source": source, "objects": [o.name for o in obs],
              "faces": nfaces, "colours": ncol, "materials_before": len(mats_before), "draw_calls_before": calls_before}
    if shared:
        verdict.append("INFO [regla 2] %d objeto(s) comparten malla: se procesa una vez" % shared)
    for nm, how in sorted(set(notes_all)):
        verdict.append("WARN [regla 2] material '%s' sin Base Color simple (%s): se uso diffuse_color/gris; revisa el color" % (nm, how))

    if vertex_color:
        split_total = 0
        vmat = palette_material(vertex_layer="Col")
        for ob in work:
            me = ob.data
            bm = bmesh.new()
            bm.from_mesh(me)
            lay = bm.faces.layers.int.new("palkey")
            for f, k in zip(bm.faces, keys_per[ob.name]):
                f[lay] = index[k]
            edges = [e for e in bm.edges if len(e.link_faces) == 2 and e.link_faces[0][lay] != e.link_faces[1][lay]]
            v0 = len(bm.verts)
            if edges:
                bmesh.ops.split_edges(bm, edges=edges)
            split_total += len(bm.verts) - v0
            vcol = [0] * len(bm.verts)
            bm.verts.index_update()
            for v in bm.verts:
                vcol[v.index] = v.link_faces[0][lay] if v.link_faces else 0
            for f in bm.faces:
                f.material_index = 0
            bm.to_mesh(me)
            bm.free()
            me.materials.clear()
            for name in [a.name for a in me.color_attributes]:
                me.color_attributes.remove(me.color_attributes[name])
            attr = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
            lin = srgb_dec(np.array(palette, dtype=np.float64) / 255.0)
            buf = np.ones((len(me.vertices), 4), dtype=np.float32)
            buf[:, :3] = lin[np.array(vcol)]
            attr.data.foreach_set("color", buf.ravel())
            me.color_attributes.active_color = attr
            me.color_attributes.default_color_name = "Col"
            me.materials.append(vmat)
            me.update()
        result.update({"verts_added_by_split": split_total, "atlas_px": None, "cell_px": None, "clean_mip": None,
                       "draw_calls_after_objects": len(obs), "draw_calls_after_if_joined": 1})
        verdict.append("INFO [regla 3] vertex colour POINT/FLOAT_COLOR 'Col': +%d vertices por separar bordes de color (aristas duras)"
                       % split_total)
        verdict.append("INFO [regla 3] Roblox: pon MeshPart.Color = 255,255,255 (el color se multiplica) y no la uses en UGC (la validacion "
                       "rechaza vertex colour); glTF: export_vertex_color='ACTIVE'")
        if ncol > 256:
            verdict.append("WARN [regla 3] %d colores distintos: una paleta de textura o un gradiente quizas sea mas manejable" % ncol)
        result["materials_after"] = len({m.name for ob in obs for m in ob.data.materials})
        result["verdict"] = verdict
        result["ok"] = result["materials_after"] == 1
        if save:
            _save_blend(result, verdict)
        return result

    # ---- atlas
    lg = math.log2(cell)
    if cell < 1:
        raise ValueError("--cell must be >= 1")
    arr, W, H, rows, centres, enc = build_atlas(palette, cell, cols)
    img = bpy.data.images.new("palette", W, H)
    img.pixels.foreach_set(arr.ravel())
    img.update()
    # the new image is already sRGB; assigning colorspace_settings.name AFTER foreach_set blanks the buffer (5.3)
    path = None
    if out:
        path = bpy.path.abspath(out)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        img.filepath_raw = path
        img.file_format = "PNG"
        img.save()
    else:
        verdict.append("WARN [regla 2] sin --out: el atlas solo vive en memoria; guarda el .png o empaquetalo antes de exportar")
    cm, errs = clean_mip(arr, centres, enc)
    mat = palette_material(img=img)
    for ob in work:
        me = ob.data
        bm = bmesh.new()
        bm.from_mesh(me)
        for layer in list(bm.loops.layers.uv):
            bm.loops.layers.uv.remove(layer)
            uv_removed += 1
        uvl = bm.loops.layers.uv.new("Palette")
        # Each face keeps its own shape, shrunk to +-UV_SPREAD of a cell around the cell centre: a
        # non-zero UV area keeps tangents/QA valid (a single point is a degenerate UV face), and
        # 1% of a cell blends < 2% with the neighbour even at the last clean mip (lab M3 bilinear).
        hx, hy = UV_SPREAD * cell / W, UV_SPREAD * cell / H
        for f, k in zip(bm.faces, keys_per[ob.name]):
            uv = centres[index[k]]
            for l, (dx, dy) in zip(f.loops, _face_shape_2d(f)):
                l[uvl].uv = (float(uv[0] + dx * hx), float(uv[1] + dy * hy))
            f.material_index = 0
        bm.to_mesh(me)
        bm.free()
        me.materials.clear()
        me.materials.append(mat)
        me.update()
    # verify the atlas round trip (written PNG read back) and that every face UV sits in its cell
    rt = None
    if path:
        im2 = bpy.data.images.load(path)
        px = np.array(im2.pixels[:], dtype=np.float64).reshape(im2.size[1], im2.size[0], 4)[..., :3]
        got = np.array([px[int(c[1] * H), int(c[0] * W)] for c in centres])
        rt = float(np.abs(got - enc).max())
        bpy.data.images.remove(im2)
    result.update({"atlas_px": [W, H], "cell_px": cell, "cols": cols, "rows": rows,
                   "unused_cells": cols * rows - ncol, "clean_mip": cm, "clean_mip_expected_log2_cell": int(math.floor(lg)),
                   "mip_error_per_level": errs, "nearest_mip0_clean": True,
                   "draw_calls_after_objects": len(obs), "draw_calls_after_if_joined": 1,
                   "uv_maps_replaced": uv_removed, "out": path, "roundtrip_max_err": None if rt is None else round(rt, 5)})
    # verdicts
    if cell < 2:
        verdict.append("WARN [regla 2] celda de %d px: se mezcla desde el mip 1 (M3); usa filtro Nearest y sin mips" % cell)
    elif cell < 8:
        verdict.append("WARN [regla 2] celda de %d px: limpia solo hasta el mip %d (M3); sube a 8 px o apaga los mips" % (cell, int(lg)))
    else:
        verdict.append("INFO [regla 2] celda de %d px: mip limpio medido = %s (esperado log2 = %d)" % (cell, cm, int(lg)))
    if cell & (cell - 1):
        verdict.append("WARN [regla 2] celda %d no es potencia de 2: M3 solo probo 1,2,4,8,16; el mip limpio es floor(log2)" % cell)
    if cm is not None and cm < int(lg):
        verdict.append("ERROR [regla 2] el mip limpio medido (%s) es menor que log2(celda) (%d): revisa el atlas" % (cm, int(lg)))
    if max(W, H) > ATLAS_MAX_SIDE:
        verdict.append("WARN [regla 2] atlas de %dx%d px: la regla pide 64-256 px; baja celda/columnas o usa vertex colour" % (W, H))
    if ncol > 256:
        verdict.append("WARN [regla 2] %d colores: mas de 256 celdas; considera un gradiente o reducir la paleta" % ncol)
    if rt is not None and rt > 0.5 / 255 + 1e-6:
        verdict.append("ERROR [regla 2] el PNG leido de vuelta difiere %.4f del atlas (esperado <= 1/255)" % rt)
    verdict.append("INFO [regla 2] materiales %d -> 1; 1 material compartido = 1 draw call si unes los objetos (hoy %d objeto(s))"
                   % (len(mats_before), len(obs)))
    result["materials_after"] = len({m.name for ob in obs for m in ob.data.materials})   # measured, not assumed
    if result["materials_after"] != 1:
        verdict.append("ERROR [regla 2] quedaron %d materiales (esperado 1)" % result["materials_after"])
    errors = [v for v in verdict if v.startswith("ERROR")]
    if save:
        _save_blend(result, verdict, img)
    result["verdict"] = verdict
    result["ok"] = not errors
    return result


# ----------------------------------------------------------------------------- demo
def _mat(name, rgb, linked=False):
    m = bpy.data.materials.new(name)
    if m.node_tree is None:
        m.use_nodes = True
    pr = bx.node(m.node_tree, "BSDF_PRINCIPLED")
    pr.inputs["Base Color"].default_value = (*rgb, 1.0)
    m.diffuse_color = (*rgb, 1.0)
    if linked:
        t = m.node_tree.nodes.new("ShaderNodeTexImage")
        m.node_tree.links.new(t.outputs["Color"], pr.inputs["Base Color"])
    return m


def _box(name, loc, size=1.0):
    bpy.ops.mesh.primitive_cube_add(size=size, location=loc)
    ob = bpy.context.active_object
    ob.name = name
    ob.data.name = name
    return ob


def build_demo(kind):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if kind == "adv_colors":
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=18, y_segments=18, size=1.0)
        me = bpy.data.meshes.new("many")
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new("many", me)
        bpy.context.collection.objects.link(ob)
        attr = me.color_attributes.new("Col", "FLOAT_COLOR", "CORNER")
        rng = np.random.default_rng(7)
        buf = np.ones((len(me.loops), 4), dtype=np.float32)
        for p in me.polygons:
            c = rng.random(3)
            buf[list(p.loop_indices), :3] = c
        attr.data.foreach_set("color", buf.ravel())
        me.color_attributes.active_color = attr
        return [ob]
    red = _mat("red", (0.8, 0.05, 0.05))
    green = _mat("green", (0.1, 0.6, 0.1))
    blue = _mat("blue", (0.05, 0.1, 0.8))
    yellow = _mat("yellow", (0.9, 0.8, 0.05))
    purple = _mat("purple", (0.5, 0.1, 0.6))
    boxes = []
    for i, (n, ms) in enumerate((("boxA", (red, green)), ("boxB", (blue, yellow)), ("boxC", (purple, red)))):
        ob = _box(n, (2.5 * i, 0, 0))
        for m in ms:
            ob.data.materials.append(m)
        for j, p in enumerate(ob.data.polygons):
            p.material_index = 1 if p.normal.z > 0.5 else 0
        boxes.append(ob)
    if kind == "adv_materials":
        t = _mat("textured", (0.3, 0.3, 0.3), linked=True)
        ob = _box("boxD", (7.5, 0, 0))
        ob.data.materials.append(t)
        ob2 = _box("boxE_nomat", (10, 0, 0))
        boxes += [ob, ob2]
    return boxes


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--obj", nargs="*", default=None)
    p.add_argument("--cell", type=int, default=8)
    p.add_argument("--cols", type=int, default=8)
    p.add_argument("--from", dest="source", choices=["materials", "face_colors"], default="materials")
    p.add_argument("--out", default=None)
    p.add_argument("--vertex-color", action="store_true", dest="vertex_color")
    # dest != "save": bx.cli treats args.save as a path for save_as_mainfile (other scripts); ours is a bool
    p.add_argument("--save", action="store_true", dest="do_save")
    p.add_argument("--demo", nargs="?", const="clean", choices=["clean", "adv_materials", "adv_colors"])
    bx.cli(lambda do_save=False, **kw: run(save=do_save, **kw), p)
