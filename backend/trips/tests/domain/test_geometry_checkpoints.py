import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from trips.domain import polyline6
from trips.domain.checkpoints import mile_markers, ownership, place_checkpoints
from trips.domain.geometry import simplify
from trips.domain.route_profile import build_profile
from trips.domain.types import LatLon
from trips.providers.here_routing import parse_response

FIX = Path(__file__).resolve().parent.parent / "fixtures" / "here"
DEP = datetime(2026, 11, 27, 14, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def profile():
    body = json.loads((FIX / "R-4b-chicago-denver-speed-spans-alternatives.json").read_text(encoding="utf-8"))
    return build_profile(parse_response(body).routes[0])


# --- polyline6 -----------------------------------------------------------------------

def test_polyline6_round_trip():
    pts = [LatLon(41.878101, -87.629768), LatLon(41.9, -87.7), LatLon(39.73846, -104.99024)]
    assert polyline6.decode(polyline6.encode(pts)) == pts


def test_polyline6_known_vector():
    # Google's example at precision 5 scaled: verify a precision-6 encode/decode is stable.
    pts = [LatLon(38.5, -120.2), LatLon(40.7, -120.95), LatLon(43.252, -126.453)]
    text = polyline6.encode(pts)
    assert polyline6.decode(text) == pts


@pytest.mark.parametrize("bad", ["_p~iF~ps|U_", "abc d", "_p~iF"])
def test_polyline6_strict_rejects(bad):
    with pytest.raises(polyline6.PolylineError):
        polyline6.decode(bad)


def test_polyline6_rejects_out_of_range():
    out: list[str] = []
    polyline6._encode_value(91_000_000, out)  # lat 91.0 at precision 6
    polyline6._encode_value(0, out)
    with pytest.raises(polyline6.PolylineError, match="out of range"):
        polyline6.decode("".join(out))


def test_simplify_keeps_endpoints_and_shrinks(profile):
    pts = profile.route.points
    out = simplify(pts, 15)
    assert out[0] == pts[0] and out[-1] == pts[-1]
    assert len(out) < len(pts)


# --- checkpoints (A-1, A-5) -------------------------------------------------------------------

def test_markers_include_destination_once():
    assert mile_markers(60, 25) == [0, 25, 50, 60]
    assert mile_markers(50, 25) == [0, 25, 50]


def test_business_logic_ownership_example():
    bounds = ownership([0, 25, 50, 60], 60)
    assert [e - s for s, e in bounds] == [12.5, 25, 17.5, 5]


@pytest.mark.parametrize("spacing", [10, 25, 50])
def test_ownership_covers_route_exactly(profile, spacing):
    cps = place_checkpoints(profile, spacing, DEP)
    assert cps[0].owned_start_mi == 0
    assert cps[-1].owned_end_mi == profile.length_mi
    for a, b in zip(cps, cps[1:]):
        assert a.owned_end_mi == b.owned_start_mi
    assert sum(c.owned_mi for c in cps) == pytest.approx(profile.length_mi, abs=1e-9)


def test_t201_example_checkpoints(profile):
    cps = place_checkpoints(profile, 25, DEP)
    assert len(cps) == 42  # T2.01 §6.3
    assert cps[-2].owned_mi == pytest.approx(14.8472, abs=1e-4)
    assert cps[-1].owned_mi == pytest.approx(2.3472, abs=1e-4)


def test_etas_from_provider_timing(profile):
    cps = place_checkpoints(profile, 25, DEP)
    assert cps[0].eta_utc == DEP
    assert cps[-1].eta_utc == DEP + timedelta(seconds=53106)  # HERE arrival 04:45:06Z
    assert cps[-1].eta_utc == datetime(2026, 11, 28, 4, 45, 6, tzinfo=timezone.utc)
    assert all(b.eta_utc >= a.eta_utc for a, b in zip(cps, cps[1:]))


def test_invalid_spacing_rejected(profile):
    with pytest.raises(ValueError):
        place_checkpoints(profile, 30, DEP)
