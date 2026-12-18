"""Checks the curve maths on synthetic roads with known radii.

Run:  python -m tests.test_curves
"""
import math
import sys
import os
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src import curves as C
from src import risk as R
from src.demo import build_road


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    return cond


def main():
    ok = True
    road = build_road([("straight", 600), ("arc", 60, 90, -1), ("straight", 120),
                       ("arc", 150, 50, 1), ("straight", 500), ("arc", 25, 160, -1), ("straight", 200)])
    pts, s = C.resample(road)
    curves = C.find_curves(pts, s)
    C.tangent_lengths(curves, s[-1])
    for c in curves:
        print(f"  curve: R={c['radius_m']:.0f} m  defl={c['deflection_deg']:.0f} deg  {c['turn']}  "
              f"len={c['length_m']:.0f} m  tangent_fwd={c['tangent_fwd_m']:.0f} m")
    ok &= check("finds 3 curves", len(curves) == 3)
    if len(curves) == 3:
        ok &= check("R=60 within 15%", abs(curves[0]["radius_m"] - 60) / 60 < 0.15)
        ok &= check("R=150 within 15%", abs(curves[1]["radius_m"] - 150) / 150 < 0.15)
        ok &= check("R=25 within 20%", abs(curves[2]["radius_m"] - 25) / 25 < 0.20)
        ok &= check("turn directions", [c["turn"] for c in curves] == ["right", "left", "right"])

    # Sparse OSM-like nodes (every 20 m) should still give a sensible radius
    sparse = build_road([("straight", 400), ("arc", 80, 90, 1), ("straight", 400)], node_spacing=20)
    pts2, s2 = C.resample(sparse)
    c2 = C.find_curves(pts2, s2)
    ok &= check("sparse nodes: one curve", len(c2) == 1)
    if c2:
        print(f"  sparse curve R={c2[0]['radius_m']:.0f} m (true 80)")
        ok &= check("sparse nodes: R within 25%", abs(c2[0]["radius_m"] - 80) / 80 < 0.25)

    # A gentle bend must not be flagged
    gentle = build_road([("straight", 300), ("arc", 800, 20, 1), ("straight", 300)])
    pts3, s3 = C.resample(gentle)
    ok &= check("gentle R=800 bend ignored", len(C.find_curves(pts3, s3)) == 0)

    # Safe speed formula: R=60, e+f=0.22 -> sqrt(127*60*0.22) = 40.9 km/h
    ok &= check("safe speed formula", abs(R.safe_speed_kmh(60) - 40.9) < 0.2)

    # Risk: the 600 m straight into the R=60 curve should be red
    R.score_curves(curves, "primary")
    for c in curves:
        print(f"  R={c['radius_m']:.0f}: safe {c['safe_kmh']:.0f}, approach {c['approach_kmh']:.0f}, "
              f"gap {c['gap_kmh']:.0f} -> {c['level']}")
    if curves:
        ok &= check("long straight into R=60 is red", curves[0]["level"] == "red")

    print("\nALL TESTS PASSED" if ok else "\nSOME TESTS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
