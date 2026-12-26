"""Auditoria de archivos .glb para Roblox (solo biblioteca estandar, sin Blender ni numpy).

Uso:
  python3 glb_audit.py A.glb [B.glb ...] [--class small|medium|large] [--complexity simple|medium|complex]
  python3 glb_audit.py --demo
Cada linea de veredicto: "ERROR|WARN|INFO [regla N] <malla>: texto". Al final imprime UNA linea "@@JSON@@{...}".
Python: import glb_audit; glb_audit.run(["a.glb"], cls="small", complexity="medium")
Exit: 0 sin ERROR, 1 con ERROR, 2 si un archivo no es un GLB valido.
"""
import argparse
import json
import math
import struct
import sys
import tempfile
from pathlib import Path

# Tope Epic en poligonos (simple/medium/complex); aqui se compara contra triangulos.
BUDGET = {"small": (400, 700, 1200), "medium": (900, 2000, 4000), "large": (2500, 6000, 9000)}
LEVELS = ("simple", "medium", "complex")
STUD_M = 0.28
FLAT_GREY = "(queda gris 163,162,165)"


class GlbError(Exception):
    pass


# ------------------------------------------------------------------ lectura
def read_glb(path):
    p = Path(path)
    if p.suffix.lower() != ".glb":
        raise GlbError(f"{p.name}: no es un .glb (solo se admite GLB binario)")
    try:
        data = p.read_bytes()
    except OSError as e:
        raise GlbError(f"{p.name}: no se puede leer ({e.strerror})")
    if len(data) < 12 or data[:4] != b"glTF":
        raise GlbError(f"{p.name}: cabecera 'glTF' ausente, no es un GLB valido")
    version, total = struct.unpack_from("<II", data, 4)
    if version != 2:
        raise GlbError(f"{p.name}: version glTF {version}, se requiere 2")
    js = binc = None
    off = 12
    while off + 8 <= min(total, len(data)):
        size, ctype = struct.unpack_from("<II", data, off)
        body = data[off + 8: off + 8 + size]
        if ctype == 0x4E4F534A and js is None:
            try:
                js = json.loads(body.decode("utf-8"))
            except ValueError:
                raise GlbError(f"{p.name}: el chunk JSON esta corrupto")
        elif ctype == 0x004E4942 and binc is None:
            binc = body
        off += 8 + size + (-size % 4)
    if js is None:
        raise GlbError(f"{p.name}: no tiene chunk JSON")
    return js, binc


# ------------------------------------------------------------------ matrices (4x4 por filas, vector columna)
def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def node_matrix(n):
    if "matrix" in n:
        a = n["matrix"]
        return [[a[c * 4 + r] for c in range(4)] for r in range(4)]
    tx, ty, tz = n.get("translation", (0, 0, 0))
    x, y, z, w = n.get("rotation", (0, 0, 0, 1))
    sx, sy, sz = n.get("scale", (1, 1, 1))
    r = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    s = (sx, sy, sz)
    return [[r[i][0] * s[0], r[i][1] * s[1], r[i][2] * s[2], t] for i, t in enumerate((tx, ty, tz))] + [[0, 0, 0, 1]]


def xform(m, p):
    return [sum(m[i][k] * p[k] for k in range(3)) + m[i][3] for i in range(3)]


def corners(mn, mx):
    return [(x, y, z) for x in (mn[0], mx[0]) for y in (mn[1], mx[1]) for z in (mn[2], mx[2])]


def pos_bounds(gltf, binc, acc):
    """min/max del accessor POSITION; si faltan, se leen del BIN (float VEC3 sin sparse)."""
    if "min" in acc and "max" in acc:
        return acc["min"][:3], acc["max"][:3]
    try:
        bv = gltf["bufferViews"][acc["bufferView"]]
        base = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        stride = bv.get("byteStride", 12)
        pts = [struct.unpack_from("<3f", binc, base + i * stride) for i in range(acc["count"])]
    except (KeyError, IndexError, struct.error, TypeError):
        raise GlbError("accessor POSITION sin min/max y no legible desde el BIN")
    return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]


def r3(v):
    return [round(x, 4) for x in v]


_COMP = {5121: ("B", 1), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}


def read_acc(gltf, binc, acc, width):
    """Lee un accessor sin sparse como lista de tuplas de `width` componentes."""
    bv = gltf["bufferViews"][acc["bufferView"]]
    fmt, size = _COMP[acc["componentType"]]
    base = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = bv.get("byteStride", size * width)
    return [struct.unpack_from(f"<{width}{fmt}", binc, base + i * stride) for i in range(acc["count"])]


def flat_tris(gltf, binc, accs, pr):
    """(triangulos facetados, triangulos con normal): facetado = sus 3 normales de esquina coinciden."""
    attrs = pr["attributes"]
    if "NORMAL" not in attrs or binc is None:
        return 0, 0
    try:
        nrm = read_acc(gltf, binc, accs[attrs["NORMAL"]], 3)
        idx = [i[0] for i in read_acc(gltf, binc, accs[pr["indices"]], 1)] if "indices" in pr else list(range(len(nrm)))
    except (KeyError, IndexError, struct.error):
        return 0, 0
    flat = sum(all(abs(nrm[idx[t]][k] - nrm[idx[t + j]][k]) < 1e-4 for j in (1, 2) for k in range(3))
               for t in range(0, len(idx) - 2, 3))
    return flat, len(idx) // 3


# ------------------------------------------------------------------ auditoria de un archivo
def audit_file(path):
    gltf, binc = read_glb(path)
    nodes, meshes_def, accs = gltf.get("nodes", []), gltf.get("meshes", []), gltf.get("accessors", [])
    mats = gltf.get("materials", [])
    if "scenes" in gltf and gltf["scenes"]:
        roots = gltf["scenes"][gltf.get("scene", 0)].get("nodes", [])
    else:
        children = {c for n in nodes for c in n.get("children", [])}
        roots = [i for i in range(len(nodes)) if i not in children]

    out, seen = [], set()

    def visit(i, parent):
        if i in seen or not 0 <= i < len(nodes):
            return
        seen.add(i)
        n = nodes[i]
        m = mat_mul(parent, node_matrix(n))
        if "mesh" in n:
            out.append(audit_mesh(gltf, binc, accs, mats, n, m))
        for c in n.get("children", []):
            visit(c, m)

    ident = [[1 if i == j else 0 for j in range(4)] for i in range(4)]
    for r in roots:
        visit(r, ident)

    lo, hi = [math.inf] * 3, [-math.inf] * 3
    for me in out:
        for i in range(3):
            lo[i], hi[i] = min(lo[i], me["_min"][i]), max(hi[i], me["_max"][i])
        del me["_min"], me["_max"]
    scene = {"tris": sum(m["tris"] for m in out), "verts": sum(m["verts"] for m in out), "meshes": len(out),
             "bbox_min": r3(lo) if out else None, "bbox_max": r3(hi) if out else None,
             "size": r3([hi[i] - lo[i] for i in range(3)]) if out else None}
    return out, scene


def audit_mesh(gltf, binc, accs, mats, node, m):
    mi = node["mesh"]
    mdef = gltf["meshes"][mi]
    tris = verts = nflat = nnorm = 0
    used, color0, textured, flat_prims, notri = [], False, False, [], []
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    for pr in mdef["primitives"]:
        attrs = pr.get("attributes", {})
        if "POSITION" not in attrs:
            continue
        pa = accs[attrs["POSITION"]]
        count = accs[pr["indices"]]["count"] if "indices" in pr else pa["count"]
        tris += count // 3
        verts += pa["count"]
        if pr.get("mode", 4) != 4:
            notri.append(pr["mode"])
        mat = pr.get("material")
        if mat not in used:
            used.append(mat)
        has_c = "COLOR_0" in attrs
        has_t = mat is not None and mat < len(mats) and \
            "baseColorTexture" in mats[mat].get("pbrMetallicRoughness", {})
        color0, textured = color0 or has_c, textured or has_t
        flat_prims.append(not has_c and not has_t)
        f, n = flat_tris(gltf, binc, accs, pr)
        nflat, nnorm = nflat + f, nnorm + n
        mn, mx = pos_bounds(gltf, binc, pa)
        for c in corners(mn, mx):
            w = xform(m, c)
            for i in range(3):
                lo[i], hi[i] = min(lo[i], w[i]), max(hi[i], w[i])
    if lo[0] == math.inf:
        lo, hi = [0.0] * 3, [0.0] * 3
    frac = nflat / nnorm if nnorm else None
    shading = ("sin normales" if frac is None else "facetado" if frac >= 0.95 else "liso" if frac <= 0.05
               else f"mixto ({frac * 100:.0f}% facetado)")
    return {"name": node.get("name") or mdef.get("name") or f"mesh_{mi}", "primitives": len(mdef["primitives"]),
            "tris": tris, "verts": verts, "materials": used, "has_color0": color0, "has_texture": textured,
            "size": r3([hi[i] - lo[i] for i in range(3)]), "shading": shading,
            "non_tri_modes": notri, "flat_color_prims": sum(flat_prims), "_min": lo, "_max": hi}


# ------------------------------------------------------------------ reglas
def judge(label, meshes, scene, cls, complexity, prefix):
    v = []
    for me in meshes:
        n = prefix + me["name"]
        for mode in me["non_tri_modes"]:
            v.append(f"WARN [regla 4] {n}: primitiva no triangular (mode {mode})")
        t, vt, sz = me["tris"], me["verts"], me["size"]
        if t > 20000:
            v.append(f"ERROR [regla 4] {n}: {t} triangulos > 20.000 (Studio la decima a 20.000)")
        elif t > 10000:
            v.append(f"WARN [regla 4] {n}: {t} triangulos > 10.000")
        if vt >= 65535:
            v.append(f"ERROR [regla 4] {n}: {vt} vertices >= 65.535 (limite de MeshPart)")
        elif vt > 41000:
            v.append(f"WARN [regla 4] {n}: {vt} vertices > 41.000 (margen: Studio guarda hasta 1,58× las tuplas)")
        if max(sz) > 2048:
            v.append(f"ERROR [regla 4] {n}: eje de {max(sz):g} studs > 2048")
        if min(sz) < 0.05:
            v.append(f"INFO [regla 4] {n}: eje minimo {min(sz):g} < 0.05 (con fisica se simula como 0,05)")
        if len({x for x in me["materials"]}) >= 2:
            v.append(f"ERROR [regla 13] {n}: {len(me['materials'])} materiales en una malla: llegara a Studio "
                     "como 1 MeshPart gris: un color por parte")
        if me["flat_color_prims"]:
            v.append(f"WARN [regla 13] {n}: color plano de material: no llega a Studio {FLAT_GREY}; usa vcolor()")
        if me["has_color0"]:
            v.append(f"INFO [regla 13] {n}: pon MeshPart.Color = 255,255,255; el vertex color no vale para UGC")
        v.append(f"INFO [regla 14] {n}: shading {me['shading']}")
    if len(meshes) > 1:
        v.append(f"INFO [regla 12] {label}: {len(meshes)} mallas = {len(meshes)} MeshParts y draw calls; "
                 "une con union([...]) lo que no se mueve por separado")
    if scene["size"]:
        x, y, z = scene["size"]
        v.append(f"INFO [regla 1] {label}: tamaño {x:g} × {y:g} × {z:g} studs "
                 f"(≈ {x * STUD_M:.2f} × {y * STUD_M:.2f} × {z * STUD_M:.2f} m)")
    if cls:
        cap = BUDGET[cls][LEVELS.index(complexity)]
        t = scene["tris"]
        note = f"tope Epic {cap} poligonos ({cls}/{complexity}), comparado con triangulos (mas estricto)"
        if t > cap:
            v.append(f"WARN [regla 5] {label}: {t} triangulos, {(t / cap - 1) * 100:.0f}% sobre el {note}")
        else:
            v.append(f"INFO [regla 5] {label}: {t} triangulos, {t / cap * 100:.0f}% usado del {note}")
    return v


def run(paths, cls=None, complexity="medium"):
    if cls is not None and cls not in BUDGET:
        raise ValueError(f"cls debe ser {sorted(BUDGET)}")
    if complexity not in LEVELS:
        raise ValueError(f"complexity debe ser {LEVELS}")
    files, verdict = [], []
    for p in paths:
        meshes, scene = audit_file(p)
        name = Path(p).name
        verdict += judge(name, meshes, scene, cls, complexity, f"{Path(p).stem}/" if len(paths) > 1 else "")
        files.append({"path": str(p), "meshes": [{k: v for k, v in m.items() if k not in ("non_tri_modes", "flat_color_prims")}
                                                  for m in meshes], "scene": scene})
    return {"files": files, "verdict": verdict, "errors": sum(s.startswith("ERROR") for s in verdict),
            "warnings": sum(s.startswith("WARN") for s in verdict)}


def report(res):
    for f in res["files"]:
        s = f["scene"]
        print(f"== {f['path']}: {s['meshes']} mallas, {s['tris']} tris, {s['verts']} verts, tamaño {s['size']}")
        for m in f["meshes"]:
            print(f"   {m['name']}: {m['tris']} tris, {m['verts']} verts, prims {m['primitives']}, "
                  f"materiales {m['materials']}, COLOR_0 {m['has_color0']}, textura {m['has_texture']}, "
                  f"size {m['size']}, {m['shading']}")
    print()
    for line in res["verdict"]:
        print(line)
    print(f"\n{res['errors']} ERROR, {res['warnings']} WARN")
    print("@@JSON@@" + json.dumps(res, ensure_ascii=False))


# ------------------------------------------------------------------ demo
def strip(n_tris, size):
    """Tira de triangulos con n_tris+2 vertices que ocupa exactamente el bbox [0,size]."""
    n = n_tris + 2
    pos = [((i % 2) * size[0], size[1] * i / (n - 1), ((i // 2) % 2) * size[2]) for i in range(n)]
    return pos, [j for i in range(n_tris) for j in ((i, i + 1, i + 2) if i % 2 == 0 else (i + 1, i, i + 2))]


def make_glb(path, meshes, materials=()):
    """meshes: [{"name", "prims": [{"pos", "idx", "color": bool, "mat": int|None}]}]; materials: [[r,g,b,a], ...]."""
    blob, views, accs, mdefs, nodes = bytearray(), [], [], [], []

    def add(raw, target, count, ctype, comp, extra=None):
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw), "target": target})
        blob.extend(raw)
        blob.extend(b"\0" * (-len(blob) % 4))
        accs.append({"bufferView": len(views) - 1, "componentType": comp, "count": count, "type": ctype, **(extra or {})})
        return len(accs) - 1

    for me in meshes:
        prims = []
        for pr in me["prims"]:
            pos = pr["pos"]
            a = {"POSITION": add(struct.pack(f"<{3 * len(pos)}f", *[c for p in pos for c in p]), 34962, len(pos), "VEC3", 5126,
                                 {"min": [min(p[i] for p in pos) for i in range(3)], "max": [max(p[i] for p in pos) for i in range(3)]})}
            if pr.get("color"):
                a["COLOR_0"] = add(struct.pack(f"<{4 * len(pos)}f", *([1.0, 0.5, 0.2, 1.0] * len(pos))), 34962, len(pos), "VEC4", 5126)
            p = {"attributes": a, "indices": add(struct.pack(f"<{len(pr['idx'])}I", *pr["idx"]), 34963, len(pr["idx"]), "SCALAR", 5125)}
            if pr.get("mat") is not None:
                p["material"] = pr["mat"]
            prims.append(p)
        mdefs.append({"name": me["name"], "primitives": prims})
        nodes.append({"name": me["name"], "mesh": len(mdefs) - 1})
    gltf = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes,
            "meshes": mdefs, "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(blob)}]}
    if materials:
        gltf["materials"] = [{"pbrMetallicRoughness": {"baseColorFactor": list(c)}} for c in materials]
    js = json.dumps(gltf).encode()
    js += b" " * (-len(js) % 4)
    body = struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(blob), 0x004E4942) + bytes(blob)
    Path(path).write_bytes(b"glTF" + struct.pack("<II", 2, 12 + len(body)) + body)


def demo():
    with tempfile.TemporaryDirectory() as d:
        clean, adv = Path(d) / "clean.glb", Path(d) / "adversarial.glb"
        pos, idx = strip(100, (1, 4, 1))
        make_glb(clean, [{"name": "clean", "prims": [{"pos": pos, "idx": idx, "color": True}]}])
        a, ai = strip(10, (1, 1, 1))
        b, bi = strip(10, (1, 1, 1))
        h, hi = strip(21000, (1, 1, 1))
        g, gi = strip(10, (1, 3000, 1))
        make_glb(adv, [{"name": "multi", "prims": [{"pos": a, "idx": ai, "mat": 0}, {"pos": b, "idx": bi, "mat": 1}]},
                       {"name": "heavy", "prims": [{"pos": h, "idx": hi, "color": True}]},
                       {"name": "giant", "prims": [{"pos": g, "idx": gi, "color": True}]}],
                 materials=[(1, 0, 0, 1), (0, 0, 1, 1)])
        rc, ra = run([str(clean)], cls="small"), run([str(adv)], cls="small")
    report(rc)
    report(ra)
    va = "\n".join(ra["verdict"])
    checks = [("clean: 0 ERROR", rc["errors"] == 0), ("clean: 0 WARN", rc["warnings"] == 0),
              ("ERROR regla 4 tris heavy", "ERROR [regla 4] heavy: 21000" in va),
              ("ERROR regla 4 tamaño giant", "ERROR [regla 4] giant: eje" in va),
              ("ERROR regla 13 multi", "ERROR [regla 13] multi" in va),
              ("WARN regla 13 color plano", "WARN [regla 13] multi" in va),
              ("WARN regla 5", "WARN [regla 5]" in va)]
    missing = [n for n, ok in checks if not ok]
    if missing:
        print("DEMO FALLO, faltó:\n  " + "\n  ".join(missing))
        return 1
    print("DEMO OK")
    return 0


def main():
    ap = argparse.ArgumentParser(description="Auditoria de GLB para Roblox")
    ap.add_argument("files", nargs="*")
    ap.add_argument("--class", dest="cls", choices=sorted(BUDGET))
    ap.add_argument("--complexity", choices=LEVELS, default="medium")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    if a.demo:
        return demo()
    if not a.files:
        ap.error("indica al menos un .glb o usa --demo")
    try:
        res = run(a.files, a.cls, a.complexity)
    except GlbError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    report(res)
    return 1 if res["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
