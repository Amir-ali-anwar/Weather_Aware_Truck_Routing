"""POST /trips/heatmap use case (BIA §7.7, T2.01 §7).

49 hours are generated from the departure alone. 200 needs ≥ 1 usable cell-hour;
zero usable cell-hours (any cause) → 503 (OD-5 as clarified in T2.01 §7.5).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from trips.config import HeatmapConfig
from trips.domain.corridor import AreaTooLarge, Cell, choose_cells
from trips.domain.risk import evaluate
from trips.domain.types import Clock, Deadline, LatLon, Notice, RiskContext, WeatherStatus
from trips.domain.weather_alignment import nearest_hour, sample_at
from trips.errors import HeatmapAreaTooLarge, WeatherUnavailable
from trips.providers.base import WeatherProvider

log = logging.getLogger(__name__)
HOURS = 49


@dataclass(frozen=True)
class HeatmapRequest:
    routes: tuple[tuple[LatLon, ...], ...]
    departure_utc: datetime
    risk_context: RiskContext


@dataclass(frozen=True)
class HeatmapResult:
    hours: tuple[datetime, ...]
    forecast_horizon_utc: datetime | None
    cell_deg: float
    cells: tuple[Cell, ...]
    risk: tuple[tuple[int, ...], ...]  # per cell, per hour: -1 | 0..4
    complete: tuple[tuple[bool, ...], ...]
    notices: tuple[Notice, ...]

    @property
    def unavailable_cell_hours(self) -> int:
        return sum(v == -1 for row in self.risk for v in row)

    @property
    def incomplete_cell_hours(self) -> int:
        return sum(r >= 0 and not c for rr, cc in zip(self.risk, self.complete) for r, c in zip(rr, cc))


def hour_frames(departure_utc: datetime) -> tuple[datetime, ...]:
    anchor = nearest_hour(departure_utc)  # half hour → later (BIA-5)
    return tuple(anchor + timedelta(hours=h) for h in range(HOURS))


class HeatmapService:
    def __init__(self, weather: WeatherProvider, clock: Clock, cfg: HeatmapConfig) -> None:
        self._weather = weather
        self._clock = clock
        self._cfg = cfg

    def build(self, req: HeatmapRequest) -> HeatmapResult:
        deadline = Deadline.after(self._clock, self._cfg.heatmap_budget_s)
        choice = choose_cells(req.routes, self._cfg.cell_deg_steps, self._cfg.max_cells, self._cfg.buffer_mi)
        if isinstance(choice, AreaTooLarge):
            raise HeatmapAreaTooLarge({"required_cells": choice.required_cells, "max_cells": choice.max_cells})

        hours = hour_frames(req.departure_utc)
        batch = self._weather.get_hourly(
            [c.weather_key for c in choice.cells], hours[0], hours[-1], deadline
        )

        risk_rows, complete_rows = [], []
        usable = 0
        for cell in choice.cells:
            series = batch.series.get(cell.weather_key)
            r_row, c_row = [], []
            for t in hours:
                cr = evaluate(sample_at(series, t), req.risk_context)
                if cr.level is None:
                    r_row.append(-1)
                    c_row.append(False)
                else:
                    usable += 1
                    r_row.append(int(cr.level))
                    c_row.append(cr.weather_status is WeatherStatus.COMPLETE)
            risk_rows.append(tuple(r_row))
            complete_rows.append(tuple(c_row))

        if usable == 0:
            cause = "all_requests_failed" if batch.all_failed else "no_usable_data"
            log.warning("heatmap: zero usable cell-hours (%s)", cause)
            raise WeatherUnavailable()

        horizons = [s.horizon_end_utc for s in batch.series.values() if not s.fetch_failed and s.horizon_end_utc]
        horizon = max(horizons) if horizons else None

        notices: list[Notice] = []
        if choice.reduced:
            notices.append(
                Notice(
                    "HEATMAP_RESOLUTION_REDUCED",
                    "info",
                    "The heatmap uses larger cells so the whole corridor fits.",
                    {"requested_cell_deg": self._cfg.cell_deg_steps[0], "used_cell_deg": choice.cell_deg},
                )
            )
        if horizon is not None and horizon < hours[-1]:
            notices.append(
                Notice(
                    "FORECAST_HORIZON_REACHED",
                    "warning",
                    "The forecast ends before the last hours of the timeline; those hours are unavailable.",
                    {"forecast_horizon_utc": horizon.strftime("%Y-%m-%dT%H:%M:%SZ")},
                )
            )
        if batch.failed_count:
            notices.append(
                Notice(
                    "WEATHER_PROVIDER_DEGRADED",
                    "warning",
                    "Weather data could not be loaded for part of the corridor.",
                    {"unavailable_points": batch.failed_count},
                )
            )
        log.info("heatmap: cells=%d cell_deg=%s failed=%d", len(choice.cells), choice.cell_deg, batch.failed_count)
        return HeatmapResult(
            hours=hours,
            forecast_horizon_utc=horizon,
            cell_deg=choice.cell_deg,
            cells=choice.cells,
            risk=tuple(risk_rows),
            complete=tuple(complete_rows),
            notices=tuple(notices),
        )
