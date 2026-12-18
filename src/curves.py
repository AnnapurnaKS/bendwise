"""Curve detection: find horizontal curves on a road line and measure them.

Pure numpy, no GIS libraries, so it is easy to test and reason about.
Coordinates come in as (lon, lat) and are projected to local metres.
"""
import math
import numpy as np

EARTH_R = 6371000.0

# Tunable parameters (see README "Method")
STEP_M = 10.0            # resample spacing along the road
HALF_SPAN_M = 30.0       # circle fitted through points +/- this distance
CURVE_MAX_RADIUS_M = 400.0   # tighter than this counts as "in a curve"
MIN_DEFLECTION_DEG = 15.0    # ignore tiny kinks
MIN_CURVE_LEN_M = 20.0


def to_local_xy(lonlat, origin):
    """Project (lon, lat) degrees to metres around origin (equirectangular)."""
    lon0, lat0 = origin
    arr = np.asarray(lonlat, dtype=float)
    x = np.radians(arr[:, 0] - lon0) * EARTH_R * math.cos(math.radians(lat0))
    y = np.radians(arr[:, 1] - lat0) * EARTH_R
    return np.column_stack([x, y])


def to_lonlat(xy, origin):
    lon0, lat0 = origin
    xy = np.asarray(xy, dtype=float)
    lon = lon0 + np.degrees(xy[:, 0] / (EARTH_R * math.cos(math.radians(lat0))))
    lat = lat0 + np.degrees(xy[:, 1] / EARTH_R)
    return np.column_stack([lon, lat])


def resample(xy, step=STEP_M):
    """Points every `step` metres along the polyline. Returns (points, chainage)."""
    xy = np.asarray(xy, dtype=float)
    seg = np.diff(xy, axis=0)
    seg_len = np.hypot(seg[:, 0], seg[:, 1])
    keep = np.concatenate([[True], seg_len > 1e-6])
    xy = xy[keep]
    seg = np.diff(xy, axis=0)
    seg_len = np.hypot(seg[:, 0], seg[:, 1])
    if len(xy) < 2:
        return xy, np.zeros(len(xy))
    cum = np.concatenate([[0.0], np.cumsum(seg_len)])
    total = cum[-1]
    s = np.arange(0.0, total + 1e-9, step)
    if total - s[-1] > step * 0.3:
        s = np.append(s, total)
    x = np.interp(s, cum, xy[:, 0])
    y = np.interp(s, cum, xy[:, 1])
    return np.column_stack([x, y]), s


def signed_curvature(pts, step=STEP_M, half_span=HALF_SPAN_M):
    """Signed curvature (1/m) at each point from a circle through i-k, i, i+k.

    Positive = left turn, negative = right turn (in direction of drawing).
    Ends of the line, where the span does not fit, get 0.
    """
    n = len(pts)
    k = max(1, int(round(half_span / step)))
    kappa = np.zeros(n)
    if n < 2 * k + 1:
        return kappa
    a = pts[:-2 * k]
    b = pts[k:-k]
    c = pts[2 * k:]
    ab = np.hypot(*(b - a).T)
    bc = np.hypot(*(c - b).T)
    ca = np.hypot(*(a - c).T)
    cross = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    denom = ab * bc * ca
    with np.errstate(divide="ignore", invalid="ignore"):
        kap = np.where(denom > 1e-9, 2.0 * cross / denom, 0.0)  # 1/R = 4*area/(abc), area = cross/2
    kappa[k:-k] = kap
    return kappa


def heading(pts):
    d = np.diff(pts, axis=0)
    return np.arctan2(d[:, 1], d[:, 0])


def _deflection_deg(pts, i0, i1):
    """Total change of direction between points i0..i1 (degrees)."""
    j0 = max(i0 - 1, 0)
    j1 = min(i1 + 1, len(pts) - 1)
    if j1 - j0 < 2:
        return 0.0
    h = heading(pts[j0:j1 + 1])
    dh = np.diff(np.unwrap(h))
    return float(abs(np.degrees(dh.sum())))


def find_curves(pts, chainage, step=STEP_M):
    """Group consecutive tight points (same turn direction) into curves.

    Returns a list of dicts with index range, radius, length, deflection, direction.
    """
    kappa = signed_curvature(pts, step)
    radius = np.where(np.abs(kappa) > 1e-9, 1.0 / np.maximum(np.abs(kappa), 1e-9), np.inf)
    tight = radius < CURVE_MAX_RADIUS_M
    sign = np.sign(kappa)

    curves = []
    i = 0
    n = len(pts)
    while i < n:
        if not tight[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and tight[j + 1] and sign[j + 1] == sign[i]:
            j += 1
        length = chainage[j] - chainage[i]
        defl = _deflection_deg(pts, i, j)
        if length >= MIN_CURVE_LEN_M - 1e-6 and defl >= MIN_DEFLECTION_DEG:
            r_seg = radius[i:j + 1]
            # Robust "design" radius: 20th percentile of the tightest part,
            # less sensitive to one noisy point than the plain minimum.
            r_min = float(np.percentile(r_seg, 20))
            apex = i + int(np.argmin(r_seg))
            curves.append({
                "i0": i, "i1": j, "apex": apex,
                "radius_m": r_min,
                "length_m": float(length),
                "deflection_deg": defl,
                "turn": "left" if sign[i] > 0 else "right",
                "s0": float(chainage[i]), "s1": float(chainage[j]),
            })
        i = j + 1
    return curves


def tangent_lengths(curves, total_len):
    """Straight distance before each curve, in both travel directions."""
    for idx, c in enumerate(curves):
        prev_end = curves[idx - 1]["s1"] if idx > 0 else 0.0
        next_start = curves[idx + 1]["s0"] if idx + 1 < len(curves) else total_len
        c["tangent_fwd_m"] = max(0.0, c["s0"] - prev_end)      # approaching in drawing direction
        c["tangent_bwd_m"] = max(0.0, next_start - c["s1"])    # approaching in reverse
    return curves
