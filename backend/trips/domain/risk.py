"""Weather + load risk engine (BUSINESS_LOGIC §3–§6; A-2, A-3, A-8, A-9, A-11, D-011, D-014).

Inputs are already normalized (mph, in/hr). Raw floats are classified; no input rounding.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .types import HourlyWeather, RiskContext, RiskLevel, WeatherStatus

L, M, H, S, NT = RiskLevel.LOW, RiskLevel.MODERATE, RiskLevel.HIGH, RiskLevel.SEVERE, RiskLevel.NO_TRAVEL

# (upper bound, upper inclusive?, level) — every band [lower, upper) unless inclusive (A-2)
WIND_BANDS = ((25.0, False, L), (35.0, False, M), (45.0, False, H), (55.0, False, S))
RAIN_BANDS = ((0.10, False, L), (0.25, False, M), (0.50, False, H), (1.00, True, S))
SNOW_BANDS = ((0.5, False, L), (1.0, False, M), (2.0, False, H), (3.0, True, S))

L2_CARGO_LB = 30_000
L3_CARGO_LB = 40_000

VARIABLES = ("sustained_wind", "rain", "snow")
_FACTOR = {"sustained_wind": "wind", "rain": "rain", "snow": "snow"}


def classify(value: float | None, bands) -> RiskLevel | None:
    if value is None:
        return None  # unavailable — never Low (A-11)
    for upper, inclusive, level in bands:
        if value < upper or (inclusive and value == upper):
            return level
    return NT


def apply_load_rules(wind_mph: float, base: RiskLevel, ctx: RiskContext) -> tuple[RiskLevel, str | None]:
    """L1–L3 on SUSTAINED wind with CARGO weight; escalate only (BUSINESS_LOGIC §4)."""
    cargo = ctx.cargo_weight_lb
    if wind_mph >= 55:
        return NT, "L1"
    if 45 <= wind_mph < 55 and cargo > L2_CARGO_LB:
        return max(base, NT), "L2"
    if 35 <= wind_mph < 45 and cargo > L3_CARGO_LB:
        return max(base, S), "L3"
    return base, None


@dataclass(frozen=True)
class CheckpointRisk:
    level: RiskLevel | None  # KNOWN risk; None ⇒ Weather Unavailable
    weather_status: WeatherStatus
    wind_level: RiskLevel | None = None
    wind_level_base: RiskLevel | None = None
    rain_level: RiskLevel | None = None
    snow_level: RiskLevel | None = None
    load_rule_applied: str | None = None
    missing_variables: tuple[str, ...] = ()
    dominant_factors: tuple[str, ...] = ()
    reasons: tuple[str, ...] = field(default_factory=tuple)


UNAVAILABLE = CheckpointRisk(level=None, weather_status=WeatherStatus.UNAVAILABLE, missing_variables=VARIABLES)


def _name(level: RiskLevel) -> str:
    return {L: "Low", M: "Moderate", H: "High", S: "Severe", NT: "No Travel"}[level]


def evaluate(sample: HourlyWeather | None, ctx: RiskContext) -> CheckpointRisk:
    if sample is None:
        return UNAVAILABLE
    wind = sample.sustained_wind_mph  # gusts are never classified (A-8)
    wind_base = classify(wind, WIND_BANDS)
    wind_level, rule = wind_base, None
    reasons: list[str] = []
    if wind is not None and wind_base is not None:
        wind_level, rule = apply_load_rules(wind, wind_base, ctx)
        if rule == "L1":
            reasons.append(f"Sustained wind {wind:.1f} mph ≥ 55 mph → No Travel (rule L1)")
        elif rule == "L2":
            reasons.append(
                f"Sustained wind {wind:.1f} mph with cargo {ctx.cargo_weight_lb:,.0f} lb > 30,000 lb → No Travel (rule L2)"
            )
        elif rule == "L3":
            reasons.append(
                f"Sustained wind {wind:.1f} mph with cargo {ctx.cargo_weight_lb:,.0f} lb > 40,000 lb → Severe (rule L3)"
            )
    rain_level = classify(sample.rain_in_per_hr, RAIN_BANDS)
    snow_level = classify(sample.snow_in_per_hr, SNOW_BANDS)

    by_var = {"sustained_wind": wind_level, "rain": rain_level, "snow": snow_level}
    known = {v: lvl for v, lvl in by_var.items() if lvl is not None}
    missing = tuple(v for v in VARIABLES if by_var[v] is None)
    if not known:
        return UNAVAILABLE
    level = max(known.values())  # A-3: highest severity, never a sum
    status = WeatherStatus.COMPLETE if not missing else WeatherStatus.INCOMPLETE
    dominant = tuple(_FACTOR[v] for v, lvl in known.items() if lvl == level)

    if level > L:
        if rain_level == level:
            reasons.append(f"Rain {sample.rain_in_per_hr:.2f} in/hr → {_name(level)}")
        if snow_level == level:
            reasons.append(f"Snow {sample.snow_in_per_hr:.2f} in/hr → {_name(level)}")
        if wind_level == level and rule is None:
            reasons.append(f"Sustained wind {wind:.1f} mph → {_name(level)}")
    for v in missing:
        reasons.append(f"{v.replace('_', ' ').capitalize()} forecast unavailable")

    return CheckpointRisk(
        level=level,
        weather_status=status,
        wind_level=wind_level,
        wind_level_base=wind_base,
        rain_level=rain_level,
        snow_level=snow_level,
        load_rule_applied=rule,
        missing_variables=missing,
        dominant_factors=dominant,
        reasons=tuple(reasons),
    )
