"""Download a corridor's main roads from OpenStreetMap and save them as plain GeoJSON lines.

Only this file needs osmnx and internet. Everything after it works from the saved file.
"""
import json
import os
from collections import Counter

ROAD_FILTER = '["highway"~"^(motorway|trunk|primary|secondary|tertiary)$"]'
# Public Overpass servers with the same OpenStreetMap data, tried in order
OVERPASS_SERVERS = [
    "https://overpass-api.de/api",
    "https://overpass.kumi.systems/api",
    "https://overpass.private.coffee/api",
    "https://maps.mail.ru/osm/tools/overpass/api",
]
CLASS_RANK = {"motorway": 5, "trunk": 4, "primary": 3, "secondary": 2, "tertiary": 1}


def _first(v):
    """osmnx sometimes stores several values as a list; keep the first useful one."""
    if isinstance(v, (list, tuple)):
        v = [x for x in v if not _missing(x)]
        return str(v[0]) if v else None
    if _missing(v):
        return None
    return str(v)


def _missing(x):
    """True for None, NaN, pandas NA and empty strings (works across pandas 2 and 3)."""
    if x is None:
        return True
    try:
        import pandas as pd
        if pd.isna(x):
            return True
    except (TypeError, ValueError):
        pass
    return str(x).strip() in ("", "nan", "<NA>", "None")


def _best_class(values):
    flat = []
    for v in values:
        flat.extend(v if isinstance(v, (list, tuple)) else [v])
    flat = [str(x) for x in flat if not _missing(x)]
    return max(flat, key=lambda h: CLASS_RANK.get(h, 0)) if flat else "unclassified"


def _mode(values):
    vals = [x for x in (_first(v) for v in values) if x]
    return Counter(vals).most_common(1)[0][0] if vals else None


def fetch_roads(lat, lon, dist_m, out_path):
    try:
        import osmnx as ox
        from shapely.ops import linemerge
    except ImportError:
        raise SystemExit("osmnx is not installed. Run:  pip install -r requirements.txt")

    ox.settings.useful_tags_way = list(set(ox.settings.useful_tags_way + ["lit", "ref", "maxspeed", "name"]))
    ox.settings.log_console = True      # show progress, so a busy server does not look like a freeze
    ox.settings.requests_timeout = 120
    if hasattr(ox.settings, "overpass_rate_limit"):
        ox.settings.overpass_rate_limit = False  # skip the extra "status" request that can hang
    print(f"Downloading roads within {dist_m/1000:.1f} km of ({lat}, {lon}) from OpenStreetMap...")
    G, errors = None, []
    for url in OVERPASS_SERVERS:
        print(f"  trying {url} ...")
        ox.settings.overpass_url = url
        try:
            G = ox.graph_from_point((lat, lon), dist=dist_m, custom_filter=ROAD_FILTER,
                                    simplify=True, retain_all=True)
            break
        except KeyboardInterrupt:
            raise
        except Exception as e:  # server busy, timed out or unreachable: try the next one
            print(f"  -> failed ({type(e).__name__}), trying the next server")
            errors.append(f"{url}: {type(e).__name__}")
    if G is None:
        raise SystemExit("Could not download map data from any server:\n  " + "\n  ".join(errors) +
                         "\nCheck your internet connection and try again in a few minutes.")
    convert = getattr(ox, "convert", ox)
    edges = convert.graph_to_gdfs(G, nodes=False).reset_index()
    print(f"  got {len(edges)} road segments")

    # Two-way roads appear twice (u->v and v->u): keep one copy
    seen, rows = set(), []
    for _, e in edges.iterrows():
        key = (min(e["u"], e["v"]), max(e["u"], e["v"]), round(float(e.get("length", 0)), 1))
        if key in seen:
            continue
        seen.add(key)
        rows.append(e)

    # Join segments of the same road (same ref, else same name) into long lines
    groups = {}
    for e in rows:
        gid = _first(e.get("ref")) or _first(e.get("name")) or f"{_first(e.get('highway'))}-{_first(e.get('osmid'))}"
        groups.setdefault(gid, []).append(e)

    features = []
    for gid, members in groups.items():
        merged = linemerge([m["geometry"] for m in members])
        parts = list(merged.geoms) if merged.geom_type == "MultiLineString" else [merged]
        props = {
            "road": gid,
            "name": _mode([m.get("name") for m in members]),
            "ref": _mode([m.get("ref") for m in members]),
            "highway": _best_class([m.get("highway") for m in members]),
            "maxspeed": _mode([m.get("maxspeed") for m in members]),
            "lit": _mode([m.get("lit") for m in members]),
        }
        for p in parts:
            if p.length <= 0:
                continue
            features.append({"type": "Feature", "properties": dict(props),
                             "geometry": {"type": "LineString", "coordinates": [list(c) for c in p.coords]}})

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "center": [lon, lat], "features": features}, f)
    print(f"  saved {len(features)} road lines to {out_path}")
