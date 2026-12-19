"""Robustness test: does the "fix first" list change if our assumptions are off?

Re-runs the analysis with each design value moved up and down, and reports how many of the
baseline top-20 bends stay in the top 20.

Run:  python -m tests.sensitivity            (all corridors with saved map data)
      python -m tests.sensitivity munnar     (one corridor)
"""
import copy
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import run  # noqa: E402
from src import risk as R  # noqa: E402

TOP = 20

VARIANTS = [
    ("baseline", {}),
    ("banking e = 0.05", {"SUPERELEVATION_E": 0.05}),
    ("banking e = 0.10", {"SUPERELEVATION_E": 0.10}),
    ("friction f = 0.12", {"SIDE_FRICTION_F": 0.12}),
    ("friction f = 0.18", {"SIDE_FRICTION_F": 0.18}),
    ("acceleration 0.4 m/s2", {"ACCEL_MS2": 0.4}),
    ("acceleration 0.8 m/s2", {"ACCEL_MS2": 0.8}),
    ("road speeds -10%", {"speed_factor": 0.9}),
    ("road speeds +10%", {"speed_factor": 1.1}),
]


def top_keys(name, terrain, overrides):
    saved = {k: getattr(R, k) for k in ("SUPERELEVATION_E", "SIDE_FRICTION_F", "ACCEL_MS2")}
    saved_speeds = copy.deepcopy(R.CLASS_SPEED_KMH)
    try:
        for k, v in overrides.items():
            if k == "speed_factor":
                for t in R.CLASS_SPEED_KMH:
                    R.CLASS_SPEED_KMH[t] = {h: s * v for h, s in R.CLASS_SPEED_KMH[t].items()}
            else:
                setattr(R, k, v)
        with open(os.path.join(run.ROOT, "data", f"roads_{name}.geojson"), encoding="utf-8") as f:
            roads = json.load(f)
        curves, _, _ = run.analyse(roads, terrain)
        keys = [(round(c["lat"], 4), round(c["lon"], 4)) for c in curves[:TOP]]
        red = sum(c["level"] == "red" for c in curves)
        return keys, red
    finally:
        for k, v in saved.items():
            setattr(R, k, v)
        R.CLASS_SPEED_KMH.clear()
        R.CLASS_SPEED_KMH.update(saved_speeds)


def corridor(name):
    cfg = run.CORRIDORS.get(name, {})
    terrain = cfg.get("terrain", "plain")
    base, base_red = top_keys(name, terrain, {})
    rows = []
    for label, ov in VARIANTS:
        keys, red = top_keys(name, terrain, ov)
        same = len(set(keys) & set(base))
        rows.append({"corridor": name, "variant": label, "top20_kept": same,
                     "top20_kept_pct": round(100 * same / max(1, len(base))), "red_bends": red})
    return rows


def main():
    names = sys.argv[1:] or [n for n in run.CORRIDORS if n != "demo"
                             and os.path.exists(os.path.join(run.ROOT, "data", f"roads_{n}.geojson"))]
    out_dir = os.path.join(run.ROOT, "validation")
    os.makedirs(out_dir, exist_ok=True)
    for name in names:
        rows = corridor(name)
        path = os.path.join(out_dir, f"sensitivity_{name}.csv")
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        worst = min(r["top20_kept_pct"] for r in rows)
        print(f"\n{name}: top-{TOP} bends kept under each change (baseline red bends: {rows[0]['red_bends']})")
        for r in rows[1:]:
            print(f"  {r['variant']:24s} {r['top20_kept']:2d}/{TOP} kept ({r['top20_kept_pct']:3d}%)   red bends: {r['red_bends']}")
        print(f"  -> worst case: {worst}% of the top-{TOP} list unchanged.  Saved {path}")


if __name__ == "__main__":
    main()
