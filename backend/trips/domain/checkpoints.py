"""Checkpoint placement, midpoint ownership (A-5) and ETAs from provider timing (D-016).

ETA = departure + interpolated provider seconds. There is no average-speed estimate.
"""
from __future__ import annotations

import bisect
from dataclasses import dataclass
from datetime import datetime, timedelta

from .geometry import interpolate
from .types import LatLon, RouteProfile

ALLOWED_SPACING_MI = (10, 25, 50)  # A-1


@dataclass(frozen=True)
class Checkpoint:
    index: int
    mile: float
    point: LatLon
    elapsed_s: float
    eta_utc: datetime
    owned_start_mi: float
    owned_end_mi: float

    @property
    def owned_mi(self) -> float:
        return self.owned_end_mi - self.owned_start_mi


def mile_markers(length_mi: float, spacing_mi: float) -> list[float]:
    """0, N, 2N, … < length, then length (the destination is always included, never twice)."""
    if length_mi <= 0 or spacing_mi <= 0:
        raise ValueError("length and spacing must be positive")
    markers: list[float] = []
    k = 0
    while k * spacing_mi < length_mi - 1e-9:
        markers.append(k * spacing_mi)
        k += 1
    markers.append(length_mi)
    return markers


def ownership(markers: list[float], length_mi: float) -> list[tuple[float, float]]:
    n = len(markers)
    bounds = []
    for i in range(n):
        start = 0.0 if i == 0 else (markers[i - 1] + markers[i]) / 2
        end = length_mi if i == n - 1 else (markers[i] + markers[i + 1]) / 2
        bounds.append((start, end))
    return bounds


def _locate(profile: RouteProfile, mile: float) -> tuple[LatLon, float]:
    cm = profile.cum_miles
    pts = profile.route.points
    if mile <= 0:
        return pts[0], 0.0
    if mile >= cm[-1]:
        return pts[-1], profile.cum_seconds[-1]
    j = bisect.bisect_right(cm, mile) - 1
    j = min(max(j, 0), len(cm) - 2)
    span = cm[j + 1] - cm[j]
    t = 0.0 if span <= 0 else (mile - cm[j]) / span
    point = interpolate(pts[j], pts[j + 1], t)
    seconds = profile.cum_seconds[j] + t * (profile.cum_seconds[j + 1] - profile.cum_seconds[j])
    return point, seconds


def place_checkpoints(profile: RouteProfile, spacing_mi: int, departure_utc: datetime) -> list[Checkpoint]:
    if spacing_mi not in ALLOWED_SPACING_MI:
        raise ValueError("spacing must be 10, 25 or 50 miles")
    if departure_utc.tzinfo is None:
        raise ValueError("departure must be timezone-aware")
    length = profile.length_mi
    markers = mile_markers(length, spacing_mi)
    bounds = ownership(markers, length)
    out: list[Checkpoint] = []
    for i, (mile, (start, end)) in enumerate(zip(markers, bounds)):
        point, seconds = _locate(profile, mile)
        out.append(
            Checkpoint(
                index=i,
                mile=mile,
                point=point,
                elapsed_s=seconds,
                eta_utc=departure_utc + timedelta(seconds=seconds),
                owned_start_mi=start,
                owned_end_mi=end,
            )
        )
    return out
