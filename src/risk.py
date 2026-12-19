"""Safe speed, approach speed and risk score for each curve."""
import math

# Design values (IRC-style geometric design; see README "Assumptions")
SUPERELEVATION_E = 0.07   # e: road banking (7%, a common maximum on plain/rolling terrain)
SIDE_FRICTION_F = 0.15    # f: design side friction between tyre and road
ACCEL_MS2 = 0.6           # how fast drivers speed up on a straight (m/s^2), modest for hill roads

# Speed drivers are assumed to reach on each road class when the straight is long enough (km/h).
# "hill" values are lower: even on a straight, nobody holds plain-road speeds on a ghat road.
CLASS_SPEED_KMH = {
    "plain": {"motorway": 100, "trunk": 80, "primary": 70, "secondary": 60, "tertiary": 50},
    "hill": {"motorway": 80, "trunk": 60, "primary": 55, "secondary": 50, "tertiary": 40},
}
DEFAULT_SPEED_KMH = {"plain": 40, "hill": 35}

RED_GAP_KMH = 25    # approach speed exceeds safe speed by this much -> red
AMBER_GAP_KMH = 10
UNLIT_FACTOR = 1.15  # extra weight for curves on roads not marked as lit


def safe_speed_kmh(radius_m, e=None, f=None):
    """v = sqrt(127 * R * (e + f)), v in km/h, R in metres. Defaults read at call time (for sensitivity tests)."""
    e = SUPERELEVATION_E if e is None else e
    f = SIDE_FRICTION_F if f is None else f
    return math.sqrt(127.0 * max(radius_m, 1.0) * (e + f))


def road_speed_kmh(highway, maxspeed=None, terrain="plain"):
    """Usual speed for the road class; a posted limit can only lower it, never raise it."""
    v = float(CLASS_SPEED_KMH[terrain].get(highway, DEFAULT_SPEED_KMH[terrain]))
    if maxspeed:
        try:
            v = min(v, float(str(maxspeed).split()[0].split(";")[0]))
        except ValueError:
            pass
    return v


def approach_speed_kmh(v_start_kmh, tangent_m, v_road_kmh, accel=None):
    """Speed a driver can reach after `tangent_m` of straight, starting at v_start."""
    accel = ACCEL_MS2 if accel is None else accel
    v0 = v_start_kmh / 3.6
    v = math.sqrt(v0 * v0 + 2.0 * accel * tangent_m) * 3.6
    return min(v, v_road_kmh)


def advisory_speed(v_safe):
    """Round down to the nearest 5 km/h, like a road sign."""
    return int(max(10, 5 * math.floor(v_safe / 5.0)))


def treatment(level, tangent_m, unlit):
    if level == "red":
        t = "Advisory speed sign + chevron boards + reflective delineators"
        if tangent_m > 300:
            t += " + rumble strips on the approach"
    elif level == "amber":
        t = "Curve warning sign + reflective delineators"
    else:
        return "No action needed"
    if unlit:
        t += "; prioritise retro-reflective items (unlit road)"
    return t


def score_curves(curves, highway, maxspeed=None, lit=None, terrain="plain"):
    """Add speeds, gap, level and score to each curve (both directions)."""
    v_road = road_speed_kmh(highway, maxspeed, terrain)
    unlit = str(lit).lower() != "yes"
    for c in curves:
        c["safe_kmh"] = min(safe_speed_kmh(c["radius_m"]), v_road)
        c["advisory_kmh"] = advisory_speed(c["safe_kmh"])
        c["road_kmh"] = v_road
        c["unlit"] = unlit

    # Free run-up: distance since the last bend that actually slows the driver.
    # Gentle bends whose safe speed is at least the road speed do not slow anyone, so they count as straight.
    slows = lambda c: c["safe_kmh"] < v_road - 5.0
    # after_*_kmh: safe speed of the bend the driver comes out of (road speed if none)
    # edge_*: the run-up reaches the end of the mapped road, so what comes before is unknown
    for idx, c in enumerate(curves):
        run, after, edge = c["tangent_fwd_m"], v_road, idx == 0
        if idx > 0:
            p = curves[idx - 1]
            if slows(p):
                after = p["safe_kmh"]
            else:
                run += p["length_m"] + p["runup_fwd_m"]
                after, edge = p["after_fwd_kmh"], p["edge_fwd"]
        c["runup_fwd_m"], c["after_fwd_kmh"], c["edge_fwd"] = run, after, edge
    for idx in range(len(curves) - 1, -1, -1):
        c = curves[idx]
        run, after, edge = c["tangent_bwd_m"], v_road, idx == len(curves) - 1
        if idx + 1 < len(curves):
            p = curves[idx + 1]
            if slows(p):
                after = p["safe_kmh"]
            else:
                run += p["length_m"] + p["runup_bwd_m"]
                after, edge = p["after_bwd_kmh"], p["edge_bwd"]
        c["runup_bwd_m"], c["after_bwd_kmh"], c["edge_bwd"] = run, after, edge

    # Speed is carried bend to bend: a driver leaves a bend at the lower of its safe speed and the
    # speed they actually had (they keep accelerating through a bend that is gentler than their speed).
    def exit_speed(c, v_arrive):
        return min(c["safe_kmh"], approach_speed_kmh(v_arrive, c["length_m"], v_road))

    v_out = v_road  # start of the road line: assume the usual road speed
    for c in curves:  # forward direction
        c["approach_fwd_kmh"] = approach_speed_kmh(v_out, c["tangent_fwd_m"], v_road)
        v_out = exit_speed(c, min(c["approach_fwd_kmh"], c["safe_kmh"]))
    v_out = v_road
    for c in reversed(curves):  # reverse direction
        c["approach_bwd_kmh"] = approach_speed_kmh(v_out, c["tangent_bwd_m"], v_road)
        v_out = exit_speed(c, min(c["approach_bwd_kmh"], c["safe_kmh"]))

    for c in curves:
        gap_f = c["approach_fwd_kmh"] - c["safe_kmh"]
        gap_b = c["approach_bwd_kmh"] - c["safe_kmh"]
        if gap_f >= gap_b:
            c["gap_kmh"], c["worst_dir"], c["approach_kmh"], c["tangent_m"] = gap_f, "fwd", c["approach_fwd_kmh"], c["runup_fwd_m"]
            c["after_kmh"], c["edge"] = c["after_fwd_kmh"], c["edge_fwd"]
        else:
            c["gap_kmh"], c["worst_dir"], c["approach_kmh"], c["tangent_m"] = gap_b, "bwd", c["approach_bwd_kmh"], c["runup_bwd_m"]
            c["after_kmh"], c["edge"] = c["after_bwd_kmh"], c["edge_bwd"]
        run = round(c["tangent_m"])
        if c["after_kmh"] < v_road - 5.0:
            c["comes_after"] = f"{run} m after a bend taken at {round(c['after_kmh'])} km/h"
        elif c["edge"]:
            c["comes_after"] = f"{run} m from the edge of the mapped area (road speed assumed)"
        else:
            c["comes_after"] = f"{run} m straight"
        c["gap_kmh"] = max(0.0, c["gap_kmh"])
        c["level"] = "red" if c["gap_kmh"] >= RED_GAP_KMH else "amber" if c["gap_kmh"] >= AMBER_GAP_KMH else "green"
        c["score"] = round(c["gap_kmh"] * (UNLIT_FACTOR if unlit else 1.0), 1)
        c["treatment"] = treatment(c["level"], c["tangent_m"], unlit)
    return curves
