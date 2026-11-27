"""Pure geometry helpers on WGS84 points."""
from __future__ import annotations

import math
from typing import Sequence

from .types import LatLon

EARTH_RADIUS_M = 6_371_008.8


def haversine_m(a: LatLon, b: LatLon) -> float:
    p1, p2 = math.radians(a.lat), math.radians(b.lat)
    dp = p2 - p1
    dl = math.radians(b.lon - a.lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def haversine_mi(a: LatLon, b: LatLon) -> float:
    return haversine_m(a, b) / 1609.344


def segment_lengths_m(points: Sequence[LatLon]) -> list[float]:
    return [haversine_m(points[i], points[i + 1]) for i in range(len(points) - 1)]


def _to_xy(p: LatLon, lat0_rad: float) -> tuple[float, float]:
    """Local equirectangular projection in metres (accurate at ~100 m scales)."""
    x = math.radians(p.lon) * math.cos(lat0_rad) * EARTH_RADIUS_M
    y = math.radians(p.lat) * EARTH_RADIUS_M
    return x, y


def point_segment_distance_m(p: LatLon, a: LatLon, b: LatLon) -> float:
    lat0 = math.radians(p.lat)
    px, py = _to_xy(p, lat0)
    ax, ay = _to_xy(a, lat0)
    bx, by = _to_xy(b, lat0)
    dx, dy = bx - ax, by - ay
    seg2 = dx * dx + dy * dy
    t = 0.0 if seg2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg2))
    cx, cy = ax + t * dx, ay + t * dy
    return math.hypot(px - cx, py - cy)


def simplify(points: Sequence[LatLon], tolerance_m: float) -> list[LatLon]:
    """Douglas–Peucker for display geometry only (BIA-9). Endpoints always kept."""
    n = len(points)
    if n <= 2:
        return list(points)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        lo, hi = stack.pop()
        best, best_i = 0.0, -1
        for i in range(lo + 1, hi):
            d = point_segment_distance_m(points[i], points[lo], points[hi])
            if d > best:
                best, best_i = d, i
        if best > tolerance_m and best_i > 0:
            keep[best_i] = True
            stack.append((lo, best_i))
            stack.append((best_i, hi))
    return [p for p, k in zip(points, keep) if k]


def interpolate(a: LatLon, b: LatLon, t: float) -> LatLon:
    """Linear interpolation (fine for the short segments of a dense route polyline)."""
    return LatLon(a.lat + (b.lat - a.lat) * t, a.lon + (b.lon - a.lon) * t)
