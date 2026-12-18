"""A synthetic winding road, so the whole pipeline can run without internet.

It is clearly labelled as synthetic in every output. Real results come from OpenStreetMap.
"""
import json
import math
import os
import numpy as np

from .curves import to_lonlat


def build_road(parts, node_spacing=5.0):
    """parts: ("straight", length_m) or ("arc", radius_m, angle_deg, +1 left / -1 right)."""
    x, y, h = 0.0, 0.0, 0.0
    pts = [(x, y)]
    for p in parts:
        if p[0] == "straight":
            n = max(1, int(p[1] / node_spacing))
            for _ in range(n):
                x += math.cos(h) * p[1] / n
                y += math.sin(h) * p[1] / n
                pts.append((x, y))
        else:
            _, rad, ang, d = p
            n = max(2, int(rad * math.radians(ang) / node_spacing))
            dh = d * math.radians(ang) / n
            for _ in range(n):
                h += dh / 2
                step = 2 * rad * math.sin(abs(dh) / 2)
                x += math.cos(h) * step
                y += math.sin(h) * step
                h += dh / 2
                pts.append((x, y))
    return np.array(pts)


DEMO_PARTS = [
    ("straight", 900), ("arc", 70, 75, -1), ("straight", 150), ("arc", 120, 60, 1),
    ("straight", 650), ("arc", 45, 110, -1), ("straight", 90), ("arc", 30, 150, 1),
    ("straight", 120), ("arc", 35, 140, -1), ("straight", 400), ("arc", 250, 35, 1),
    ("straight", 800), ("arc", 55, 95, 1), ("straight", 200), ("arc", 180, 40, -1),
    ("straight", 500),
]


def write_demo(out_path, center=(77.00, 10.05)):
    xy = build_road(DEMO_PARTS)
    xy = xy - xy.mean(axis=0)
    lonlat = to_lonlat(xy, center)
    feat = {"type": "Feature",
            "properties": {"road": "DEMO", "name": "Demo ghat road (synthetic)", "ref": None,
                           "highway": "primary", "maxspeed": None, "lit": "no"},
            "geometry": {"type": "LineString", "coordinates": lonlat.tolist()}}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "center": list(center), "features": [feat]}, f)
    print(f"Wrote synthetic demo road to {out_path}")
