# Architectural Decisions Log

Status values:
- **Approved**: approved by the project owner as written.
- **Approved with clarification**: approved, with the owner's clarification incorporated (shown as *Conditional* in summaries).
- **Pending**: presented for review; **not final**; no code depends on it until approved.
- **Superseded**: replaced by a later decision.

---

## 1. Decision Summary

### 1.1 Approved

| ID | Decision | Date |
|---|---|---|
| A-1 | Checkpoint spacing user-selectable 10 / 25 / 50 mi, default 25; never auto-selected | 2026-11-25 |
| A-2 | Bands are `[lower, upper)`; a category's lower-bound value belongs to that category; Severe/No-Travel edge per table `≥`/`>` | 2026-11-25 |
| A-3 | Checkpoint risk = highest of wind (after load rules), rain, snow; no summing | 2026-11-25 |
| A-4 | Ranking: No-Travel mi → Severe mi → High mi → average risk → travel time | 2026-11-25 |
| A-5 | Midpoint distance allocation of route miles to checkpoints | 2026-11-25 |
| A-6 | Distance-weighted average risk, scores Low 0 … No Travel 4 | 2026-11-25 |
| A-7 | Forecast slider hour 0 = selected departure; covers departure → +48 h | 2026-11-25 |
| A-8 | Sustained wind for classification; gusts display-only; missing sustained wind ⇒ wind assessment unavailable | 2026-11-25 |
| A-9 | Hourly precipitation intensity (in/hr), units normalized; never daily accumulation | 2026-11-25 |
| A-11 | Missing weather is never Low or No Travel; "Weather Unavailable", coverage %, warnings, provisional recommendation | 2026-11-25 |
| A-14 | Risk-level heatmap with 6 categories (Low … No Travel + Weather Unavailable), hours relative to departure | 2026-11-25 |
| A-15 | Address search restricted to the United States, communicated in the UI | 2026-11-25 |
| D-005 | Provider alternatives only, normalized and de-duplicated; no synthetic routes; notice if < 3 | 2026-11-25 |
| D-012 | Duplicate route ⇔ ≥ 90% of the shorter route lies within ~100 m of the other | 2026-11-25 |

### 1.2 Approved with clarification (conditional)

| ID | Decision | Clarification |
|---|---|---|
| A-10 | Weight limits | 80,000 lb = assumed **max gross vehicle weight**; configurable empty-truck weight 35,000 lb ⇒ **default max cargo 45,000 lb**. An assessment assumption based on a standard US configuration, not a universal legal limit. |
| A-13 | Departure window | Scheduling up to **7 days** ahead is allowed, but this is **separate from forecast availability**. Weather is never invented or extrapolated beyond the provider's horizon. |
| D-011 | Truck weight | **Total vehicle weight = empty-truck weight + cargo weight**, sent to the truck router. **Cargo weight alone** feeds the weather load-risk rules. Kept as separate values throughout. |

### 1.3 Architecture decisions — approved (third review, 2026-11-25)

| ID | Decision | Owner's note incorporated |
|---|---|---|
| A-12 / D-003b | **HERE Routing API v8 (truck mode)** is the routing provider | **No automatic fallback to car routing.** Routing failures and the absence of truck-valid routes are reported clearly. Truck dimensions are **configurable assessment assumptions**, not verified specifications. |
| D-001 | Stateless backend owns all business logic | Each plan request is processed independently; no server-side session or plan storage. Short-lived caching only if justified. |
| D-002 | Layered Django architecture with pure domain modules | Weather classification, risk aggregation and ranking must be independently testable, separate from views, serializers and integrations. |
| D-003a | Mapbox GL JS (map) + Mapbox Geocoding (US) | Used independently of the HERE integration. |
| D-004 | Open-Meteo hourly forecasts | Respect actual forecast availability; never invent or extrapolate. |
| D-006 | Separate `/trips/plan` and `/trips/heatmap` endpoints | Grid data is loaded once; the 0–48 h slider updates the map locally with no network requests. |
| D-007 v2 | Grid-cell heatmap with exact category colours | No density-based rendering. |
| D-008 | No database | Stateless architecture and its implications are recorded in the D-008 review record (§5) and SYSTEM_ARCHITECTURE §10. |
| D-009 | TanStack Query (server state) · Zustand (transient UI state) · React Hook Form (forms) · Zod (validation) | Avoid duplicating state: server data lives only in the Query cache; Zustand holds only UI state. |
| D-015 | Cargo weight 0–45,000 lb; 0 is valid | Separate fields and types for cargo, empty-truck and gross weight. Router ← gross; risk engine ← cargo. |

### 1.4 Approved with modification (third review)

| ID | Decision | Modification |
|---|---|---|
| D-014 | Partially missing weather | **No "At least High" wording.** The checkpoint is marked **Incomplete**, and the **known risk** (max of available parameters) is shown *separately* from the incomplete status. Incomplete miles tracked independently. Known values feed **preliminary** risk-mile metrics. Ranking criteria are unchanged. See §6. |

### 1.4b Backend architecture — approved (2026-11-25)

[BACKEND_ARCHITECTURE.md](BACKEND_ARCHITECTURE.md) and proposals **BA-1 … BA-12** approved, with owner clarifications:

| ID | Clarification |
|---|---|
| BA-7 | Timeouts/retries are initial configurable defaults; retry transient failures only, never auth (401/403), validation (400/422) or rate-limit (429); respect provider retry guidance |
| BA-8 | Batch size and concurrency are initial configurable values within Open-Meteo's **verified** limits (V-11) |
| BA-9 | Heatmap coverage never silently truncated: documented coarser cell size + explicit notice, or `422 HEATMAP_AREA_TOO_LARGE` |
| BA-12 | Duration scaling only with valid route-level duration **and** reliable segment timing; segment durations never fabricated; otherwise route discard (`timing_unavailable`), and if none remain `502 ROUTE_TIMING_UNAVAILABLE` |

HERE-specific items in that document remain **unverified (⚠ T2.00)**.

### 1.4c Backend implementation architecture — approved (2026-11-25)

[BACKEND_IMPLEMENTATION_ARCHITECTURE.md](BACKEND_IMPLEMENTATION_ARCHITECTURE.md) rev. 2 and **BIA-1 … BIA-19** approved with the wording in its §17:

| ID | Summary |
|---|---|
| BIA-1 | Adapter labels provider notices; `domain.route_validation` discards restriction violations of **any severity**, matched by verified code (revised by D-017) |
| BIA-2 | `domain/vehicle.py` alone derives gross = empty + cargo and builds the three weight types |
| BIA-3 | `Clock` Protocol + monotonic `Deadline` in `domain/types.py`; `SystemClock` in `services/clock.py`; budgets 25 s (plan) / 20 s (heatmap), configurable |
| BIA-4 | Container built lazily per worker (lock + pid guard); idempotent shutdown via gunicorn `worker_exit` + `atexit`; test override/reset |
| BIA-5 | Nearest forecast hour; exact half-hour → later hour; fetch windows end at the ceiling hour |
| BIA-6 | `WEATHER_SNAP_DEG` 0.1° (revisit after V-12) |
| BIA-7 | `RouteSection`s + flat per-segment arrays (`None` = missing timing) |
| BIA-8 | Route IDs r1–r3 / names A–C in provider order after filtering and dedup |
| BIA-9 | Presenters: miles/average via the ranking quantization functions; weather values unrounded; display geometry simplified at 15 m |
| BIA-10 | Heatmap input pipeline: 1 MiB body, 1–3 polylines, 200k chars each, strict decode, ≤ 20k points, US region boxes |
| BIA-11 | `trips/observability.py`; masked `Secret`; request ID propagated to executor threads |
| BIA-12 | Provider DTOs private to adapters |
| BIA-13 | Contract tests with JSON Schemas (`jsonschema` dev dependency, installed only with approval in T3.02) |
| BIA-14 | Integration tests with respx-stubbed HTTP |
| BIA-15 | `HEATMAP_BUFFER_MI` 20 |
| BIA-16 | Same-location check in `TripPlanner` |
| BIA-17 | `api/` may import only domain `types`, `vehicle`, `polyline6`, `us_regions`, `geometry` |
| BIA-18 | Strict pure-Python polyline6 codec in `domain/polyline6.py` |
| BIA-19 | One gunicorn `gthread` worker × 8 threads per instance; DRF in-memory throttles; `TRUSTED_PROXY_COUNT` |

### 1.4d T2.00-driven revisions (approved 2026-11-26)

Evidence: [T2.00 findings](tasks/T2.00-here-routing-verification.md#findings-executed-2026-11-26), artifacts in `docs/tasks/T2.00-artifacts/`.

| ID | Decision | Rationale (evidence) | Revises |
|---|---|---|---|
| **D-016** | HERE per-segment timing comes **only** from **speed spans**: request `spans=length,duration,dynamicSpeedInfo` and use each span's `duration` (seconds; includes `turnTime`; speeds in m/s). Validate coverage (offset 0, increasing, full length), finite ≥ 0, and sum within 5% of `summary.duration`. Time inside a span is interpolated by length (HERE's constant-speed unit). **Turn-by-turn `actions` are never used for ETAs.** If speed-span timing is missing or invalid → route discarded (`timing_unavailable`); none left → `502 ROUTE_TIMING_UNAVAILABLE`. Never fabricated or distributed from the route total (BA-12) | F-3: `spans=length,duration` returns one span per route (no breakdown); actions span up to ~356 mi. F-12 (R-4b): 738/955/878 speed spans for 3 alternatives, durations sum to the total at 0.000%; span.duration ≈ length/trafficSpeed + turnTime (≤ 5.4 s per span) | BA-12's provisional "spans → speed spans → actions" source chain |
| **D-017** | Truck-restriction violations are identified by an **explicit list of verified notice codes**, **regardless of severity** (`info`, `warning`, `critical`): `violatedAdminWideVehicleRestriction` (observed), `violatedVehicleRestriction` (documented by HERE). A matching route is invalid and discarded (`TRUCK_ROUTE_DISCARDED`, reason `restriction_violation`); if all are discarded → `422 NO_TRUCK_VALID_ROUTE`. `422 NO_TRUCK_ROUTE` stays reserved for HERE returning **no routes** (HTTP 200, `routes: []`, `noRouteFound`). No broad pattern matching; unknown codes are logged, not discarded; new codes are added only with evidence and approval | F-6: R-6 (height 500 cm) returned 2 routes, each with `violatedAdminWideVehicleRestriction` at severity **`info`** (NY 413 cm limit). Under the previous "critical only" rule they would have been shown. F-7: no-route behaviour | A-12 failure table row and BIA-1 ("critical restriction-violation notice") |

**Open decisions resolved:**

| ID | Decision |
|---|---|
| OD-1 | Same location = straight-line distance **< 1 mile → 422 `SAME_LOCATION`** (previously only an assumption; now a decided rule) |
| OD-2 | US **bounding boxes** (contiguous US, Alaska, Hawaii) for all points and endpoints on `/trips/heatmap` **and** `/trips/plan`; border-dipping routes inside the boxes allowed (A-15); contiguous ↔ Alaska transits rejected (400) |
| OD-3 | API returns **unrounded** weather values; the frontend formatter is **threshold-aware** (wind 1 dp truncated; rain/snow 2 dp; No-Travel open-interval values shown as `> 1.00` / `> 3.0`). **Supersedes the A-2 "truncate to one decimal" display note** |
| OD-4 | Ranking-key quantization: decimal half-up, identical in key and presenters |
| OD-5 | Heatmap with no weather at all → 503 `WEATHER_PROVIDER_UNAVAILABLE`. **Clarified (T2.01 rev. 3 §7.5, 2026-11-27):** "no weather at all" = **zero usable cell-hours** across the grid and all 49 hours, whatever the cause (all requests failed after retry, no usable values, or horizon before `hours[0]`). A short horizon with ≥ 1 usable cell-hour → `200` with unavailable frames + `FORECAST_HORIZON_REACHED` |
| OD-6 | Rate limiting beyond one process/instance deferred (no Redis/proxy now) |

### 1.4e API contract v1.0 — approved (T2.01 rev. 3, 2026-11-26/27)

[API_CONTRACTS.md](API_CONTRACTS.md) v1.0 is authoritative. Decisions C-1 … C-14 ([T2.01 §9](tasks/T2.01-api-contracts.md)):

| ID | Decision |
|---|---|
| C-1 | `routes[].provider_index` removed from the public contract (internal tie-break only) |
| C-2 | Plan response echoes `request.origin` / `destination` |
| C-3 | `checkpoints[].weather` always an object; values nullable |
| C-4 | Notices: `severity` `info`/`warning`, `details` object, per-endpoint catalogue, unknown codes tolerated |
| C-5 | `VALIDATION_ERROR.details.fields` with dotted/indexed paths; cross-field under `"_"` |
| C-6 | `request_id` in errors; CORS exposes `X-Request-ID`, `Retry-After` |
| C-7 | `RATE_LIMITED.details.retry_after_s` |
| C-8 | Heatmap: 49 backend-generated hours; per-cell `r0…r48` + `c0…c48`; frames past the actual horizon −1/false, never fabricated |
| C-9 | `routes[].label` nullable, backend-formatted |
| C-10 | Numeric rules, formulas and invariant (Σ level miles + unavailable = length); decimal half-up |
| C-11 | Unknown request fields (body, nested, query) → 400 `"Unknown field."` |
| C-12 | `/api/v1` changes additive only |
| C-13 | `details` for `SAME_LOCATION`, `NO_TRUCK_VALID_ROUTE`, `ROUTE_TIMING_UNAVAILABLE` |
| C-14 | v1.0 supersedes draft v0.1, with changelog |

### 1.5 Pending

None. All Phase 0–1 decisions are resolved. Open *verification* items are listed in §7.

### 1.6 Superseded

| ID | Was | Replaced by |
|---|---|---|
| D-005 (v1) | Via-waypoint offset fallback to force 3 routes | D-005 (v2) |
| D-007 (v1) | Mapbox `heatmap` layer weighted by risk | D-007 (v2) |
| A-12 fallback | "Mapbox Directions as fallback router" | Removed: no automatic car-routing fallback |
| D-014 (proposal) | "At least X" display | D-014 (modified) |
| A-2 display note | "Display truncates to one decimal" | OD-3: threshold-aware frontend formatting of unrounded API values |

---

## 2. Approved Decisions

### A-1 — Checkpoint spacing
**Final interpretation.** Required form control with exactly 10 / 25 / 50 mi; default 25. Never derived from trip length.
**Why.** The most literal reading of the brief. The feature is visible, and the user controls the detail-vs-speed trade-off.
**Impact.** `checkpoint_spacing_mi` is a required enum `{10, 25, 50}` in both the DRF serializer and the zod schema. The domain function takes spacing as a parameter with no hidden default. Changing spacing triggers a new plan request (backend caching deferred per D-001).
**Edge cases.** Route shorter than spacing → origin + destination only. Length an exact multiple → destination not duplicated. 10 mi on ~2,800 mi → ~281 checkpoints per route (performance test case).

### A-2 — Threshold boundaries
**Final interpretation.** `[lower, upper)` bands. 35 mph → High · 0.25 in/hr → High · 1.00 in/hr → Severe · >1.00 → No Travel · 55 mph → No Travel · 3.0 in/hr snow → Severe.
**Why.** Weather values are continuous; a single half-open rule closes the table's gaps (34→35) and resolves its shared edges (0.25).
**Impact.** Bands stored as data; raw floats classified without rounding. ~~Display formatting truncates to one decimal (54.96 → "54.9")~~ *Superseded by OD-3 (2026-11-25):* the API returns unrounded values, and the frontend formatter is threshold-aware (wind 1 dp truncated, e.g. 54.96 → "54.9"; rain/snow 2 dp; values in a No-Travel open interval shown as "> 1.00" / "> 3.0"), so a displayed value never appears to be in a different band than its level.
**Edge cases.** Every edge value and ±ε neighbours are tested.

### A-3 — Multiple conditions
**Final interpretation.** `level = max(wind_after_load, rain, snow)`; no addition, no cumulative score.
**Impact.** `RiskLevel` is an `IntEnum`; output lists `dominant_factors`.
**Edge cases.** Ties list several factors; missing variables → D-014.

### A-4 — Ranking order
**Final interpretation.** 1) fewest No-Travel miles 2) fewest Severe 3) fewest High 4) lowest average risk 5) shortest time; deterministic provider-order tie-break. With zero No-Travel miles everywhere, identical to the assessment.
**Impact.** See [ROUTE_RECOMMENDATION.md](ROUTE_RECOMMENDATION.md).

### A-5 — Midpoint distance allocation
**Final interpretation.** Each checkpoint represents the nearest portion of the route. The boundary between consecutive checkpoints is placed halfway between their mile markers. The first checkpoint's portion starts at mile 0, and the last checkpoint's portion ends at the route's final mile.
**Why.** Each sample is the best available estimate for the road nearest to it. Halfway boundaries are unbiased: no checkpoint "reaches" further forward than backward.
**Guarantees (each is a unit-test property).**
1. Every route mile is counted **exactly once**: portions are contiguous, `end(i) == start(i+1)`.
2. **No overlap**, and no gap.
3. First portion starts at 0; last portion ends at route length.
4. `Σ owned_miles == route_length` (within 1e-9).
5. Risk miles per level are sums of owned miles. The same allocation feeds level miles, average risk and coverage, so all three are consistent.
**Edge cases.** Single checkpoint (impossible: origin and destination always exist) · two checkpoints (each owns half) · uneven last spacing (e.g. 60 mi at 25 → portions 12.5 / 25 / 17.5 / 5).

### A-6 — Average risk
**Final interpretation.** `avg = Σ(score_i × owned_miles_i) / Σ owned_miles_i` with Low 0, Moderate 1, High 2, Severe 3, No Travel 4, over checkpoints that have a level (see D-014 for incomplete ones). No-Travel, Severe and High miles remain **separate** ranking metrics (criteria 1–3); the average is only criterion 4.
**Why.** Weighting by miles keeps the average consistent with the mile-based criteria; a 5-mile stub doesn't count as much as a 25-mile portion.

### A-7 — Forecast slider
**Final interpretation.** 49 hourly positions, `h ∈ 0..48`; hour 0 = selected departure; frame `h` uses the forecast hour nearest to departure + `h`.
**Edge cases.** Trip > 48 h (checkpoints beyond +48 h still evaluated, heatmap stops at +48 h). Frames beyond the provider horizon → Weather Unavailable (A-13). DST shifts handled by computing labels from UTC.

### A-8 — Sustained wind
**Final interpretation.** Wind classification and load rules use **sustained wind speed** (Open-Meteo `wind_speed_10m`). Gusts (`wind_gusts_10m`) are shown as supplementary information only and **never substitute** for sustained wind. If sustained wind is missing, the **wind assessment is unavailable** (`wind_level = None`, `wind_status = "unavailable"`). Load rules cannot be applied without sustained wind.
**Why.** The assessment's wind thresholds don't mention gusts; using gusts would silently change the rules.
**Edge cases.** Gust present but sustained missing → wind unavailable (gust still displayed). Gust ≥ 55 mph with sustained 30 → wind Moderate; the gust is shown in the popup but not classified.

### A-9 — Rain intensity
**Final interpretation.** Rain risk uses **hourly precipitation intensity in in/hr**: the liquid precipitation (rain + showers) in the forecast hour. Daily or multi-hour accumulations are **never** used. The provider adapter **normalizes units before thresholds are applied**: it reads the provider's declared units (`hourly_units`) and converts (e.g. mm → in ÷ 25.4; cm snow → in ÷ 2.54). If a unit is unrecognized, the adapter treats the value as missing rather than guessing.
**Why.** Thresholds are per hour; accumulated totals would grossly over-classify.
**Edge cases.** Provider returns mm despite the inch request → converted. Unknown unit string → value missing → D-014 / A-11 path. Negative values → clamped to 0 and logged.

### A-11 — Missing weather
**Final interpretation.** Missing weather is **never** treated as Low risk or as No Travel.
- Checkpoints with no usable weather are labelled **Weather Unavailable** (grey on map and in the legend).
- Each route tracks **weather coverage**: the percentage of route miles whose checkpoint has complete weather (A-5 allocation).
- The UI displays the coverage % per route and a **warning** whenever coverage < 100%.
- The recommendation is marked **provisional** when critical weather information is missing (trigger defined in D-014).
- The UI **never** describes a route as safe when its weather is incomplete (no "safe"/"clear" wording; "Lowest known risk" instead).
**Impact.** New response fields `coverage_pct`, `unavailable_miles`, `incomplete_miles`; recommendation status `provisional`; UI warning components.

### A-14 — Risk-level heatmap
**Final interpretation.** The corridor heatmap shows **categorical risk levels**: Low · Moderate · High · Severe · No Travel · **Weather Unavailable**. Computed with the same engine and cargo weight as checkpoints. Slider hour `h` = departure + `h`.
**Technical consequence.** A density heatmap can't faithfully show categories or "Unavailable" (resolved by D-007 v2, approved: grid cells).

### A-15 — US-only address search
**Final interpretation.** Geocoding/autocomplete restricted to the United States (`country=us`). The UI states this in the input helper text ("US addresses only") and in the empty-results message.
**Why.** Thresholds and weights are imperial and US-trucking based; it also reduces ambiguous matches.
**Edge cases.** Non-US query → no suggestions + "Only US locations are supported." Coordinates near borders (e.g. a route dipping into Canada between US points) are allowed; only search is restricted.

### D-005 — Route alternatives
**Final interpretation.** One provider request for primary + up to 2 alternatives → normalize → de-duplicate (D-012) → show 1–3 routes; `FEWER_ROUTES_AVAILABLE` notice when < 3. No synthetic routes.
**Trade-off.** Every route shown is genuinely proposed by the routing engine, at the cost of sometimes showing fewer than 3.

### D-012 — Route de-duplication
**Final interpretation.** Routes A and B are duplicates if **≥ 90% of the shorter route's length lies within ~100 m of the other route**. The duplicate that the provider ranked lower is dropped.

**Geometry comparison approach**
1. Take the shorter route S and the other route L (both as lat/lon polylines, already decoded).
2. Sample S at a fixed interval (~0.25 mi ≈ 400 m), giving points `p_k`. Each sample represents an equal length of S.
3. For each `p_k`, compute the minimum distance to L: point-to-segment distance using a local **equirectangular projection** (accurate to well under 1% at 100 m scales).
4. To avoid O(n·m) cost, first index L's segments in a simple **grid bucket** (~0.01° cells) and check only nearby buckets.
5. `overlap = (#samples within 100 m) / (#samples)`. Duplicate if `overlap ≥ 0.90`.
6. Compare every pair (≤ 3 routes ⇒ ≤ 3 pairs).

**Limitations (documented, accepted)**
- **Asymmetry:** the ratio is relative to the shorter route. A longer route that shares 90%+ of a short route but adds a long detour elsewhere counts as a duplicate. On long trips 10% can be tens of miles of genuine difference. *(Possible future refinement: require overlap in both directions.)*
- **Parallel roads within 100 m** (frontage roads, collector-distributor lanes) may look identical.
- **Divided highways with wide medians** (>100 m) only matter if two routes use opposite carriageways, which doesn't happen for same-direction routes.
- **Sampling interval** means divergences shorter than ~0.25 mi aren't detected; these are irrelevant at route-comparison scale.
- Threshold values (90% / 100 m) are heuristics, not standards; they are constants in one place.

---

## 3. Approved with Clarification

### A-10 — Weight limits
**Final interpretation.**
- `MAX_GROSS_VEHICLE_WEIGHT_LB = 80,000` (server setting): the assumed maximum **gross vehicle weight**.
- `EMPTY_TRUCK_WEIGHT_LB = 35,000` (server setting, configurable).
- `MAX_CARGO_WEIGHT_LB = MAX_GROSS − EMPTY = 45,000` (derived, not separately configured).
- The form's "Load weight" field is **cargo weight**, validated `≤ 45,000 lb` (lower bound: D-015).
**Disclaimer (README + UI helper text):** *"Weight limits are an assessment assumption based on a standard US 5-axle tractor-trailer (80,000 lb gross, ~35,000 lb empty). They are not a universal legal limit; actual limits vary by permits, axle configuration and state."*
**Why.** Load rules are about cargo; truck routers need gross weight; one derived limit keeps both consistent.
**Impact.** Both load rules stay reachable within the range (L2 > 30,000; L3 > 40,000 ≤ 45,000). Frontend mirrors the 45,000 limit as a constant; backend validation is authoritative (`400` with a clear message if exceeded).
**Edge cases.** 45,000 accepted; 45,000.1 rejected. If `EMPTY_TRUCK_WEIGHT_LB` is reconfigured, the cargo max changes automatically, and the frontend constant must be updated too (documented in `.env.example`).

### A-13 — Departure window vs forecast availability
**Final interpretation.** Two **separate** concepts:

| Concept | Rule | Owner |
|---|---|---|
| **Departure scheduling window** | `now − 15 min ≤ departure ≤ now + 7 days` (input validation) | Serializer |
| **Forecast availability horizon** | The last hour for which the weather provider actually returned data (Open-Meteo: requested up to its maximum, currently ~16 days) | Weather adapter |

Any checkpoint ETA or heatmap frame after the forecast horizon is **Weather Unavailable**. It is never extrapolated, never copied from the last available hour, and never filled from climatology.
**Impact.** The adapter returns the actual last available timestamp; the service compares each ETA/frame to it. The UI explains "Forecast not yet available for this time" in popups.
**Edge cases.** Departure +7 days with a 3-day trip and 48 h slider: normally within Open-Meteo's horizon, but if the provider returns fewer days, the tail becomes Unavailable automatically. Departure in the 15-minute grace window → hour 0 may be slightly in the past; still valid.

### D-011 — Truck weight separation
**Final interpretation.**

```text
cargo_weight_lb      (user input, "Load weight")  ──► risk engine load rules (L1–L3)
empty_truck_weight_lb (server setting, 35,000)
gross_vehicle_weight_lb = empty + cargo            ──► truck routing provider only
```

- Domain types keep these separate: `RiskContext(cargo_weight_lb)` vs `VehicleProfile(gross_weight_lb, height, width, length, …)`. The risk engine **cannot** receive gross weight because its function signature only accepts `RiskContext`.
- Units: the routing adapter converts lb → kg (or tonnes) at the boundary.
- Default dimensions for the truck router (13 ft 6 in high, 8 ft 6 in wide, ~70 ft long) are **configurable assessment assumptions** typical of a US tractor-trailer, **not verified vehicle specifications**. They are server settings sent to HERE (A-12).
- Three separate fields and types (D-015): `cargo_weight_lb` (input) · `empty_truck_weight_lb` (setting) · `gross_vehicle_weight_lb` (derived).
- The response echoes both values (`cargo_weight_lb`, `gross_vehicle_weight_lb`) so the UI can show "Cargo 38,000 lb · Gross 73,000 lb (assumed empty truck 35,000 lb)".
**Edge cases.** Cargo 0 → gross 35,000. Changing cargo may change HERE's routes, so a cargo change always re-requests routes.

---

## 4. A-12 — Routing Provider (Approved)

**Final decision.** **HERE Routing API v8, truck mode**, is the only routing provider. **Mapbox** is used for map rendering and US geocoding, independently of HERE. Comparison record: [THIRD_PARTY_INTEGRATIONS.md §2](THIRD_PARTY_INTEGRATIONS.md).

**Why.** It is the only compared option that is fully truck-aware (gross weight, dimensions, truck speeds) *and* exposes per-segment data for accurate checkpoint ETAs. Truck speeds directly affect which forecast hour each checkpoint uses.

**No automatic car-routing fallback.** If HERE fails, the plan fails with a clear error. A car route presented to a truck driver could be illegal (low bridges, weight limits), which is worse than no answer.

| Situation | Behaviour | API result |
|---|---|---|
| HERE unreachable / timeout / 5xx (after 1 retry) | Plan fails; message "Truck routing service is unavailable. Please try again." | `503 ROUTING_PROVIDER_UNAVAILABLE` |
| HERE auth / quota error | Plan fails; logged server-side; generic message to the user | `503 ROUTING_PROVIDER_UNAVAILABLE` |
| HERE returns no route | "No truck route found between these locations." | `422 NO_TRUCK_ROUTE` |
| A route carries a verified restriction-violation notice code (`violatedAdminWideVehicleRestriction`, `violatedVehicleRestriction`), **any severity** (D-017) | That route is **discarded** and never shown as truck-valid | `notices: TRUCK_ROUTE_DISCARDED` |
| All routes discarded for violations | "No truck-valid route found for this vehicle's weight/dimensions." | `422 NO_TRUCK_VALID_ROUTE` |

**Dimensions.** Height 13 ft 6 in, width 8 ft 6 in, length ~70 ft (and axle count, if verified as useful in T2.00) are **configurable assessment assumptions**, not verified specifications of any real vehicle. They are documented as such in the README and settings.

**Verification.** Exact parameter names, units, alternatives limit, span attributes and notice codes are confirmed in **T2.00** before implementation.

---

## 5. D-001 to D-009 — Review Record (all Approved 2026-11-25)

> Packets kept as the decision record. Owner's notes from the approval are in §1.3 and take precedence over the text below.

### D-001 — Stateless backend owns all business logic

1. **Problem.** Risk classification, aggregation and ranking must produce one consistent answer across checkpoint popups, route cards, recommendation and heatmap. API keys must stay secret.
2. **Proposed solution.** The Django API performs *all* business computation and returns final levels, metrics and the recommendation. The React app only renders. The backend keeps no per-user state between requests (no sessions/DB rows); provider responses are cached.
3. **Alternatives.** (a) Frontend computes risk from raw weather the backend proxies. (b) Hybrid: backend ranks, frontend classifies heatmap cells. (c) Stateful backend that stores a plan and returns a `plan_id`.
4. **Pros / cons.** + Single tested implementation of graded rules; + keys server-side; + frontend simpler. − Every input change (e.g. cargo weight) requires a round-trip. − Rules duplicated nowhere, so the frontend can't preview changes offline (not needed).
5. **Technical implications.** The response must carry everything the UI shows (levels, reasons, coverage). The heatmap endpoint receives route geometry back from the client (see D-006), since the server stores nothing. **Owner's note: no caching in the baseline.** A short-lived cache may be added in Phase 6 if justified. If so, Django's in-memory cache is per process (each gunicorn worker has its own), and Redis is a drop-in setting change.
6. **Cost & complexity.** Low. No database, no session store; scales horizontally.
7. **Recommendation.** Approve.

### D-002 — Layered backend with a pure domain layer

1. **Problem.** Business logic (40% of the grade) must be easy to test and explain, and the routing provider is still undecided.
2. **Proposed solution.** `api/` (DRF views + serializers) → `services/` (orchestration) → `domain/` (pure functions + dataclasses, no Django/HTTP) → `providers/` (one adapter per external API behind a `typing.Protocol`).
3. **Alternatives.** (a) "Fat views": all logic inside DRF views. (b) Model-centric Django (logic on models), which doesn't fit since we have no models. (c) Several Django apps (`routing`, `weather`, `risk`).
4. **Pros / cons.** + Domain tests run in milliseconds without mocks; + provider swap touches one file (makes A-12 low-risk); + each layer maps to a clear interview explanation. − More files and indirection than a fat view; − contributors must respect the boundaries.
5. **Technical implications.** Dataclasses are the internal contract; serializers translate at the edge. Services receive providers via constructor arguments (simple dependency injection), so tests pass fakes.
6. **Cost & complexity.** Low–medium: a few extra modules; no extra dependencies.
7. **Recommendation.** Approve.

### D-003a — Mapbox GL JS for map display + Mapbox Geocoding

1. **Problem.** We need a performant interactive map (routes, hundreds of checkpoints, a 49-frame heatmap) and US address autocomplete.
2. **Proposed solution.** Mapbox GL JS via `react-map-gl` for rendering; Mapbox Geocoding (`country=us`) via a backend proxy.
3. **Alternatives.** (a) MapLibre GL JS (open-source fork, same API) + free OSM tiles, with geocoding from another vendor. (b) Leaflet. (c) HERE Maps API for JS (if HERE routing is chosen). (d) Google Maps JS.
4. **Pros / cons.** + WebGL, data-driven paint expressions (needed for instant slider updates); + mature React wrapper; + one account for map + geocoding. − Vendor token required; − usage-based pricing beyond free tier; − geocoding terms restrict permanent storage (we don't store).
5. **Technical implications.** Public token in the frontend (restricted by URL); geocoding token server-side. If Mapbox becomes a problem, MapLibre is API-compatible, so the switch is mostly configuration.
6. **Cost & complexity.** Free tier (≈50k map loads/month, ≈100k geocoding requests/month, *verify*) covers the assessment. Low complexity.
7. **Recommendation.** Approve, with MapLibre noted as fallback.

### D-004 — Open-Meteo for weather forecasts

1. **Problem.** We need hourly forecasts (wind mph, rain in/hr, snow in/hr) at hundreds of points, up to ~10 days ahead, with no data invented.
2. **Proposed solution.** Open-Meteo Forecast API: hourly `wind_speed_10m`, `wind_gusts_10m`, `rain`, `showers`, `snowfall`, with imperial units; batched multi-location requests; cached.
3. **Alternatives.** (a) **NOAA/NWS api.weather.gov** (US-only, free, official): one gridpoint per call with a two-step lookup; quantitative precipitation is typically in multi-hour periods, which conflicts with A-9's hourly intensity. (b) OpenWeatherMap (hourly limited to 48 h on free tier, one location per call). (c) Tomorrow.io / Visual Crossing (tight free quotas, keys).
4. **Pros / cons.** + Free, keyless; + hourly to ~16 days; + native mph/inch; + many locations per call. − Free tier is non-commercial; − rate limits require batching/caching; − third-party aggregation of national models (fine for an assessment).
5. **Technical implications.** Adapter chunks ~50–100 coordinates per request, runs chunks in a small thread pool, reads `hourly_units` for normalization (A-9), and reports the actual horizon (A-13).
6. **Cost & complexity.** Free. Low–medium (batching + normalization).
7. **Recommendation.** Approve.

### D-006 — Two endpoints: `/trips/plan` and `/trips/heatmap`

1. **Problem.** The heatmap (hundreds of grid points × 49 hours) is heavier than the route plan; waiting for both delays the main answer.
2. **Proposed solution.** `POST /trips/plan` returns routes, checkpoints, risk and recommendation. The frontend then calls `POST /trips/heatmap` with the simplified route geometries, departure and cargo weight.
3. **Alternatives.** (a) One combined endpoint. (b) Plan endpoint stores routes in cache and returns `plan_id`; heatmap fetched by `GET /heatmap?plan_id=`. (c) Streaming response (SSE).
4. **Pros / cons.** + Routes appear sooner; + a heatmap failure doesn't block the recommendation; + each endpoint is simpler. − Two requests; − the client re-sends geometry (a few KB to ~100 KB after simplification).
5. **Technical implications.** The heatmap request body is validated like any other input (max points, US bounds). Without a backend cache (D-001) the heatmap fetches its own grid forecasts, which are mostly different points from the checkpoints anyway. The frontend loads all 49 frames once; the slider never triggers requests.
6. **Cost & complexity.** Low. Option (b) is a good upgrade if payloads become large.
7. **Recommendation.** Approve (stateless variant).

### D-007 (v2) — Heatmap data & rendering *(revised for A-14)*

1. **Problem.** A-14 requires a heatmap of **six discrete categories**, including **Weather Unavailable**, across 49 hourly frames, and the slider must stay smooth. Mapbox's `heatmap` layer colours by **point density**: overlapping points add up and can display "Severe" where only several Moderate points overlap. It also can't draw an "Unavailable" category (weight 0 = invisible). So the v1 plan would misrepresent the data.
2. **Proposed solution.** A **categorical risk grid**: the backend returns corridor grid **cells** (small polygons, ~0.15°, roughly 10 × 7 mi) as GeoJSON with flat properties `r0 … r48` (score 0–4, or −1 for Unavailable). The frontend renders one `fill` layer with `fill-color = ['match', ['get', 'r' + h], 0, green, 1, yellow, 2, orange, 3, red, 4, purple, -1, grey, grey]` and semi-transparent opacity. The slider calls `setPaintProperty` to swap `'r' + h`: no network, no data re-upload.
3. **Alternatives.** (a) Mapbox `heatmap` layer (v1): smooth look, but misleading for categories and can't show Unavailable. (b) Circle layer with blur per grid point: soft visual, but overlapping blurs mix colours. (c) Raster tiles rendered server-side: heavy, needs a tile pipeline. (d) deck.gl `H3HexagonLayer`: elegant, but adds a library and H3 dependency.
4. **Pros / cons.** + Every visible colour is an exact category; + Unavailable is visible; + GPU-cheap (a few hundred polygons); + slider update is a single paint-property change. − Blocky look compared with a blurred heatmap (mitigated with ~0.45 opacity and an optional slight `fill-antialias`); − the polygons make the payload somewhat larger than points (mitigated with rounded coordinates).
5. **Technical implications.** Corridor generation emits cells instead of points (snapped to a fixed lat/lon grid, so cells tile without overlap). Flat `r0..r48` properties are kept because Mapbox GL stringifies nested arrays in feature properties. The legend is shared with checkpoint markers.
6. **Cost & complexity.** Medium, similar to v1; no extra dependencies.
7. **Recommendation.** Approve v2 (categorical grid).

### D-008 — No domain database

1. **Problem.** Does anything need to be persisted?
2. **Proposed solution.** No models or migrations of our own. SQLite remains only for Django internals; caching uses the cache framework.
3. **Alternatives.** (a) `TripPlan` model to store results (shareable links, history). (b) PostgreSQL + Redis from day one.
4. **Pros / cons.** + Simpler deployment (no managed DB); + nothing to migrate; + matches the stateless design. − No history or shareable plans (not required); − in-memory cache is lost on restart (fine).
5. **Technical implications.** The rationale is recorded here. A future `TripPlan` model would need its own decision (the earlier sketch is in Git history, commit dae4fec, `docs/DATABASE_DESIGN.md`).
6. **Cost & complexity.** Lowest.
7. **Recommendation.** Approve.

### D-009 — Frontend state management

1. **Problem.** The UI has three kinds of state: server data (plan, heatmap, geocode suggestions), shared UI state across sibling trees (selected route, slider hour, hovered checkpoint), and form state.
2. **Proposed solution.** **TanStack Query** for server state, **one small Zustand store** for shared UI state, **react-hook-form + zod** for the form.
3. **Alternatives.** (a) React Context + `useReducer` only. (b) Redux Toolkit + RTK Query. (c) SWR + Jotai. (d) Plain `useEffect` fetching + lifted state.
4. **Pros / cons.** + Each tool solves one problem; + Query gives loading/error/cancel/cache for free; + Zustand selector subscriptions stop the map re-rendering when unrelated state changes (Context would re-render all consumers on slider moves); + zod schema mirrors backend validation. − Three small libraries to learn and explain; − Redux would be more familiar to some interviewers.
5. **Technical implications.** Slider hour lives in Zustand; the map layer subscribes to just that value and calls `setPaintProperty`. Query keys include all request inputs so changing spacing/cargo produces a new cached entry.
6. **Cost & complexity.** Low; combined bundle impact is small (~15–20 KB gzipped, *verify at setup*).
7. **Recommendation.** Approve.

---

## 6. Derived Decisions

### D-014 — Partially missing weather *(Approved with modification)*

**Final rules**

1. Compute the **known risk**: the maximum severity among the weather parameters that *are* available (wind after load rules only if sustained wind exists).
2. If any required parameter (sustained wind, rain, snow) is missing, the checkpoint's weather status is **Incomplete**.
3. The UI shows the known risk and the incomplete status as **two separate facts**, e.g.
   `Known risk: High` · `⚠ Incomplete — sustained wind unavailable`.
   We **do not** use "At least High" wording.
4. **Incomplete miles** are tracked independently per route.
5. Missing data is **never** classified as Low or No Travel. A missing parameter has no level; it is not an implicit Low.
6. Known risk values are used for **preliminary** risk-mile metrics (level miles, average). Results built on incomplete data are labelled preliminary.
7. The recommendation is **provisional** whenever any candidate route has incomplete weather coverage (coverage < 100%: any incomplete *or* unavailable miles).
8. If the best-ranked route has No-Travel miles, the **No Safe Route** warning takes priority over the provisional warning.
9. **Ranking criteria are unchanged** (A-4). Coverage affects the recommendation *status* and the warnings, never the sort order.

**Known risk vs unknown risk**

| Term | Meaning | Example |
|---|---|---|
| **Known risk** | Severity derived from parameters that were actually forecast | Snow 2.4 in/hr → Severe (known) |
| **Unknown risk** | Severity that *could* come from a missing parameter; we have no estimate and never invent one | Sustained wind missing → wind risk unknown (could be Low or No Travel) |
| **Incomplete checkpoint** | Some known risk plus some unknown risk | Known risk Severe; wind unknown |
| **Weather Unavailable** | Nothing is known | ETA beyond forecast horizon |

Interpretation for users: an incomplete checkpoint's true risk is **the known risk or higher**, because a missing parameter could only raise the maximum. The UI conveys this through the separate "Incomplete" warning rather than a combined label.

| Weather status | Known risk shown | In preliminary level miles & average | Counted as covered |
|---|---|---|---|
| `complete` | Level | Yes | Yes |
| `incomplete` | Level of available params + Incomplete badge | Yes (preliminary) | **No** (`incomplete_miles`) |
| `unavailable` | "Weather Unavailable" | No | **No** (`unavailable_miles`) |

**Why the modification.** "At least High" merges two facts into one label and can be misread as a stronger or different classification. Separating *known risk* from *data completeness* is clearer and keeps the risk scale identical to the assessment's.

### D-015 — Zero cargo weight *(Approved)*

Valid cargo range `0 ≤ cargo_weight_lb ≤ 45,000`; 0 is valid (empty/deadhead trip → gross 35,000 lb; no load rules escalate). Separate fields and types are kept for cargo, empty-truck and gross weight: the router receives gross, the risk engine receives cargo.

---

## 7. Assumptions Still Needing Verification

These are not open *decisions*. They are facts to confirm before or during implementation.

| # | Item | How / when |
|---|---|---|
| V-1 | HERE parameter names & units (`vehicle[grossWeight]` kg, `vehicle[height]`/`width`/`length` cm), `transportMode=truck` | ✅ **Verified** T2.00 F-1 (2026-11-26) |
| V-2 | HERE `alternatives` maximum and how many genuinely distinct truck routes it returns on long US trips | ✅ **Verified** F-4: 3/3/2 distinct routes (maximum value not tested) |
| V-3 | HERE per-segment timing: whether `spans` supports a duration attribute, or ETAs must come from `actions` / speed spans; whether section-level `summary.duration` is always present; whether segment sums match it within tolerance (BA-12) | ✅ **Verified** F-3/F-12 → D-016 |
| V-4 | HERE restriction-violation notice codes and severities | ✅ **Verified** F-6 → D-017 |
| V-5 | HERE free-tier terms for truck routing (5,000/month vs 1,000/day "Limited" plan), and whether a credit card is required | ❌ **Open**: not visible via the API (T2.00 F-9); owner to check the HERE portal |
| V-6 | HERE terms allow displaying HERE routes on a Mapbox basemap | ❌ **Open, production provider-selection blocker** (owner, 2026-11-26): not verifiable by requests (T2.00 F-9). The HERE + Mapbox combination is **not assumed permitted**; if prohibited, A-12 / D-003a must be revisited before production |
| V-7 | Mapbox free-tier quotas (map loads, geocoding) and geocoding storage terms (we don't persist) | T3.x setup |
| V-8 | Open-Meteo `snowfall` returned in inches with `precipitation_unit=inch`; `hourly_units` labels; actual horizon returned | ✅ **Verified** M4 (2026-11-27): `start_hour`/`end_hour` honoured; `hourly_units` wind `mp/h`, rain/showers/snowfall `inch`; horizon covers ≥ 9 days (recorded fixture) |
| V-9 | Mapbox GL stringifies nested arrays in feature properties (basis for flat `r0..r48`) | ✅ Flat `r…`/`c…` properties render and recolour in Mapbox GL (owner browser check, M11, 2026-11-27) |
| V-10 | Truck dimension defaults are assessment assumptions (not verified specs) | Documented; no verification possible or needed |
| V-11 | Open-Meteo multi-location limits: max locations per request and how they count against the free quota | ⚠ **Partly verified**: ≤ 1,000 locations per request (Open-Meteo docs); batches of 100 work live. Free tier < 10,000 calls/day, 5,000/h, 600/min, **non-commercial**. **Open:** how multi-location requests count against the quota (if per location, one heatmap ≈ 134–400 calls) |
| V-12 | Open-Meteo effective model resolution over the US vs 0.1° checkpoint snapping (BIA-6) | ✅ M4: provider grid ≈ 0.05–0.08°, finer than 0.1° snapping |
| V-13 | DRF JSON parsing honours `DATA_UPLOAD_MAX_MEMORY_SIZE` (else an explicit `Content-Length` guard) | ✅ Explicit `Content-Length` guard added (M10) and tested for plan and heatmap |