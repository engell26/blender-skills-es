"""Check (and optionally fix) the mirror seam of Mirror-X half-mesh objects.

Usage:
  blender -b f.blend -P seam_check.py -- [--objects Body ...] [--fix] [--save f.blend]
Reports per object: seam_report (negative-x verts, internal x=0 faces, near-center
gaps, open edges) + stats (base/evaluated counts). --fix pins near-center verts
to x=0 and removes the internal faces.
"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(__file__))
import _bpyx as bx  # noqa: E402
import boxmod as bm  # noqa: E402


def run(objects=None, fix=False, **_):
    if objects:
        missing = [n for n in objects if n not in bpy.data.objects]
        if missing:
            raise ValueError(f"objects not found: {missing}")
    bx.object_mode()
    objs = [o for o in bx.objects(objects) if o.type == "MESH"]
    if not objs:
        raise ValueError("no mesh objects to check")
    res = {}
    for o in objs:
        entry = {"seam": bm.seam_report(o)}
        if fix:
            entry["seam_after_fix"] = bm.fix_seam(o)
        entry["stats"] = bm.stats(o)
        res[o.name] = entry
    ok = all((e.get("seam_after_fix") or e["seam"])["ok"] and e["stats"]["flipped_faces"] == 0
             and e["stats"]["flipped_faces_base"] == 0 for e in res.values())
    return {"ok": ok, "objects": res}


if __name__ == "__main__":
    p = bx.parser(__doc__)
    p.add_argument("--objects", nargs="*", default=None)
    p.add_argument("--fix", action="store_true")
    p.add_argument("--save", default="")
    bx.cli(run, p)
