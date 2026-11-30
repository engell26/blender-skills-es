"""Clean a video frame into a white-on-black silhouette mask for compare_ref.py.

Usage (plain python3, no Blender needed; falls back to bpy if PIL is missing):
  python3 -I clean_ref.py frame.png --out mask.png --threshold 90 --bbox 300,80,760,640 \
      --mask-rect "0,500,260,720;900,300,1280,720" --mirror left --close 5 --open 3 --fill-holes
Steps, in this order: threshold (gray > N) -> blank the --mask-rect rectangles (overlays, text,
presenter camera) -> keep only --bbox -> --mirror left|right (copy the well-lit half onto the
other one about the bbox center) -> closing --close K (fills wire/grid lines thinner than 2K+1 px)
-> opening --open K (drops specks and thin axes) -> --fill-holes (background not connected to the
border, e.g. selection boxes). Coordinates are pixels "x0,y0,x1,y1" (x1,y1 exclusive).
Tip: measure the gray of background and model first (the shaded model drops below 120).
Prints one @@JSON@@ line: {"ok", "out", "bbox_of_mask", "white_px", "size"}.
"""
import argparse
import json
import os
import sys

MARK = "@@JSON@@"


def _np():
    import numpy as np
    return np


def _load_gray(path):
    np = _np()
    try:
        from PIL import Image
        return np.asarray(Image.open(path).convert("L"), dtype=np.float32)
    except ImportError:
        import bpy
        img = bpy.data.images.load(path)
        try:
            w, h = img.size
            px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, img.channels)
            g = px[..., :3].mean(axis=2) if img.channels >= 3 else px[..., 0]
            return g[::-1] * 255.0
        finally:
            bpy.data.images.remove(img)


def _save_mask(mask, path):
    np = _np()
    arr = (mask * 255).astype(np.uint8)
    try:
        from PIL import Image
        Image.fromarray(arr).save(path)
    except ImportError:
        import bpy
        h, w = arr.shape
        img = bpy.data.images.new("clean_ref", w, h)
        rgba = np.zeros((h, w, 4), dtype=np.float32)
        rgba[..., :3] = (arr[::-1, :, None] / 255.0)
        rgba[..., 3] = 1.0
        img.pixels.foreach_set(rgba.ravel())
        img.filepath_raw = path
        img.file_format = "PNG"
        img.save()
        bpy.data.images.remove(img)


def _rects(txt, what):
    out = []
    for part in str(txt or "").split(";"):
        part = part.strip()
        if not part:
            continue
        try:
            x0, y0, x1, y1 = (int(float(v)) for v in part.split(","))
        except ValueError:
            raise ValueError(f"{what} must be 'x0,y0,x1,y1[;...]', got {txt!r}") from None
        if x1 <= x0 or y1 <= y0:
            raise ValueError(f"{what}: empty rectangle {part!r} (need x1>x0 and y1>y0)")
        out.append((x0, y0, x1, y1))
    return out


def _dilate(m, r):
    np = _np()
    h, w = m.shape
    p = np.pad(m, r)
    out = np.zeros_like(m)
    for dy in range(2 * r + 1):
        for dx in range(2 * r + 1):
            out |= p[dy:dy + h, dx:dx + w]
    return out


def _erode(m, r):
    return ~_dilate(~m, r)


def _fill_holes(m):
    np = _np()
    bg = ~m
    seed = np.zeros_like(m)
    seed[0, :], seed[-1, :], seed[:, 0], seed[:, -1] = bg[0, :], bg[-1, :], bg[:, 0], bg[:, -1]
    while True:
        g = seed.copy()
        g[1:, :] |= seed[:-1, :]
        g[:-1, :] |= seed[1:, :]
        g[:, 1:] |= seed[:, :-1]
        g[:, :-1] |= seed[:, 1:]
        g &= bg
        if (g == seed).all():
            return ~seed
        seed = g


def run(frame="", out="", threshold=120.0, bbox="", mask_rect="", mirror="none",
        fill_holes=False, open_k=0, close_k=0, **_):
    np = _np()
    if not frame or not os.path.isfile(frame):
        raise ValueError(f"frame not found: {frame!r}")
    if not out:
        raise ValueError("--out is required")
    if mirror not in ("left", "right", "none"):
        raise ValueError("--mirror must be left, right or none")
    gray = _load_gray(frame)
    H, W = gray.shape
    m = gray > float(threshold)
    for x0, y0, x1, y1 in _rects(mask_rect, "--mask-rect"):
        m[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = False
    bb = _rects(bbox, "--bbox")
    if len(bb) > 1:
        raise ValueError("--bbox takes a single rectangle")
    x0, y0, x1, y1 = bb[0] if bb else (0, 0, W, H)
    if not (0 <= x0 < x1 <= W and 0 <= y0 < y1 <= H):
        raise ValueError(f"--bbox {x0},{y0},{x1},{y1} outside the image {W}x{H}")
    keep = np.zeros_like(m)
    keep[y0:y1, x0:x1] = True
    m &= keep
    if mirror != "none":
        cx = (x0 + x1) // 2
        half = min(cx - x0, x1 - cx)
        if mirror == "left":
            m[:, cx:cx + half] = m[:, cx - half:cx][:, ::-1]
        else:
            m[:, cx - half:cx] = m[:, cx:cx + half][:, ::-1]
    if close_k > 0:
        m = _erode(_dilate(m, close_k), close_k)
    if open_k > 0:
        m = _dilate(_erode(m, open_k), open_k)
    if fill_holes:
        m = _fill_holes(m)
    ys, xs = np.nonzero(m)
    if len(ys) == 0:
        raise ValueError("the mask is empty: lower --threshold or check --bbox / --mask-rect")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    _save_mask(m, out)
    return {"ok": True, "out": out, "size": [W, H], "white_px": int(m.sum()),
            "bbox_of_mask": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]}


def main(argv=None):
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description=(__doc__ or "").strip().splitlines()[0])
    p.add_argument("frame")
    p.add_argument("--out", required=True)
    p.add_argument("--threshold", type=float, default=120.0)
    p.add_argument("--bbox", default="")
    p.add_argument("--mask-rect", dest="mask_rect", default="")
    p.add_argument("--mirror", default="none", choices=["left", "right", "none"])
    p.add_argument("--fill-holes", dest="fill_holes", action="store_true")
    p.add_argument("--open", dest="open_k", type=int, default=0)
    p.add_argument("--close", dest="close_k", type=int, default=0)
    a = p.parse_args(argv)
    try:
        res = run(**vars(a))
    except Exception as e:  # clear one-line error, nonzero exit
        print(MARK + json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}))
        sys.exit(1)
    print(MARK + json.dumps(res))


if __name__ == "__main__":
    main()
