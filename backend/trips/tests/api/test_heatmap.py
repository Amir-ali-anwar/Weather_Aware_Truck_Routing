"""POST /api/v1/trips/heatmap (T2.01 §7) with fake weather (no network)."""
import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest
from django.conf import settings

from trips import wiring
from trips.domain import polyline6
from trips.domain.geometry import simplify
from trips.providers.here_routing import parse_response
from trips.services.heatmap_service import HeatmapService, hour_frames
from trips.tests.fakes.clock import FixedClock
from trips.tests.fakes.providers import FakeWeather

URL = "/api/v1/trips/heatmap"
NOW = datetime(2026, 11, 27, 13, 0, tzinfo=timezone.utc)
FIX = Path(__file__).resolve().parent.parent / "fixtures" / "here"


@pytest.fixture(scope="module")
def polylines():
    body = json.loads((FIX / "R-4b-chicago-denver-speed-spans-alternatives.json").read_text(encoding="utf-8"))
    return [polyline6.encode(simplify(r.points, 15)) for r in parse_response(body).routes]


def container(weather=None, **hm_over):
    cfg = settings.APP_CONFIG
    if hm_over:
        cfg = replace(cfg, heatmap=replace(cfg.heatmap, **hm_over))
    clock = FixedClock(NOW)
    svc = HeatmapService(weather or FakeWeather(), clock, cfg.heatmap)
    return wiring.Container(config=cfg, clock=clock, trip_planner=None, heatmap_service=svc)


def post(api, c, payload):
    with wiring.override_container(c):
        return api.post(URL, payload, format="json")


def body(polylines, **over):
    b = {"routes": polylines[:1], "departure_time": "2026-11-27T08:00:00-06:00", "cargo_weight_lb": 42000}
    b.update(over)
    return b


@pytest.mark.parametrize("dep,anchor", [("08:20", 14), ("08:30", 15), ("08:40", 15)])
def test_hour_anchor(dep, anchor):
    t = datetime.fromisoformat(f"2026-11-27T{dep}:00-06:00")
    frames = hour_frames(t)
    assert len(frames) == 49 and frames[0].hour == anchor
    assert (frames[-1] - frames[0]).total_seconds() == 48 * 3600


def test_200_structure(api, polylines):
    r = post(api, container(), body(polylines))
    assert r.status_code == 200, r.json()
    d = r.json()
    assert len(d["hours"]) == 49 and d["hours"][0] == "2026-11-27T14:00:00Z"
    feats = d["grid"]["features"]
    assert d["stats"]["cells"] == len(feats) <= 400
    for f in feats:
        props = f["properties"]
        assert len(props) == 98
        for h in range(49):
            r_, c_ = props[f"r{h}"], props[f"c{h}"]
            assert r_ in (-1, 0, 1, 2, 3, 4) and isinstance(c_, bool)
            assert not (r_ == -1 and c_)  # never occurs (T2.01 §7.3)
    assert feats[0]["geometry"]["type"] == "Polygon"


def test_load_rule_in_heatmap(api, polylines):
    d = post(api, container(FakeWeather(wind=40)), body(polylines)).json()
    assert d["grid"]["features"][0]["properties"]["r0"] == 3  # L3 → severe with 42,000 lb cargo


def test_short_horizon_200_with_unavailable_frames(api, polylines):
    d = post(api, container(FakeWeather(hours=5)), body(polylines)).json()
    props = d["grid"]["features"][0]["properties"]
    assert props["r4"] >= 0 and props["c4"] is True
    assert props["r5"] == -1 and props["c5"] is False and props["r48"] == -1
    assert d["forecast_horizon_utc"] == "2026-11-27T18:00:00Z"
    assert "FORECAST_HORIZON_REACHED" in {n["code"] for n in d["notices"]}


def test_incomplete_flags(api, polylines):
    d = post(api, container(FakeWeather(missing_snow=True)), body(polylines)).json()
    props = d["grid"]["features"][0]["properties"]
    assert props["r0"] == 0 and props["c0"] is False
    assert d["stats"]["incomplete_cell_hours"] == d["stats"]["cells"] * 49


@pytest.mark.parametrize("weather", [FakeWeather(fail=True), FakeWeather(empty=True)])
def test_zero_usable_cell_hours_is_503(api, polylines, weather):
    r = post(api, container(weather), body(polylines))
    assert r.status_code == 503 and r.json()["error"]["code"] == "WEATHER_PROVIDER_UNAVAILABLE"


def test_area_too_large_422(api, polylines):
    r = post(api, container(max_cells=5), body(polylines))
    assert r.status_code == 422
    assert r.json()["error"]["details"]["max_cells"] == 5


def test_resolution_reduced_notice(api, polylines):
    d = post(api, container(max_cells=300), body(polylines, routes=polylines)).json()
    assert d["cell_size_deg"] == 0.5
    assert "HEATMAP_RESOLUTION_REDUCED" in {n["code"] for n in d["notices"]}


@pytest.mark.parametrize(
    "over,field",
    [
        ({"routes": ["!!!"]}, "routes.0"),
        ({"routes": []}, "routes"),
        ({"routes": [polyline6.encode([])]}, "routes.0"),
        ({"cargo_weight_lb": 50000}, "cargo_weight_lb"),
        ({"extra": 1}, "extra"),
    ],
)
def test_validation(api, polylines, over, field):
    r = post(api, container(), body(polylines, **over))
    assert r.status_code == 400 and field in r.json()["error"]["details"]["fields"]


def test_point_outside_us_rejected(api):
    from trips.domain.types import LatLon

    paris = polyline6.encode([LatLon(41.88, -87.63), LatLon(48.85, 2.35), LatLon(39.74, -104.99)])
    r = post(api, container(), {"routes": [paris], "departure_time": "2026-11-27T08:00:00-06:00", "cargo_weight_lb": 0})
    assert r.status_code == 400 and "Point 1" in r.json()["error"]["details"]["fields"]["routes.0"][0]


def test_body_size_guard(api, polylines):
    with wiring.override_container(container()):
        r = api.post(URL, body(polylines), format="json", CONTENT_LENGTH=str(2 * 1024 * 1024))
    assert r.status_code == 400
