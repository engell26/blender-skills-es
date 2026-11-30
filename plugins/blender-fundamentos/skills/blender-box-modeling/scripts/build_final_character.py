"""Final character ("viejito") of G. Coronel's video (25:05-25:36): face islands example.

Usage:
  blender -b --factory-startup --python-exit-code 1 -P build_final_character.py -- --stage 5 --save out.blend
  --stage 1 torso, 2 arm+hand, 3 legs+boots, 4 neck+head, 5 face islands (default 5)
Ported from a blind test to the boxmod API: even_rings, add_island(part=), bend_cap, rotate_part.
Reference: ../examples/coronel/ref_final_front.png (see its README).

PLAN (rule 29/33). H = 2.0 (model units), front = -Y, Mirror X + Subsurf (1 viewport / 2 render).
Measured on the front-ortho frame 25:35 (g_053), evaluated targets (z from the sole):
  head    z 1.36-2.00 (0.32 H -> ~3 heads tall). jowl/chin bulb widest hw 0.235 @1.50, chin hangs
          in front of the chest down to 1.36; skull hw 0.17 @1.88, 0.134 @1.96, flat top 2.0.
          depth (side 20:50 frame, scaled): forehead y -0.30, back +0.27.
  ears    z 1.66-1.84, outer x 0.26, C-shape with cavity (lateral island)
  brows   two lateral islands, x 0.05-0.18, z 1.83-1.92, heavy, outer ends down/back
  nose    centered island, z 1.69-1.89, root y -0.30 -> tip y -0.50, bulbous tip hw 0.055
  mustache centered island, horseshoe: bar z 1.70-1.74 to x 0.158, tips x 0.124 z 1.57
  shirt   z 1.06-1.50, hw 0.31; hem ring z 1.06-1.11 hw 0.313 overhanging the pants
  pants   z 0.78-1.03, hw 0.297, rounded bottom
  arm     T pose, axis z 1.39. puffy sleeve x 0.31-0.53 (r 0.09 root, 0.13 max @0.46),
          cuff ring x 0.545-0.61 r 0.12, forearm x 0.625-1.11 r 0.071, hand x 1.11-1.35
          (palm r 0.055, index on top to x 1.35)
  leg     center x 0.176, r 0.036, z 0.80-0.37
  boot    z 0-0.365, top cuff hw 0.106, waist hw 0.067 @0.17, sole hw 0.089, toe forward
Islands: brows, nose, mustache, ears (rule 25). Integrated: shirt hem, cuffs, boot cuff (rings).
Joints with 3 loops: shoulder(sleeve), elbow (in forearm), wrist, knee, ankle(boot top).
"""
import math
import os
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402
import boxmod as bm  # noqa: E402


# ----------------------------------------------------------------- small helpers (mine)
def shape_part(obj, part, fn):
    """Apply fn(co)->co to every vert of a part (verts on x=0 stay on the plane)."""
    with bm._bm(obj) as b:
        for v in bm._part_verts(obj, b, part):
            on = abs(v.co.x) < bm.EPS
            v.co = fn(v.co.copy())
            if on:
                v.co.x = 0.0
        bm._finish(b)


def fit(obj, idx, **t):
    bm.fit_faces(obj, idx, t)


def ring(obj, axis, value, part, **t):
    bm.fit_ring(obj, axis, value, t, part=part)


def remove_default():
    for n in ("Cube", "Light", "Camera"):
        o = bpy.data.objects.get(n)
        if o:
            bpy.data.objects.remove(o, do_unlink=True)


# torso rings: (z, half width, y front, y back) of the CAGE
TORSO = ((0.845, 0.26, -0.19, 0.18),    # bottom cap (crotch)
         (0.88, 0.288, -0.255, 0.225),
         (0.95, 0.302, -0.280, 0.245),  # pants widest
         (1.03, 0.290, -0.265, 0.235),  # pants top (under the hem)
         (1.06, 0.325, -0.295, 0.265),  # hem bottom
         (1.11, 0.330, -0.295, 0.265),  # hem top
         (1.14, 0.306, -0.262, 0.240),  # shirt
         (1.27, 0.310, -0.258, 0.235),
         (1.37, 0.308, -0.238, 0.225),
         (1.46, 0.300, -0.205, 0.205),
         (1.50, 0.250, -0.160, 0.160))  # shoulder top cap
HEAD = ((1.50, 0.235, -0.30, 0.20),     # underside (front pulled down by chin_fn = chin)
        (1.60, 0.258, -0.350, 0.265),   # jowl, widest
        (1.70, 0.240, -0.345, 0.290),
        (1.80, 0.205, -0.320, 0.300),
        (1.90, 0.190, -0.310, 0.290),
        (1.97, 0.165, -0.285, 0.265),
        (2.02, 0.120, -0.220, 0.205))   # flat top


def run(stage=5, save="", **_):
    remove_default()
    report = {}
    # ------------------------------------------------------------ 1. torso (shirt + pants)
    obj = bm.new_half_cube("Viejito", size=(0.62, 0.52, 0.655), location=(0, 0, 1.1725))
    bm.tag_part(obj, list(range(len(obj.data.polygons))), "torso")
    bm.loop_cut(obj, "Z", [r[0] for r in TORSO[1:-1]])
    bm.loop_cut(obj, "Y", [-0.09, 0.0, 0.09])
    bm.loop_cut(obj, "X", [0.15, 0.20, 0.25])
    for z, hw, yf, yb in TORSO:
        ring(obj, "Z", z, "torso", x=(0.0, hw), y=(yf, yb))
    r = bm.round_sections(obj, "Z", part="torso", n=2.3, oversize=1.03)
    report["torso_round"] = r["warnings"]
    bm.bulge(obj, (0, -0.30, 0.93), 0.20, (0, -0.02, 0), part="torso")   # pants belly
    bm.bulge(obj, (0, -0.27, 1.22), 0.18, (0, -0.015, 0), part="torso")  # chest/belly under shirt
    if stage < 2:
        return finish(obj, save, report)

    # ------------------------------------------------------------ 2. arm with puffy sleeve
    sel = bm.select_faces(obj, part="torso", normal=(1, 0, 0), min_dot=0.7,
                          bbox=((0.29, -0.12, 1.26), (0.40, 0.12, 1.47)))  # 2x2 faces (no L)
    zc = 1.39
    segs = [  # (x, half z, half y)
        (0.36, 0.105, 0.105),    # sleeve root
        (0.45, 0.170, 0.165),    # sleeve bulb (oversized: Subsurf shrinks short segments)
        (0.53, 0.112, 0.110),    # sleeve neck
        (0.548, 0.140, 0.138),   # cuff start
        (0.60, 0.140, 0.138),    # cuff end
        (0.618, 0.078, 0.078),   # forearm start
        (0.82, 0.077, 0.077),    # elbow loop
        (0.90, 0.076, 0.076),
        (1.10, 0.072, 0.072),    # wrist
    ]
    cap = sel
    x_prev = 0.31
    for x, hz, hy in segs:
        cap = bm.extrude_idx(obj, cap, (x - x_prev, 0, 0), part="arm")
        fit(obj, cap, x=(x, x), z=(zc - hz, zc + hz), y=(-hy, hy))
        x_prev = x
    bm.loop_cut(obj, "X", [0.33, 0.40, 0.50, 0.574, 0.76, 0.86, 1.04], part="arm")
    r = bm.round_sections(obj, "X", part="arm", n=2.2, oversize=1.0)
    report["arm_round"] = r["warnings"]
    # hand: palm, index on top, thumb in front
    pc = bm.extrude_idx(obj, cap, (0.13, 0, 0), part="hand")
    fit(obj, pc, x=(1.235, 1.235), z=(1.335, 1.47), y=(-0.06, 0.05))
    bm.loop_cut(obj, "X", [1.125, 1.19], part="hand")
    top = bm.select_faces(obj, part="hand", normal=(1, 0, 0), bbox=((1.2, -0.2, 1.40), (1.3, 0.2, 1.5)))
    tip = bm.extrude_idx(obj, top, (0.12, 0, 0.0), segments=2, part="hand")
    fit(obj, tip, z=(1.418, 1.458), y=(-0.03, 0.025))
    thumb = bm.select_faces(obj, part="hand", normal=(0, -1, 0), min_dot=0.6,
                            bbox=((1.13, -0.2, 1.32), (1.20, 0.0, 1.40)))
    th = bm.extrude_idx(obj, thumb, (0.05, -0.035, 0.0), segments=1, scale=0.7, part="hand")
    if stage < 3:
        return finish(obj, save, report)

    # ------------------------------------------------------------ 3. legs + boots
    sel = bm.select_faces(obj, part="torso", normal=(0, 0, -1), min_dot=0.7,
                          bbox=((0.13, -0.06, 0.70), (0.26, 0.06, 0.86)))  # 3x2 faces
    lx = (0.136, 0.216)
    legs = [  # (z, x range, half y)
        (0.79, (0.132, 0.220), 0.050),
        (0.60, lx, 0.042),
        (0.52, lx, 0.041),     # knee
        (0.44, (0.138, 0.214), 0.040),
        (0.385, (0.140, 0.212), 0.039),
        # boot
        (0.372, (0.060, 0.314), 0.128),   # boot top ledge
        (0.330, (0.058, 0.316), 0.130),   # cuff
        (0.310, (0.082, 0.292), 0.108),   # under the cuff
        (0.17, (0.130, 0.244), 0.060),    # boot waist
        (0.065, (0.086, 0.288), 0.105),
        (0.0, (0.090, 0.284), 0.102),     # sole
    ]
    cap = sel
    z_prev = 0.845
    for z, (x0, x1), hy in legs:
        cap = bm.extrude_idx(obj, cap, (0, 0, z - z_prev), part="leg")
        fit(obj, cap, z=(z, z), x=(x0, x1), y=(-hy, hy))
        z_prev = z
    bm.loop_cut(obj, "Z", [0.56, 0.48, 0.022], part="leg")
    r = bm.round_sections(obj, "Z", part="leg", n=2.2, oversize=1.0)
    report["leg_round"] = r["warnings"]
    # foot: front faces of the lower boot pushed forward
    fsel = bm.select_faces(obj, part="leg", normal=(0, -1, 0), min_dot=0.5,
                           bbox=((0.05, -0.3, -0.01), (0.33, -0.03, 0.13)))
    toe = bm.extrude_idx(obj, fsel, (0, -0.15, -0.01), segments=2, scale=0.85, part="foot")
    bm.set_coord(obj, "z", 0.0, bbox=((0.0, -0.5, -0.01), (0.4, -0.05, 0.012)), part="foot")
    if stage < 4:
        return finish(obj, save, report)

    # ------------------------------------------------------------ 4. neck + head
    nsel = bm.select_faces(obj, part="torso", normal=(0, 0, 1), min_dot=0.7,
                           bbox=((-0.01, -0.12, 1.45), (0.09, 0.12, 1.55)))
    nc = bm.extrude_idx(obj, nsel, (0, 0, 0.02), part="neck")
    fit(obj, nc, z=(1.52, 1.52), x=(0.0, 0.12), y=(-0.10, 0.12))
    hc = nc
    z_prev = 1.52
    for z, hw, yf, yb in HEAD:
        dz = max(z - z_prev, 0.012)
        hc = bm.extrude_idx(obj, hc, (0, 0, dz), part="head")
        fit(obj, hc, z=(z_prev + dz, z_prev + dz), x=(0.0, hw), y=(yf, yb))
        z_prev = z_prev + dz
    bm.even_rings(obj, "Z", part="head", mode="angle")
    bm.smooth(obj, bbox=((0, -0.4, 2.0), (0.3, 0.4, 2.1)), factor=0.5, repeat=3)  # top cap interior

    # chin/jowl: the front of the lower head hangs down over the chest (side + front frames)
    def chin_fn(co):
        w = min(1.0, max(0.0, (1.72 - co.z) / (1.72 - 1.532)))
        f = min(1.0, max(0.0, (0.18 - co.y) / 0.45)) ** 1.3
        co.z -= 0.17 * w * w * f
        co.y -= 0.03 * w * f
        return co
    shape_part(obj, "head", chin_fn)
    if stage < 5:
        return finish(obj, save, report)

    # ------------------------------------------------------------ 5. face islands
    # brows (lateral): two heavy blobs almost meeting over the nose, outer end down and back
    bm.add_island(obj, "cube", (0.108, -0.34, 1.885), (0.165, 0.13, 0.14), part="brow")
    bm.loop_cut(obj, "X", [0.112], part="brow")

    def brow_fn(co):
        t = (co.x - 0.032) / 0.16           # 0 inner .. 1 outer
        co.z -= 0.012 * t
        co.y += 0.085 * t * t
        return co
    shape_part(obj, "brow", brow_fn)

    # nose (centered): narrow root between the brows, bulbous tip low and forward
    bm.add_island(obj, "cube", (0, -0.32, 1.80), (0.07, 0.04, 0.20), part="nose")
    bm.loop_cut(obj, "X", [0.018], part="nose")
    bm.loop_cut(obj, "Z", [1.79], part="nose")
    cap = bm.select_faces(obj, part="nose", normal=(0, -1, 0))
    for y, x1, z0, z1 in ((-0.39, 0.042, 1.71, 1.865),
                          (-0.46, 0.070, 1.685, 1.815),
                          (-0.515, 0.055, 1.705, 1.79)):
        cap = bm.extrude_idx(obj, cap, (0, -0.06, 0), part="nose")
        fit(obj, cap, y=(y, y), x=(0.0, x1), z=(z0, z1))
    r = bm.round_sections(obj, "Y", part="nose", n=2.0, oversize=1.05)
    report["nose_round"] = r["warnings"]
    bm.add_island(obj, "cube", (0.080, -0.418, 1.722), (0.075, 0.085, 0.062), part="nostril")

    # mustache (centered): bar under the nose + arms bent out and down (horseshoe)
    bm.add_island(obj, "cube", (0, -0.385, 1.714), (0.12, 0.09, 0.085), part="mustache")
    bm.loop_cut(obj, "Z", [1.715], part="mustache")
    cap = bm.select_faces(obj, part="mustache", normal=(1, 0, 0))
    prev = Vector((0.06, -0.385, 1.714))
    path = [  # (x, z, y, tangent(x, z), half thickness): bar -> arm bent out and down (horseshoe)
        (0.090, 1.706, -0.384, (1.0, -0.35), 0.044),
        (0.118, 1.678, -0.380, (0.6, -1.0), 0.046),
        (0.132, 1.636, -0.374, (0.1, -1.0), 0.045),
        (0.127, 1.597, -0.366, (-0.25, -1.0), 0.037),
        (0.113, 1.567, -0.358, (-0.45, -1.0), 0.024),
        (0.100, 1.548, -0.352, (-0.5, -1.0), 0.010),
    ]
    phi_prev, ht_prev = 0.0, 0.0425
    for x, z, y, t, ht in path:
        c = Vector((x, y, z))
        phi = math.degrees(math.atan2(-t[1], t[0]))       # downward angle of the tangent
        cap = bm.extrude_idx(obj, cap, (c - prev).length, scale=ht / ht_prev, part="mustache")
        bm.bend_cap(obj, cap, "Y", phi - phi_prev, pivot="center")   # one bend per segment
        prev, phi_prev, ht_prev = c, phi, ht

    # ears (lateral): C shape = block + inset + inward extrusion, turned toward the front
    ec = Vector((0.226, 0.0, 1.765))
    bm.add_island(obj, "cube", tuple(ec), (0.062, 0.155, 0.225), part="ear")
    out = bm.select_faces(obj, part="ear", normal=(1, 0, 0))
    inner = bm.inset_idx(obj, out, 0.034, part="ear")          # rim
    inner = bm.inset_idx(obj, inner, 0.006, part="ear")        # rim support (rule 7)
    bm.extrude_idx(obj, inner, -0.04, part="ear")              # cavity (rule 20)
    bm.rotate_part(obj, "ear", "Y", -8, pivot=ec)             # turn the ear toward the front
    bm.rotate_part(obj, "ear", "Z", -42, pivot=ec)
    return finish(obj, save, report)


def finish(obj, save, report):
    report["seam"] = bm.fix_seam(obj)
    obj.data.shade_smooth()
    st = bm.stats(obj)
    dg = bpy.context.evaluated_depsgraph_get()
    eo = obj.evaluated_get(dg)
    report.update({"ok": bool(report["seam"]["ok"]) and st["non_quads"] == 0
                   and st["nonmanifold_eval"] == 0 and st["flipped_faces"] == 0,
                   "stats": st, "dims": bx.r(eo.dimensions),
                   "parts": sorted(bm._parts(obj))})
    if save:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(save))
    return report


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--stage", type=int, default=5)
    p.add_argument("--save", default="")
    bx.cli(run, p)
