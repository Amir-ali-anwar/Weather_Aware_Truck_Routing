# Backend Architecture

> **Status: ✅ Approved 2026-11-25**, including proposals BA-1 … BA-12, with owner clarifications to BA-7, BA-8, BA-9 and BA-12 (§15.1). **HERE items verified in T2.00 on 2026-11-26** (§16), with revisions D-016 and D-017 (§15.2); quota (V-5) and display terms (V-6) remain open. Documentation only: no code, no dependencies.
> **Scope:** the complete Django + DRF backend: layers, modules, contracts, request lifecycles, errors, configuration, security, performance, observability, testing.
> **Builds on (approved, not changed here):** [DECISIONS](DECISIONS.md) · [BUSINESS_LOGIC](BUSINESS_LOGIC.md) · [ROUTE_RECOMMENDATION](ROUTE_RECOMMENDATION.md) · [API_CONTRACTS](API_CONTRACTS.md) (draft) · [THIRD_PARTY_INTEGRATIONS](THIRD_PARTY_INTEGRATIONS.md)
> **Provisional:** anything HERE-specific is marked **⚠ T2.00** until the provider verification is complete.

---

## 0. What this document adds

The earlier documents defined *what* the backend must compute. This one defines *how the backend is organised* so it can be built task by task.

| Already documented elsewhere | Added here |
|---|---|
| Business rules (thresholds, load rules, allocation, ranking) | Exactly which module owns each rule, and what it may import |
| Endpoint list and draft JSON | Full request lifecycle per endpoint, step by step |
| Layer names (API / Service / Domain / Provider) | **Dependency rule**, module contracts, domain types |
| "Timeouts, 1 retry" | Concrete timeout/retry/concurrency policy and time budget |
| Error codes | Exception hierarchy → error code → HTTP mapping, partial-failure semantics |
| "Keys server-side" | Settings design, secrets handling, **log redaction**, CORS, throttling |
| "Testable" | Test boundary per layer and what each test level fakes |

Design proposals introduced here are labelled **BA-1 … BA-12** (§15) and need your approval along with the document.

---

## 1. Approved constraints the backend must honour

| Constraint | Source | Where it is enforced |
|---|---|---|
| Stateless; no database, no plan storage, no backend cache in baseline | D-001, D-008 | No models; services hold no state between requests |
| Business logic independent of Django and providers | D-002 | `domain/` imports nothing from Django, DRF, httpx or providers |
| HERE truck routing only, **no car fallback** | A-12 | Only one `RoutingProvider` implementation is wired; failures → error |
| HERE receives **gross** weight; risk engine receives **cargo** weight | D-011, D-015 | Separate types `VehicleProfile` vs `RiskContext` |
| Spacing ∈ {10, 25, 50} | A-1 | Request serializer |
| `[lower, upper)` thresholds, max-of-conditions, load rules on sustained wind | A-2, A-3, A-8 | `domain/risk.py` |
| Missing weather never Low / No Travel; Incomplete tracked; coverage %; provisional | A-11, D-014 | `domain/risk.py`, `domain/aggregation.py`, `domain/recommendation.py` |
| Midpoint allocation, weighted average | A-5, A-6 | `domain/aggregation.py` |
| Ranking order unchanged by completeness | A-4, D-014 | `domain/recommendation.py` |
| Provider alternatives only, de-duplicated; no waypoint-generated routes | D-005, D-012 | `domain/route_dedup.py`; no via-waypoint code exists |
| Heatmap: discrete categories, hours 0–48 from departure, never extrapolated | A-7, A-13, A-14, D-007 | `domain/corridor.py`, `services/heatmap_service.py` |
| US-only geocoding | A-15 | `providers/mapbox_geocoding.py` |

---

## 2. Architecture overview

```mermaid
flowchart TB
    Client["React SPA<br/>(HTTPS JSON)"]

    subgraph Django["Django process (gunicorn worker)"]
        direction TB
        MW["Middleware<br/>security · CORS · request-id · throttling"]
        subgraph API["1 · API layer — trips/api/"]
            V["Views (DRF APIView)"]
            RS["Request serializers<br/>(validation)"]
            PR["Presenters<br/>(domain → JSON)"]
            EH["Exception handler<br/>(error envelope)"]
        end
        subgraph SVC["2 · Application services — trips/services/"]
            TP["TripPlanner"]
            HS["HeatmapService"]
            GS["GeocodeService"]
        end
        subgraph DOM["3 · Domain — trips/domain/ (pure Python)"]
            D1["types · geometry · checkpoints"]
            D2["weather_alignment · risk · aggregation"]
            D3["route_dedup · recommendation · corridor"]
        end
        subgraph PRV["4 · Providers — trips/providers/"]
            P1["HereTruckRoutingProvider ⚠ T2.00"]
            P2["OpenMeteoWeatherProvider"]
            P3["MapboxGeocodingProvider"]
            HC["http client<br/>timeouts · retry · redaction"]
        end
        CFG["config/ settings → AppConfig"]
        WIRE["trips/wiring.py<br/>builds services + providers"]
    end

    HERE["HERE Routing v8 (truck)"]
    OM["Open-Meteo"]
    MB["Mapbox Geocoding"]

    Client --> MW --> V
    V --> RS
    V --> TP & HS & GS
    V --> PR
    TP & HS --> DOM
    TP & HS & GS --> PRV
    P1 & P2 & P3 --> HC
    HC --> HERE & OM & MB
    CFG --> WIRE --> V
```

**In plain language:** a request enters through Django middleware, which handles security headers, CORS, the request ID and throttling. A **view** asks a **request serializer** to validate the input, then calls one **application service**. The service orchestrates the work: it asks **providers** for external data (routes, weather, places) and passes that data through pure **domain** functions that apply the business rules. The view then hands the domain result to a **presenter**, which turns it into the JSON described in API_CONTRACTS. Any error becomes the standard error envelope in one place, the **exception handler**.

### 2.1 The dependency rule (the single most important rule)

```mermaid
flowchart LR
    API["api/"] --> SVC["services/"]
    SVC --> DOM["domain/"]
    SVC --> PORTS["providers/base.py<br/>(Protocols only)"]
    ADP["providers/*.py<br/>(adapters)"] --> PORTS
    ADP --> DOM
    WIRE["wiring.py"] --> ADP
    WIRE --> SVC
```

| Module | May import | Must **not** import |
|---|---|---|
| `domain/` | Python standard library only | Django, DRF, httpx, `providers/`, `services/`, settings |
| `providers/base.py` | `domain/types` | concrete adapters, Django |
| `providers/*.py` (adapters) | `domain/types`, `providers/base`, `providers/http`, `polyline`/`flexpolyline` | `services/`, `api/`, Django views |
| `services/` | `domain/`, `providers/base` (Protocols), `config.AppConfig` type | Concrete adapters, DRF, Django request objects |
| `api/` | DRF, `services/`, `domain/types`, presenters | Adapters directly |
| `wiring.py` | everything (it is the composition root) | — |

> **React analogy:** like keeping pure utility functions in `lib/` that never import React or `fetch`, while components and hooks import them. The domain is our `lib/`; the services are our hooks; the views are our route handlers.

Why it matters:
- **Testability.** Domain tests need no Django, no network and no mocks.
- **Replaceability.** Replacing HERE (or Open-Meteo) touches one adapter and `wiring.py`; risk and ranking code is untouched.
- **Interview clarity.** "Where is the No-Travel rule?" has exactly one answer.

The rule will be checked automatically in tests (§13.5).

---

## 3. Folder structure

```text
backend/
├── manage.py
├── requirements.txt            # runtime deps (pinned in Phase 3)
├── requirements-dev.txt        # pytest, respx, ruff …
├── pytest.ini
├── .env.example                # every setting from §9, no real secrets
├── config/                     # Django *project* (global wiring)
│   ├── settings.py             # reads env → Django settings + AppConfig
│   ├── urls.py                 # /api/v1/ → trips.api.urls
│   └── wsgi.py                 # gunicorn entry point
└── trips/                      # the single Django *app* (one domain: planning a trip)
    ├── apps.py
    ├── wiring.py               # composition root: builds providers & services from AppConfig
    ├── config.py               # AppConfig frozen dataclass (business/ops settings)
    ├── errors.py               # AppError hierarchy (§8)
    ├── api/
    │   ├── urls.py             # endpoint routing
    │   ├── views.py            # PlanTripView, HeatmapView, GeocodeView, HealthView
    │   ├── serializers.py      # request validation → domain request types
    │   ├── presenters.py       # domain results → response dicts (API_CONTRACTS shape)
    │   ├── exception_handler.py# AppError/DRF errors → error envelope
    │   └── throttling.py       # throttle classes/scopes
    ├── services/
    │   ├── trip_planner.py     # POST /trips/plan use case
    │   ├── heatmap_service.py  # POST /trips/heatmap use case
    │   ├── geocode_service.py  # GET /geocode use case
    │   └── clock.py            # Clock protocol + SystemClock (injectable "now")
    ├── domain/                 # PURE PYTHON — no Django, no I/O
    │   ├── types.py            # frozen dataclasses & enums (§5)
    │   ├── units.py            # lb↔kg, in↔cm, m↔mi, mm↔in (ceil helpers for vehicle values)
    │   ├── geometry.py         # haversine, cumulative distance, interpolation, simplification
    │   ├── route_profile.py    # RawRoute → RouteProfile (cum_miles, cum_seconds)
    │   ├── checkpoints.py      # spacing markers, positions, ETAs, midpoint ownership
    │   ├── route_dedup.py      # D-012 overlap test
    │   ├── weather_alignment.py# nearest-hour selection, horizon cut-off
    │   ├── risk.py             # bands, load rules, known risk, weather status
    │   ├── aggregation.py      # level miles, weighted average, coverage, preliminary flag
    │   ├── recommendation.py   # ranking key, status precedence, reason text
    │   └── corridor.py         # heatmap grid cells around routes
    ├── providers/
    │   ├── base.py             # Protocols: RoutingProvider, WeatherProvider, GeocodingProvider
    │   ├── errors.py           # ProviderError hierarchy
    │   ├── http.py             # shared httpx client: timeouts, retry, URL redaction, logging
    │   ├── here_routing.py     # ⚠ T2.00 — HERE v8 truck adapter
    │   ├── open_meteo.py       # Open-Meteo hourly adapter (batched)
    │   └── mapbox_geocoding.py # Mapbox forward geocoding (US only)
    └── tests/
        ├── domain/  services/  providers/  api/  architecture/
        └── fixtures/           # recorded provider JSON (from T2.00 etc.)
```

**Why one Django app?** Django "apps" are packaging units (like an npm workspace package). Everything here serves one domain, trip planning, so the separation that matters is the **internal layering**, not several apps.

**Why `wiring.py`?** It's the one place that knows which concrete classes are used (HERE adapter, Open-Meteo adapter). Views ask it for ready-made services, and tests build services with fakes instead. This is plain dependency injection without a framework.

> **Node analogy:** like an Express `app.ts` that creates `new WeatherClient(config)` and passes it into route handlers, instead of each handler importing a singleton.

---

## 4. Layer responsibilities in detail

### 4.1 API layer (`trips/api/`)

| Component | Responsibility | Does NOT |
|---|---|---|
| **Views** | Receive HTTP, run the serializer, call **one** service method, pass the result to a presenter, return `Response` | Contain business rules, call providers, catch-and-hide errors |
| **Request serializers** | Shape/type/range validation: coordinates, enum spacing, cargo `0–45,000`, departure window, timezone offset **required**, polylines decodable and within US bounds, payload size limits. Output: a domain request dataclass | Compute risk; call external APIs |
| **Presenters** | Convert domain results to API JSON: units/rounding for display, ISO-8601 UTC strings, polyline6 encoding of **simplified** display geometry, GeoJSON for heatmap | Change any value's meaning (no re-classification) |
| **Exception handler** | Single mapping of `AppError` and DRF `ValidationError` to `{error:{code,message,details}}` and HTTP status; logs unexpected errors with request ID; never leaks internals | — |
| **Throttling** | DRF scoped throttles: `plan`, `heatmap`, `geocode` per IP | — |

**Why presenters instead of DRF output serializers?** The heatmap response is ~300–400 cells × 49 hourly properties. Plain dict building is simpler and faster than nested DRF serializers for large read-only payloads. Request validation still uses DRF serializers, where they are strongest.

> **Analogy:** request serializers ≈ `zod.parse()` on input; presenters ≈ a `toDTO()` mapper before `res.json()`.

### 4.2 Application services (`trips/services/`)

Services are **use cases**: they decide the *order* of operations, call providers, call domain functions, and assemble notices. They contain no threshold or ranking rules themselves.

| Service | Input | Output | Collaborators |
|---|---|---|---|
| `TripPlanner.plan()` | `PlanRequest` | `PlanResult` | RoutingProvider, WeatherProvider, Clock, domain modules |
| `HeatmapService.build()` | `HeatmapRequest` | `HeatmapResult` | WeatherProvider, Clock, domain (`corridor`, `risk`, `weather_alignment`) |
| `GeocodeService.search()` | query, limit | `list[Place]` | GeocodingProvider |

Services receive dependencies through their constructor (from `wiring.py`), so tests can pass fakes.

### 4.3 Domain (`trips/domain/`)

Pure functions over immutable dataclasses. Same input → same output, with no clock, randomness, network or settings access. Business constants (thresholds) live here as data. Operational settings (empty-truck weight, dimensions) arrive as **arguments**, never via `settings` imports.

### 4.4 Providers (`trips/providers/`)

Each adapter talks to exactly one external API and **normalizes** its response into domain types:
- unit conversion (kg/cm/m/mm → our units, or the reverse for requests)
- timestamps parsed to **timezone-aware UTC**
- provider-specific formats decoded (HERE flexible polyline → `list[LatLon]`)
- provider errors translated into `ProviderError` subclasses

Adapters contain **no business rules**: they never classify risk or decide whether a route is "good".

---

## 5. Domain model (types)

All types are **frozen dataclasses** (immutable, like `Readonly<T>` in TypeScript) or enums, defined in `domain/types.py`. The fields below are conceptual; exact names are finalized in T2.02.

### 5.1 Requests & vehicle

```text
LatLon(lat: float, lon: float)

WeightBreakdown                      # three separate values (D-015)
  cargo_weight_lb: float             # user input, 0–45,000
  empty_truck_weight_lb: float       # setting, 35,000
  gross_vehicle_weight_lb: float     # derived = empty + cargo

VehicleProfile                       # → RoutingProvider ONLY
  gross_vehicle_weight_lb: float
  height_in, width_in, length_in: float    # configurable assessment assumptions

RiskContext                          # → risk engine ONLY
  cargo_weight_lb: float

PlanRequest
  origin, destination: LatLon (+ labels)
  departure_utc: datetime            # timezone-AWARE, UTC
  checkpoint_spacing_mi: Literal[10, 25, 50]
  weights: WeightBreakdown
  vehicle: VehicleProfile
  risk_context: RiskContext

HeatmapRequest
  route_points: list[list[LatLon]]   # decoded from client polylines
  departure_utc: datetime
  risk_context: RiskContext
```

`VehicleProfile` has **no** cargo field and `RiskContext` has **no** gross field, so mixing them up is a type error, not a silent bug.

### 5.2 Routing

```text
RawRoute                              # provider-normalized, provider-independent
  provider_index: int
  points: list[LatLon]                # full-resolution geometry
  segment_length_m: list[float]       # len = len(points) - 1
  segment_duration_s: list[float]     # per HERE speed span: span.duration (s), verified T2.00 F-12
  total_length_m: float               # section summaries summed
  total_duration_s: float
  departure_utc, arrival_utc: datetime
  label: str | None                   # e.g. "via I-80" (⚠ T2.00 routeLabels)
  duration_source: "speed_spans"      # the only approved source (D-016); actions are never used for ETAs

RouteProfile
  points: list[LatLon]
  cum_miles: list[float]              # cum_miles[0] = 0
  cum_seconds: list[float]            # scaled so last == total_duration_s
  length_mi: float
```

### 5.3 Checkpoints, weather, risk

```text
Checkpoint
  index: int
  mile: float
  point: LatLon
  eta_utc: datetime
  owned_start_mi, owned_end_mi: float       # midpoint allocation (A-5)

HourlyWeather
  time_utc: datetime                        # aware UTC
  sustained_wind_mph: float | None
  gust_mph: float | None
  rain_in_per_hr: float | None
  snow_in_per_hr: float | None

WeatherSeries
  key: GridKey                              # snapped coordinate
  hours: list[HourlyWeather]
  horizon_end_utc: datetime | None          # last hour actually returned
  fetch_failed: bool

RiskLevel(IntEnum): LOW=0 MODERATE=1 HIGH=2 SEVERE=3 NO_TRAVEL=4
WeatherStatus(Enum): COMPLETE | INCOMPLETE | UNAVAILABLE

CheckpointRisk
  level: RiskLevel | None                   # KNOWN risk (D-014)
  weather_status: WeatherStatus
  wind_level, wind_level_base, rain_level, snow_level: RiskLevel | None
  load_rule_applied: "L1" | "L2" | "L3" | None
  missing_variables: list[str]
  dominant_factors: list[str]
  reasons: list[str]
```

### 5.4 Results

```text
RouteRiskSummary
  miles_by_level: dict[RiskLevel, float]
  no_travel_miles, severe_miles, high_miles: float
  incomplete_miles, unavailable_miles: float
  coverage_pct: float
  average_risk: float | None
  max_level: RiskLevel | None
  metrics_preliminary: bool

EvaluatedRoute(route_id, raw, profile, checkpoints, risks, summary)

Recommendation
  status: "recommended" | "provisional" | "no_safe_route"
  route_id: str
  ranking: list[str]
  deciding_criterion: str
  reason: str

Notice(code, severity, message, details)

PlanResult(request, weights, vehicle, routes: list[EvaluatedRoute], recommendation, notices)

GridCell(key, polygon: list[LatLon], scores: list[int])   # len 49; -1 = Weather Unavailable
HeatmapResult(hours_utc: list[datetime], horizon_end_utc, cell_size_deg, cells, stats, notices)
```

---

## 6. Domain modules: contracts

Each module is independently testable. "Pure" means no I/O, no clock, no settings.

| Module | Main functions (conceptual) | Input → Output | Key rules |
|---|---|---|---|
| `units.py` | `lb_to_kg_ceil`, `in_to_cm_ceil`, `m_to_mi`, `mm_to_in`, `cm_to_in` | numbers → numbers | Vehicle values rounded **up** for safety |
| `geometry.py` | `haversine_m`, `cumulative_distances`, `interpolate`, `point_segment_distance_m`, `simplify` | points → distances/points | Equirectangular projection for local distances |
| `route_profile.py` | `validate_timing(raw)`, `build_profile(raw)` | `RawRoute → RouteProfile` or `TimingUnavailable` | BA-12 (§6.1): scale only when route-level duration **and** reliable segment timing exist; never fabricate segment durations |
| `checkpoints.py` | `mile_markers(length, spacing)`, `place_checkpoints(profile, markers, departure_utc)` | profile → `list[Checkpoint]` | Origin + every N mi + destination; no duplicate end; midpoint ownership; ETA = departure + interpolated seconds |
| `route_dedup.py` | `is_duplicate(a, b)`, `dedupe(routes)` | routes → kept routes + dropped count | ≥ 90% of shorter within ~100 m (D-012); keep provider's earlier route |
| `weather_alignment.py` | `sample_at(series, t)` | series + time → `HourlyWeather \| None` | Nearest hour; `None` if beyond horizon or fetch failed (A-13) |
| `risk.py` | `classify_wind/rain/snow`, `apply_load_rules`, `assess(sample, risk_context)` | sample → `CheckpointRisk` | `[lower,upper)` bands; L1–L3 on **sustained** wind and **cargo**; max of known; status complete/incomplete/unavailable; missing ≠ Low |
| `aggregation.py` | `summarize(checkpoints, risks, length_mi)` | → `RouteRiskSummary` | Level miles, weighted average (0–4), coverage %, preliminary flag |
| `recommendation.py` | `ranking_key`, `recommend(routes)` | → `Recommendation` | No-Travel → Severe → High → avg → duration → provider index; rounding 0.1 mi / 0.01; status `no_safe_route` > `provisional` > `recommended` |
| `corridor.py` | `count_cells(routes_points, cell_deg, buffer_mi)`, `choose_cell_size(…, steps, max_cells)`, `build_cells(…)` | → `list[GridCell]` (scores empty) or `AreaTooLarge` | Fixed lat/lon grid, non-overlapping; **full coverage or explicit failure**, never truncated (BA-9, §10.4) |

### 6.1 Route timing validation & scaling (BA-12, approved with clarification; source verified in T2.00, revised by D-016)

Checkpoint ETAs need time **along** the route.

**Verified timing source (D-016, T2.00 F-3/F-12):**
- Request `spans=length,duration,dynamicSpeedInfo`. `dynamicSpeedInfo` makes HERE split each section into **speed spans**, segments with one constant speed. With `duration` also requested, each span carries its own `duration`:
  - integer seconds
  - **includes the span's `turnTime`**: span.duration ≈ length / trafficSpeed + turnTime, within ≤ 5.4 s per span
  - speeds are in m/s
- Evidence (R-4b, 3 alternatives, 738/955/878 spans):
  - spans start at polyline offset 0, strictly increase, and cover every point
  - span lengths sum exactly to `summary.length`
  - span durations sum **exactly** (0.000%) to `summary.duration`
- `spans=length,duration` **alone** returns one span per section (only the total), so it is **not** a per-segment source.
- **Turn-by-turn `actions` are not used for ETAs.** They are too coarse (single actions up to ~356 mi). There is no fallback source.
- **Inside one span**, time is interpolated linearly by length. This uses the provider's own constant-speed unit and doesn't spread the route total. Spans are short: median 0.2 mi, 95th percentile < 8 mi, longest observed 74 mi on a single constant-speed interstate stretch.

The rules:

1. **Route-level duration** (sum of HERE `sections[].summary.duration`) must be present, finite and > 0. It was present in every section in T2.00.
2. **Segment timing** must be **reliable**:
   - taken from provider data only: the `duration` of each HERE speed span (D-016). Nothing else is accepted
   - it covers **every** segment of the geometry, with no gaps: first span offset 0, offsets strictly increasing, last offset within the polyline, span lengths summing to the section length
   - every value is finite and ≥ 0
   - its sum agrees with the route-level duration within a configurable tolerance (`ROUTE_TIMING_TOLERANCE_PCT`, initial default 5%; validated against T2.00 data)
3. Only when **1 and 2** hold does `build_profile` scale cumulative time so the final value equals the route-level duration. Scaling only removes small rounding differences; it never creates timing.
4. **Never fabricated:** segment durations are never invented. This includes spreading the total duration evenly over distance (an assumed average speed), copying a neighbour's value, or filling gaps.
5. If 1 or 2 fails, the route is **discarded** with notice `TRUCK_ROUTE_DISCARDED` (`details.reason = "timing_unavailable"`). This is the documented route-discard behaviour. If **every** route is discarded for timing, the plan fails with `502 ROUTE_TIMING_UNAVAILABLE`. It does not fall back to another provider or estimate.

| Missing data | Meaning | Behaviour |
|---|---|---|
| Route/section-level duration missing or invalid | Can't anchor ETAs at all | Discard route (reason `timing_unavailable`) |
| Segment timing missing / incomplete / inconsistent beyond tolerance | Can't place checkpoints in time reliably | Discard route (reason `timing_unavailable`) |
| Both present and consistent | Normal | Scale to route total, compute ETAs |

Example of independence: `risk.assess()` can be tested with a hand-made `HourlyWeather` and `RiskContext`. No route, no provider and no Django is needed.

---

## 7. Request lifecycles

### 7.1 `POST /api/v1/trips/plan`

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant V as PlanTripView
    participant S as PlanRequestSerializer
    participant T as TripPlanner
    participant R as RoutingProvider (HERE ⚠ T2.00)
    participant W as WeatherProvider (Open-Meteo)
    participant D as Domain
    participant P as Presenter

    C->>V: POST JSON
    V->>S: validate (shape, ranges, window, tz offset)
    S-->>V: PlanRequest (UTC, WeightBreakdown, VehicleProfile, RiskContext)
    V->>T: plan(request)
    T->>R: get_routes(origin, dest, departure_utc, VehicleProfile, max_alternatives=2)
    alt provider error
        R-->>T: RoutingUnavailable / NoRoute
        T-->>V: raise AppError (503 / 422) — no car fallback
    end
    R-->>T: RoutingResult(routes, violating_routes_dropped)
    T->>D: dedupe(routes)
    T->>D: build_profile + place_checkpoints (per route)
    T->>D: unique snapped coordinates (all routes)
    T->>W: get_hourly(points, start, end) — batched, parallel
    W-->>T: WeatherSeries per point (some may be failed)
    T->>D: sample_at → assess → summarize (per route)
    T->>D: recommend(evaluated routes)
    T-->>V: PlanResult (+ notices)
    V->>P: present(PlanResult)
    P-->>C: 200 JSON
```

**`TripPlanner.plan()` steps (pseudocode, not final code):**

```text
1. routing = routing_provider.get_routes(req.origin, req.destination,
                                         req.departure_utc, req.vehicle, max_alternatives=2)
      - provider failure          → AppError ROUTING_PROVIDER_UNAVAILABLE (503)
      - no route                  → AppError NO_TRUCK_ROUTE (422)
      - all routes violated rules → AppError NO_TRUCK_VALID_ROUTE (422)
      - some dropped              → notice TRUCK_ROUTE_DISCARDED (reason restriction_violation)
1b. for each route: validate_timing(route) (BA-12, §6.1)
      - invalid timing            → discard, notice TRUCK_ROUTE_DISCARDED (reason timing_unavailable)
      - none left                 → AppError ROUTE_TIMING_UNAVAILABLE (502)
2. routes, dropped = dedupe(valid routes)              → notice FEWER_ROUTES_AVAILABLE if len < 3
3. for each route: profile = build_profile(route)
                   checkpoints = place_checkpoints(profile, mile_markers(...), req.departure_utc)
4. points = unique snapped coordinates of all checkpoints
   window = [departure_utc floor hour, max(eta) ceil hour]
   series = weather_provider.get_hourly(points, window)  # never raises for partial failure
5. for each checkpoint: sample = sample_at(series[key], eta); risk = assess(sample, req.risk_context)
6. for each route: summary = summarize(...)
7. recommendation = recommend(evaluated_routes)
8. notices: INCOMPLETE_WEATHER / FORECAST_HORIZON_REACHED / WEATHER_PROVIDER_DEGRADED as applicable
9. return PlanResult
```

**Key point:** a routing failure **stops** the plan (there is nothing to evaluate, and no fallback is allowed). A weather failure **degrades** it: checkpoints become Weather Unavailable, coverage drops, and the recommendation becomes provisional (A-11).

### 7.2 `POST /api/v1/trips/heatmap`

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant V as HeatmapView
    participant S as HeatmapRequestSerializer
    participant H as HeatmapService
    participant D as Domain (corridor, alignment, risk)
    participant W as WeatherProvider

    C->>V: POST {routes: polyline6[], departure_time, cargo_weight_lb}
    V->>S: validate + decode polylines (1–3, US bounds, size cap)
    S-->>V: HeatmapRequest
    V->>H: build(request)
    H->>D: choose_cell_size + build_cells (full coverage or 422 HEATMAP_AREA_TOO_LARGE)
    H->>W: get_hourly(cell centres, departure → departure+48h)
    W-->>H: series (partial failures allowed)
    alt no weather at all
        H-->>V: AppError WEATHER_PROVIDER_UNAVAILABLE (503)
    end
    loop 49 hours × cells
        H->>D: sample_at(series, departure + h) → assess(sample, RiskContext)
    end
    H-->>V: HeatmapResult (scores 0–4 / -1)
    V-->>C: 200 GeoJSON cells with r0..r48
```

Each of the 49 frames uses the forecast hour nearest to `departure + h` (A-7). Hours past the returned horizon → `-1` (A-13). The cell score is the **known risk** level (D-014); cells with incomplete data are counted in `stats.incomplete_cell_hours`. The frontend loads this once and recolours locally when the slider moves (D-006).

### 7.3 `GET /api/v1/geocode`

View → serializer (`q` 3–100 chars) → `GeocodeService.search()` → `MapboxGeocodingProvider` (`country=us`, short timeout, no retry: it's interactive) → presenter → `{results:[…]}`. A provider failure returns `503 GEOCODING_PROVIDER_UNAVAILABLE`.

### 7.4 `GET /api/v1/health`

Returns `{"status":"ok"}` without calling external providers. It is a liveness check for the hosting platform and must not burn API quota.

---

## 8. Error handling

### 8.1 Two error families

```mermaid
flowchart LR
    subgraph Providers
        PE["ProviderError<br/>Timeout · HttpError · AuthError · RateLimited · InvalidResponse"]
    end
    subgraph Services
        T{"Which provider?"}
    end
    subgraph App
        AE["AppError(code, http_status, message, details)"]
    end
    subgraph API
        EH["exception_handler → error envelope"]
    end
    PE --> T
    T -- "routing / geocoding" --> AE
    T -- "weather in /plan" --> DEG["Degrade: Weather Unavailable<br/>+ notice, no exception"]
    T -- "weather in /heatmap, zero data" --> AE
    AE --> EH
```

| Family | Raised by | Meaning |
|---|---|---|
| `ProviderError` (+ subclasses) | adapters | "The external call failed in this technical way" |
| `AppError` (+ subclasses) | services / serializers | "The user-visible outcome is this error code" |

Services translate one into the other. That decision is a **use-case decision**: the same weather timeout is fatal for the heatmap but not for the plan.

### 8.2 Mapping

| Situation | Exception | HTTP | Code |
|---|---|---|---|
| Invalid input | DRF `ValidationError` | 400 | `VALIDATION_ERROR` (`details` per field) |
| Origin ≈ destination (< 1 mi) | `SameLocation` | 422 | `SAME_LOCATION` |
| HERE: no route | `NoTruckRoute` | 422 | `NO_TRUCK_ROUTE` |
| HERE: every route violates restrictions ⚠ T2.00 | `NoTruckValidRoute` | 422 | `NO_TRUCK_VALID_ROUTE` |
| HERE: timeout / 5xx / auth / quota / 429 | `RoutingUnavailable` | 503 | `ROUTING_PROVIDER_UNAVAILABLE` |
| Mapbox geocoding failure | `GeocodingUnavailable` | 503 | `GEOCODING_PROVIDER_UNAVAILABLE` |
| Heatmap with zero weather | `WeatherUnavailable` | 503 | `WEATHER_PROVIDER_UNAVAILABLE` |
| Heatmap corridor exceeds the cell limit even at the coarsest documented size (BA-9) | `HeatmapAreaTooLarge` | 422 | `HEATMAP_AREA_TOO_LARGE` |
| Every route discarded for missing/unreliable timing (BA-12) ⚠ T2.00 | `RouteTimingUnavailable` | 502 | `ROUTE_TIMING_UNAVAILABLE` |
| Throttle exceeded | DRF `Throttled` | 429 | `RATE_LIMITED` |
| Anything unexpected | any | 500 | `INTERNAL_ERROR` (generic message; full trace in logs with request ID) |

**Never in an error response:** stack traces, provider URLs, API keys, raw provider bodies. User messages are fixed strings per code.

### 8.3 Partial-failure semantics (summary)

| Failure | `/trips/plan` | `/trips/heatmap` |
|---|---|---|
| Routing fails | Error (no fallback) | n/a |
| Some weather batches fail | 200; affected checkpoints `unavailable`; `WEATHER_PROVIDER_DEGRADED`; provisional | 200; affected cells `-1` |
| All weather fails | 200; all checkpoints unavailable; coverage 0%; provisional | 503 |
| Forecast horizon reached | 200; `FORECAST_HORIZON_REACHED`; later checkpoints unavailable | 200; later frames `-1` |

---

## 9. Configuration & settings

### 9.1 Two kinds of settings

| Kind | Where | Examples |
|---|---|---|
| **Django/infra** | `config/settings.py` (from env via `django-environ`) | `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, throttle rates, logging |
| **Application** | `AppConfig` frozen dataclass built once in `settings.py`, passed by `wiring.py` | weights, dimensions, departure window, provider URLs/keys/timeouts |

The domain never reads settings. Values reach it as function arguments, so domain tests don't depend on configuration.

### 9.2 Environment variables (`.env.example` lists all, no real values)

| Variable | Default | Notes |
|---|---|---|
| `DJANGO_SECRET_KEY` | — (required in prod) | Secret |
| `DJANGO_DEBUG` | `false` | |
| `DJANGO_ALLOWED_HOSTS` | — | |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` | Frontend origin(s) only |
| `HERE_API_KEY` | — (required) | **Secret**, server-only (⚠ T2.00: API key vs OAuth) |
| `HERE_ROUTING_URL` | `https://router.hereapi.com/v8/routes` | |
| `MAPBOX_GEOCODING_TOKEN` | — (required) | **Secret-ish** server token, separate from the frontend's public map token |
| `OPEN_METEO_URL` | `https://api.open-meteo.com/v1/forecast` | No key |
| `MAX_GROSS_VEHICLE_WEIGHT_LB` | `80000` | Assessment assumption (A-10) |
| `EMPTY_TRUCK_WEIGHT_LB` | `35000` | Assessment assumption; max cargo derived = 45,000 |
| `TRUCK_HEIGHT_IN` / `TRUCK_WIDTH_IN` / `TRUCK_LENGTH_IN` | `162` / `102` / `840` | Configurable assessment assumptions, not verified specs |
| `DEPARTURE_MAX_DAYS_AHEAD` | `7` | A-13 |
| `DEPARTURE_PAST_GRACE_MIN` | `15` | A-13 |
| `HTTP_CONNECT_TIMEOUT_S` | `3` | §10.2 |
| `HERE_READ_TIMEOUT_S` / `OPEN_METEO_READ_TIMEOUT_S` / `MAPBOX_READ_TIMEOUT_S` | `10` / `10` / `4` | §10.2 |
| `WEATHER_BATCH_SIZE` / `WEATHER_MAX_WORKERS` | `100` / `4` | §10.3 |
| `HEATMAP_MAX_CELLS` / `HEATMAP_CELL_DEG_STEPS` | `400` / `0.15,0.25,0.5` | §10.4. Never truncated; explicit notice or 422 |
| `HTTP_RETRY_MAX` / `HTTP_RETRY_BACKOFF_CAP_S` | `1` / `2` | §10.2. Transient failures only |
| `ROUTE_TIMING_TOLERANCE_PCT` | `5` | §6.1. Validated against T2.00 data |
| `THROTTLE_PLAN` / `THROTTLE_HEATMAP` / `THROTTLE_GEOCODE` | `20/min` / `20/min` / `60/min` | Per IP |

Startup **fails fast** if a required secret is missing in production, so the app never "half-works".

### 9.3 Security

| Concern | Approach |
|---|---|
| Secrets | Only in environment variables. `.env` is git-ignored; `.env.example` holds placeholders. Never in frontend bundles, responses, logs or fixtures |
| **Key redaction** | The shared HTTP client logs URLs only after removing `apiKey`, `access_token` and similar params; it never logs request URLs on error paths. A unit test asserts redaction (HERE uses a query-string key, ⚠ T2.00) |
| CORS | `django-cors-headers`, allow-list of the frontend origin(s) only |
| Transport | HTTPS in production; `SECURE_PROXY_SSL_HEADER`, HSTS, secure cookies (no cookies are actually used) |
| Django hardening | `DEBUG=False`, explicit `ALLOWED_HOSTS`, security middleware, no admin site |
| Input limits | Request body size cap; heatmap polyline count/length caps; geocode query length cap |
| Abuse / quota protection | DRF throttling per IP and endpoint (free-tier HERE limits, ⚠ T2.00) |
| Error hygiene | Fixed user messages per code; internals only in server logs |
| Auth | None (public demo); there is no user data to protect |

---

## 10. Performance, concurrency, limits

### 10.1 Execution model

- **Synchronous Django** under gunicorn (e.g. 2–3 workers × a few threads). It's simple and well understood.
- Inside a request, weather batches run **in parallel** via `concurrent.futures.ThreadPoolExecutor` (I/O-bound work, so threads are appropriate).
- No async views, no Celery: one request = one computation, finished within the request.

> **Node analogy:** like `await Promise.all(batches.map(fetchWeather))` inside one Express handler, with a concurrency limit.

### 10.2 Timeouts, retries, time budget (BA-7, approved with clarification)

All values below are **initial, configurable defaults** (environment variables, §9.2), to be tuned with measurements in Phase 6.

| Call | Connect | Read | Max retries | Notes |
|---|---|---|---|---|
| HERE routing | 3 s | 10 s | 1 | Transient failures only |
| Open-Meteo batch | 3 s | 10 s | 1 | Failed batch → its points unavailable |
| Mapbox geocode | 3 s | 4 s | 0 | Interactive; user retypes |

**Retry policy (applies to every provider):**

| Failure | Retried? |
|---|---|
| Connect timeout, read timeout, connection reset | ✅ transient |
| HTTP 502, 503, 504 | ✅ transient |
| HTTP 500 | ✅ once (treated as transient) |
| HTTP 400 / 422 (validation) | ❌ never |
| HTTP 401 / 403 (authentication/authorization) | ❌ never |
| HTTP 429 (rate limit) | ❌ never. Logged with any `Retry-After` value and surfaced as provider unavailable |
| HTTP 404 / other 4xx | ❌ never |
| Malformed/unparseable response body | ❌ never (retrying won't fix it) |

**Respecting provider retry guidance:** if a retryable response carries a `Retry-After` header (or a documented provider equivalent), the retry waits that long **only if** the wait fits within the configured backoff cap (default 2 s) and the request's time budget. Otherwise the call is not retried and fails as unavailable. Any provider-specific retry guidance found in T2.00 (HERE) or the weather adapter task (Open-Meteo) is recorded and applied in that adapter.

**Plan request budget (target):** routing ≤ ~10 s worst case (with retry) + weather (parallel batches) ≤ ~10 s + compute < 1 s, giving a **hard ceiling of ~25 s**. Typical expected: 2–5 s. Final numbers come from T2.00 latencies and Phase 6 measurement.

### 10.3 Weather call volume (BA-8, approved with clarification)

`WEATHER_BATCH_SIZE` (default 100) and `WEATHER_MAX_WORKERS` (default 4) are **initial, configurable values**. They must stay within Open-Meteo's **verified** limits on locations per request, URL length, request rate and quota accounting (**V-11, unverified**). The weather adapter task (T4.08) documents those limits with evidence. If a verified limit is lower than the default, the default is lowered in configuration and documentation. Requests are never sent that knowingly exceed a documented limit. The examples below assume the defaults.

```text
worst case: 3 routes × (2,800 mi / 10 mi + 1) ≈ 845 checkpoints
→ snap to ~0.1° grid & dedupe        ≈ 400–600 unique points (routes overlap)
→ batches of 100                     ≈ 4–6 Open-Meteo requests, 4 in parallel
typical (1,000 mi @ 25 mi):          ≈ 120 checkpoints → ~80 unique → 1 request
```

### 10.4 Heatmap volume and the cell limit (BA-9, approved with clarification)

**Coverage is never silently truncated.** The corridor around *all* displayed routes is always covered completely, or the request fails explicitly.

```mermaid
flowchart TD
    A["Corridor around all routes"] --> B["Count cells at configured size<br/>HEATMAP_CELL_DEG (default 0.15°)"]
    B --> C{"cells ≤ HEATMAP_MAX_CELLS<br/>(default 400)?"}
    C -- yes --> OK["Build full grid"]
    C -- no --> D["Next documented coarser size<br/>HEATMAP_CELL_DEG_STEPS (default 0.15 → 0.25 → 0.5°)"]
    D --> E{"fits within limit<br/>at some step?"}
    E -- yes --> OK2["Build full grid at coarser size<br/>+ notice HEATMAP_RESOLUTION_REDUCED<br/>(response states cell_size_deg)"]
    E -- no --> ERR["422 HEATMAP_AREA_TOO_LARGE<br/>details: required_cells, max_cells"]
```

- Coverage is never cut off: no cells are dropped from the edges or the middle of the corridor.
- Coarser resolution is a **documented limitation**, always explicit: the `HEATMAP_RESOLUTION_REDUCED` notice plus the actual `cell_size_deg` in the response, shown in the UI legend ("Grid ≈ 35 × 27 mi").
- If even the coarsest documented size exceeds the limit, the request fails with **`422 HEATMAP_AREA_TOO_LARGE`** instead of returning a partial map.
- Rough guide for a single route with a ±20 mi corridor at ~40°N (0.15° ≈ 10 × 8 mi): up to **≈ 700 mi** fits at 0.15°, **≈ 1,800 mi** at 0.25°, and a ~2,800 mi cross-country trip needs 0.5°. Several diverging alternatives need more cells. These are estimates, to be measured in Phase 6; the cap and steps may be re-tuned (with approval) so typical trips keep the finest resolution.
- Cell size steps and the cap are configurable values.

- `≤ 400` cells × 49 hours ≈ 19,600 classifications: trivial CPU.
- Weather: ≤ 400 points over a ~49 h window → ≈ 4 batched requests.
- Payload: rounded coordinates (5 decimals) and small integers keep it to roughly 100–300 KB uncompressed. Gzip middleware is enabled.

### 10.5 Scalability

Stateless workers scale horizontally with no shared state. The real limits are **provider quotas**, not CPU. Mitigations: dedupe, batching, throttling, and the optional Phase 6 cache (D-001).

---

## 11. Time handling (timezone-aware throughout)

| Point | Rule |
|---|---|
| Inbound | `departure_time` **must** include an offset (`-06:00` or `Z`); naive timestamps → 400 |
| Internal | Only **aware UTC** `datetime`s inside services and domain. Naive datetimes are treated as a bug (a domain assertion) |
| HERE | Parse returned `departure/arrival.time` with their offsets → convert to UTC (⚠ T2.00: format confirmed by R-9) |
| Open-Meteo | Requested with `timezone=UTC`; returned local-looking strings are explicitly tagged UTC by the adapter |
| "Now" | Comes from an injected `Clock` (BA-5), never `datetime.now()` inside services or domain, so tests can freeze time |
| Outbound | ISO-8601 with `Z`; the frontend formats into the viewer's timezone |

---

## 12. Logging & observability

| Aspect | Approach |
|---|---|
| Format | Structured (key=value / JSON) logs to stdout, collected by the host |
| Correlation | Middleware assigns a `request_id` (or accepts `X-Request-ID`), included in every log line and returned in a response header |
| What is logged | Endpoint, status, total duration; per provider call: provider name, status, latency, retry count, batch size; counts of routes, checkpoints, unique weather points, unavailable points |
| Never logged | API keys/tokens, full provider URLs with query strings, raw provider bodies at INFO level |
| Errors | Unexpected exceptions logged once (with stack trace) at the exception handler |
| Health | `/health` for the platform's liveness probe |

---

## 13. Testing boundaries

| Level | Location | What is real | What is faked | Focus |
|---|---|---|---|---|
| **Domain unit** | `tests/domain/` | everything | nothing | Thresholds and boundaries, load rules, missing-data rules, allocation properties, ranking, dedup, corridor. **The bulk of the tests** |
| **Provider adapter** | `tests/providers/` | adapter + parsing | HTTP via `respx` using **recorded fixtures** (T2.00 for HERE) | Normalization, units, timezones, error translation, **key redaction** |
| **Service** | `tests/services/` | services + domain | providers (fake classes implementing the Protocols), Clock | Orchestration, notices, degrade-vs-fail behaviour, no car fallback |
| **API** | `tests/api/` | DRF stack + services + domain | providers (fakes via `wiring` override) | Validation errors, error envelope, status codes, response shape vs API_CONTRACTS |
| **Architecture** | `tests/architecture/` | import graph | — | `domain/` imports no Django/httpx/providers; `services/` imports no concrete adapters |
| Live smoke (manual) | not in CI | real providers | — | Detect provider contract drift |

No database is involved at any level (D-008).

---

## 14. Extensibility (without changing business logic)

| Future change | What changes |
|---|---|
| Different routing provider | New adapter implementing `RoutingProvider` + `wiring.py`. Requires a new owner decision (no automatic fallback) |
| Different weather provider | New `WeatherProvider` adapter |
| Short-lived cache (Phase 6) | A caching decorator around the provider Protocols in `wiring.py`; services and domain are untouched |
| OAuth for HERE | Inside `here_routing.py` / `http.py` only |
| User-supplied truck dimensions | Serializer + `VehicleProfile` construction; risk unaffected |
| Persistence (not planned) | New `TripPlan` model (see DECISIONS D-008); services unchanged |

---

## 15. Design proposals in this document (need approval)

| ID | Proposal | Rationale |
|---|---|---|
| BA-1 | Strict **dependency rule** (§2.1), enforced by an architecture test | Keeps D-002 true over time |
| BA-2 | **`wiring.py` composition root** with constructor injection | Swappable providers; easy fakes in tests |
| BA-3 | **Presenters** (plain dict builders) for responses; DRF serializers for **requests** | Performance on large heatmap payloads; clear separation |
| BA-4 | **Two error families**: `ProviderError` (technical) → translated by services into `AppError` (user outcome) | The same failure can be fatal or degraded depending on the use case |
| BA-5 | Injectable **`Clock`**; aware-UTC datetimes only; offsets required on input | Deterministic tests; correct time zones |
| BA-6 | `AppConfig` frozen dataclass; the domain never reads settings | Pure domain; config validated at startup |
| BA-7 | Timeouts/retries per §10.2 | Bounded latency; no retry storms |
| BA-8 | Weather batching (≈100 points) with a 4-thread pool | Fast, bounded fan-out |
| BA-9 | Heatmap cell size 0.15° (with documented coarser steps), cap ≈ 400 cells | Detail vs payload/quota balance |
| BA-10 | Request-ID middleware + structured logs + **URL/key redaction** | Observability without leaking secrets |
| BA-11 | Per-endpoint DRF throttles (20/min plan & heatmap, 60/min geocode) | Protect free-tier quotas |
| BA-12 | `RawRoute.duration_source` + scaling cumulative time to the provider's total | ETAs consistent with HERE's arrival time whatever the T2.00 outcome |

**All BA-1 … BA-12: ✅ Approved 2026-11-25.**

### 15.1 Owner clarifications (binding)

| ID | Clarification | Recorded in |
|---|---|---|
| BA-7 | Timeout and retry values are **initial configurable defaults**. Retry **only transient** failures (timeouts, connection errors, 500/502/503/504); **never** authentication (401/403), validation (400/422) or rate-limit (429) errors. Respect provider retry guidance (`Retry-After`, documented provider rules) | §10.2, §9.2 |
| BA-8 | Batch size and concurrency are **initial configurable values**; they must respect Open-Meteo's **verified** request limits (V-11), and constraints are documented in T4.08 | §10.3 |
| BA-9 | Heatmap coverage is **never silently truncated**. Use documented coarser cell steps with an explicit `HEATMAP_RESOLUTION_REDUCED` notice, or return `422 HEATMAP_AREA_TOO_LARGE` | §10.4, §8.2 |
| BA-12 | Scaling is allowed **only** when valid route-level duration **and** reliable segment timing exist. Segment durations are **never fabricated**. Missing required timing → documented route discard (`timing_unavailable`); all discarded → `502 ROUTE_TIMING_UNAVAILABLE` | §6.1, §8.2 |

*Small design choices made while applying the clarifications (open to your adjustment):* the coarser-step ladder `0.15 → 0.25 → 0.5°` (BA-9), the 5% timing tolerance (BA-12), and HTTP 500 counted as transient (BA-7).

### 15.2 Revisions from T2.00 evidence (approved 2026-11-26)

| ID | Revision | Evidence | Replaces |
|---|---|---|---|
| **D-016** | BA-12 timing source = HERE **speed spans** (`spans=length,duration,dynamicSpeedInfo`), using each span's `duration` (includes turn time). Actions are **never** used for ETAs; if speed-span timing is missing or fails validation → discard (`timing_unavailable`) / `502 ROUTE_TIMING_UNAVAILABLE` | T2.00 F-3, F-12 (R-1, R-4, R-4b) | The "spans duration → speed spans → actions" fallback chain in §6.1 / §16 |
| **D-017** | Restriction violations are recognised by an **explicit list of verified notice codes**, regardless of severity (`info` / `warning` / `critical`) | T2.00 F-6 (R-6) | "Critical restriction-violation notice" wording |

BA-12 itself (validate, never fabricate, scale only small rounding differences, discard otherwise) is unchanged. The 5% tolerance is kept; the observed difference was 0.000%.

---

## 16. Dependencies on T2.00 (HERE verification)

**Updated 2026-11-26 with T2.00 evidence** ([findings](tasks/T2.00-here-routing-verification.md#findings-executed-2026-11-26)).

| Area | Original assumption | T2.00 result | Status |
|---|---|---|---|
| Parameter names/units | `vehicle[grossWeight]` kg, dimensions cm | Confirmed; grossWeight honoured (changes speeds); height honoured (413 cm limit cited). `truck[...]` also accepted; keep `vehicle[...]` (F-1) | ✅ Verified |
| Alternatives | `alternatives=2` → 1–3 routes | 3 / 3 / 2 distinct routes observed (F-4) | ✅ Verified |
| Per-segment time | `spans=length,duration`; fallbacks speed spans → actions | `spans=length,duration` gives only 1 span. **`spans=length,duration,dynamicSpeedInfo` gives per-span durations summing exactly to the total**; actions too coarse → **no fallback** (F-3, F-12, D-016) | ✅ Verified, **revised** |
| Section-level duration | `summary.duration` present | Present in every section: `{duration, length, baseDuration}` (F-2) | ✅ Verified |
| Retry guidance | none known | None observed in responses | ⚪ Nothing to apply |
| Restriction notices | Critical `violatedVehicleRestriction` → discard | Observed `violatedAdminWideVehicleRestriction` with severity **`info`** → classify by **code**, not severity (F-6, D-017) | ✅ Verified, **revised** |
| No route | unknown | HTTP 200, `routes: []` + `noRouteFound` notice → `NO_TRUCK_ROUTE` (F-7) | ✅ Verified |
| Auth error | unknown | 401 `{"error","error_description"}`; key not echoed (F-8) | ✅ Verified |
| Timestamps | offset-aware | Offsets in each place's **local** time (`-06:00` origin, `-07:00` destination); convert to UTC (F-2) | ✅ Verified |
| Geometry | flexible polyline | v1, precision 6, no 3rd dimension; one section per route (F-2) | ✅ Verified |
| Auth method | API key in query string (redacted) | Works | ✅ Verified |
| Quota (V-5) / licensing on a Mapbox basemap (V-6) | — | Not verifiable via the API | ❌ **Open**: owner to check the HERE portal / terms |

---

## 17. Open questions / assumptions

1. **Thread pool size, batch size, timeouts, retry backoff cap, throttle rates, heatmap cell steps/cap, timing tolerance** (BA-7, BA-8, BA-9, BA-11, BA-12) are initial configurable values, tuned in Phase 6 within verified provider limits.
2. **Open-Meteo multi-location limits:** maximum locations per request and how locations count against the free-tier quota → verify in the weather adapter task (adds **V-11** to DECISIONS §7).
3. **Django apps needed by DRF** (`auth`/`contenttypes`) without using a DB → resolved in T3.02 (see BACKEND_IMPLEMENTATION_ARCHITECTURE §16.2b).
4. **Heatmap total-weather-failure behaviour** stays as drafted (503) unless changed in T2.01.

---

## 18. Interview corner

- *"Walk me through a plan request."* Serializer → TripPlanner → HERE (gross weight) → dedupe → checkpoints and ETAs → batched Open-Meteo → `risk.assess` with cargo weight → aggregation → lexicographic ranking → presenter.
- *"Where would you change the 35 mph threshold?"* One place: `domain/risk.py` band data, with its tests next to it.
- *"How do you test without calling HERE?"* Services take Protocol-typed providers; tests pass fakes. Adapters are tested against recorded fixtures with `respx`.
- *"What happens if Open-Meteo times out?"* In `/plan`, affected checkpoints become Weather Unavailable, coverage drops, and the recommendation is provisional. In `/heatmap` with no data at all, a 503.
- *"Why not async Django?"* One request does a handful of parallel I/O calls; a small thread pool is simpler and adequate.
- *"How do you keep secrets out of logs?"* One shared HTTP client redacts query-string credentials, and a test proves it.
