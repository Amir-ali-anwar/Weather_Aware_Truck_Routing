"""Route de-duplication (D-012): ≥ 90 % of the shorter route within ~100 m of the other.

The earlier (provider-order) route is kept. A grid-bucket index over the longer route's
segments keeps this roughly linear in the number of points.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Sequence

from .geometry import point_segment_distance_m
from .types import LatLon, RouteProfile

OVERLAP_SHARE = 0.90
NEAR_M = 100.0
_CELL_DEG = 0.01  # ≈ 1.1 km; neighbours searched → covers the 100 m radius


def _cell(p: LatLon) -> tuple[int, int]:
    return int(p.lat // _CELL_DEG), int(p.lon // _CELL_DEG)


def _index(points: Sequence[LatLon]) -> dict[tuple[int, int], list[int]]:
    idx: dict[tuple[int, int], list[int]] = defaultdict(list)
    for i in range(len(points) - 1):
        a, b = points[i], points[i + 1]
        lat_lo, lat_hi = sorted((a.lat, b.lat))
        lon_lo, lon_hi = sorted((a.lon, b.lon))
        for ci in range(int(lat_lo // _CELL_DEG), int(lat_hi // _CELL_DEG) + 1):
            for cj in range(int(lon_lo // _CELL_DEG), int(lon_hi // _CELL_DEG) + 1):
                idx[(ci, cj)].append(i)
    return idx


def overlap_share(shorter: Sequence[LatLon], longer: Sequence[LatLon]) -> float:
    idx = _index(longer)
    near = 0
    for p in shorter:
        ci, cj = _cell(p)
        hit = False
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                for seg in idx.get((ci + di, cj + dj), ()):
                    if point_segment_distance_m(p, longer[seg], longer[seg + 1]) <= NEAR_M:
                        hit = True
                        break
                if hit:
                    break
            if hit:
                break
        near += hit
    return near / len(shorter) if shorter else 1.0


def is_duplicate(a: RouteProfile, b: RouteProfile) -> bool:
    shorter, longer = (a, b) if a.length_mi <= b.length_mi else (b, a)
    return overlap_share(shorter.route.points, longer.route.points) >= OVERLAP_SHARE


def dedupe(profiles: Sequence[RouteProfile]) -> list[RouteProfile]:
    kept: list[RouteProfile] = []
    for p in profiles:  # provider order: earlier routes win
        if not any(is_duplicate(p, k) for k in kept):
            kept.append(p)
    return kept
