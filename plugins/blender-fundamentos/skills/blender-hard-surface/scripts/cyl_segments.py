"""Cylinder segment count: smallest N whose facet error is below a pixel tolerance (pure Python).

Usage (no Blender needed):
  python3 cyl_segments.py --H 100,500,1000,2000 [--tol 1] [--mult 4]
  python3 cyl_segments.py --demo
  blender -b -P cyl_segments.py -- --H 500          (same CLI after '--'; prints @@JSON@@ too)
Facet error (sagitta) = 1 - cos(pi/N) of the radius; on a cylinder whose diameter spans H px the
silhouette error is sagitta * H / 2 px. n_min = floor(pi / acos(1 - 2*tol/H)) + 1 (lab E4:
H=100 -> 16, 500 -> 36, 1000 -> 50, 2000 -> 71). n_round rounds n_min UP to a multiple of --mult
(4 or 8) so vertices land on +-X/+-Y (derivation: N % 4 == 0 puts vertices on the axes).
Python: from cyl_segments import n_min, n_round, sagitta
"""
import argparse
import json
import math
import sys

MARK = "@@JSON@@"


def sagitta(n):
    """Facet error as a fraction of the radius."""
    return 1.0 - math.cos(math.pi / n)


def n_min(h_px, tol_px=1.0):
    """Smallest N with sagitta(N) * h_px / 2 < tol_px (N >= 3)."""
    if h_px <= 0 or tol_px <= 0:
        raise ValueError("h_px and tol_px must be > 0")
    c = 1.0 - 2.0 * tol_px / h_px
    if c <= -1.0:  # tolerance larger than the whole diameter
        return 3
    return max(3, int(math.pi // math.acos(c)) + 1)


def n_round(n, mult=4):
    """Round n up to a multiple of mult (4 or 8)."""
    if mult not in (1, 4, 8):
        raise ValueError("mult must be 4 or 8")
    return int(math.ceil(n / mult) * mult)


def table(hs, tol=1.0, mult=4):
    rows = []
    for h in hs:
        n = n_min(h, tol)
        rows.append({"H_px": h, "n_min": n, "n_round": n_round(n, mult),
                     "err_px_at_n_min": round(sagitta(n) * h / 2, 4),
                     "err_px_at_n_round": round(sagitta(n_round(n, mult)) * h / 2, 4)})
    return rows


def run(H="100,500,1000,2000", tol=1.0, mult=4, demo=False, **_):
    hs = [float(v) for v in str(H).split(",") if v.strip()]
    rows = table(hs, float(tol), int(mult))
    out = {"ok": True, "tol_px": float(tol), "mult": int(mult), "rows": rows,
           "sagitta_pct_radius": {str(n): round(sagitta(n) * 100, 3) for n in (8, 12, 16, 24, 32, 64)}}
    if demo:
        expect = {100: 16, 500: 36, 1000: 50, 2000: 71}
        got = {int(r["H_px"]): r["n_min"] for r in table(list(expect), 1.0, 4)}
        out["e4_check"] = {"expected": expect, "got": got, "match": got == expect}
        out["ok"] = got == expect
    return out


def main(argv):
    p = argparse.ArgumentParser(description="min cylinder segments for a pixel tolerance")
    p.add_argument("--H", default="100,500,1000,2000", help="diameter in px, comma list")
    p.add_argument("--tol", type=float, default=1.0)
    p.add_argument("--mult", type=int, default=4, choices=[1, 4, 8])
    p.add_argument("--demo", action="store_true")
    res = run(**vars(p.parse_args(argv)))
    print("H_px  n_min  n_round  err_px(n_min)")
    for r in res["rows"]:
        print(f"{r['H_px']:<5g} {r['n_min']:<6} {r['n_round']:<8} {r['err_px_at_n_min']}")
    print(MARK + json.dumps(res, separators=(",", ":")))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    sys.exit(main(a))
