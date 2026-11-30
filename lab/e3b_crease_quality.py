import sys, math
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import subd_lab as L
for q in (3, 6, 10):
    row=[]
    for c in (0.5, 0.6, 0.7, 0.75, 0.8, 0.9, 0.95, 0.99, 1.0):
        L.cleanup()
        ob = L.make_object(L.build_cube(1.0), smooth=True)
        L.set_edge_crease(ob, c)
        m = L.add_subsurf(ob, 3); m.quality = q
        ev = L.evaluate(ob)
        d = L.edge_delta(ev)
        row.append(f"{c}:{d/(math.sqrt(2)-1):.4f}")
    print("Q", q, " ".join(row))
