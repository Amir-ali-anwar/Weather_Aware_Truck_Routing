# Business Logic — Weather & Load Risk Engine

> Status: **Approved** (all rules). A-2, A-3, A-5, A-6, A-8, A-9, A-11, A-14, D-015; A-10 & D-011 with clarification; D-014 with modification (§5.2).
> Implementation target: `backend/trips/domain/risk.py`, `aggregation.py` (pure Python, no Django imports)

This document is the single source of truth for how a weather sample becomes a risk level and how levels become route metrics. Every rule here gets a unit test.

---

## 1. Risk Levels

Levels are **ordinal**: they have an order, and comparing them is meaningful.

| Level | Score | Map colour (proposed) |
|---|---|---|
| Low | 0 | green |
| Moderate | 1 | yellow |
| High | 2 | orange |
| Severe | 3 | red |
| No Travel | 4 | dark purple |
| **Weather Unavailable** | — (no score) | grey |

In Python this is an `IntEnum`, so `RiskLevel.SEVERE > RiskLevel.HIGH` and `max(levels)` gives the worst level.

> **React analogy:** like a TypeScript numeric `enum RiskLevel { Low = 0, Moderate = 1, ... }`.

**Weather Unavailable is not part of the ordinal scale** (A-11). It is represented separately (`level = None`, `weather_status = "unavailable"`), so it can never win a `max()`, never be read as Low or No Travel, and never enter an average.

## 2. Inputs

```text
WeatherSample                     # produced by the weather adapter, units already normalized
  sustained_wind_mph: float | None   # A-8: the ONLY wind value used for classification
  gust_mph:           float | None   # A-8: display only, never classified
  rain_in_per_hr:     float | None   # A-9: liquid precipitation intensity in the forecast hour
  snow_in_per_hr:     float | None   # snowfall in the forecast hour, inches
  forecast_time_utc:  datetime

RiskContext
  cargo_weight_lb: float             # D-011: CARGO only, never gross vehicle weight
```

### 2.1 Weight separation (D-011, A-10)

```text
cargo_weight_lb  (user "Load weight", 0 ≤ cargo ≤ 45,000)  ──► RiskContext ──► load rules L1–L3
empty_truck_weight_lb = 35,000 (server setting)
gross_vehicle_weight_lb = empty + cargo                     ──► VehicleProfile ──► truck router only
```

The risk engine's functions accept `RiskContext`, a type with no gross-weight field, so gross weight *cannot* reach the load rules by mistake.

> **A-10 assumption:** 80,000 lb is the assumed maximum **gross** vehicle weight of a standard US 5-axle tractor-trailer; with a 35,000 lb empty truck the maximum cargo is 45,000 lb. This is an assessment assumption, not a universal legal limit.

### 2.2 Units & intensity (A-9)

- Rain risk uses **hourly intensity (in/hr)**: precipitation in the forecast hour. **Never** daily or multi-hour accumulation.
- The **adapter** normalizes units *before* thresholds are applied: it reads the provider's declared units and converts (mm → in ÷ 25.4; cm → in ÷ 2.54). If a unit is unrecognized, the value becomes `None` (missing), never a guess.
- Negative values are clamped to 0 and logged.
- The risk engine assumes inputs are already in mph and in/hr.

### 2.3 Sustained wind (A-8)

- Classification and load rules use **sustained** wind only.
- Gusts are passed through for display and never substitute for sustained wind.
- `sustained_wind_mph is None` ⇒ **wind assessment unavailable** (`wind_level = None`), even if gust data exists. Load rules are not applied (they need sustained wind).

## 3. Threshold Boundary Rules (A-2, approved)

> **Every band is lower-bound inclusive, upper-bound exclusive — `[lower, upper)` — except where the table explicitly writes `≥` or `>` for No Travel.** A threshold value that is the lower bound of a category belongs to that (higher) category.

Confirmed examples: 35 mph → High · 0.25 in/hr → High · 1.00 in/hr → Severe · >1.00 in/hr → No Travel.

### 3.1 Wind — sustained (mph)

| Level | Condition |
|---|---|
| Low | `w < 25` |
| Moderate | `25 ≤ w < 35` |
| High | `35 ≤ w < 45` |
| Severe | `45 ≤ w < 55` |
| No Travel | `w ≥ 55` |

### 3.2 Rain (in/hr)

| Level | Condition |
|---|---|
| Low | `r < 0.10` |
| Moderate | `0.10 ≤ r < 0.25` |
| High | `0.25 ≤ r < 0.50` |
| Severe | `0.50 ≤ r ≤ 1.00` |
| No Travel | `r > 1.00` |

### 3.3 Snow (in/hr)

| Level | Condition |
|---|---|
| Low | `s < 0.5` |
| Moderate | `0.5 ≤ s < 1.0` |
| High | `1.0 ≤ s < 2.0` |
| Severe | `2.0 ≤ s ≤ 3.0` |
| No Travel | `s > 3.0` |

**No rounding of inputs.** Raw floats are classified; rounding is display-only. The API returns unrounded values, and the frontend formatter is threshold-aware (OD-3): wind 1 decimal truncated (54.96 → "54.9", never "55.0"), rain/snow 2 decimals, and values in a No-Travel open interval shown as "> 1.00" / "> 3.0". A displayed value never appears to be in a different band than its level.

### 3.4 Implementation shape (pseudocode — not final code)

```python
WIND_BANDS = [(25, False, LOW), (35, False, MODERATE), (45, False, HIGH), (55, False, SEVERE)]
RAIN_BANDS = [(0.10, False, LOW), (0.25, False, MODERATE), (0.50, False, HIGH), (1.00, True, SEVERE)]
SNOW_BANDS = [(0.5, False, LOW), (1.0, False, MODERATE), (2.0, False, HIGH), (3.0, True, SEVERE)]

def classify(value, bands):
    if value is None:
        return None                     # unavailable, never Low
    for upper, inclusive, level in bands:
        if value < upper or (inclusive and value == upper):
            return level
    return NO_TRAVEL
```

## 4. Load-Based Adjustment (wind only)

| Rule | Sustained wind band | Cargo condition | Result |
|---|---|---|---|
| L1 | `w ≥ 55` | any cargo | No Travel |
| L2 | `45 ≤ w < 55` | `cargo > 30,000 lb` | No Travel |
| L3 | `35 ≤ w < 45` | `cargo > 40,000 lb` | Severe |

- Same wind bands as §3.1, so the rules are mutually exclusive.
- Strictly greater-than: exactly 30,000 / 40,000 lb does **not** escalate.
- Escalate only; never lower a level.
- Wind only, as the assessment states. No invented rules for rain/snow.
- Uses **cargo** weight (D-011). Both L2 and L3 remain reachable within the 0–45,000 lb cargo range.
- Not applied when sustained wind is unavailable (A-8).
- Each application is recorded in `reasons`, e.g. *"Sustained wind 48 mph with cargo 35,000 lb > 30,000 lb → No Travel (rule L2)"*.

| Sustained wind | Cargo | Base | Adjusted | Rule |
|---|---|---|---|---|
| 40 | 40,000 | High | High | L3 needs > 40,000 |
| 40 | 40,001 | High | **Severe** | L3 |
| 44.9 | 45,000 | High | **Severe** | L3 |
| 45 | 30,000 | Severe | Severe | L2 needs > 30,000 |
| 45 | 30,001 | Severe | **No Travel** | L2 |
| 50 | 20,000 | Severe | Severe | — |
| 55 | 0 | No Travel | No Travel | L1 |
| 34.9 | 45,000 | Moderate | Moderate | no rule < 35 |
| None (gust 60) | 45,000 | unavailable | unavailable | A-8: gusts never substitute |

## 5. Combining Conditions at a Checkpoint

### 5.1 Highest severity (A-3, approved)

```text
checkpoint_level = max(wind_level_after_load_rules, rain_level, snow_level)
```

No adding risks together, no cumulative score. The checkpoint records `dominant_factors` (all conditions equal to the max).

### 5.2 Missing data (A-11, D-014 — approved with modification)

Missing weather is **never** treated as Low and **never** as No Travel. A missing parameter has *no* level.

**Known risk vs unknown risk**
- **Known risk** = the highest severity among parameters that were actually forecast.
- **Unknown risk** = whatever a missing parameter might contribute. We never estimate it.
- An incomplete checkpoint's true risk is *the known risk or higher*, because a missing parameter could only raise the maximum. We communicate this with a separate **Incomplete** status, **not** with "At least X" wording.

| Data | `weather_status` | UI shows | In preliminary level miles & average? | Counts as covered? |
|---|---|---|---|---|
| Sustained wind, rain, snow all present | `complete` | `High` | Yes | Yes |
| Some missing | `incomplete` | `Known risk: High` + separate badge `⚠ Incomplete — sustained wind unavailable` | Yes, labelled **preliminary** | **No** → `incomplete_miles` |
| None, or ETA beyond forecast horizon (A-13) | `unavailable` | `Weather Unavailable` | **No** | **No** → `unavailable_miles` |

```text
known = [lvl for lvl in (wind_after_load, rain, snow) if lvl is not None]
level  = max(known) if known else None         # known risk only
status = "complete" if len(known) == 3 else ("incomplete" if known else "unavailable")
```

Ranking criteria are **not** changed by completeness (A-4 stays exactly as approved). Completeness affects only the recommendation **status** and the warnings (§7.4).

### 5.3 Forecast horizon (A-13)

If a checkpoint's ETA is later than the last hour the provider actually returned, the checkpoint is `unavailable`. **No extrapolation**, no copying of the last available hour, no climatology fill.

## 6. Checkpoint Risk Output (conceptual)

```text
CheckpointRisk
  level: RiskLevel | None            # KNOWN risk; None ⇒ Weather Unavailable
  weather_status: "complete" | "incomplete" | "unavailable"
  wind_level, rain_level, snow_level: RiskLevel | None
  wind_level_base: RiskLevel | None  # before load rule
  load_rule_applied: "L1" | "L2" | "L3" | None
  missing_variables: list[str]       # e.g. ["sustained_wind"]
  dominant_factors: list[str]
  reasons: list[str]
```

## 7. Route-Level Statistics

### 7.1 Midpoint distance allocation (A-5, approved)

Each checkpoint represents the nearest portion of the route; boundaries lie halfway between consecutive checkpoints; the first and last portions extend to the route endpoints.

```text
start(0)   = 0
start(i)   = (mile[i-1] + mile[i]) / 2         for i > 0
end(i)     = (mile[i] + mile[i+1]) / 2         for i < last
end(last)  = route_length
owned(i)   = end(i) - start(i)
```

**Guarantees (property-tested)**
1. Every route mile counted exactly once: `end(i) == start(i+1)`.
2. No overlaps, no gaps.
3. `start(0) == 0` and `end(last) == route_length`.
4. `Σ owned(i) == route_length` (tolerance 1e-9).
5. The same `owned(i)` values feed level miles, average risk and coverage, so the metrics are consistent.

Example: route 60 mi, spacing 25 → checkpoints 0, 25, 50, 60 → portions 0–12.5, 12.5–37.5, 37.5–55, 55–60 → 12.5 + 25 + 17.5 + 5 = **60** ✔

### 7.2 Level miles (separate ranking metrics)

```text
no_travel_miles = Σ owned(i) where level(i) == NO_TRAVEL
severe_miles    = Σ owned(i) where level(i) == SEVERE
high_miles      = Σ owned(i) where level(i) == HIGH
moderate_miles, low_miles likewise
unavailable_miles = Σ owned(i) where weather_status == "unavailable"
incomplete_miles  = Σ owned(i) where weather_status == "incomplete"
```

No-Travel, Severe and High miles are kept **separate** (ranking criteria 1–3); they are never folded into the average.

### 7.3 Average risk (A-6, approved)

```text
average_risk = Σ(score(level_i) × owned_i) / Σ owned_i     over checkpoints with a level
               scores: Low 0 · Moderate 1 · High 2 · Severe 3 · No Travel 4
```

- Distance-weighted: a 5-mile end portion doesn't weigh as much as a 25-mile one.
- Unavailable checkpoints are excluded from both numerator and denominator.
- If no checkpoint has a level → `average_risk = None`.

### 7.4 Weather coverage (A-11)

```text
coverage_pct = 100 × Σ owned(i) where weather_status == "complete" / route_length
```

- Displayed per route ("Weather coverage: 92% of miles").
- `coverage_pct < 100` ⇒ warning on the route card and in the summary; metrics labelled **preliminary** (`metrics_preliminary = true`).
- Recommendation is **provisional** whenever any candidate route has coverage < 100% (D-014).
- Precedence: if the best-ranked route has known No-Travel miles → **No Safe Route** warning first, then provisional.

### 7.5 Output

```text
RouteRiskSummary
  miles_by_level: {low, moderate, high, severe, no_travel}
  no_travel_miles, severe_miles, high_miles
  unavailable_miles, incomplete_miles
  coverage_pct
  metrics_preliminary: bool          # True when coverage_pct < 100
  average_risk: float | None
  max_level: RiskLevel | None
  checkpoint_counts_by_status
```

## 8. Heatmap Risk (A-14)

The corridor grid uses **the same classification functions** and the same **cargo** weight for every cell and every forecast hour `h ∈ 0..48` (hour 0 = departure). Each cell-hour is one of six categories: Low, Moderate, High, Severe, No Travel, **Weather Unavailable** (encoded as score `-1`). Cells beyond the forecast horizon are Unavailable. A cell-hour with some parameters missing shows its known risk colour; cell-level incompleteness is not separately rendered, to keep six categories. It **is exposed** in the API per cell and hour (`c0…c48`, API v1.0 / C-8) and counted in the response `stats`. Rendering: grid cells with exact category colours (D-007 v2, approved).

## 9. Testing Checklist

- Every band edge (and ±ε) for wind/rain/snow, including the approved examples.
- All load-rule examples in §4, including the gust-only row.
- Cargo vs gross separation: risk engine output is unchanged when the empty-truck setting changes.
- Unit normalization: mm/cm inputs → in; unknown unit → missing.
- Max combination, ties, dominant factors.
- Missing-data table (§5.2): known risk computed from available parameters only; status complete/incomplete/unavailable; missing never yields Low or No Travel. Horizon cut-off (§5.3).
- Allocation properties (§7.1) for 2, 3 and many checkpoints and uneven final spacing.
- Weighted average vs hand calculation; Unavailable excluded.
- Coverage % with mixed statuses.
