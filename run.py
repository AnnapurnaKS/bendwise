"""BendWise: find the rural curves that are faster than they look.

Usage (from the project folder):
    python run.py                     # Munnar ghat corridor (downloads OSM data the first time)
    python run.py --all               # every built-in corridor (Kerala + Tamil Nadu)
    python run.py --corridor valparai # one corridor: munnar, kallatty, valparai, yercaud, demo
    python run.py --corridor custom --lat 10.05 --lon 77.0 --dist 8000 --name myroad --terrain hill
    python run.py --refresh           # download the map data again

Then double-click web/index.html.
"""
import argparse
import csv
import json
import os
import sys

import numpy as np

from src import curves as C
from src import risk as R

ROOT = os.path.dirname(os.path.abspath(__file__))

CORRIDORS = {
    # Adimali - Munnar section of the Kochi - Dhanushkodi road (NH 85), Idukki, Kerala
    "munnar": {"lat": 10.05, "lon": 77.005, "dist": 8500, "terrain": "hill",
               "label": "Adimali - Munnar ghat corridor, Kerala"},
    # Kallatty ghat (Ooty - Masinagudi road, 36 hairpins), Nilgiris, Tamil Nadu
    "kallatty": {"lat": 11.50, "lon": 76.66, "dist": 6000, "terrain": "hill",
                 "label": "Kallatty ghat (Ooty - Masinagudi), Nilgiris, Tamil Nadu"},
    # Aliyar - Valparai ghat road (40 hairpins), Coimbatore, Tamil Nadu
    "valparai": {"lat": 10.42, "lon": 76.97, "dist": 6000, "terrain": "hill",
                 "label": "Aliyar - Valparai ghat road, Coimbatore, Tamil Nadu"},
    # Salem - Yercaud ghat road (20 hairpins), Salem, Tamil Nadu
    "yercaud": {"lat": 11.72, "lon": 78.19, "dist": 6000, "terrain": "hill",
                "label": "Salem - Yercaud ghat road, Tamil Nadu"},
    "demo": {"lat": 10.05, "lon": 77.00, "dist": 0, "terrain": "plain",
             "label": "Demo ghat road (synthetic, for testing)"},
}


def load_roads(name, cfg, refresh):
    path = os.path.join(ROOT, "data", f"roads_{name}.geojson")
    if name == "demo":
        from src.demo import write_demo
        write_demo(path, center=(cfg["lon"], cfg["lat"]))
    elif refresh or not os.path.exists(path):
        from src.fetch import fetch_roads
        fetch_roads(cfg["lat"], cfg["lon"], cfg["dist"], path)
    else:
        print(f"Using saved map data {path} (add --refresh to download again)")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def road_label(p):
    """Name, else reference number, else 'Unnamed <class> road' (never an internal OSM id)."""
    return p.get("name") or p.get("ref") or f"Unnamed {p.get('highway') or 'local'} road"


def analyse(roads, terrain="plain"):
    lon0, lat0 = roads["center"]
    origin = (lon0, lat0)
    all_curves, lines = [], []
    for feat in roads["features"]:
        p = feat["properties"]
        coords = feat["geometry"]["coordinates"]
        if len(coords) < 3:
            continue
        xy = C.to_local_xy(coords, origin)
        pts, s = C.resample(xy)
        if len(pts) < 8:
            continue
        cs = C.find_curves(pts, s)
        C.tangent_lengths(cs, s[-1])
        R.score_curves(cs, p.get("highway"), p.get("maxspeed"), p.get("lit"), terrain)
        ll = C.to_lonlat(pts, origin)
        for c in cs:
            c["line"] = len(lines)
            # Centre of the fitted circle at the apex (for the satellite check overlay)
            a = c["apex"]
            t = pts[min(a + 1, len(pts) - 1)] - pts[max(a - 1, 0)]
            t = t / (np.hypot(*t) or 1.0)
            side = 1.0 if c["turn"] == "left" else -1.0
            centre = pts[a] + side * c["radius_m"] * np.array([-t[1], t[0]])
            cl = C.to_lonlat(centre[None, :], origin)[0]
            c["clon"], c["clat"] = float(cl[0]), float(cl[1])
            c["road"] = road_label(p)
            c["highway"] = p.get("highway")
            c["coords"] = [[round(a, 6), round(b, 6)] for a, b in ll[c["i0"]:c["i1"] + 1]]
            c["lon"], c["lat"] = float(ll[c["apex"]][0]), float(ll[c["apex"]][1])
        all_curves.extend(cs)
        lines.append({"props": p, "pts": pts, "s": s, "ll": ll, "curves": cs, "length": float(s[-1])})

    all_curves.sort(key=lambda c: -c["score"])
    for rank, c in enumerate(all_curves, 1):
        c["rank"] = rank
        c["id"] = f"C{rank:03d}"
    return all_curves, lines, origin


def _route_from_line(L, terrain):
    step = 2  # keep every 2nd point (20 m) to keep the file small
    route = [[round(float(a), 6), round(float(b), 6)] for a, b in L["ll"][::step]]
    chain = [round(float(x), 1) for x in L["s"][::step]]
    rc = [{
        "id": c["id"], "s0": c["s0"], "s1": c["s1"], "turn": c["turn"],
        "radius_m": round(c["radius_m"]), "safe_kmh": round(c["safe_kmh"]),
        "advisory_kmh": c["advisory_kmh"],
        "approach_kmh": round(c["approach_fwd_kmh"]),
        "gap_kmh": round(max(0.0, c["approach_fwd_kmh"] - c["safe_kmh"])),
    } for c in L["curves"]]
    for c in rc:
        c["level"] = "red" if c["gap_kmh"] >= R.RED_GAP_KMH else "amber" if c["gap_kmh"] >= R.AMBER_GAP_KMH else "green"
    p = L["props"]
    return {"name": road_label(p),
            "road_kmh": R.road_speed_kmh(p.get("highway"), p.get("maxspeed"), terrain),
            "coords": route, "chainage": chain, "curves": rc, "length_m": round(L["length"]),
            "red": sum(c["level"] == "red" for c in rc), "amber": sum(c["level"] == "amber" for c in rc)}


def drive_routes(lines, terrain="plain", n=6):
    """Routes for drive mode: the main road first, then the roads with the most dangerous bends."""
    if not lines:
        return []
    rank = {"motorway": 5, "trunk": 4, "primary": 3, "secondary": 2, "tertiary": 1}
    main = max(lines, key=lambda L: (rank.get(L["props"].get("highway"), 0), L["length"]))
    routes = [_route_from_line(L, terrain) for L in lines if L["length"] >= 2000 or L is main]
    main_r = next(r for r in routes if r["length_m"] == round(main["length"]) and r["name"] == road_label(main["props"]))
    others = sorted((r for r in routes if r is not main_r), key=lambda r: -(3 * r["red"] + r["amber"]))
    return [main_r] + others[:n - 1]


def write_outputs(name, label, curves, lines, origin, terrain="plain"):
    out = os.path.join(ROOT, "outputs")
    os.makedirs(out, exist_ok=True)

    cols = ["rank", "id", "level", "road", "radius_m", "safe_kmh", "advisory_kmh", "approach_kmh",
            "gap_kmh", "comes_after", "runup_m", "deflection_deg", "turn", "unlit", "score", "treatment", "lat", "lon",
            "satellite_link", "satellite_check"]
    # Keep satellite checks done earlier (validation/satellite_check_<name>.csv), matched by location
    checks = {}
    vpath = os.path.join(ROOT, "validation", f"satellite_check_{name}.csv")
    if os.path.exists(vpath):
        with open(vpath, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                checks[(round(float(r["lat"]), 4), round(float(r["lon"]), 4))] = r["satellite_check"]
    csv_path = os.path.join(out, f"danger_curves_{name}.csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for c in curves:
            link = f"https://www.google.com/maps/@{c['lat']:.6f},{c['lon']:.6f},19z/data=!3m1!1e3"
            w.writerow([c["rank"], c["id"], c["level"], c["road"], round(c["radius_m"]), round(c["safe_kmh"]),
                        c["advisory_kmh"], round(c["approach_kmh"]), round(c["gap_kmh"]), c["comes_after"], round(c["tangent_m"]),
                        round(c["deflection_deg"]), c["turn"], c["unlit"], c["score"], c["treatment"],
                        round(c["lat"], 6), round(c["lon"], 6), link,
                        checks.get((round(c["lat"], 4), round(c["lon"], 4)), "")])

    keep = ["id", "rank", "level", "road", "highway", "turn", "unlit", "treatment", "advisory_kmh", "line", "comes_after"]
    rnd = ["radius_m", "safe_kmh", "approach_kmh", "gap_kmh", "tangent_m", "deflection_deg", "length_m", "score",
           "s0", "s1", "approach_fwd_kmh", "approach_bwd_kmh"]
    feats = []
    for c in curves:
        props = {k: c[k] for k in keep}
        props.update({k: round(float(c[k]), 1) for k in rnd})
        props["lat"], props["lon"] = round(c["lat"], 6), round(c["lon"], 6)
        props["clat"], props["clon"] = round(c["clat"], 6), round(c["clon"], 6)
        props["check"] = checks.get((round(c["lat"], 4), round(c["lon"], 4)), "")
        feats.append({"type": "Feature", "properties": props,
                      "geometry": {"type": "LineString", "coordinates": c["coords"]}})
    gj = {"type": "FeatureCollection", "features": feats}
    with open(os.path.join(out, f"curves_{name}.geojson"), "w", encoding="utf-8") as f:
        json.dump(gj, f)

    roads = [[[round(float(a), 5), round(float(b), 5)] for a, b in L["ll"][::3]] for L in lines]
    roads_s = [[round(float(x), 1) for x in L["s"][::3]] for L in lines]
    roads_name = [road_label(L["props"]) for L in lines]
    counts = {lv: sum(1 for c in curves if c["level"] == lv) for lv in ("red", "amber", "green")}
    data = {
        "corridor": name, "label": label, "center": [origin[1], origin[0]],
        "synthetic": name == "demo", "counts": counts,
        "road_km": round(sum(L["length"] for L in lines) / 1000, 1),
        "assumptions": {"e": R.SUPERELEVATION_E, "f": R.SIDE_FRICTION_F, "accel": R.ACCEL_MS2,
                        "red_gap": R.RED_GAP_KMH, "amber_gap": R.AMBER_GAP_KMH},
        "terrain": terrain, "curves": gj, "roads": roads, "roads_s": roads_s, "roads_name": roads_name, "routes": drive_routes(lines, terrain),
    }
    os.makedirs(os.path.join(ROOT, "web", "data"), exist_ok=True)
    with open(os.path.join(ROOT, "web", "data", f"{name}.js"), "w", encoding="utf-8") as f:
        f.write("window.BENDWISE_DATA = window.BENDWISE_DATA || {};\n")
        f.write(f"window.BENDWISE_DATA[{json.dumps(name)}] = " + json.dumps(data) + ";\n")
    update_index(name, {"name": name, "label": label, "counts": counts, "road_km": data["road_km"],
                        "curves": len(curves), "synthetic": name == "demo", "terrain": terrain,
                        "validated": validation_summary(name)})
    return csv_path, counts


def validation_summary(name):
    vpath = os.path.join(ROOT, "validation", f"satellite_check_{name}.csv")
    if not os.path.exists(vpath):
        return None
    with open(vpath, encoding="utf-8-sig") as f:
        vals = [r["satellite_check"].strip().lower() for r in csv.DictReader(f) if r["satellite_check"].strip()]
    return {"checked": len(vals), "yes": vals.count("yes"), "partly": vals.count("partly"), "no": vals.count("no")}


def update_index(name, entry):
    """web/corridors.js lists every corridor analysed so far, for the home page and pickers."""
    path = os.path.join(ROOT, "data", "corridors_index.json")
    idx = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            idx = json.load(f)
    idx[name] = entry
    order = list(CORRIDORS)
    items = sorted(idx.values(), key=lambda e: (e["synthetic"], order.index(e["name"]) if e["name"] in order else 99))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(idx, f, indent=1)
    import time
    with open(os.path.join(ROOT, "web", "corridors.js"), "w", encoding="utf-8") as f:
        f.write("window.BENDWISE_CORRIDORS = " + json.dumps(items) + ";\n")
        f.write(f"window.BENDWISE_BUILD = {json.dumps(time.strftime('%Y%m%d%H%M%S'))};\n")  # makes browsers fetch fresh data


def main():
    ap = argparse.ArgumentParser(description="BendWise curve risk analysis")
    ap.add_argument("--corridor", default="munnar", help="munnar, kallatty, valparai, yercaud, demo or custom")
    ap.add_argument("--all", action="store_true", help="run every built-in corridor")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--dist", type=float, default=8000, help="half-width of the area in metres")
    ap.add_argument("--name", default="custom")
    ap.add_argument("--terrain", choices=["plain", "hill"], help="road speeds to assume (default: corridor setting)")
    ap.add_argument("--refresh", action="store_true", help="download the map data again")
    a = ap.parse_args()

    if a.all:
        jobs = [(n, c) for n, c in CORRIDORS.items()]
    elif a.corridor == "custom":
        if a.lat is None or a.lon is None:
            sys.exit("For --corridor custom, give --lat and --lon")
        jobs = [(a.name, {"lat": a.lat, "lon": a.lon, "dist": a.dist, "terrain": "plain", "label": a.name})]
    elif a.corridor in CORRIDORS:
        jobs = [(a.corridor, CORRIDORS[a.corridor])]
    else:
        sys.exit(f"Unknown corridor '{a.corridor}'. Use: {', '.join(CORRIDORS)} or custom")

    for name, cfg in jobs:
        try:
            run_one(name, cfg, a.terrain, a.refresh)
        except SystemExit as e:
            if len(jobs) == 1:
                raise
            print(f"\n  !! {name} skipped: {e}\n")
    print("\nOpen web/index.html to see the results.")


def run_one(name, cfg, terrain_arg, refresh):
    terrain = terrain_arg or cfg.get("terrain", "plain")
    roads = load_roads(name, cfg, refresh)
    curves, lines, origin = analyse(roads, terrain)
    csv_path, counts = write_outputs(name, cfg["label"], curves, lines, origin, terrain)

    print("")
    print(f"BendWise results for: {cfg['label']}  (terrain: {terrain})")
    print(f"  road analysed : {sum(L['length'] for L in lines)/1000:.1f} km in {len(lines)} lines")
    print(f"  curves found  : {len(curves)}  (red {counts['red']}, amber {counts['amber']}, green {counts['green']})")
    print("  top 5 curves to fix first:")
    for c in curves[:5]:
        print(f"    {c['id']}  {str(c['road'])[:28]:28s}  R={c['radius_m']:4.0f} m  safe {c['safe_kmh']:3.0f} km/h"
              f"  approach {c['approach_kmh']:3.0f} km/h  gap {c['gap_kmh']:3.0f}")
    print(f"  table : {csv_path}")


if __name__ == "__main__":
    main()
