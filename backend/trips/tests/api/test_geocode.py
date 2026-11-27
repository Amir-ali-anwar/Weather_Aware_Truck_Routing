"""GET /api/v1/geocode with a mocked Mapbox transport (live check pending P-2b / V-7)."""
import httpx
import pytest
from django.conf import settings

from trips import wiring
from trips.config import HttpProviderConfig, MapboxGeocodingConfig, Secret
from trips.providers.http import HttpTransport
from trips.providers.mapbox_geocoding import MapboxGeocodingProvider
from trips.services.geocode_service import GeocodeService
from trips.tests.fakes.clock import FixedClock

FEATURES = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [-87.6298, 41.8781]},
            "properties": {"name": "Chicago", "place_formatted": "Illinois, United States"},
        },
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [-104.9903, 39.7392]},
            "properties": {"full_address": "Denver, Colorado, United States"},
        },
        {"type": "Feature", "geometry": None, "properties": {"name": "broken"}},
    ],
}


def make_container(handler, token="tok-SECRET"):
    clock = FixedClock()
    cfg = MapboxGeocodingConfig(Secret(token), HttpProviderConfig("https://mb.example/geocode", 3, 4, 0, 0))
    transport = HttpTransport("mapbox_geocoding", httpx.Client(transport=httpx.MockTransport(handler)), cfg.http, clock)
    svc = GeocodeService(MapboxGeocodingProvider(cfg, transport), clock)
    return wiring.Container(config=settings.APP_CONFIG, clock=clock, trip_planner=None, geocode_service=svc)


def get(api, container, query):
    with wiring.override_container(container):
        return api.get("/api/v1/geocode", query)


def test_results_normalized_and_us_only_param(api):
    seen = {}

    def handler(req):
        seen.update(req.url.params)
        return httpx.Response(200, json=FEATURES)

    r = get(api, make_container(handler), {"q": "  chic  ", "limit": 3})
    assert r.status_code == 200
    assert r.json() == {
        "results": [
            {"label": "Chicago, Illinois, United States", "lat": 41.8781, "lon": -87.6298},
            {"label": "Denver, Colorado, United States", "lat": 39.7392, "lon": -104.9903},
        ]
    }
    assert seen["country"] == "us" and seen["q"] == "chic" and seen["limit"] == "3"


@pytest.mark.parametrize("query", [{"q": "ab"}, {"q": "x" * 101}, {"q": "chicago", "limit": 11}, {"q": "chicago", "foo": "1"}])
def test_validation(api, query):
    r = get(api, make_container(lambda req: httpx.Response(200, json=FEATURES)), query)
    assert r.status_code == 400 and r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_unknown_param_reported(api):
    r = get(api, make_container(lambda req: httpx.Response(200, json=FEATURES)), {"q": "chicago", "foo": "1"})
    assert r.json()["error"]["details"]["fields"]["foo"] == ["Unknown field."]


@pytest.mark.parametrize("status", [401, 500, 429])
def test_provider_failure_is_503_without_retry(api, status):
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(status)

    r = get(api, make_container(handler), {"q": "chicago"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "GEOCODING_PROVIDER_UNAVAILABLE"
    assert len(calls) == 1  # retry_max = 0 for geocoding


def test_missing_token_is_503(api):
    r = get(api, make_container(lambda req: httpx.Response(200, json=FEATURES), token=""), {"q": "chicago"})
    assert r.status_code == 503


def test_token_never_logged(api, caplog):
    caplog.set_level("DEBUG")
    get(api, make_container(lambda req: httpx.Response(200, json=FEATURES)), {"q": "chicago"})
    assert "tok-SECRET" not in caplog.text


def test_only_v6_types_requested(api):
    seen = {}

    def handler(req):
        seen.update(req.url.params)
        return httpx.Response(200, json=FEATURES)

    get(api, make_container(handler), {"q": "chicago"})
    allowed = {"country", "region", "postcode", "district", "place", "locality", "neighborhood",
               "street", "block", "address", "secondary_address"}
    assert set(seen["types"].split(",")) <= allowed  # v6 rejects e.g. "poi" with 422
