"""Ranking & recommendation (ROUTE_RECOMMENDATION, A-4, D-014, OD-4, BIA §7.6.1).

The ranking is computed once, here. Quantization (0.1 mi, 0.01 avg; decimal half-up) is
used inside the ranking key AND by presenters, so displayed numbers equal compared numbers.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Sequence

from .aggregation import RouteRiskSummary


def _half_up(x: float, places: str) -> float:
    return float(Decimal(repr(x)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def quantize_miles(x: float) -> float:
    return _half_up(x, "0.1")


def quantize_avg(x: float | None) -> float | None:
    return None if x is None else _half_up(x, "0.01")


def quantize_pct(x: float) -> float:
    return _half_up(x, "0.1")


@dataclass(frozen=True)
class RankInput:
    route_id: str
    name: str
    provider_index: int
    duration_s: float
    summary: RouteRiskSummary


@dataclass(frozen=True)
class Recommendation:
    status: str  # "recommended" | "provisional" | "no_safe_route"
    route_id: str
    ranking: tuple[str, ...]
    deciding_criterion: str
    reason: str

    def rank_of(self, route_id: str) -> int:
        return self.ranking.index(route_id) + 1


def ranking_key(r: RankInput) -> tuple:
    s = r.summary
    avg = quantize_avg(s.average_risk)
    return (
        quantize_miles(s.no_travel_miles),  # 1. safety first (A-4)
        quantize_miles(s.severe_miles),  # 2.
        quantize_miles(s.high_miles),  # 3.
        avg if avg is not None else float("inf"),  # 4. no levels → sorts last
        r.duration_s,  # 5.
        r.provider_index,  # deterministic tie-break
    )


_CRITERIA = ("no_travel_miles", "severe_miles", "high_miles", "average_risk", "duration")
_LABEL = {"no_travel_miles": "No-Travel", "severe_miles": "Severe", "high_miles": "High"}


def _fmt_duration(seconds: float) -> str:
    s = round(abs(seconds))
    if s < 60:
        return f"{s} s"
    minutes = round(s / 60)
    if minutes < 60:
        return f"about {minutes} min"
    h, m = divmod(minutes, 60)
    return f"about {h} h {m} min" if m else f"about {h} h"


def _reason(criterion: str, best: RankInput, second: RankInput) -> str:
    kb, ks = ranking_key(best), ranking_key(second)
    if criterion in _LABEL:
        i = _CRITERIA.index(criterion)
        diff = quantize_miles(ks[i] - kb[i])
        return f"{best.name} has {diff:.1f} fewer {_LABEL[criterion]} miles than {second.name}."
    if criterion == "average_risk":
        sec = "n/a" if ks[3] == float("inf") else f"{ks[3]:.2f}"
        return f"{best.name} has a lower average risk ({kb[3]:.2f} vs {sec}) than {second.name}."
    if criterion == "duration":
        return (
            f"{best.name} and {second.name} have the same weather risk; "
            f"{best.name} is {_fmt_duration(ks[4] - kb[4])} faster."
        )
    return f"{best.name} and {second.name} are tied on every criterion; {best.name} is listed first."


def recommend(routes: Sequence[RankInput]) -> Recommendation:
    if not routes:
        raise ValueError("at least one route is required")
    ranked = sorted(routes, key=ranking_key)
    best = ranked[0]

    if len(ranked) == 1:
        criterion, reason = "single_route", "Only one route is available between these locations."
    else:
        second = ranked[1]
        kb, ks = ranking_key(best), ranking_key(second)
        criterion = next((c for i, c in enumerate(_CRITERIA) if kb[i] != ks[i]), "tie")
        reason = _reason(criterion, best, second)

    if quantize_miles(best.summary.no_travel_miles) > 0:
        status = "no_safe_route"
    elif any(r.summary.coverage_pct < 100 for r in routes):
        status = "provisional"
    else:
        status = "recommended"
    return Recommendation(
        status=status,
        route_id=best.route_id,
        ranking=tuple(r.route_id for r in ranked),
        deciding_criterion=criterion,
        reason=reason,
    )
