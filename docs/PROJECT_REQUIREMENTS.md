# Project Requirements — Weather-Aware Truck Routing

> **Phase 0 deliverable: Requirement Analysis**
> Status: **Complete. All Phase 0–1 decisions resolved 2026-11-25** (see §7). Verification items are tracked in DECISIONS §7.
> Source: `fs-assessment-spotter.pdf` (Spotter Full Stack Developer assessment)

---

## 1. Assessment Summary (verbatim intent)

Build a **React + Django** web app that helps a truck driver choose the **safest route** based on **weather, load weight, and travel time**.

**User inputs**
- Origin & destination
- Departure date/time
- Load weight

**The app should**
1. Generate **3 route options** using a routing API.
2. Sample weather every **10 / 25 / 50 miles**, using the truck's **estimated arrival time** at each checkpoint.
3. Calculate weather risk using the provided risk/load rules.
4. Recommend the best route, balancing **weather risk and travel time**.
5. Show all routes, checkpoints, risk levels, ETAs, and route summaries **on a map**.
6. Show a **weather heatmap along the trip corridor** with a **0–48 hour forecast slider**.

Third-party APIs are allowed for routing, geocoding and weather. We do **not** build a routing engine.

**Deliverables:** GitHub repository · Hosted application · 5–10 min Loom walkthrough

**Evaluation weights**

| Weight | Area | What this means for us |
|---|---|---|
| 40% | Routes, weather, risk & recommendation logic | Business logic must be exact, deterministic and fully unit-tested |
| 40% | UI, map & heatmap smoothness and performance | WebGL map layers, no React-per-marker rendering, slider must not refetch |
| 15% | Code quality | Clean layering, typed contracts, small pure functions |
| 5% | Documentation & walkthrough | These docs + README + Loom script |

> "Prioritize correctness and clarity over extra features."

---

## 2. Functional Requirements

| ID | Requirement | Source |
|---|---|---|
| FR-01 | User can enter an origin and a destination (free text with **US-only** autocomplete → coordinates; limitation shown in UI, A-15) | Inputs |
| FR-02 | User can enter a departure date and time | Inputs |
| FR-03 | User can enter a load (cargo) weight in lb, 0–45,000 (A-10, D-015); gross vehicle weight is derived (empty truck 35,000 lb + cargo) for routing only (D-011) | Inputs / load rules use lb |
| FR-04 | System requests **3** route options (primary + 2 alternatives) from a routing API; shows all genuinely distinct ones (1–3) and explains when fewer than 3 exist (D-005) | "Generate 3 route options" |
| FR-05 | User selects checkpoint spacing of **10, 25 or 50 miles** (default 25); checkpoints placed along each route at that spacing (A-1) | "Sample weather every 10/25/50 miles" |
| FR-06 | System computes the truck's **ETA at every checkpoint** from departure time + route travel time | "estimated arrival time at each checkpoint" |
| FR-07 | System fetches the weather **forecast valid at each checkpoint's ETA** (not current weather) | same |
| FR-08 | System classifies wind, rain and snow per checkpoint into Low / Moderate / High / Severe / No Travel | Risk Rules table |
| FR-09 | System applies load-weight escalation rules to wind risk | Load rules |
| FR-10 | System aggregates checkpoint risk into route statistics (miles per risk level, average risk) | Needed for recommendation |
| FR-11 | System ranks routes lexicographically: fewest No-Travel miles (A-4) → fewest Severe miles → fewest High miles → lowest average risk → shortest travel time | Route Recommendation |
| FR-12 | System marks one route as **recommended** and explains why | "Recommend the best route" |
| FR-13 | Map shows all 3 routes, checkpoints, per-checkpoint risk level and ETA | "Show all routes, checkpoints…" |
| FR-14 | UI shows a summary per route (distance, duration, miles per risk level, average risk, rank) | "route summaries" |
| FR-15 | Map shows a categorical risk-level heatmap (6 categories incl. Weather Unavailable) covering the trip corridor (A-14) | "weather heatmap along the trip corridor" |
| FR-17 | Each route shows its weather coverage % and a warning when < 100%; recommendation is marked provisional when weather is incomplete (A-11) | Derived (correctness) |
| FR-16 | A slider selects forecast hour 0–48 where hour 0 = selected departure time (A-7); the heatmap updates to that hour | "0–48 hour forecast slider" |

## 3. Non-Functional Requirements

| ID | Requirement | Rationale |
|---|---|---|
| NFR-01 | **Correctness**: threshold boundaries behave exactly as documented in `BUSINESS_LOGIC.md` | 40% of score |
| NFR-02 | **Determinism**: same inputs + same weather data ⇒ same ranking (no randomness, stable tie-breaking) | Explainability, testability |
| NFR-03 | **Map performance**: panning/zooming and slider scrubbing stay smooth (target ~60 fps) on a mid-range laptop | 40% of score |
| NFR-04 | **Slider changes must not trigger network requests** — all 49 forecast hours are loaded once | Smoothness |
| NFR-05 | **Responsiveness**: route plan result in a few seconds for a typical (≤1,500 mi) trip at 25-mi spacing | UX |
| NFR-06 | **Resilience**: partial weather failures degrade gracefully (marked "Weather Unavailable", never Low), not crash the request | Real APIs fail |
| NFR-07 | **Security**: secret API keys never shipped to the browser; CORS restricted to the frontend origin | Hosted app |
| NFR-08 | **API economy**: de-duplicate and batch weather calls; one routing call per plan; stay inside free-tier limits (server caching deferred, D-001) | Hosted demo on free tiers |
| NFR-09 | **Testability**: business logic is pure Python with no Django/HTTP dependencies, unit-tested with pytest | Code quality |
| NFR-10 | **Type safety**: typed API contract shared conceptually between DRF serializers and TS interfaces | Code quality |
| NFR-11 | **Responsive UI** usable on desktop and tablet; usable (stacked) on phone | UI score |
| NFR-12 | **Accessibility basics**: risk is never conveyed by colour alone (labels/icons too); keyboard-usable form and slider | Quality |

## 4. Business Rules (exact, from assessment)

Full precise rules, boundary handling and examples live in [`BUSINESS_LOGIC.md`](BUSINESS_LOGIC.md) and [`ROUTE_RECOMMENDATION.md`](ROUTE_RECOMMENDATION.md). Summary:

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind | <25 mph | 25–34 | 35–44 | 45–54 | ≥55 mph |
| Rain | <0.10 in/hr | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow | <0.5 in/hr | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

Load rules: wind ≥55 → No Travel (any load) · wind 45–54 & load >30,000 lb → No Travel · wind 35–44 & load >40,000 lb → Severe.

Recommendation order (assessment): 1) fewest Severe miles 2) fewest High miles 3) lowest average risk 4) shortest travel time.
Final order with A-4: **fewest No-Travel miles** first, then the four above.

## 5. External Dependencies

| Need | Candidate | Notes |
|---|---|---|
| Geocoding (text → lat/lon) | Mapbox Geocoding | Autocomplete support |
| Truck routing with alternatives | **HERE Routing API v8 (truck mode)** (A-12) | No car-routing fallback; details verified in T2.00 |
| Hourly weather forecast | Open-Meteo | Free, no key, multi-location requests, mph & inch units, 16-day horizon |
| Map rendering + heatmap | Mapbox GL JS (via `react-map-gl`) | WebGL, native heatmap layer |

Justification and alternatives: [`THIRD_PARTY_INTEGRATIONS.md`](THIRD_PARTY_INTEGRATIONS.md).

## 6. Technical Challenges

1. **Getting 3 routes.** Routing APIs return *up to* N alternatives; on many corridors (e.g. long interstate trips) they return only 1–2. Per D-005 we show only genuine, de-duplicated provider routes and clearly communicate when fewer than 3 exist.
   - **Truck legality.** Car routers may send a truck down roads with weight/height limits or truck bans. Solved with HERE truck routing (A-12); routes that violate a truck restriction are discarded, never shown as valid.
2. **Time-aware sampling.** Each checkpoint needs the forecast for the hour the truck *arrives*, which requires an accurate cumulative-time profile along the route geometry (not just total duration ÷ distance).
3. **Volume of weather lookups.** 3 routes × (1,500 mi ÷ 10 mi) ≈ 450 checkpoints, plus heatmap grid points. Needs batching, coordinate de-duplication and caching.
4. **Threshold boundaries.** The table has gaps (wind 34→35) and overlaps (rain 0.25 appears in Moderate and High). We need one unambiguous rule (see BUSINESS_LOGIC §3).
5. **Overlapping conditions.** Wind, rain and snow can all be elevated at once; we need a documented combination rule.
6. **Turning point samples into "miles".** Recommendation is in *miles* at each level, but we only have *point* samples; each checkpoint must own a portion of the route.
7. **Heatmap smoothness.** 49 forecast frames × hundreds of grid points must switch instantly as the slider moves.
8. **Time zones.** Departure entered in the user's local time; forecasts in UTC; route can cross time zones and DST changes.
9. **Floating-point ties.** Comparing "Severe miles" as raw floats makes tie-breakers meaningless; needs rounding policy.

## 7. Ambiguous Requirements & Decisions

Full rationale, impact and edge cases for each decision: [`DECISIONS.md`](DECISIONS.md).

### 7.1 Approved (2026-11-25)

| # | Ambiguity | Final interpretation |
|---|---|---|
| A-1 | "every 10 / 25 / 50 miles" | **User selects 10, 25 or 50 mi; default 25.** Never auto-selected from trip length. |
| A-2 | Boundary values | **`[lower, upper)` bands.** 35 mph → High, 0.25 in/hr → High, 1.00 in/hr → Severe, >1.00 → No Travel; wind 55 → No Travel; snow 3.0 → Severe. |
| A-3 | Multiple conditions at once | **Highest severity** of wind (after load rules), rain, snow. No adding risks, no cumulative score. |
| A-4 | No Travel missing from ranking | **1) fewest No-Travel mi 2) fewest Severe 3) fewest High 4) lowest average risk 5) shortest time.** |
| A-5 | Point samples → miles | **Midpoint allocation**: boundaries halfway between checkpoints; first/last portions extend to route endpoints; every mile counted exactly once. |
| A-6 | Average risk | **Distance-weighted**, Low 0 · Moderate 1 · High 2 · Severe 3 · No Travel 4; No-Travel/Severe/High miles stay separate ranking metrics. |
| A-7 | Forecast slider anchor | **Hour 0 = selected departure**; slider covers departure → +48 h. |
| A-8 | Which wind value | **Sustained wind** for classification; gusts display-only; missing sustained wind ⇒ wind assessment unavailable. |
| A-9 | Which rain value | **Hourly precipitation intensity (in/hr)**; never daily accumulation; units normalized before thresholds. |
| A-11 | Missing weather | Never Low, never No Travel → **Weather Unavailable**; per-route **coverage %**; warnings when incomplete; recommendation **provisional** when critical data missing; never called "safe" when incomplete. |
| A-14 | Heatmap content | **Categorical risk-level heatmap**: Low, Moderate, High, Severe, No Travel, Weather Unavailable; hours relative to departure. |
| A-15 | Address search scope | **United States only**; limitation stated in the UI. |
| D-005 | Getting 3 routes | **Provider alternatives only**, normalized and de-duplicated; **no manufactured routes**; notice if < 3. |
| D-012 | Duplicate routes | ≥ 90% of the shorter route within ~100 m of the other ⇒ duplicate. |

### 7.2 Approved with clarification (conditional)

| # | Topic | Final interpretation |
|---|---|---|
| A-10 | Weight limits | 80,000 lb = assumed **max gross vehicle weight**; empty truck 35,000 lb (configurable) ⇒ **max cargo 45,000 lb**. Assessment assumption based on a standard US configuration, not a universal legal limit. |
| A-13 | Departure vs forecast | Departure may be scheduled up to **7 days** ahead (≥ now − 15 min). This is **separate** from forecast availability: weather beyond the provider's actual horizon is **Weather Unavailable**, never invented or extrapolated. |
| D-011 | Truck weight | **Gross = empty truck + cargo** → routing provider only. **Cargo alone** → load-risk rules. Separate values throughout. |

### 7.3 Routing & architecture (approved 2026-11-25)

| # | Final decision |
|---|---|
| A-12 | **HERE Routing API v8, truck mode** for routing; Mapbox for map + US geocoding. **No automatic car-routing fallback**: routing failures and the absence of truck-valid routes are reported clearly. Truck dimensions are configurable assessment assumptions. No Hours-of-Service rest breaks are modelled. |
| D-001 … D-009 | Approved (stateless backend, layered architecture, Mapbox, Open-Meteo, plan + heatmap endpoints, grid-cell heatmap, no database, TanStack Query / Zustand / React Hook Form / Zod). See [DECISIONS §1.3](DECISIONS.md). |
| D-014 (modified) | Partially missing weather → checkpoint **Incomplete**; **known risk** shown separately from the incomplete status (no "at least" wording); incomplete miles tracked; known values feed preliminary metrics; recommendation provisional when any route has incomplete coverage; No Safe Route warning takes priority. Ranking criteria unchanged. |
| D-015 | Cargo 0–45,000 lb; 0 valid. Separate fields for cargo, empty-truck and gross weight. |

Facts still to verify (not decisions): [DECISIONS §7](DECISIONS.md).

## 8. Edge Cases

**Input**
- Origin equals destination, or they are < 1 mile apart (straight line) → 422 `SAME_LOCATION` (OD-1, decided 2026-11-25).
- Origin/destination or heatmap points outside the US region boxes (contiguous US, Alaska, Hawaii) → 400; routes dipping into Canada/Mexico inside the boxes are allowed; contiguous ↔ Alaska transits rejected (OD-2).
- Unroutable pair (e.g. island, no road connection) → HERE returns no route → `422 NO_TRUCK_ROUTE` with a clear message.
- Departure earlier than now − 15 min, or later than now + 7 days → validation error (A-13).
- Cargo < 0, non-numeric, or > 45,000 lb → validation error (A-10). Cargo 0 is valid (D-015).
- Non-US address search → no suggestions + "Only US locations are supported" (A-15).
- Load exactly 30,000 / 40,000 lb → **no** escalation (rules say strictly `>`).

**Routing**
- Provider returns 1 or 2 routes → display them with a `FEWER_ROUTES_AVAILABLE` notice (no synthetic routes, D-005).
- HERE unavailable / timeout / auth or quota error → `503 ROUTING_PROVIDER_UNAVAILABLE`; **no car-routing fallback** (A-12).
- Route carries a verified truck-restriction violation notice code (any severity, D-017) → route discarded (`TRUCK_ROUTE_DISCARDED` notice); if none remain → `422 NO_TRUCK_VALID_ROUTE`.
- Two "alternatives" nearly identical → de-duplicate by geometric overlap (D-012), then notice if < 3 remain.
- Truck-aware provider: load weight changes may change the routes themselves (D-011).
- Route shorter than the checkpoint spacing → checkpoints at origin and destination only.
- Very long route (cross-country, ~2,800 mi at 10-mi spacing ≈ 280 checkpoints per route) → batching required.
- Route crossing time zones / DST transition → all times computed in UTC, formatted at the edge.

**Weather**
- Provider timeout / 5xx → retry once, then mark affected checkpoints **Weather Unavailable** (partial result) rather than failing the whole plan; recommendation becomes provisional.
- `null` value for one parameter → checkpoint **Incomplete**; known risk from available parameters shown separately; miles counted as `incomplete_miles`, not covered; recommendation provisional (D-014).
- Sustained wind missing but gust present → wind assessment unavailable; gust never substitutes (A-8).
- Unrecognized unit from provider → value treated as missing (A-9).
- ETA or heatmap hour beyond the provider's actual forecast horizon → Weather Unavailable; never extrapolated (A-13).
- Values exactly on a boundary (25.0 mph, 0.10 in/hr, 0.25 in/hr, 1.00 in/hr, 55.0 mph) → explicit tests.
- Wind and snow both severe → max rule.

**Ranking**
- All routes identical on criteria 1–3 → decided by travel time; if *still* tied → stable by provider order.
- All routes contain No-Travel segments → still ranked, but response says **no safe route** at this departure time.

**UI**
- Map with no results (initial state), loading state, error state.
- Slider beyond trip duration still shows the corridor forecast (heatmap is time-based, not trip-progress-based).
- Many checkpoints → must stay smooth (WebGL layers, not DOM markers).

## 9. Out of Scope (explicitly not building)

User accounts, saved trips, real-time traffic re-routing, Hours-of-Service planning, bridge-height/hazmat restrictions, multi-stop trips, turn-by-turn navigation, push notifications. These are not in the assessment.
