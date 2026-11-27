"""HERE adapter + route selection on real T2.00 responses (no network)."""
import json
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from trips.config import HereConfig, HttpProviderConfig, Secret
from trips.domain.route_profile import build_profile, validate_timing
from trips.domain.types import Deadline, LatLon, RouteNoticeKind, SpanTiming, VehicleProfile
from trips.errors import NoTruckRoute, NoTruckValidRoute, RouteTimingUnavailable
from trips.providers.errors import ProviderAuthError, ProviderTimeout, ProviderUnavailable
from trips.providers.here_routing import HereTruckRoutingProvider, build_params, parse_response
from trips.providers.http import HttpTransport
from trips.services.route_selection import select_routes
from trips.tests.fakes.clock import FixedClock

FIX = Path(__file__).resolve().parent.parent / "fixtures" / "here"
TOL = 5.0


def load(name: str) -> dict:
    return json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))


R4B = "R-4b-chicago-denver-speed-spans-alternatives"


# --- parsing -----------------------------------------------------------------------------

def test_parses_three_alternatives_with_speed_spans():
    result = parse_response(load(R4B))
    assert len(result.routes) == 3
    r = result.routes[0]
    assert len(r.points) == 7600
    assert len(r.spans) == 738
    assert r.length_m == 1616899
    assert r.duration_s == 53106
    assert r.departure_utc == datetime(2026, 11, 27, 14, 0, tzinfo=timezone.utc)
    assert r.arrival_utc == datetime(2026, 11, 28, 4, 45, 6, tzinfo=timezone.utc)  # -07:00 → UTC


@pytest.mark.parametrize("name,count", [("R-1-chicago-denver", 3), ("R-5-la-sandiego", 3), ("R-6-nyc-oversize", 2)])
def test_alternative_counts_3_3_2(name, count):
    assert len(parse_response(load(name)).routes) == count


def test_route_labels_parsed():
    r = parse_response(load("R-1-chicago-denver")).routes[0]
    assert r.label_names == ("I-80", "I-76")


# --- timing (D-016, BA-12) ------------------------------------------------------------------

def test_speed_span_timing_validates_for_all_alternatives():
    for r in parse_response(load(R4B)).routes:
        assert validate_timing(r, TOL)


def test_profile_reaches_route_totals():
    r = parse_response(load(R4B)).routes[0]
    p = build_profile(r)
    assert p.cum_seconds[-1] == 53106
    assert p.length_mi == pytest.approx(1004.69446, abs=1e-4)
    assert all(b >= a for a, b in zip(p.cum_seconds, p.cum_seconds[1:]))
    assert all(b >= a for a, b in zip(p.cum_miles, p.cum_miles[1:]))


def test_corrupted_span_duration_rejected():
    r = parse_response(load(R4B)).routes[0]
    spans = list(r.spans)
    spans[10] = replace(spans[10], duration_s=None)
    assert not validate_timing(replace(r, spans=tuple(spans)), TOL)


def test_span_sum_outside_tolerance_rejected():
    r = parse_response(load(R4B)).routes[0]
    spans = list(r.spans)
    spans[0] = replace(spans[0], duration_s=spans[0].duration_s + r.duration_s * 0.06)
    assert not validate_timing(replace(r, spans=tuple(spans)), TOL)


def test_span_coverage_gap_rejected():
    r = parse_response(load(R4B)).routes[0]
    assert not validate_timing(replace(r, spans=(SpanTiming(5, 10.0, 10.0),) + r.spans[1:]), TOL)


def test_missing_spans_means_timing_unavailable():
    r = parse_response(load("R-3-chicago-denver-truck-prefix")).routes[0]
    assert r.spans is None
    assert not validate_timing(r, TOL)


# --- restrictions (D-017) ---------------------------------------------------------------------

def test_restriction_notice_info_severity_discards_all_routes():
    result = parse_response(load("R-6-nyc-oversize"))
    assert all(
        any(n.kind is RouteNoticeKind.RESTRICTION_VIOLATION and n.severity == "info" for n in r.notices)
        for r in result.routes
    )
    with pytest.raises(NoTruckValidRoute) as e:
        select_routes(result, TOL)
    assert e.value.details == {"discarded_routes": 2}


def test_toll_transponder_is_not_a_restriction():
    r = parse_response(load("R-5-la-sandiego")).routes[1]
    assert [n.code for n in r.notices] == ["tollTransponder"]
    assert r.notices[0].kind is RouteNoticeKind.OTHER


def test_unknown_notice_code_does_not_invalidate():
    body = load(R4B)
    body["routes"][0]["sections"][0]["notices"] = [{"code": "someNewCode", "severity": "critical"}]
    selected = select_routes(parse_response(body), TOL)
    assert len(selected.profiles) == 3


def test_empty_routes_is_no_truck_route():
    result = parse_response(load("R-7-honolulu-la-noroute"))
    assert result.routes == ()
    with pytest.raises(NoTruckRoute):
        select_routes(result, TOL)


def test_all_untimed_is_route_timing_unavailable():
    with pytest.raises(RouteTimingUnavailable) as e:
        select_routes(parse_response(load("R-3-chicago-denver-truck-prefix")), TOL)
    assert e.value.details == {"discarded_routes": 3}


def test_selection_keeps_three_distinct_routes_and_reports_discards():
    body = load(R4B)
    body["routes"][2]["sections"][0]["spans"][3]["duration"] = None
    selected = select_routes(parse_response(body), TOL)
    assert len(selected.profiles) == 2
    codes = {(n.code, n.details.get("reason")) for n in selected.notices}
    assert ("TRUCK_ROUTE_DISCARDED", "timing_unavailable") in codes
    assert ("FEWER_ROUTES_AVAILABLE", None) in codes


def test_identical_routes_are_deduplicated():
    body = load(R4B)
    body["routes"][1] = json.loads(json.dumps(body["routes"][0]))
    selected = select_routes(parse_response(body), TOL)
    assert [p.route.provider_index for p in selected.profiles] == [0, 2]


# --- request + transport ------------------------------------------------------------------------

def test_request_uses_gross_weight_metric_ceil_and_d016_spans():
    params = dict(
        build_params(
            LatLon(41.8781, -87.6298),
            LatLon(39.7392, -104.9903),
            datetime(2026, 11, 27, 14, 0, tzinfo=timezone.utc),
            VehicleProfile(77000, 162, 102, 840),
            2,
            "KEY",
        )
    )
    assert params["transportMode"] == "truck"
    assert params["vehicle[grossWeight]"] == "34927"  # 77,000 lb → 34,926.6 kg, rounded up
    assert params["vehicle[height]"] == "412"  # 162 in = 411.48 cm → 412
    assert params["spans"] == "length,duration,dynamicSpeedInfo"
    assert params["departureTime"] == "2026-11-27T14:00:00Z"


def _provider(handler, clock=None, retry_max=1):
    clock = clock or FixedClock()
    cfg = HereConfig(Secret("SECRET-KEY-123"), HttpProviderConfig("https://router.example/v8/routes", 3, 10, retry_max, 2))
    transport = HttpTransport("here", httpx.Client(transport=httpx.MockTransport(handler)), cfg.http, clock)
    return HereTruckRoutingProvider(cfg, transport), clock


def _call(provider, clock):
    return provider.get_routes(
        LatLon(41.8781, -87.6298),
        LatLon(39.7392, -104.9903),
        datetime(2026, 11, 27, 14, 0, tzinfo=timezone.utc),
        VehicleProfile(77000, 162, 102, 840),
        2,
        Deadline.after(clock, 25),
    )


def test_401_maps_to_auth_error_without_retry():
    calls = []

    def handler(req):
        calls.append(req)
        return httpx.Response(401, json=load("R-8-invalid-key"))

    provider, clock = _provider(handler)
    with pytest.raises(ProviderAuthError):
        _call(provider, clock)
    assert len(calls) == 1


def test_503_retried_once_then_unavailable():
    calls = []

    def handler(req):
        calls.append(req)
        return httpx.Response(503)

    provider, clock = _provider(handler)
    with pytest.raises(ProviderUnavailable):
        _call(provider, clock)
    assert len(calls) == 2


def test_transient_then_success():
    responses = [httpx.Response(502), httpx.Response(200, json=load("R-5-la-sandiego"))]
    provider, clock = _provider(lambda req: responses.pop(0))
    assert len(_call(provider, clock).routes) == 3


def test_timeout_retried_then_raised():
    def handler(req):
        raise httpx.ReadTimeout("slow", request=req)

    provider, clock = _provider(handler)
    with pytest.raises(ProviderTimeout):
        _call(provider, clock)


def test_api_key_never_logged(caplog):
    caplog.set_level("DEBUG")
    provider, clock = _provider(lambda req: httpx.Response(200, json=load("R-5-la-sandiego")))
    _call(provider, clock)
    assert "SECRET-KEY-123" not in caplog.text
    assert "/v8/routes" in caplog.text


def test_fixtures_contain_no_credentials():
    for f in FIX.glob("*.json"):
        text = f.read_text(encoding="utf-8")
        assert "apiKey=" not in text and "access_token" not in text, f.name


def test_redaction_filter_masks_credentials():
    from trips.observability import redact

    text = "GET https://x/y?origin=1&apiKey=abc123&access_token=pk.zzz&limit=5"
    assert redact(text) == "GET https://x/y?origin=1&apiKey=***&access_token=***&limit=5"


# --- added in the validation pass ---------------------------------------------------------------

def test_multi_section_route_is_concatenated_with_shared_boundary():
    """Multi-section routes were not observed in T2.00; verify the concat logic synthetically."""
    import flexpolyline

    body = load(R4B)
    sec = body["routes"][0]["sections"][0]
    pts = flexpolyline.decode(sec["polyline"])
    spans = sec["spans"]
    cut_span = len(spans) // 2
    cut = spans[cut_span]["offset"]  # boundary point index
    first, second = json.loads(json.dumps(sec)), json.loads(json.dumps(sec))
    first["polyline"] = flexpolyline.encode(pts[: cut + 1], precision=6)
    second["polyline"] = flexpolyline.encode(pts[cut:], precision=6)
    first["spans"] = spans[:cut_span]
    second["spans"] = [dict(s, offset=s["offset"] - cut) for s in spans[cut_span:]]
    d1 = sum(s["duration"] for s in first["spans"])
    l1 = sum(s["length"] for s in first["spans"])
    first["summary"] = {"duration": d1, "length": l1}
    second["summary"] = {"duration": sec["summary"]["duration"] - d1, "length": sec["summary"]["length"] - l1}
    body["routes"][0]["sections"] = [first, second]

    whole = parse_response(load(R4B)).routes[0]
    split = parse_response(body).routes[0]
    assert len(split.points) == len(whole.points)  # boundary point counted once
    assert [s.offset for s in split.spans] == [s.offset for s in whole.spans]
    assert split.duration_s == whole.duration_s and split.length_m == whole.length_m
    assert validate_timing(split, TOL)


def test_retry_after_above_cap_is_not_retried():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(503, headers={"Retry-After": "30"})

    provider, clock = _provider(handler)
    with pytest.raises(ProviderUnavailable):
        _call(provider, clock)
    assert len(calls) == 1 and clock.slept == []


def test_retry_after_within_cap_is_honoured():
    responses = [httpx.Response(503, headers={"Retry-After": "1"}), httpx.Response(200, json=load("R-5-la-sandiego"))]
    provider, clock = _provider(lambda req: responses.pop(0))
    _call(provider, clock)
    assert clock.slept == [1.0]


def test_429_is_rate_limited_without_retry():
    from trips.providers.errors import ProviderRateLimited

    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(429, headers={"Retry-After": "5"})

    provider, clock = _provider(handler)
    with pytest.raises(ProviderRateLimited) as e:
        _call(provider, clock)
    assert len(calls) == 1 and e.value.retry_after_s == 5


def test_expired_deadline_raises_timeout_without_calling():
    calls = []
    provider, clock = _provider(lambda req: calls.append(1) or httpx.Response(200, json={}))
    with pytest.raises(ProviderTimeout):
        provider.get_routes(
            LatLon(41.8781, -87.6298), LatLon(39.7392, -104.9903),
            datetime(2026, 11, 27, 14, 0, tzinfo=timezone.utc), VehicleProfile(77000, 162, 102, 840), 2,
            Deadline.after(clock, 0),
        )
    assert calls == []


def test_400_rejected_and_bad_json():
    from trips.providers.errors import ProviderBadResponse, ProviderRequestRejected

    provider, clock = _provider(lambda req: httpx.Response(400, json={"title": "bad"}))
    with pytest.raises(ProviderRequestRejected):
        _call(provider, clock)
    provider, clock = _provider(lambda req: httpx.Response(200, content=b"not json"))
    with pytest.raises(ProviderBadResponse):
        _call(provider, clock)
