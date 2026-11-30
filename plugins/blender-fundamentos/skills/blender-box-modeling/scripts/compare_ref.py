"""Compare a model silhouette against a reference image (rule 33: the reference wins).

Usage:
  blender -b f.blend -P compare_ref.py -- --ref ref.png --view front --ref-bbox 270,90,720,415 \
      --out cmp.png [--objects Body] [--ref-threshold 120] [--ref-open 2] [--align bbox|centroid] [--model-zrange 0.23,1] [--res 800]
Renders the object(s) as a flat white silhouette (Workbench, orthographic), thresholds the
reference (gray > ref-threshold) inside ref-bbox "x0,y0,x1,y1" (pixels), crops both masks to
their bbox, scales them to the SAME height, centers them on the bbox center and reports:
  iou         silhouette intersection-over-union
  worst_rows  5 heights (fractions of the compared silhouette, 0=bottom, 1=top) with the largest
              width difference; width = row extent, relative to silhouette height;
              diff_rel>0 means the model is wider than the reference there
--ref-open R removes reference clutter thinner than 2R+1 px (grid lines, axes) by a binary opening; enclosed holes (selection boxes, origin dot) are filled.
--align centroid centers the masks by center of mass instead of bbox center (use for side views).
Partial references (e.g. side view cut at the bottom): --model-zrange "z0,z1" keeps only that
fraction of the model height (0=sole, 1=top) before comparing; each worst row then also gets
"z_model" = height as a fraction of the whole model.
Edges: each edge is compared on its own every 2.5% of height (front view: left/right; right view:
front/back; left view: back/front). edge_rows holds the signed offset (+ model outside the ref, -
inside, as a fraction of the silhouette height). concavities = >=2 consecutive bands where the
model edge is inside the ref by more than 0.015 (the abdomen "pinch", rule 5d).
ok = iou >= --min-iou AND no width row with |diff|>15% (and >1% of height) AND no concavity;
--ignore-rows "a,b;c,d" excludes height ranges (justify them, e.g. an overlay in the reference).
--levels viewport|render and --shading flat|smooth|asis are passed to render_views, and so is the
matched camera (--camera ortho|persp --ortho-scale --center x,y,z --fov --azimuth --elevation
--distance, see render_views.py) to compare against a perspective or close-up reference; --view
then only selects the edge names. The result also reports flipped_faces of the compared objects.
Output image: [ref mask | model mask | overlay] (ref red, model cyan, both white); yellow bars =
width-fail rows, magenta bars = concavities.
Python: import compare_ref; compare_ref.run(objects=["Character"], ref=..., ...)
"""
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402
import boxmod as bm  # noqa: E402
import render_views as rv  # noqa: E402

CANVAS_H = 400
ROW_STEP = 0.05        # width rows: every 5% of the silhouette height
EDGE_STEP = 0.025      # edge rows: every 2.5%
WIDTH_TOL = 0.15       # |diff_rel| above this fails (and |model_w-ref_w| > WIDTH_ABS)
WIDTH_ABS = 0.01
CONCAVITY_TOL = 0.015  # edge inside the ref by more than this (fraction of height)
MIN_RUN = 2            # consecutive edge bands to call it a concavity
_EDGE_NAMES = {"right": ("front", "back"), "left": ("back", "front")}  # image left, right


def _load_gray(path):
    """Gray float array (0..255) of an image. PIL if present, else bpy.data.images + numpy."""
    import numpy as np
    try:
        from PIL import Image
        return np.asarray(Image.open(path).convert("L"), dtype=np.float32)
    except ImportError:
        img = bpy.data.images.load(path)
        try:
            w, h = img.size
            px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, img.channels)
            g = px[..., :3].mean(axis=2) if img.channels >= 3 else px[..., 0]
            return g[::-1] * 255.0  # bpy rows start at the bottom
        finally:
            bpy.data.images.remove(img)


def _open(mask, r):
    """Binary opening with a (2r+1)^2 square: removes grid/axis lines thinner than 2r+1 px."""
    import numpy as np
    if r <= 0:
        return mask
    k = 2 * r + 1
    h, w = mask.shape
    p = np.pad(mask, r)
    er = np.ones_like(mask)
    for dy in range(k):
        for dx in range(k):
            er &= p[dy:dy + h, dx:dx + w]
    p = np.pad(er, r)
    out = np.zeros_like(mask)
    for dy in range(k):
        for dx in range(k):
            out |= p[dy:dy + h, dx:dx + w]
    return out


def _fill_holes(mask):
    """Fill background regions not connected to the image border (selection boxes, origin dots)."""
    import numpy as np
    bg = ~mask
    seed = np.zeros_like(mask)
    seed[0, :] = bg[0, :]
    seed[-1, :] = bg[-1, :]
    seed[:, 0] = bg[:, 0]
    seed[:, -1] = bg[:, -1]
    while True:
        g = seed.copy()
        g[1:, :] |= seed[:-1, :]
        g[:-1, :] |= seed[1:, :]
        g[:, 1:] |= seed[:, :-1]
        g[:, :-1] |= seed[:, 1:]
        g &= bg
        if (g == seed).all():
            break
        seed = g
    return ~seed


def _crop_mask(mask):
    """Crop a bool mask to its bbox (raises if empty)."""
    import numpy as np
    ys, xs = np.nonzero(mask)
    if len(ys) == 0:
        raise ValueError("empty silhouette (nothing above the threshold / nothing rendered)")
    return mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def _normalize(mask, width, align="bbox"):
    """Scale a cropped mask to CANVAS_H rows and center it horizontally on a canvas."""
    import numpy as np
    from PIL import Image
    h, w = mask.shape
    nw = max(1, int(round(w * CANVAS_H / h)))
    im = Image.fromarray((mask * 255).astype(np.uint8)).resize((nw, CANVAS_H), Image.BILINEAR)
    arr = np.asarray(im) > 127
    canvas = np.zeros((CANVAS_H, width), dtype=bool)
    if nw > width:
        raise ValueError("silhouette too wide for canvas; check ref_bbox / view")
    x0 = (width - nw) // 2
    if align == "centroid":  # center of mass on the canvas center (asymmetric profiles)
        cx = np.nonzero(arr)[1].mean()
        x0 = int(round(width / 2 - cx))
        x0 = min(max(x0, 0), width - nw)
    canvas[:, x0:x0 + nw] = arr
    return canvas


def _parse_ranges(txt):
    """'0.7,0.8;0.1,0.2' -> [(0.7, 0.8), (0.1, 0.2)] (fractions of silhouette height)."""
    out = []
    for part in str(txt or "").split(";"):
        if part.strip():
            try:
                lo, hi = (float(v) for v in part.split(","))
            except ValueError:
                raise ValueError(f"ignore_rows must be 'a,b[;c,d]', got {txt!r}") from None
            out.append((min(lo, hi), max(lo, hi)))
    return out


def _row_edges(band):
    """Mean first/last white column over a band of rows (None if a row is empty)."""
    import numpy as np
    lefts, rights = [], []
    for row in band:
        nz = np.nonzero(row)[0]
        if len(nz):
            lefts.append(nz[0])
            rights.append(nz[-1])
    if not lefts:
        return None
    return float(np.mean(lefts)), float(np.mean(rights))


def _row_widths(mask):
    import numpy as np
    out = np.zeros(mask.shape[0])
    for i, row in enumerate(mask):
        nz = np.nonzero(row)[0]
        out[i] = (nz[-1] - nz[0] + 1) if len(nz) else 0
    return out


def run(objects=None, ref="", view="front", ref_bbox="", ref_threshold=120, out="",
        res=512, model_zrange="", ref_open=2, align="bbox", levels="viewport",
        shading="asis", min_iou=0.85, ignore_rows="", camera=None, ortho_scale=None,
        center=None, fov=None, azimuth=None, elevation=None, distance=None, **_):
    import numpy as np
    from PIL import Image, ImageDraw
    if not ref or not os.path.isfile(bpy.path.abspath(ref)):
        raise ValueError(f"reference image not found: {ref!r}")
    if objects:
        missing = [n for n in objects if n not in bpy.data.objects]
        if missing:
            raise ValueError(f"objects not found: {missing}")
    if view not in rv.VIEW_DIRS:
        raise ValueError(f"unknown view {view!r}; valid: {sorted(rv.VIEW_DIRS)}")

    # 1. model silhouette
    with tempfile.TemporaryDirectory() as td:
        rv.run(objects=objects, out=td, views=view, res=res, wire=False, cavity=False,
               flat=True, levels=levels, shading=shading, camera=camera,
               ortho_scale=ortho_scale, center=center, fov=fov, azimuth=azimuth,
               elevation=elevation, distance=distance)
        model = _load_gray(os.path.join(td, f"{view}.png")) > 128

    z0 = z1 = None
    if model_zrange:
        z0, z1 = (float(v) for v in str(model_zrange).split(","))
        if not 0 <= z0 < z1 <= 1:
            raise ValueError("model_zrange must be 'z0,z1' with 0<=z0<z1<=1")
        mc = _crop_mask(model)
        n = mc.shape[0]
        model = mc[int(round(n * (1 - z1))):int(round(n * (1 - z0)))]
        if not model.any():
            raise ValueError("model_zrange leaves an empty silhouette")

    # 2. reference mask
    gray = _load_gray(bpy.path.abspath(ref))
    if ref_bbox:
        try:
            bx0, by0, bx1, by1 = (int(float(v)) for v in str(ref_bbox).split(","))
        except ValueError:
            raise ValueError(f"ref_bbox must be 'x0,y0,x1,y1', got {ref_bbox!r}") from None
        if not (0 <= bx0 < bx1 <= gray.shape[1] and 0 <= by0 < by1 <= gray.shape[0]):
            raise ValueError(f"ref_bbox {ref_bbox!r} outside image {gray.shape[1]}x{gray.shape[0]}")
        gray = gray[by0:by1, bx0:bx1]
    rmask = _fill_holes(_open(gray > float(ref_threshold), int(ref_open)))

    # 3. normalize
    mc, rc = _crop_mask(model), _crop_mask(rmask)
    width = int(max(mc.shape[1] * CANVAS_H / mc.shape[0],
                    rc.shape[1] * CANVAS_H / rc.shape[0]) + 40)
    if align not in ("bbox", "centroid"):
        raise ValueError("align must be 'bbox' or 'centroid'")
    m, r = _normalize(mc, width, align), _normalize(rc, width, align)

    # 4. metrics
    inter, union = (m & r).sum(), (m | r).sum()
    iou = float(inter / union) if union else 0.0
    ignored = _parse_ranges(ignore_rows)

    def zmap(h0, h1):
        return [round(z0 + h0 * (z1 - z0), 3), round(z0 + h1 * (z1 - z0), 3)] if z0 is not None else None

    def skip(h0, h1):
        return any(h0 < hi and h1 > lo for lo, hi in ignored)

    # 4a. width per row (every 5% of the silhouette height)
    wm, wr = _row_widths(m), _row_widths(r)
    rows = []
    step = max(1, int(CANVAS_H * ROW_STEP))
    for a in range(0, CANVAS_H, step):
        b = min(CANVAS_H, a + step)
        mw, rw = wm[a:b].mean() / CANVAS_H, wr[a:b].mean() / CANVAS_H
        # a counts from the top; report heights from the bottom (0=bottom, 1=top)
        h0, h1 = 1 - b / CANVAS_H, 1 - a / CANVAS_H
        d = (mw - rw) / rw if rw > 1e-6 else (1.0 if mw > 1e-6 else 0.0)
        row = {"h0": round(h0, 2), "h1": round(h1, 2), "ref_w": round(rw, 3),
               "model_w": round(mw, 3), "diff_rel": round(d, 3)}
        if z0 is not None:
            row["z_model"] = zmap(h0, h1)
        row["msg"] = (f"{row['h0']:.2f}-{row['h1']:.2f}: model {abs(d) * 100:.0f}% "
                      f"{'wider' if d > 0 else 'narrower'} than ref")
        rows.append(row)
    worst = sorted(rows, key=lambda x: -abs(x["diff_rel"]))[:5]
    width_fail = [x for x in rows if abs(x["diff_rel"]) > WIDTH_TOL
                  and abs(x["model_w"] - x["ref_w"]) > WIDTH_ABS and not skip(x["h0"], x["h1"])]

    # 4b. each edge on its own, signed: + = model OUTSIDE the reference, - = INSIDE
    names = _EDGE_NAMES.get(view, ("left", "right"))
    estep = max(1, int(CANVAS_H * EDGE_STEP))
    edge_rows, runs = [], {names[0]: [], names[1]: []}
    for a in range(0, CANVAS_H, estep):
        b = min(CANVAS_H, a + estep)
        h0, h1 = round(1 - b / CANVAS_H, 4), round(1 - a / CANVAS_H, 4)
        em, er = _row_edges(m[a:b]), _row_edges(r[a:b])
        row = {"h0": h0, "h1": h1}
        if z0 is not None:
            row["z_model"] = zmap(h0, h1)
        if em is not None and er is not None:
            outs = ((er[0] - em[0]) / CANVAS_H, (em[1] - er[1]) / CANVAS_H)  # left, right outward
            for nm, o in zip(names, outs):
                row[nm] = round(o, 4)
                if o < -CONCAVITY_TOL and not skip(h0, h1):
                    runs[nm].append((h0, h1, o))
        edge_rows.append(row)
    concavities = []
    for nm, lst in runs.items():  # consecutive bands where the model edge is inside the ref
        grp = []
        for item in lst + [None]:
            if item is not None and (not grp or abs(item[1] - grp[-1][0]) < 1e-3):
                grp.append(item)
                continue
            if len(grp) >= MIN_RUN:
                lo, hi = min(g[0] for g in grp), max(g[1] for g in grp)
                cc = {"edge": nm, "h0": lo, "h1": hi,
                      "max_inside": round(min(g[2] for g in grp), 4)}
                if z0 is not None:
                    cc["z_model"] = zmap(lo, hi)
                concavities.append(cc)
            grp = [item] if item is not None else []

    reasons = []
    if iou < min_iou:
        reasons.append(f"iou {iou:.3f} < {min_iou}")
    if width_fail:
        reasons.append(f"{len(width_fail)} width rows beyond {int(WIDTH_TOL * 100)}%")
    if concavities:
        reasons.append(f"{len(concavities)} concavities (model edge inside ref > {CONCAVITY_TOL})")
    res_d = {"ok": not reasons, "iou": round(iou, 4), "min_iou": min_iou, "fail": reasons,
             "worst_rows": worst, "width_fail_rows": [x["msg"] for x in width_fail],
             "concavities": concavities, "edge_rows": edge_rows, "edges": list(names),
             "view": view}
    res_d["flipped_faces"] = sum(bm.stats(o)["flipped_faces"] for o in bx.objects(objects)
                                 if o.type == "MESH")

    # 5. image [ref | model | overlay] with marks on the problem rows
    if out:
        outp = bpy.path.abspath(out)
        os.makedirs(os.path.dirname(outp) or ".", exist_ok=True)
        img = np.zeros((CANVAS_H, width * 3 + 8, 3), dtype=np.uint8)
        img[:, :width] = r[..., None] * 255
        img[:, width + 4:2 * width + 4] = m[..., None] * 255
        ov = np.zeros((CANVAS_H, width, 3), dtype=np.uint8)
        ov[r & ~m] = (255, 40, 40)
        ov[m & ~r] = (40, 220, 255)
        ov[r & m] = (255, 255, 255)
        pil = Image.fromarray(ov)
        dr = ImageDraw.Draw(pil)
        for x in width_fail:  # yellow bars on both margins: width off by more than the tolerance
            ya = int((1 - x["h1"]) * CANVAS_H)
            yb = int((1 - x["h0"]) * CANVAS_H)
            dr.rectangle([0, ya, 6, yb], fill=(255, 220, 0))
            dr.rectangle([width - 7, ya, width - 1, yb], fill=(255, 220, 0))
        for c in concavities:  # magenta bar on the side of the concave edge
            ya = int((1 - c["h1"]) * CANVAS_H)
            yb = int((1 - c["h0"]) * CANVAS_H)
            x0 = 8 if c["edge"] == names[0] else width - 15
            dr.rectangle([x0, ya, x0 + 6, yb], fill=(255, 0, 255))
        img[:, 2 * width + 8:] = np.asarray(pil)
        Image.fromarray(img).save(outp)
        res_d["image"] = outp
    return res_d


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--objects", nargs="*", default=None)
    p.add_argument("--ref", default="")
    p.add_argument("--view", default="front")
    p.add_argument("--ref-bbox", dest="ref_bbox", default="")
    p.add_argument("--ref-threshold", dest="ref_threshold", type=float, default=120)
    p.add_argument("--align", default="bbox", choices=["bbox", "centroid"])
    p.add_argument("--ref-open", dest="ref_open", type=int, default=2)
    p.add_argument("--model-zrange", dest="model_zrange", default="")
    p.add_argument("--levels", default="viewport", choices=["viewport", "render"])
    p.add_argument("--shading", default="asis", choices=["flat", "smooth", "asis"])
    p.add_argument("--min-iou", dest="min_iou", type=float, default=0.85)
    p.add_argument("--ignore-rows", dest="ignore_rows", default="",
                   help="'a,b;c,d' height ranges (0=bottom,1=top of the silhouette) excluded from "
                        "width/concavity checks, e.g. an overlay in the reference")
    p.add_argument("--out", default="")
    p.add_argument("--res", default="512", help="N or WxH")
    p.add_argument("--camera", choices=["ortho", "persp"], default=None)
    p.add_argument("--ortho-scale", dest="ortho_scale", type=float, default=None)
    p.add_argument("--center", default=None)
    p.add_argument("--fov", type=float, default=None)
    p.add_argument("--azimuth", type=float, default=None)
    p.add_argument("--elevation", type=float, default=None)
    p.add_argument("--distance", type=float, default=None)
    p.add_argument("--save", default="")
    bx.cli(run, p)
