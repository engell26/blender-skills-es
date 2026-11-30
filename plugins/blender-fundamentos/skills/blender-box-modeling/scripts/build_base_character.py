"""Build the base character of the Coronel video (T-pose, no face) by box modeling.

Usage:
  blender -b --factory-startup -P build_base_character.py -- --stage blockout --save out.blend
  flags: --stage blockout|final  (blockout: Flat shading, what the video shows; final: Shade Smooth)
         --features (brows/nose/ear islands, off by default) --no-arms (torso/legs/head only)
         --height H --subsurf N --keep-default (keep the startup Cube)
Python: import build_base_character as b; b.run(stage="final")
Reference views for this example: ../examples/coronel/ (see its README); compare with
  compare_ref.py --ref ../examples/coronel/ref_front.png --view front --ref-threshold 128 ...

Plan (rule 29). H = total height (2.0). Front = -Y. Mirror X + Subsurf 1. Orthographic
measurements on the EVALUATED mesh, fractions of H:
  head   z 0.79-1.00, width 0.186, depth 0.21      neck  z 0.733-0.79, width 0.052, depth 0.069
  torso  z 0.446-0.733; width 0.24 armpit, 0.22 chest, 0.245 hip; depth 0.17 chest, 0.195 belly,
         0.21 buttock
  arm    straight T, z 0.657-0.727, depth ~0.075, wrist x 0.512
  hand   fist x 0.512-0.63, index x 0.63-0.677 (up), thumb toward -Y
  leg    z 0-0.446, center x 0.085, width 0.08, depth 0.077, straight
  foot   z 0-0.056, tip y -0.18, heel y +0.047
Method (rules 5d, 18, 34): 8-vert sections in torso, neck, head, arms and legs; every region is
tagged as a part (torso/arm/hand/leg/foot/neck/head) and selected by part + index, not by
absolute bbox; round_sections() projects the rings of torso, arms, legs and head onto
superellipses and bulge() pushes belly and chest with falloff, so the frontal profile is convex
from the chest to the crotch. 3 loops per joint (elbow, wrist, knee, ankle) + support loops.
"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402
import boxmod as bm  # noqa: E402


def _clear_default_cube():
    cube = bpy.data.objects.get("Cube")
    if cube and cube.type == "MESH" and len(cube.data.vertices) == 8 and not cube.modifiers:
        bpy.data.objects.remove(cube, do_unlink=True)


# torso ring table: (z, half width, y front, y back) of the CAGE (evaluated is ~5% smaller)
TORSO_RINGS = ((0.44, 0.120, -0.080, 0.083),    # crotch support
               (0.465, 0.118, -0.080, 0.090),   # hip
               (0.505, 0.115, -0.090, 0.090),   # belly + buttock
               (0.58, 0.101, -0.088, 0.086),    # upper belly
               (0.65, 0.112, -0.068, 0.084),    # chest / armpit
               (0.69, 0.115, -0.062, 0.072),    # shoulder middle
               (0.745, 0.116, -0.044, 0.050))   # shoulders
HEAD_RINGS = ((0.805, 0.070, -0.112, 0.028),    # chin
              (0.85375, 0.097, -0.106, 0.098),
              (0.9025, 0.098, -0.106, 0.112),
              (0.95125, 0.090, -0.094, 0.102),
              (1.0, 0.068, -0.062, 0.072))      # top, smaller


def run(name="Character", height=2.0, features=False, subsurf=1, save="",
        clear_default=False, arms=True, stage="blockout", **_):
    if height <= 0:
        raise ValueError("height must be > 0")
    if stage not in ("blockout", "final"):
        raise ValueError("stage must be 'blockout' or 'final'")
    if clear_default:
        _clear_default_cube()
    bx.object_mode()
    H = float(height)

    def P(*v):
        return tuple(x * H for x in v)

    def BB(lo, hi):
        return (P(*lo), P(*hi))

    def pick(part, normal, lo, hi, min_dot=0.9):
        return bm.select_faces(obj, part=part, normal=normal, min_dot=min_dot, bbox=BB(lo, hi))

    def fit(idx, **t):  # t: x=(lo, hi) ... in fractions of H
        bm.fit_faces(obj, idx, {k: (a * H, b * H) for k, (a, b) in t.items()})

    def ring(axis, value, part, **t):
        bm.fit_ring(obj, axis, value * H, {k: (a * H, b * H) for k, (a, b) in t.items()}, part=part)

    # ------------------------------------------------------------------ 1. torso (primary)
    # cage oversized vs the target (Subsurf shrinks): z 0.44-0.745
    obj = bm.new_half_cube(name, size=P(0.27, 0.22, 0.305), location=P(0, 0, 0.5925))
    obj.modifiers["Subdivision"].levels = int(subsurf)
    bm.tag_part(obj, list(range(len(obj.data.polygons))), "torso")
    # cuts that isolate 2x2-face regions (8-vert sections) for arm, leg and neck
    bm.loop_cut(obj, "Z", [z * H for z in (0.465, 0.505, 0.58, 0.65, 0.69)])
    bm.loop_cut(obj, "Y", [-0.042 * H, 0.004 * H, 0.042 * H])
    bm.loop_cut(obj, "X", [0.035 * H, 0.085 * H])
    for z, hw, yf, yb in TORSO_RINGS:
        ring("Z", z, "torso", x=(0.0, hw), y=(yf, yb))
    # rule 5d: octagon-like barrel, not a box; then belly and chest pushed with falloff
    r = bm.round_sections(obj, "Z", part="torso", n=2.4, oversize=1.04)
    warnings = list(r["warnings"])
    bm.bulge(obj, P(0.0, -0.10, 0.54), 0.13 * H, P(0.0, -0.014, 0.0), part="torso")   # belly
    bm.bulge(obj, P(0.0, -0.085, 0.66), 0.10 * H, P(0.0, -0.008, 0.0), part="torso")  # chest

    # ------------------------------------------------------------------ 2. arm (T-pose)
    if arms:
        sel = pick("torso", (1, 0, 0), (0.10, -0.05, 0.655), (0.15, 0.05, 0.74))
        c1 = bm.extrude_idx(obj, sel, P(0.12, 0, 0), part="arm")
        fit(c1, x=(0.245, 0.245), z=(0.657, 0.729), y=(-0.046, 0.042))      # shoulder
        c2 = bm.extrude_idx(obj, c1, P(0.075, 0, 0), part="arm")
        fit(c2, x=(0.32, 0.32), z=(0.657, 0.729), y=(-0.046, 0.042))        # elbow
        c3 = bm.extrude_idx(obj, c2, P(0.19, 0, 0), part="arm")
        fit(c3, x=(0.51, 0.51), z=(0.657, 0.729), y=(-0.046, 0.042))        # wrist
        # armpit loop, elbow 3 loops (0.29, ring 0.32, 0.35), wrist support 0.48
        bm.loop_cut(obj, "X", [x * H for x in (0.15, 0.29, 0.35, 0.48)], part="arm")
        r = bm.round_sections(obj, "X", part="arm", n=2.5, oversize=1.04)
        warnings += r["warnings"]

        # -------------------------------------------------------------- 3. hand
        pc = bm.extrude_idx(obj, bm.select_faces(obj, part="arm", normal=(1, 0, 0),
                                                 bbox=BB((0.5, -0.1, 0.6), (0.53, 0.1, 0.8))),
                            P(0.09, 0, 0), part="hand")                       # flat palm
        fit(pc, x=(0.60, 0.60), z=(0.674, 0.726), y=(-0.075, 0.066))
        bm.loop_cut(obj, "X", [0.535 * H, 0.57 * H], part="hand")             # wrist 3rd loop
        # index finger: inset the palm end, extrude in 2 segments along +X
        fi = bm.inset_idx(obj, pick("hand", (1, 0, 0), (0.59, -0.1, 0.6), (0.61, 0.1, 0.8)),
                          0.005 * H, part="hand")
        fit(fi, z=(0.698, 0.725), y=(-0.026, 0.056))
        tip = bm.extrude_idx(obj, fi, P(0.077, 0, 0), segments=2, part="hand")
        fit(tip, z=(0.701, 0.723), y=(-0.014, 0.046))
        # thumb: inset the front (-Y) face of the last palm segment, extrude forward-outward
        ti = bm.inset_idx(obj, pick("hand", (0, -1, 0), (0.565, -0.2, 0.6), (0.605, -0.02, 0.695),
                                    min_dot=0.6), 0.005 * H, part="hand")
        fit(ti, x=(0.573, 0.598), z=(0.675, 0.701))
        bm.extrude_idx(obj, ti, P(0.035, -0.05, 0.0), segments=1, scale=0.8, part="hand")

    # ------------------------------------------------------------------ 4. legs
    sel = pick("torso", (0, 0, -1), (0.04, -0.03, 0.43), (0.13, 0.03, 0.45))
    sec = dict(x=(0.045, 0.118), y=(-0.031, 0.048))
    l1 = bm.extrude_idx(obj, sel, P(0, 0, -0.205), part="leg")
    fit(l1, z=(0.235, 0.235), **sec)                                          # knee
    l2 = bm.extrude_idx(obj, l1, P(0, 0, -0.175), part="leg")
    fit(l2, z=(0.06, 0.06), **sec)                                            # ankle
    l3 = bm.extrude_idx(obj, l2, P(0, 0, -0.06), part="leg")
    fit(l3, z=(0.0, 0.0), **sec)                                              # sole
    # knee 3 loops (0.20, ring 0.235, 0.27), thigh 0.40, ankle 3 loops (0.09, ring 0.06, 0.035),
    # sole support 0.012
    bm.loop_cut(obj, "Z", [z * H for z in (0.2, 0.27, 0.40, 0.09, 0.035, 0.012)], part="leg")
    ring("Z", 0.40, "leg", x=(0.042, 0.119), y=(-0.044, 0.062))               # thigh is wider
    r = bm.round_sections(obj, "Z", part="leg", n=2.5, oversize=1.04)
    warnings += r["warnings"]

    # ------------------------------------------------------------------ 5. feet (forward, -Y)
    fsel = pick("leg", (0, -1, 0), (0.03, -0.1, -0.01), (0.14, -0.015, 0.07))
    bm.extrude_idx(obj, fsel, P(0, -0.15, 0), part="foot")
    bm.loop_cut(obj, "Y", [-0.17 * H], part="foot")                           # toe support
    # instep slopes down toward the toe
    bm.set_coord(obj, "z", 0.036 * H, bbox=BB((0.02, -0.3, 0.05), (0.2, -0.15, 0.07)))
    bm.set_coord(obj, "z", 0.030 * H, bbox=BB((0.02, -0.3, 0.032), (0.2, -0.175, 0.04)))

    # ------------------------------------------------------------------ 6. neck
    nsel = pick("torso", (0, 0, 1), (-0.01, -0.03, 0.74), (0.05, 0.03, 0.75))
    nc = bm.extrude_idx(obj, nsel, P(0, 0, 0.05), part="neck")
    fit(nc, z=(0.795, 0.795), x=(0.0, 0.022), y=(-0.040, 0.015))
    bm.set_coord(obj, "x", 0.02 * H, bbox=BB((0.02, -0.03, 0.741), (0.045, 0.06, 0.749)),
                 part="torso")                                                # narrow neck base
    bm.loop_cut(obj, "Z", [0.765 * H], part="neck")
    ring("Z", 0.765, "neck", x=(0.0, 0.022), y=(-0.040, 0.030))

    # ------------------------------------------------------------------ 7. head
    hc = bm.extrude_idx(obj, bm.select_faces(obj, part="neck", normal=(0, 0, 1),
                                             bbox=BB((-0.01, -0.05, 0.79), (0.05, 0.05, 0.8))),
                        P(0, 0, 0.01), part="head")
    hc = bm.extrude_idx(obj, hc, P(0, 0, 0.195), segments=4, part="head")
    for z, hw, yf, yb in HEAD_RINGS:
        ring("Z", z, "head", x=(0.0, hw), y=(yf, yb))
    bm.loop_cut(obj, "Z", [0.817 * H], part="head")                           # flat square jaw
    ring("Z", 0.817, "head", x=(0.0, 0.088), y=(-0.112, 0.070))
    r = bm.round_sections(obj, "Z", part="head", n=2.6, oversize=1.03)
    warnings += r["warnings"]

    # ------------------------------------------------------------------ 8. face features
    if features:
        bm.add_island(obj, "cube", P(0, -0.105, 0.935), P(0.2, 0.025, 0.025))   # brows (centered)
        bm.add_island(obj, "cube", P(0, -0.108, 0.88), P(0.04, 0.05, 0.08))     # nose (centered)
        bm.add_island(obj, "cube", P(0.105, 0.0, 0.9), P(0.04, 0.04, 0.08))     # ear (off-center)

    # ------------------------------------------------------------------ 9. clean-up + stage
    bm.fix_seam(obj)
    me = obj.data
    if stage == "final":
        me.shade_smooth()
    else:
        me.shade_flat()   # blockout: Flat shading, rule 5b
    me.update()

    seam = bm.seam_report(obj)
    st = bm.stats(obj)
    dg = bpy.context.evaluated_depsgraph_get()
    dims = bx.r(obj.evaluated_get(dg).dimensions)
    out = {"ok": bool(seam["ok"]) and st["non_quads"] == 0 and st["nonmanifold_eval"] == 0
           and st["flipped_faces"] == 0 and st["flipped_faces_base"] == 0,
           "object": obj.name, "stage": stage, "stats": st, "seam": seam,
           "non_quads": st["non_quads"], "nonmanifold_eval": st["nonmanifold_eval"],
           "flipped_faces": st["flipped_faces"],
           "dimensions": dims, "base_min_z": round(min(v.co.z for v in me.vertices), 4),
           "parts": sorted(bm._parts(obj)), "warnings": warnings}
    if save:
        bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(save))
    return out


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--name", default="Character")
    p.add_argument("--height", type=float, default=2.0)
    p.add_argument("--stage", default="blockout", choices=["blockout", "final"])
    p.add_argument("--features", action="store_true", help="add brows/nose/ear islands")
    p.add_argument("--no-arms", dest="arms", action="store_false", help="torso/legs/head only")
    p.add_argument("--subsurf", type=int, default=1)
    p.add_argument("--keep-default", dest="clear_default", action="store_false",
                   help="keep the startup Cube (default: removed)")
    p.add_argument("--save", default="")
    bx.cli(run, p)
