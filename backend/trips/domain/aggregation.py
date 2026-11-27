"""Route-level statistics on UNQUANTIZED values (BUSINESS_LOGIC §7, T2.01 §3.1).

Invariant: Σ miles_by_level + unavailable_miles = route length.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from .risk import CheckpointRisk
from .types import RiskLevel, WeatherStatus


@dataclass(frozen=True)
class RouteRiskSummary:
    miles_by_level: dict  # RiskLevel -> miles
    unavailable_miles: float
    incomplete_miles: float
    length_mi: float
    coverage_pct: float
    average_risk: float | None
    max_level: RiskLevel | None

    @property
    def no_travel_miles(self) -> float:
        return self.miles_by_level[RiskLevel.NO_TRAVEL]

    @property
    def severe_miles(self) -> float:
        return self.miles_by_level[RiskLevel.SEVERE]

    @property
    def high_miles(self) -> float:
        return self.miles_by_level[RiskLevel.HIGH]

    @property
    def metrics_preliminary(self) -> bool:
        return self.coverage_pct < 100


def summarize(owned_miles: Sequence[float], risks: Sequence[CheckpointRisk], length_mi: float) -> RouteRiskSummary:
    if len(owned_miles) != len(risks) or length_mi <= 0:
        raise ValueError("one owned-mile value per checkpoint and a positive length are required")
    by_level = {lvl: 0.0 for lvl in RiskLevel}
    unavailable = incomplete = 0.0
    weighted = levelled = 0.0
    for owned, risk in zip(owned_miles, risks):
        if risk.level is None:
            unavailable += owned
            continue
        by_level[risk.level] += owned  # includes incomplete checkpoints at their known level (D-014)
        weighted += int(risk.level) * owned
        levelled += owned
        if risk.weather_status is WeatherStatus.INCOMPLETE:
            incomplete += owned
    known = [r.level for r in risks if r.level is not None]
    return RouteRiskSummary(
        miles_by_level=by_level,
        unavailable_miles=unavailable,
        incomplete_miles=incomplete,
        length_mi=length_mi,
        coverage_pct=100.0 * (length_mi - incomplete - unavailable) / length_mi,
        average_risk=(weighted / levelled) if levelled > 0 else None,
        max_level=max(known) if known else None,
    )
