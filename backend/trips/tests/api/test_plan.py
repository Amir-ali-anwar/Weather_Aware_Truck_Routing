"""POST /api/v1/trips/plan with fake providers (no network)."""
from datetime import datetime, timezone

import pytest
from django.conf import settings

from trips import wiring
from trips.providers.errors import ProviderAuthError
from trips.services.trip_planner import TripPlanner
from trips.tests.fakes.clock import FixedClock
from trips.tests.fakes.providers import FakeRouting, FakeWeather

URL = "/api/v1/trips/plan"
NOW = datetime(2026, 11, 27, 13, 0, tzinfo=timezone.utc)


def body(**over):
    b = {
        "origin": {"lat": 41.8781, "lon": -87.6298, "label": "Chicago, IL"},
        "destination": {"lat": 39.7392, "lon": -104.9903, "label": "Denver, CO"},
        "departure_time": "2026-11-27T08:00:00-06:00",
        "cargo_weight_lb": 42000,
        "checkpoint_spacing_mi": 25,
    }
    b.update(over)
    return b


@pytest.fixture
def container_factory():
    def make(routing=None, weather=None):
        cfg = settings.APP_CONFIG
        clock = FixedClock(NOW)
        planner = TripPlanner(routing or FakeRouting(), weather or FakeWeather(), clock, cfg.planning, cfg.vehicle)
        return wiring.Container(config=cfg, clock=clock, trip_planner=planner)

    return make


def post(api, container, payload):
    with wiring.override_container(container):
        return api.post(URL, payload, format="json")


def test_plan_success_shape_and_invariants(api, container_factory):
    routing = FakeRouting()
    r = post(api, container_factory(routing=routing), body())
    assert r.status_code == 200, r.json()
    data = r.json()
    assert routing.calls[0]["vehicle"].gross_weight_lb == 77000  # gross → router (D-011)
    assert data["vehicle"]["gross_vehicle_weight_lb"] == 77000
    assert data["request"]["departure_time_utc"] == "2026-11-27T14:00:00Z"
    assert [x["id"] for x in data["routes"]] == ["r1", "r2", "r3"]
    rec = data["recommendation"]
    assert sorted(rec["ranking"]) == ["r1", "r2", "r3"] and rec["route_id"] == rec["ranking"][0]
    for route in data["routes"]:
        assert route["rank"] == rec["ranking"].index(route["id"]) + 1
        s = route["summary"]
        total = sum(s["miles_by_level"].values()) + s["unavailable_miles"]
        nonzero = sum(1 for v in s["miles_by_level"].values() if v) + (1 if s["unavailable_miles"] else 0)
        assert abs(total - route["distance_mi"]) <= 0.05 * nonzero + 1e-9
        assert route["checkpoints"][0]["eta_utc"] == "2026-11-27T14:00:00Z"
    r1 = data["routes"][0]
    assert r1["distance_mi"] == 1004.7 and r1["duration_s"] == 53106
    assert r1["arrival_time_utc"] == "2026-11-28T04:45:06Z"
    assert len(r1["checkpoints"]) == 42
    assert rec["status"] == "recommended"  # wind 10 mph everywhere, complete weather
    assert "provider_index" not in r1  # C-1


def test_load_rule_uses_cargo(api, container_factory):
    r = post(api, container_factory(weather=FakeWeather(wind=40.0)), body(cargo_weight_lb=42000))
    cp = r.json()["routes"][0]["checkpoints"][1]
    assert cp["risk"]["level"] == "severe" and cp["risk"]["load_rule_applied"] == "L3"
    r = post(api, container_factory(weather=FakeWeather(wind=40.0)), body(cargo_weight_lb=40000))
    assert r.json()["routes"][0]["checkpoints"][1]["risk"]["level"] == "high"


def test_weather_failure_degrades_to_provisional(api, container_factory):
    r = post(api, container_factory(weather=FakeWeather(fail=True)), body())
    assert r.status_code == 200
    data = r.json()
    assert data["recommendation"]["status"] == "provisional"
    s = data["routes"][0]["summary"]
    assert s["coverage_pct"] == 0.0 and s["average_risk"] is None and s["metrics_preliminary"]
    assert data["routes"][0]["checkpoints"][3]["weather"]["sustained_wind_mph"] is None
    codes = {n["code"] for n in data["notices"]}
    assert {"WEATHER_PROVIDER_DEGRADED", "INCOMPLETE_WEATHER"} <= codes


def test_incomplete_weather_known_risk(api, container_factory):
    r = post(api, container_factory(weather=FakeWeather(missing_snow=True)), body())
    cp = r.json()["routes"][0]["checkpoints"][2]
    assert cp["risk"]["weather_status"] == "incomplete" and cp["risk"]["level"] == "low"
    assert cp["risk"]["missing_variables"] == ["snow"]


def test_short_horizon_not_fabricated(api, container_factory):
    r = post(api, container_factory(weather=FakeWeather(hours=3)), body())
    data = r.json()
    last = data["routes"][0]["checkpoints"][-1]
    assert last["risk"]["weather_status"] == "unavailable" and last["weather"]["forecast_time_utc"] is None
    assert "FORECAST_HORIZON_REACHED" in {n["code"] for n in data["notices"]}


def test_routing_failure_is_503_no_fallback(api, container_factory):
    r = post(api, container_factory(routing=FakeRouting(error=ProviderAuthError("here"))), body())
    assert r.status_code == 503 and r.json()["error"]["code"] == "ROUTING_PROVIDER_UNAVAILABLE"


@pytest.mark.parametrize(
    "fixture,status,code",
    [
        ("R-7-honolulu-la-noroute", 422, "NO_TRUCK_ROUTE"),
        ("R-6-nyc-oversize", 422, "NO_TRUCK_VALID_ROUTE"),
        ("R-3-chicago-denver-truck-prefix", 502, "ROUTE_TIMING_UNAVAILABLE"),
    ],
)
def test_route_outcomes(api, container_factory, fixture, status, code):
    r = post(api, container_factory(routing=FakeRouting(fixture)), body())
    assert r.status_code == status and r.json()["error"]["code"] == code


def test_same_location_422(api, container_factory):
    r = post(api, container_factory(), body(destination={"lat": 41.879, "lon": -87.63}))
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "SAME_LOCATION"


def test_unknown_fields_rejected_with_paths(api, container_factory):
    payload = body(cargo_weight_lbs=42000, origin={"lat": 41.8, "lon": -87.6, "alt": 180})
    del payload["cargo_weight_lb"]
    r = post(api, container_factory(), payload)
    assert r.status_code == 400
    fields = r.json()["error"]["details"]["fields"]
    assert fields["cargo_weight_lbs"] == ["Unknown field."]
    assert fields["origin.alt"] == ["Unknown field."]
    assert fields["cargo_weight_lb"] == ["This field is required."]


@pytest.mark.parametrize(
    "over,field",
    [
        ({"departure_time": "2026-11-27T08:00:00"}, "departure_time"),  # naive
        ({"departure_time": "2026-11-20T08:00:00Z"}, "departure_time"),  # past
        ({"departure_time": "2026-12-10T08:00:00Z"}, "departure_time"),  # > 7 days
        ({"cargo_weight_lb": 45001}, "cargo_weight_lb"),
        ({"cargo_weight_lb": -1}, "cargo_weight_lb"),
        ({"cargo_weight_lb": "42000"}, "cargo_weight_lb"),
        ({"checkpoint_spacing_mi": 30}, "checkpoint_spacing_mi"),
        ({"origin": {"lat": 48.85, "lon": 2.35}}, "origin"),  # Paris
        ({"origin": {"lat": 95, "lon": 0}}, "origin.lat"),
    ],
)
def test_validation_errors(api, container_factory, over, field):
    r = post(api, container_factory(), body(**over))
    assert r.status_code == 400, r.json()
    assert field in r.json()["error"]["details"]["fields"]


def test_cargo_zero_is_valid(api, container_factory):
    assert post(api, container_factory(), body(cargo_weight_lb=0)).status_code == 200


def test_contiguous_alaska_rejected(api, container_factory):
    r = post(api, container_factory(), body(destination={"lat": 61.2, "lon": -149.9}))
    assert r.status_code == 400 and "_" in r.json()["error"]["details"]["fields"]
