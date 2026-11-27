"""Timing validation and cumulative profile (BA-12, D-016).

Timing comes ONLY from provider speed spans. A route whose spans are missing, malformed,
incomplete or inconsistent with the route total is rejected — never estimated or repaired.
"""
from __future__ import annotations

import math

from .geometry import segment_lengths_m
from .types import RawRoute, RouteProfile
from .units import m_to_mi


def _finite_nonneg(x: float | None) -> bool:
    return x is not None and isinstance(x, (int, float)) and math.isfinite(x) and x >= 0


def validate_timing(route: RawRoute, tolerance_pct: float) -> bool:
    n_points = len(route.points)
    spans = route.spans
    if n_points < 2 or not spans:
        return False
    if not _finite_nonneg(route.duration_s) or route.duration_s <= 0:  # type: ignore[operator]
        return False
    if not (math.isfinite(route.length_m) and route.length_m > 0):
        return False
    # Coverage: first span starts at point 0, offsets strictly increase, all inside the line.
    if spans[0].offset != 0:
        return False
    for prev, cur in zip(spans, spans[1:]):
        if cur.offset <= prev.offset:
            return False
    if spans[-1].offset > n_points - 2:
        return False
    if not all(_finite_nonneg(s.duration_s) and _finite_nonneg(s.length_m) for s in spans):
        return False
    total = sum(s.duration_s for s in spans)  # type: ignore[misc]
    return abs(total - route.duration_s) <= route.duration_s * tolerance_pct / 100  # type: ignore[operator]


def build_profile(route: RawRoute) -> RouteProfile:
    """Cumulative miles and seconds at every polyline point. Call only after validate_timing.

    Within a span, time and the span's provider length are spread over its polyline segments
    in proportion to their geodesic length (constant speed within a span, D-016). Seconds are
    then scaled so the destination equals the route-level duration (BA-12).
    """
    spans = route.spans
    assert spans, "build_profile requires validated spans"
    n = len(route.points)
    seg_geo = segment_lengths_m(route.points)
    seg_len = [0.0] * (n - 1)
    seg_time = [0.0] * (n - 1)
    for i, span in enumerate(spans):
        start = span.offset
        end = spans[i + 1].offset if i + 1 < len(spans) else n - 1
        geo = seg_geo[start:end]
        geo_total = sum(geo)
        k = end - start
        for j in range(start, end):
            share = (seg_geo[j] / geo_total) if geo_total > 0 else 1.0 / k
            seg_len[j] = span.length_m * share  # type: ignore[operator]
            seg_time[j] = span.duration_s * share  # type: ignore[operator]

    span_total_m = sum(seg_len)
    span_total_s = sum(seg_time)
    len_scale = route.length_m / span_total_m if span_total_m > 0 else 1.0
    time_scale = route.duration_s / span_total_s if span_total_s > 0 else 1.0  # type: ignore[operator]

    cum_m, cum_s = [0.0], [0.0]
    for j in range(n - 1):
        cum_m.append(cum_m[-1] + seg_len[j] * len_scale)
        cum_s.append(cum_s[-1] + seg_time[j] * time_scale)
    cum_m[-1] = route.length_m  # remove float drift at the destination
    cum_s[-1] = float(route.duration_s)  # type: ignore[arg-type]
    return RouteProfile(
        route=route,
        cum_miles=tuple(m_to_mi(m) for m in cum_m),
        cum_seconds=tuple(cum_s),
    )
