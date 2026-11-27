"""Domain results → JSON (T2.01 §6.3). Presenters never re-classify or re-rank (BA-3)."""
from __future__ import annotations

from datetime import datetime, timezone

from trips.config import AppConfig
from trips.domain import polyline6
from trips.domain.geometry import simplify
from trips.domain.recommendation import quantize_avg, quantize_miles, quantize_pct
from trips.domain.types import Notice, RiskLevel
from trips.domain.weather_alignment import nearest_hour
from trips.services.trip_planner import EvaluatedCheckpoint, PlannedRoute, PlanResult

ASSUMPTIONS_NOTE = (
    "Empty-truck weight and dimensions are configurable assessment assumptions, not verified vehicle specifications."
)


def iso_z(t: datetime | None) -> str | None:
    return None if t is None else t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _lvl(level: RiskLevel | None) -> str | None:
    return None if level is None else level.api_name


def present_notice(n: Notice) -> dict:
    return {"code": n.code, "severity": n.severity, "message": n.message, "details": dict(n.details)}


def _checkpoint(e: EvaluatedCheckpoint) -> dict:
    cp, w, r = e.checkpoint, e.weather, e.risk
    return {
        "index": cp.index,
        "mile": quantize_miles(cp.mile),
        "lat": round(cp.point.lat, 6),
        "lon": round(cp.point.lon, 6),
        "eta_utc": iso_z(cp.eta_utc),
        "owned_miles": {"start": quantize_miles(cp.owned_start_mi), "end": quantize_miles(cp.owned_end_mi)},
        "weather": {  # always an object; values unrounded (C-3, OD-3)
            "forecast_time_utc": iso_z(nearest_hour(cp.eta_utc)) if w is not None else None,
            "sustained_wind_mph": None if w is None else w.sustained_wind_mph,
            "gust_mph": None if w is None else w.gust_mph,
            "rain_in_per_hr": None if w is None else w.rain_in_per_hr,
            "snow_in_per_hr": None if w is None else w.snow_in_per_hr,
        },
        "risk": {
            "level": _lvl(r.level),
            "weather_status": r.weather_status.value,
            "wind_level": _lvl(r.wind_level),
            "wind_level_base": _lvl(r.wind_level_base),
            "rain_level": _lvl(r.rain_level),
            "snow_level": _lvl(r.snow_level),
            "load_rule_applied": r.load_rule_applied,
            "missing_variables": list(r.missing_variables),
            "dominant_factors": list(r.dominant_factors),
            "reasons": list(r.reasons),
        },
    }


def _route(p: PlannedRoute, rank: int, simplify_m: float) -> dict:
    s = p.summary
    route = p.profile.route
    return {
        "id": p.route_id,
        "name": p.name,
        "label": ("via " + ", ".join(route.label_names)) if route.label_names else None,
        "rank": rank,
        "distance_mi": quantize_miles(p.profile.length_mi),
        "duration_s": int(round(p.profile.duration_s)),
        "arrival_time_utc": iso_z(p.arrival_utc),
        "geometry": polyline6.encode(simplify(route.points, simplify_m)),
        "checkpoints": [_checkpoint(e) for e in p.checkpoints],
        "summary": {
            "miles_by_level": {lvl.api_name: quantize_miles(s.miles_by_level[lvl]) for lvl in RiskLevel},
            "no_travel_miles": quantize_miles(s.no_travel_miles),
            "severe_miles": quantize_miles(s.severe_miles),
            "high_miles": quantize_miles(s.high_miles),
            "incomplete_miles": quantize_miles(s.incomplete_miles),
            "unavailable_miles": quantize_miles(s.unavailable_miles),
            "coverage_pct": quantize_pct(s.coverage_pct),
            "average_risk": quantize_avg(s.average_risk),
            "max_level": _lvl(s.max_level),
            "metrics_preliminary": s.metrics_preliminary,
        },
    }


def present_heatmap(result) -> dict:
    features = []
    for cell, rrow, crow in zip(result.cells, result.risk, result.complete):
        props: dict = {}
        for h, (r, c) in enumerate(zip(rrow, crow)):
            props[f"r{h}"] = r
            props[f"c{h}"] = c
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [cell.ring()]},
                "properties": props,
            }
        )
    return {
        "hours": [iso_z(t) for t in result.hours],
        "forecast_horizon_utc": iso_z(result.forecast_horizon_utc),
        "cell_size_deg": result.cell_deg,
        "grid": {"type": "FeatureCollection", "features": features},
        "stats": {
            "cells": len(result.cells),
            "unavailable_cell_hours": result.unavailable_cell_hours,
            "incomplete_cell_hours": result.incomplete_cell_hours,
        },
        "notices": [present_notice(n) for n in result.notices],
    }


def present_geocode(places) -> dict:
    return {"results": [{"label": p.label, "lat": p.point.lat, "lon": p.point.lon} for p in places]}


def present_plan(result: PlanResult, config: AppConfig) -> dict:
    req, rec = result.request, result.recommendation
    v = config.vehicle
    return {
        "request": {
            "origin": {"lat": req.origin.lat, "lon": req.origin.lon, "label": req.origin_label},
            "destination": {"lat": req.destination.lat, "lon": req.destination.lon, "label": req.destination_label},
            "departure_time_utc": iso_z(req.departure_utc),
            "checkpoint_spacing_mi": req.spacing_mi,
        },
        "vehicle": {
            "cargo_weight_lb": req.weights.cargo_lb,
            "empty_truck_weight_lb": req.weights.empty_truck_lb,
            "gross_vehicle_weight_lb": req.weights.gross_lb,
            "dimensions": {"height_in": v.height_in, "width_in": v.width_in, "length_in": v.length_in},
            "assumptions_note": ASSUMPTIONS_NOTE,
        },
        "routes": [_route(p, rec.rank_of(p.route_id), config.planning.display_simplify_m) for p in result.routes],
        "recommendation": {
            "status": rec.status,
            "route_id": rec.route_id,
            "ranking": list(rec.ranking),
            "deciding_criterion": rec.deciding_criterion,
            "reason": rec.reason,
        },
        "notices": [present_notice(n) for n in result.notices],
    }
