"""Truck-validity filter on normalized notices (BIA-1, D-017)."""
from __future__ import annotations

from typing import Sequence

from .types import RawRoute, RouteNoticeKind


def violates_restriction(route: RawRoute) -> bool:
    """Any RESTRICTION_VIOLATION notice, whatever its severity (D-017)."""
    return any(n.kind is RouteNoticeKind.RESTRICTION_VIOLATION for n in route.notices)


def partition_truck_valid(routes: Sequence[RawRoute]) -> tuple[list[RawRoute], list[RawRoute]]:
    valid = [r for r in routes if not violates_restriction(r)]
    discarded = [r for r in routes if violates_restriction(r)]
    return valid, discarded
