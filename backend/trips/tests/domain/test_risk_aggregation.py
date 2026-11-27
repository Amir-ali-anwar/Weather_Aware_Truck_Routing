"""Business rules from BUSINESS_LOGIC §3–§7 and the T2.01 §6.3 worked examples."""
from datetime import datetime, timezone

import pytest

from trips.domain.aggregation import summarize
from trips.domain.risk import RAIN_BANDS, SNOW_BANDS, WIND_BANDS, classify, evaluate
from trips.domain.types import HourlyWeather, RiskContext, RiskLevel, WeatherStatus

L, M, H, S, NT = RiskLevel.LOW, RiskLevel.MODERATE, RiskLevel.HIGH, RiskLevel.SEVERE, RiskLevel.NO_TRAVEL
T = datetime(2026, 11, 27, 15, tzinfo=timezone.utc)
EPS = 1e-9


def wx(wind=0.0, rain=0.0, snow=0.0, gust=None):
    return HourlyWeather(T, wind, gust, rain, snow)


# --- bands [lower, upper) (A-2) ---------------------------------------------------------------

@pytest.mark.parametrize(
    "value,level",
    [(24.999, L), (25, M), (34.999, M), (35, H), (44.999, H), (45, S), (54.999, S), (55, NT), (80, NT)],
)
def test_wind_bands(value, level):
    assert classify(value, WIND_BANDS) is level


@pytest.mark.parametrize(
    "value,level",
    [(0.0999, L), (0.10, M), (0.2499, M), (0.25, H), (0.4999, H), (0.50, S), (1.00, S), (1.00 + EPS, NT)],
)
def test_rain_bands(value, level):
    assert classify(value, RAIN_BANDS) is level


@pytest.mark.parametrize(
    "value,level",
    [(0.4999, L), (0.5, M), (0.9999, M), (1.0, H), (1.9999, H), (2.0, S), (3.0, S), (3.0 + EPS, NT)],
)
def test_snow_bands(value, level):
    assert classify(value, SNOW_BANDS) is level


def test_missing_value_is_not_low():
    assert classify(None, WIND_BANDS) is None


# --- load rules (BUSINESS_LOGIC §4 table) -------------------------------------------------------

@pytest.mark.parametrize(
    "wind,cargo,level,rule",
    [
        (40, 40_000, H, None),
        (40, 40_001, S, "L3"),
        (44.9, 45_000, S, "L3"),
        (45, 30_000, S, None),
        (45, 30_001, NT, "L2"),
        (50, 20_000, S, None),
        (55, 0, NT, "L1"),
        (34.9, 45_000, M, None),
    ],
)
def test_load_rules(wind, cargo, level, rule):
    r = evaluate(wx(wind=wind), RiskContext(cargo))
    assert r.wind_level is level and r.load_rule_applied == rule and r.level is level


def test_gust_never_substitutes_for_sustained_wind():
    r = evaluate(HourlyWeather(T, None, 60.0, 0.0, 0.0), RiskContext(45_000))
    assert r.wind_level is None and r.load_rule_applied is None
    assert r.weather_status is WeatherStatus.INCOMPLETE
    assert r.missing_variables == ("sustained_wind",)
    assert r.level is L  # known risk from rain/snow only


def test_t201_example_checkpoint_reason():
    r = evaluate(wx(wind=41.2, rain=0.02, gust=51.0), RiskContext(42_000))
    assert r.level is S and r.wind_level_base is H and r.load_rule_applied == "L3"
    assert r.reasons[0] == "Sustained wind 41.2 mph with cargo 42,000 lb > 40,000 lb → Severe (rule L3)"
    assert r.dominant_factors == ("wind",)


def test_max_combination_and_ties():
    r = evaluate(wx(wind=36, rain=0.3, snow=0.1), RiskContext(0))
    assert r.level is H and set(r.dominant_factors) == {"wind", "rain"}


def test_unavailable_when_no_sample_or_all_missing():
    for sample in (None, HourlyWeather(T, None, 30, None, None)):
        r = evaluate(sample, RiskContext(0))
        assert r.level is None and r.weather_status is WeatherStatus.UNAVAILABLE


def test_cargo_not_gross_drives_rules():
    # Same cargo, whatever the empty-truck weight: rule depends on RiskContext only (D-011).
    assert evaluate(wx(wind=40), RiskContext(41_000)).load_rule_applied == "L3"
    assert evaluate(wx(wind=40), RiskContext(39_000)).load_rule_applied is None


# --- aggregation (T2.01 §3.1, §6.3) -----------------------------------------------------------------

def risk(level, status=WeatherStatus.COMPLETE):
    from trips.domain.risk import UNAVAILABLE, CheckpointRisk

    if level is None:
        return UNAVAILABLE
    return CheckpointRisk(level=level, weather_status=status)


def test_t201_main_example_route_a():
    length = 1004.69446
    owned = [12.5] + [25.0] * 40 + [14.8472, 2.3472]
    owned[-1] = length - sum(owned[:-1])  # exact closure
    levels = [L] * len(owned)
    levels[0] = M  # origin 12.5
    levels[1] = S  # mile 25
    levels[2] = M  # mile 50
    levels[3] = H
    levels[4] = H
    s = summarize(owned, [risk(lvl) for lvl in levels], length)
    assert s.miles_by_level[M] == pytest.approx(37.5)
    assert s.miles_by_level[S] == pytest.approx(25.0)
    assert s.miles_by_level[H] == pytest.approx(50.0)
    assert s.miles_by_level[L] == pytest.approx(892.19446, abs=1e-6)
    assert sum(s.miles_by_level.values()) + s.unavailable_miles == pytest.approx(length, abs=1e-9)
    assert s.average_risk == pytest.approx(212.5 / length)
    assert round(s.average_risk, 2) == 0.21
    assert s.coverage_pct == 100.0 and not s.metrics_preliminary
    assert s.max_level is S


def test_t201_incomplete_unavailable_example():
    owned = [12.5, 137.5, 25.0, 25.0]
    risks = [
        risk(L, WeatherStatus.INCOMPLETE),
        risk(L),
        risk(M),
        risk(None),
    ]
    s = summarize(owned, risks, 200.0)
    assert s.miles_by_level[L] == 150.0 and s.miles_by_level[M] == 25.0
    assert s.unavailable_miles == 25.0 and s.incomplete_miles == 12.5
    assert sum(s.miles_by_level.values()) + s.unavailable_miles == 200.0
    assert s.coverage_pct == 81.25  # → 81.3 with decimal half-up at output (M6)
    assert s.average_risk == pytest.approx(25 / 175)  # unavailable excluded → 0.14
    assert s.metrics_preliminary


def test_no_levels_average_is_none():
    s = summarize([10.0], [risk(None)], 10.0)
    assert s.average_risk is None and s.max_level is None and s.coverage_pct == 0
