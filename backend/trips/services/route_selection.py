"""Route filtering pipeline used by TripPlanner (BIA §7.2).

Order: restriction filter → timing filter → de-duplication. Never adds routes, never
estimates timing (A-12, D-005, D-016, D-017).
"""
from __future__ import annotations

from dataclasses import dataclass

from trips.domain.route_dedup import dedupe
from trips.domain.route_profile import build_profile, validate_timing
from trips.domain.route_validation import partition_truck_valid
from trips.domain.types import Notice, RouteProfile, RoutingResult
from trips.errors import NoTruckRoute, NoTruckValidRoute, RouteTimingUnavailable

MAX_ROUTES = 3


@dataclass(frozen=True)
class SelectedRoutes:
    profiles: tuple[RouteProfile, ...]
    notices: tuple[Notice, ...]


def select_routes(result: RoutingResult, timing_tolerance_pct: float) -> SelectedRoutes:
    if not result.routes:
        raise NoTruckRoute()

    valid, restricted = partition_truck_valid(result.routes)
    if not valid:
        raise NoTruckValidRoute({"discarded_routes": len(restricted)})

    timed = [r for r in valid if validate_timing(r, timing_tolerance_pct)]
    untimed = len(valid) - len(timed)
    if not timed:
        raise RouteTimingUnavailable({"discarded_routes": untimed})

    profiles = dedupe([build_profile(r) for r in timed])[:MAX_ROUTES]

    notices: list[Notice] = []
    if restricted:
        notices.append(
            Notice(
                "TRUCK_ROUTE_DISCARDED",
                "warning",
                f"{len(restricted)} route(s) removed because they break truck restrictions for this vehicle.",
                {"reason": "restriction_violation", "count": len(restricted)},
            )
        )
    if untimed:
        notices.append(
            Notice(
                "TRUCK_ROUTE_DISCARDED",
                "warning",
                f"{untimed} route(s) removed because their timing could not be verified.",
                {"reason": "timing_unavailable", "count": untimed},
            )
        )
    if len(profiles) < MAX_ROUTES:
        notices.append(
            Notice(
                "FEWER_ROUTES_AVAILABLE",
                "info",
                f"Only {len(profiles)} distinct truck route(s) are available for this trip.",
                {"requested": MAX_ROUTES, "returned": len(profiles)},
            )
        )
    return SelectedRoutes(tuple(profiles), tuple(notices))
