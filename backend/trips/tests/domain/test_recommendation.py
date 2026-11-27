"""ROUTE_RECOMMENDATION §5–§6 tests."""
import random

from trips.domain.aggregation import RouteRiskSummary
from trips.domain.recommendation import RankInput, quantize_avg, quantize_miles, quantize_pct, recommend
from trips.domain.types import RiskLevel

L, M, H, S, NT = RiskLevel.LOW, RiskLevel.MODERATE, RiskLevel.HIGH, RiskLevel.SEVERE, RiskLevel.NO_TRAVEL


def summary(nt=0.0, sev=0.0, high=0.0, avg=0.5, coverage=100.0, length=500.0):
    by = {lvl: 0.0 for lvl in RiskLevel}
    by[NT], by[S], by[H] = nt, sev, high
    by[L] = length - nt - sev - high
    return RouteRiskSummary(by, 0.0, 0.0, length, coverage, avg, None)


def route(i, duration=36000, **kw):
    return RankInput(f"r{i}", "Route " + "ABC"[i - 1], i - 1, duration, summary(**kw))


def test_half_up_quantization():
    assert quantize_pct(81.25) == 81.3  # banker's rounding would give 81.2 (OD-4)
    assert quantize_miles(12.25) == 12.3
    assert quantize_avg(0.215) == 0.22
    assert quantize_avg(None) is None


def test_example_1_duration_decides():
    a = route(1, duration=34800, sev=25.0, avg=1.10)
    b = route(2, duration=36900, high=12.5, avg=0.80)
    c = route(3, duration=36300, high=12.5, avg=0.80)
    rec = recommend([a, b, c])
    assert rec.ranking == ("r3", "r2", "r1")
    assert rec.deciding_criterion == "duration"
    assert rec.status == "recommended"


def test_example_2_no_travel_gate():
    a = route(1, duration=28800, nt=12.5)
    b = route(2, duration=39600, sev=37.5)
    rec = recommend([a, b])
    assert rec.route_id == "r2" and rec.deciding_criterion == "no_travel_miles"
    assert rec.status == "recommended"


def test_example_3_no_safe_route_beats_provisional():
    a = route(1, nt=5.0, coverage=80.0)
    b = route(2, nt=10.0)
    rec = recommend([a, b])
    assert rec.route_id == "r1" and rec.status == "no_safe_route"


def test_example_4_provisional():
    a = route(1, coverage=88.0)
    b = route(2, sev=10.0)
    rec = recommend([a, b])
    assert rec.route_id == "r1" and rec.status == "provisional"


def test_each_criterion_alone():
    assert recommend([route(1, sev=1.0), route(2)]).deciding_criterion == "severe_miles"
    assert recommend([route(1, high=1.0), route(2)]).deciding_criterion == "high_miles"
    assert recommend([route(1, avg=0.6), route(2, avg=0.5)]).deciding_criterion == "average_risk"


def test_earlier_criterion_dominates():
    rec = recommend([route(1, sev=1.0, duration=1000), route(2, sev=0.0, high=100, duration=99999)])
    assert rec.route_id == "r2"


def test_float_noise_is_a_tie():
    rec = recommend([route(1, sev=12.500000001, duration=100), route(2, sev=12.499999998, duration=50)])
    assert rec.deciding_criterion == "duration" and rec.route_id == "r2"


def test_tie_and_single_route():
    rec = recommend([route(1), route(2)])
    assert rec.deciding_criterion == "tie" and rec.ranking == ("r1", "r2")
    assert recommend([route(1)]).deciding_criterion == "single_route"


def test_no_levels_sorts_last_on_average():
    rec = recommend([route(1, avg=None), route(2, avg=3.9)])
    assert rec.route_id == "r2"


def test_shuffled_input_same_ranking():
    routes = [route(1, sev=5), route(2, high=3), route(3, avg=0.2)]
    expected = recommend(routes).ranking
    for _ in range(5):
        random.shuffle(routes)
        assert recommend(routes).ranking == expected


def test_t201_reason_text():
    a = route(1, sev=25.0)
    c = route(3, sev=50.0)
    b = route(2, sev=75.0)
    rec = recommend([a, b, c])
    assert rec.ranking == ("r1", "r3", "r2")
    assert rec.reason == "Route A has 25.0 fewer Severe miles than Route C."
    assert rec.rank_of("r2") == 3
