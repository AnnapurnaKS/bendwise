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


def safe_speed_kmh(radius_m, e=SUPERELEVATION_E, f=SIDE_FRICTION_F):
    """v = sqrt(127 * R * (e + f)), v in km/h, R in metres."""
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


def approach_speed_kmh(v_start_kmh, tangent_m, v_road_kmh, accel=ACCEL_MS2):
    """Speed a driver can reach after `tangent_m` of straight, starting at v_start."""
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

    # Forward direction: speed carried out of the previous curve
    for idx, c in enumerate(curves):
        v_prev = curves[idx - 1]["safe_kmh"] if idx > 0 else v_road
        c["approach_fwd_kmh"] = approach_speed_kmh(v_prev, c["tangent_fwd_m"], v_road)
    # Reverse direction
    for idx in range(len(curves) - 1, -1, -1):
        c = curves[idx]
        v_prev = curves[idx + 1]["safe_kmh"] if idx + 1 < len(curves) else v_road
        c["approach_bwd_kmh"] = approach_speed_kmh(v_prev, c["tangent_bwd_m"], v_road)

    for c in curves:
        gap_f = c["approach_fwd_kmh"] - c["safe_kmh"]
        gap_b = c["approach_bwd_kmh"] - c["safe_kmh"]
        if gap_f >= gap_b:
            c["gap_kmh"], c["worst_dir"], c["approach_kmh"], c["tangent_m"] = gap_f, "fwd", c["approach_fwd_kmh"], c["tangent_fwd_m"]
        else:
            c["gap_kmh"], c["worst_dir"], c["approach_kmh"], c["tangent_m"] = gap_b, "bwd", c["approach_bwd_kmh"], c["tangent_bwd_m"]
        c["gap_kmh"] = max(0.0, c["gap_kmh"])
        c["level"] = "red" if c["gap_kmh"] >= RED_GAP_KMH else "amber" if c["gap_kmh"] >= AMBER_GAP_KMH else "green"
        c["score"] = round(c["gap_kmh"] * (UNLIT_FACTOR if unlit else 1.0), 1)
        c["treatment"] = treatment(c["level"], c["tangent_m"], unlit)
    return curves
