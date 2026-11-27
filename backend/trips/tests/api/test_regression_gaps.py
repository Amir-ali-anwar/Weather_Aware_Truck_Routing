"""Regression tests for requirements not covered elsewhere (validation pass, 2026-11-27).

All mocked: no live provider is called.
"""
import json
import logging
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from django.conf import settings

from trips import wiring
from trips.domain.route_dedup import dedupe
from trips.domain.route_profile import build_profile
from trips.domain.types import LatLon
from trips.providers.here_routing import parse_response
from trips.services.heatmap_service import HeatmapService
from trips.services.trip_planner import TripPlanner
from trips.tests.fakes.clock import FixedClock
from trips.tests.fakes.providers import FakeRouting, FakeWeather

NOW = datetime(2026, 11, 27, 13, 0, tzinfo=timezone.utc)
FIX = Path(__file__).resolve().parent.parent / "fixtures" / "here"
R4B = "R-4b-chicago-denver-speed-spans-alternatives"


def plan_body(**over):
    b = {
        "origin": {"lat": 41.8781, "lon": -87.6298},
        "destination": {"lat": 39.7392, "lon": -104.9903},
        "departure_time": "2026-11-27T08:00:00-06:00",
        "cargo_weight_lb": 42000,
        "checkpoint_spacing_mi": 25,
    }
    b.update(over)
    return b


def make(routing=None, weather=None, clock=None):
    cfg = settings.APP_CONFIG
    clock = clock or FixedClock(NOW)
    weather = weather or FakeWeather()
    return wiring.Container(
        config=cfg,
        clock=clock,
        trip_planner=TripPlanner(routing or FakeRouting(), weather, clock, cfg.planning, cfg.vehicle),
        heatmap_service=HeatmapService(weather, clock, cfg.heatmap),
    )


def post(api, c, url, payload, **extra):
    with wiring.override_container(c):
        return api.post(url, payload, format="json", **extra)


# --- plan: spacing, labels, departure window --------------------------------------------------

@pytest.mark.parametrize("spacing,count", [(10, 102), (25, 42), (50, 22)])
def test_spacing_options_produce_expected_checkpoints(api, spacing, count):
    # 1,004.69 mi: markers 0..1000 step N, plus the destination.
    r = post(api, make(), "/api/v1/trips/plan", plan_body(checkpoint_spacing_mi=spacing))
    assert r.status_code == 200
    assert len(r.json()["routes"][0]["checkpoints"]) == count


def test_label_null_when_provider_gives_none(api):
    r = post(api, make(), "/api/v1/trips/plan", plan_body())  # R-4b has no routeLabels
    assert all(route["label"] is None for route in r.json()["routes"])


@pytest.mark.parametrize(
    "offset,ok",
    [
        (timedelta(minutes=-15), True),  # grace boundary inclusive
        (timedelta(minutes=-16), False),
        (timedelta(days=7), True),  # max inclusive
        (timedelta(days=7, minutes=1), False),
    ],
)
def test_departure_window_boundaries(api, offset, ok):
    t = (NOW + offset).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = post(api, make(), "/api/v1/trips/plan", plan_body(departure_time=t))
    assert (r.status_code == 200) is ok, r.json()


@pytest.mark.parametrize("cargo", [45000, 45000.0, 0])
def test_cargo_boundaries_accepted(api, cargo):
    assert post(api, make(), "/api/v1/trips/plan", plan_body(cargo_weight_lb=cargo)).status_code == 200


@pytest.mark.parametrize("bad", [True, None, "25", 25.5])
def test_spacing_type_strict(api, bad):
    r = post(api, make(), "/api/v1/trips/plan", plan_body(checkpoint_spacing_mi=bad))
    assert r.status_code == 400


def test_missing_body_fields_and_malformed_json(api):
    with wiring.override_container(make()):
        r = api.post("/api/v1/trips/plan", "{not json", content_type="application/json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    r = post(api, make(), "/api/v1/trips/plan", {})
    fields = r.json()["error"]["details"]["fields"]
    assert {"origin", "destination", "departure_time", "cargo_weight_lb", "checkpoint_spacing_mi"} <= set(fields)


def test_plan_body_size_guard(api):
    r = post(api, make(), "/api/v1/trips/plan", plan_body(), CONTENT_LENGTH=str(2 * 1024 * 1024))
    assert r.status_code == 400


def test_same_location_details(api):
    r = post(api, make(), "/api/v1/trips/plan", plan_body(destination={"lat": 41.882, "lon": -87.634}))
    err = r.json()["error"]
    assert err["code"] == "SAME_LOCATION" and err["details"]["distance_mi"] < 1


# --- plan: route filtering notices ---------------------------------------------------------------

class PatchedRouting(FakeRouting):
    def __init__(self, patch):
        super().__init__()
        self.patch = patch

    def get_routes(self, *a, **k):
        body = json.loads((FIX / f"{R4B}.json").read_text(encoding="utf-8"))
        self.patch(body)
        return parse_response(body)


def test_partial_restriction_discard_notice(api):
    def patch(body):
        body["routes"][1]["sections"][0]["notices"] = [
            {"code": "violatedVehicleRestriction", "severity": "critical"}
        ]

    r = post(api, make(routing=PatchedRouting(patch)), "/api/v1/trips/plan", plan_body())
    data = r.json()
    assert r.status_code == 200 and len(data["routes"]) == 2
    notices = {(n["code"], n["details"].get("reason")) for n in data["notices"]}
    assert ("TRUCK_ROUTE_DISCARDED", "restriction_violation") in notices
    assert ("FEWER_ROUTES_AVAILABLE", None) in notices
    # ids follow provider order after filtering (T2.01 §6.2)
    assert [x["id"] for x in data["routes"]] == ["r1", "r2"]


def test_all_timing_invalid_reports_count(api):
    def patch(body):
        for route in body["routes"]:
            route["sections"][0]["spans"][0]["duration"] = -5

    r = post(api, make(routing=PatchedRouting(patch)), "/api/v1/trips/plan", plan_body())
    assert r.status_code == 502
    assert r.json()["error"]["details"] == {"discarded_routes": 3}


def test_partially_overlapping_routes_are_kept():
    body = json.loads((FIX / f"{R4B}.json").read_text(encoding="utf-8"))
    profiles = [build_profile(r) for r in parse_response(body).routes]
    assert len(dedupe(profiles)) == 3  # real alternatives diverge: not duplicates


# --- plan: request id, throttling, logging -------------------------------------------------------

def test_error_envelope_request_id_matches_header(api):
    r = post(api, make(), "/api/v1/trips/plan", plan_body(cargo_weight_lb=-1))
    assert r.json()["error"]["request_id"] == r["X-Request-ID"]


def test_plan_throttle_20_per_minute(api):
    c = make()
    codes = [post(api, c, "/api/v1/trips/plan", plan_body(cargo_weight_lb=-1)).status_code for _ in range(21)]
    assert codes[:20] == [400] * 20  # throttle runs before validation, so 20 are allowed
    assert codes[20] == 429


def test_request_id_reaches_log_records(api, caplog):
    caplog.set_level(logging.INFO, logger="trips.access")
    with wiring.override_container(make()):
        r = api.get("/api/v1/health", HTTP_X_REQUEST_ID="trace-me-123")
    assert r["X-Request-ID"] == "trace-me-123"
    from trips.observability import RequestContextFilter

    record = next(rec for rec in caplog.records if rec.name == "trips.access")
    assert "/api/v1/health" in record.getMessage()
    assert RequestContextFilter().filter(record)  # filter attaches request_id without error


def test_cors_preflight_for_post(api):
    r = api.options(
        "/api/v1/trips/plan",
        HTTP_ORIGIN="http://localhost:5173",
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-type",
    )
    assert r["Access-Control-Allow-Origin"] == "http://localhost:5173"
    assert "content-type" in r["Access-Control-Allow-Headers"].lower()


# --- risk: rain/snow independent of cargo -------------------------------------------------------

def test_rain_and_snow_not_affected_by_cargo(api):
    for cargo in (0, 45000):
        r = post(api, make(weather=FakeWeather(wind=5, rain=0.3, snow=0.0)), "/api/v1/trips/plan", plan_body(cargo_weight_lb=cargo))
        cp = r.json()["routes"][0]["checkpoints"][1]["risk"]
        assert cp["level"] == "high" and cp["load_rule_applied"] is None


def test_no_travel_wind_gives_no_safe_route(api):
    r = post(api, make(weather=FakeWeather(wind=56)), "/api/v1/trips/plan", plan_body())
    data = r.json()
    assert data["recommendation"]["status"] == "no_safe_route"
    assert data["routes"][0]["checkpoints"][1]["risk"]["load_rule_applied"] == "L1"


# --- heatmap edge cases --------------------------------------------------------------------------

def _hm_body():
    from trips.domain import polyline6

    route = [LatLon(41.88, -87.63), LatLon(41.6, -90.5), LatLon(41.2, -95.9)]
    return {"routes": [polyline6.encode(route)], "departure_time": "2026-11-27T08:00:00-06:00", "cargo_weight_lb": 42000}


def test_horizon_before_first_hour_is_503(api):
    # Provider responds but has no hour inside the window → zero usable cell-hours (T2.01 §7.5 case 3)
    r = post(api, make(weather=FakeWeather(hours=0)), "/api/v1/trips/heatmap", _hm_body())
    assert r.status_code == 503 and r.json()["error"]["code"] == "WEATHER_PROVIDER_UNAVAILABLE"


def test_heatmap_stats_match_cells(api):
    d = post(api, make(weather=FakeWeather(hours=10)), "/api/v1/trips/heatmap", _hm_body()).json()
    cells = d["stats"]["cells"]
    assert d["stats"]["unavailable_cell_hours"] == cells * 39  # hours 10..48
    assert d["stats"]["incomplete_cell_hours"] == 0


def test_heatmap_partial_weather_failure_degraded(api):
    class HalfFail(FakeWeather):
        def get_hourly(self, points, start, end, deadline):
            res = super().get_hourly(points, start, end, deadline)
            from trips.domain.types import WeatherBatchResult, WeatherSeries

            series = dict(res.series)
            for k in list(series)[: len(series) // 2]:
                series[k] = WeatherSeries({}, None, fetch_failed=True)
            return WeatherBatchResult(series)

    r = post(api, make(weather=HalfFail()), "/api/v1/trips/heatmap", _hm_body())
    assert r.status_code == 200
    assert "WEATHER_PROVIDER_DEGRADED" in {n["code"] for n in r.json()["notices"]}


def test_heatmap_contiguous_to_hawaii_endpoints_rejected_outside_extent(api):
    from trips.domain import polyline6

    body = _hm_body()
    body["routes"] = [polyline6.encode([LatLon(41.88, -87.63), LatLon(30.0, -140.0), LatLon(21.3, -157.8)])]
    r = post(api, make(), "/api/v1/trips/heatmap", body)
    assert r.status_code == 400


def test_heatmap_fetch_window_covers_49_frames():
    w = FakeWeather()
    cfg = settings.APP_CONFIG
    svc = HeatmapService(w, FixedClock(NOW), replace(cfg.heatmap))
    from trips.services.heatmap_service import HeatmapRequest
    from trips.domain.types import RiskContext

    req = HeatmapRequest(
        ((LatLon(41.88, -87.63), LatLon(41.2, -95.9)),),
        datetime(2026, 11, 27, 14, 30, tzinfo=timezone.utc),
        RiskContext(0),
    )
    res = svc.build(req)
    _, start, end = w.calls[0]
    assert start == res.hours[0] == datetime(2026, 11, 27, 15, tzinfo=timezone.utc)
    assert end == res.hours[-1] and len(res.hours) == 49
