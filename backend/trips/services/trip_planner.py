"""POST /trips/plan use case (BIA §7.1)."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from trips.config import PlanningConfig, VehicleConfig
from trips.domain.aggregation import RouteRiskSummary, summarize
from trips.domain.checkpoints import Checkpoint, place_checkpoints
from trips.domain.geometry import haversine_mi
from trips.domain.recommendation import RankInput, Recommendation, quantize_pct, recommend
from trips.domain.risk import CheckpointRisk, evaluate
from trips.domain.types import (
    Clock,
    Deadline,
    HourlyWeather,
    LatLon,
    Notice,
    RiskContext,
    RouteProfile,
    VehicleProfile,
    WeatherStatus,
    WeightBreakdown,
)
from trips.domain.weather_alignment import floor_hour, nearest_hour, sample_at, snap_key
from trips.errors import RoutingUnavailable, SameLocation
from trips.providers.base import RoutingProvider, WeatherProvider
from trips.providers.errors import ProviderError

from .route_selection import select_routes

log = logging.getLogger(__name__)

NAMES = ("Route A", "Route B", "Route C")
MAX_ALTERNATIVES = 2


@dataclass(frozen=True)
class PlanRequest:
    origin: LatLon
    destination: LatLon
    origin_label: str | None
    destination_label: str | None
    departure_utc: datetime
    spacing_mi: int
    weights: WeightBreakdown
    vehicle: VehicleProfile
    risk_context: RiskContext


@dataclass(frozen=True)
class EvaluatedCheckpoint:
    checkpoint: Checkpoint
    weather: HourlyWeather | None
    risk: CheckpointRisk


@dataclass(frozen=True)
class PlannedRoute:
    route_id: str
    name: str
    profile: RouteProfile
    checkpoints: tuple[EvaluatedCheckpoint, ...]
    summary: RouteRiskSummary

    @property
    def arrival_utc(self) -> datetime:
        return self.checkpoints[-1].checkpoint.eta_utc


@dataclass(frozen=True)
class PlanResult:
    request: PlanRequest
    routes: tuple[PlannedRoute, ...]
    recommendation: Recommendation
    notices: tuple[Notice, ...]


class TripPlanner:
    def __init__(
        self,
        routing: RoutingProvider,
        weather: WeatherProvider,
        clock: Clock,
        planning: PlanningConfig,
        vehicle: VehicleConfig,
    ) -> None:
        self._routing = routing
        self._weather = weather
        self._clock = clock
        self._cfg = planning
        self._vehicle_cfg = vehicle

    def plan(self, req: PlanRequest) -> PlanResult:
        deadline = Deadline.after(self._clock, self._cfg.plan_budget_s)

        distance = haversine_mi(req.origin, req.destination)
        if distance < self._cfg.same_location_threshold_mi:  # OD-1
            raise SameLocation({"distance_mi": round(distance, 1)})

        try:
            result = self._routing.get_routes(
                req.origin, req.destination, req.departure_utc, req.vehicle, MAX_ALTERNATIVES, deadline
            )
        except ProviderError as exc:  # no car fallback, ever (A-12)
            log.warning("routing provider failed: %s", type(exc).__name__)
            raise RoutingUnavailable() from None

        selected = select_routes(result, self._cfg.timing_tolerance_pct)
        notices = list(selected.notices)

        placed = [place_checkpoints(p, req.spacing_mi, req.departure_utc) for p in selected.profiles]

        # Weather: one batch for all checkpoints of all routes (snapped keys).
        snap = self._cfg.weather_snap_deg
        all_cps = [cp for cps in placed for cp in cps]
        keys = {snap_key(cp.point, snap) for cp in all_cps}
        last_eta = max(cp.eta_utc for cp in all_cps)
        batch = self._weather.get_hourly(
            sorted(keys), floor_hour(req.departure_utc), nearest_hour(last_eta) + timedelta(hours=1), deadline
        )

        failed_points = 0
        beyond_horizon: list[datetime] = []
        planned: list[PlannedRoute] = []
        for i, (profile, cps) in enumerate(zip(selected.profiles, placed)):
            evaluated = []
            for cp in cps:
                series = batch.series.get(snap_key(cp.point, snap))
                sample = sample_at(series, cp.eta_utc)
                if series is None or series.fetch_failed:
                    failed_points += 1
                elif sample is None and series.horizon_end_utc is not None and nearest_hour(cp.eta_utc) > series.horizon_end_utc:
                    beyond_horizon.append(series.horizon_end_utc)
                evaluated.append(EvaluatedCheckpoint(cp, sample, evaluate(sample, req.risk_context)))
            summary = summarize([e.checkpoint.owned_mi for e in evaluated], [e.risk for e in evaluated], profile.length_mi)
            planned.append(PlannedRoute(f"r{i + 1}", NAMES[i], profile, tuple(evaluated), summary))

        if failed_points:
            notices.append(
                Notice(
                    "WEATHER_PROVIDER_DEGRADED",
                    "warning",
                    "Weather data could not be loaded for some checkpoints.",
                    {"unavailable_points": failed_points},
                )
            )
        if beyond_horizon:
            notices.append(
                Notice(
                    "FORECAST_HORIZON_REACHED",
                    "warning",
                    "Some checkpoints are beyond the available forecast; their weather is unavailable.",
                    {"forecast_horizon_utc": min(beyond_horizon).strftime("%Y-%m-%dT%H:%M:%SZ")},
                )
            )
        incomplete = [p for p in planned if p.summary.coverage_pct < 100]
        if incomplete:
            notices.append(
                Notice(
                    "INCOMPLETE_WEATHER",
                    "warning",
                    "Weather data is incomplete for part of the trip; risk metrics are preliminary.",
                    {
                        "route_ids": [p.route_id for p in incomplete],
                        "min_coverage_pct": quantize_pct(min(p.summary.coverage_pct for p in incomplete)),
                    },
                )
            )

        recommendation = recommend(
            [
                RankInput(p.route_id, p.name, p.profile.route.provider_index, p.profile.duration_s, p.summary)
                for p in planned
            ]
        )
        log.info(
            "plan: routes=%d checkpoints=%d weather_keys=%d failed_keys=%d",
            len(planned),
            len(all_cps),
            len(keys),
            batch.failed_count,
        )
        return PlanResult(req, tuple(planned), recommendation, tuple(notices))


def status_counts(route: PlannedRoute) -> dict[str, int]:
    counts = {s.value: 0 for s in WeatherStatus}
    for e in route.checkpoints:
        counts[e.risk.weather_status.value] += 1
    return counts
