# Backend Implementation Architecture

> **Status: ✅ Approved 2026-11-25 (rev. 2)**, including BIA-1 … BIA-19 with the wording in §17, and open decisions OD-1 … OD-6 resolved as recorded in §16.3. Documentation only: no code, no dependencies, no scripts. **HERE items verified in T2.00 (2026-11-26)**, with revisions D-016 (speed-span timing) and D-017 (code-based restriction classification) recorded in §6.2 and §18.2b. V-5/V-6 remain open.
> **Purpose:** turn the approved [BACKEND_ARCHITECTURE.md](BACKEND_ARCHITECTURE.md) into an implementation-ready blueprint: exact modules, component contracts, internal data models, request lifecycles, provider integration, tests and configuration.
> **Source of truth (not modified by this document):** BACKEND_ARCHITECTURE (BA-1 … BA-12, with owner clarifications) · [DECISIONS](DECISIONS.md) (A-1 … A-15, D-001 … D-015) · [BUSINESS_LOGIC](BUSINESS_LOGIC.md) · [ROUTE_RECOMMENDATION](ROUTE_RECOMMENDATION.md) · [API_CONTRACTS](API_CONTRACTS.md) (v1.0) · [THIRD_PARTY_INTEGRATIONS](THIRD_PARTY_INTEGRATIONS.md)
> **Conflict rule:** where this document seems to differ from an approved document, the approved document wins. Every new choice is labelled **BIA-n** (§17) and is not binding until approved.
> **Verification markers:** ⚠ **T2.00** = HERE capability not yet verified (blocked: no API key yet) · ⚠ **V-n** = other unverified provider fact from DECISIONS §7.

---

## Table of contents

1. Inputs reviewed & what this document adds
2. Architecture at a glance (diagrams)
3. Project structure & import boundaries
4. Request lifecycle (generic)
5. Core components: responsibilities & contracts
6. External integrations
7. Core workflows
8. Domain models & data contracts
9. API design
10. Error handling
11. Configuration, secrets & environment
12. Concurrency, time budget & performance
13. Logging, request IDs & observability
14. Testing architecture
15. Traceability: approved decisions → sections
16. Unresolved questions, assumptions & verification dependencies
17. Proposed decisions needing approval (BIA-1 … BIA-19), with review assessment
18. Architecture review log (rev. 2): issues found and resolutions

---

## 1. Inputs reviewed & what this document adds

### 1.1 Reviewed

| Document | Used for |
|---|---|
| BACKEND_ARCHITECTURE.md (approved) | Layers, folder skeleton, dependency rule, error families, retry/timeout policy, heatmap cell policy, timing rules, settings, tests |
| DECISIONS.md | A-1 … A-15, D-001 … D-015, BA clarifications, verification list V-1 … V-11 |
| BUSINESS_LOGIC.md / ROUTE_RECOMMENDATION.md | Risk bands, load rules, D-014 known-risk semantics, allocation, ranking, statuses |
| API_CONTRACTS.md (draft) | Endpoint shapes, notice codes, error codes |
| THIRD_PARTY_INTEGRATIONS.md, T2.00 task doc | Provider facts and which ones are unverified |
| Project tree | No backend code exists yet (`backend/` absent) |

### 1.2 Implementation questions the approved documents leave open

| # | Gap | Resolved here by |
|---|---|---|
| G-1 | Approved §7.1 sequence shows the adapter returning routes with "violating routes dropped", but approved §4.4 says adapters make **no business decisions** | BIA-1: adapter **classifies** notices; a domain function **decides** the discard |
| G-2 | Where gross-weight derivation (D-011) lives | BIA-2: `domain/vehicle.py` |
| G-3 | How the "request time budget" in BA-7 is carried to retries | BIA-3: `Deadline` value passed to provider calls |
| G-4 | Lifecycle of `wiring.py` objects (HTTP clients, thread pool) and how tests override them | BIA-4 |
| G-5 | Nearest-hour tie rule (ETA exactly at :30) | BIA-5 |
| G-6 | Weather coordinate snapping size as a setting | BIA-6 |
| G-7 | Route section/segment representation | BIA-7: `RouteSection` + flat segment arrays |
| G-8 | Route identifiers and names | BIA-8 |
| G-9 | Numeric presentation (rounding vs. A-2 display truncation) | BIA-9 |
| G-10 | Request size limits for `/trips/heatmap` (open in API_CONTRACTS §7) | BIA-10 |
| G-11 | Where request-ID middleware and log context live | BIA-11 |
| G-12 | Adapter internal structure (DTO parsing) | BIA-12 |
| G-13 | Contract and integration test layers + their tools | BIA-13, BIA-14 |
| G-14 | Heatmap corridor buffer as a setting | BIA-15 |
| G-15 | Same-location check placement (approved: 422, not 400) | BIA-16 |
| G-16 | Display-geometry simplification tolerance | Covered by BIA-9 |
| G-17 | Where `Clock`/`Deadline` live so providers can use them without importing services (review A) | BIA-3 (rev.) |
| G-18 | How throttling behaves across Gunicorn workers (review B) | §12.1, BIA-19 |
| G-19 | HTTP client / executor lifecycle across fork and shutdown (review C) | §12.2, BIA-4 (rev.) |
| G-20 | Approved api import list names `domain/types` only, but serializers need pure validation/construction helpers | BIA-17 |
| G-21 | Strict polyline6 decoding without adding a third-party library to the API layer | BIA-18 |

---

## 2. Architecture at a glance

### 2.1 High-level system architecture

```mermaid
flowchart LR
    U([Driver / dispatcher])
    subgraph FE["React SPA (browser)"]
        UI[Form · route cards · slider]
        MAP["Mapbox GL map<br/>(public token, tiles direct from Mapbox)"]
    end
    subgraph BE["Django + DRF backend (stateless)"]
        API["/api/v1/* endpoints"]
        CORE["Services → Domain"]
        ADP["Provider adapters"]
    end
    HERE["HERE Routing v8<br/>truck mode ⚠ T2.00"]
    OM["Open-Meteo<br/>hourly forecast ⚠ V-8, V-11"]
    MBG["Mapbox Geocoding<br/>US only ⚠ V-7"]
    MBT["Mapbox tiles"]

    U --> UI
    UI -- "HTTPS JSON" --> API
    API --> CORE --> ADP
    ADP --> HERE & OM & MBG
    MAP --> MBT
```

**Plain language:** the browser talks only to our backend for data, and to Mapbox only for map tiles. The backend calls HERE for truck routes, Open-Meteo for weather and Mapbox for address search, runs every business rule itself, and returns finished results. Nothing is stored between requests.

### 2.2 Backend component & dependency diagram

```mermaid
flowchart TB
    subgraph CFGP["config/ (Django project)"]
        SET["settings.py<br/>env → Django settings + AppConfig"]
        URLS["urls.py"]
    end
    subgraph TR["trips/ (Django app)"]
        WIRE["wiring.py<br/>composition root"]
        APPCFG["config.py<br/>AppConfig"]
        ERR["errors.py<br/>AppError family"]
        OBS["observability.py<br/>request-id · log context"]
        subgraph API["api/"]
            V["views.py"]
            S["serializers.py"]
            P["presenters.py"]
            EH["exception_handler.py"]
            TH["throttling.py"]
        end
        subgraph SVC["services/"]
            TPL["trip_planner.py"]
            HMS["heatmap_service.py"]
            GEO["geocode_service.py"]
            CLK["clock.py (SystemClock implementation)"]
        end
        subgraph DOM["domain/ (pure)"]
            TYP["types.py<br/>(incl. Clock Protocol · Deadline)"]
            DM["vehicle · units · geometry · polyline6 · us_regions<br/>route_validation · route_profile · checkpoints · route_dedup<br/>weather_alignment · risk · aggregation · recommendation · corridor"]
        end
        subgraph PRV["providers/"]
            BASE["base.py (Protocols)"]
            PERR["errors.py (ProviderError)"]
            HTTP["http.py (client · retry · redaction)"]
            HEREA["here_routing.py ⚠ T2.00"]
            OMA["open_meteo.py"]
            MBA["mapbox_geocoding.py"]
        end
    end

    SET --> APPCFG
    URLS --> V
    V --> S & P & EH
    V --> WIRE
    WIRE --> TPL & HMS & GEO & HEREA & OMA & MBA & HTTP & APPCFG & CLK
    V --> SVC
    SVC --> DOM
    SVC --> BASE
    SVC --> ERR
    SVC --> PERR
    CLK --> TYP
    HEREA & OMA & MBA --> BASE & HTTP & PERR & TYP
    HTTP --> PERR & TYP
    BASE --> TYP
    S & P --> DM
    S & P --> TYP
    EH --> ERR
```

Arrows mean "imports / depends on". **Nothing points into `api/` from below, and `domain/` points to nothing.** `Clock` (Protocol) and `Deadline` are defined in `domain/types.py`. `services/clock.py` only *implements* `SystemClock`, and `wiring.py` injects that instance into services and into `providers/http.py`, so no provider ever imports a service (review A, BIA-3).

---

## 3. Project structure & import boundaries

### 3.1 Directory tree

The approved skeleton (BACKEND_ARCHITECTURE §3) is kept unchanged. Additions are marked **＋ (BIA-n)**.

```text
backend/
├── manage.py
├── requirements.txt                 # runtime deps — pinned in T3.02 (needs approval)
├── requirements-dev.txt             # test/lint deps — pinned in T3.02
├── pytest.ini                       # DJANGO_SETTINGS_MODULE, test paths, markers
├── gunicorn.conf.py                 # ＋ (BIA-4, BIA-19) worker model + worker_exit hook → wiring.shutdown()
├── .env.example                     # every variable of §11, placeholders only
├── config/                          # Django PROJECT
│   ├── __init__.py
│   ├── settings.py                  # env → Django settings; builds AppConfig once (BA-6)
│   ├── urls.py                      # path("api/v1/", include("trips.api.urls"))
│   └── wsgi.py                      # gunicorn entry point
└── trips/                           # the single Django APP
    ├── __init__.py
    ├── apps.py
    ├── config.py                    # AppConfig + sub-configs (frozen dataclasses) + loader
    ├── wiring.py                    # composition root (BA-2, BIA-4)
    ├── errors.py                    # AppError hierarchy (BA-4)
    ├── observability.py             # ＋ (BIA-11) request-id middleware, log context filter, JSON formatter
    ├── api/
    │   ├── __init__.py
    │   ├── urls.py                  # plan / heatmap / geocode / health routes
    │   ├── views.py                 # thin views (one service call each)
    │   ├── serializers.py           # request validation → domain request objects (BA-3)
    │   ├── presenters.py            # domain results → JSON dicts (BA-3, BIA-9)
    │   ├── exception_handler.py     # AppError / DRF errors → error envelope
    │   └── throttling.py            # scoped throttles (BA-11)
    ├── services/
    │   ├── __init__.py
    │   ├── trip_planner.py          # POST /trips/plan use case
    │   ├── heatmap_service.py       # POST /trips/heatmap use case
    │   ├── geocode_service.py       # GET /geocode use case
    │   └── clock.py                 # SystemClock (implements domain.types.Clock); FixedClock lives in tests
    ├── domain/                      # PURE PYTHON — stdlib only
    │   ├── __init__.py
    │   ├── types.py                 # all frozen dataclasses & enums (§8) + Clock Protocol + Deadline (BIA-3 rev.)
    │   ├── vehicle.py               # ＋ (BIA-2) WeightBreakdown / VehicleProfile / RiskContext builders
    │   ├── units.py                 # conversions; ceil helpers for vehicle values
    │   ├── geometry.py              # haversine, cumulative distance, interpolation, simplify, point-segment distance
    │   ├── polyline6.py             # ＋ (BIA-18) strict pure-Python polyline6 encode/decode
    │   ├── us_regions.py            # ＋ (BIA-10 rev.) US region extents & endpoint checks (data + pure tests)
    │   ├── route_validation.py      # ＋ (BIA-1) truck-validity filter on normalized notices
    │   ├── route_profile.py         # validate_timing + build_profile (BA-12)
    │   ├── checkpoints.py           # markers, placement, ETAs, midpoint ownership
    │   ├── route_dedup.py           # D-012 overlap test
    │   ├── weather_alignment.py     # snapping key (BIA-6), nearest hour (BIA-5), horizon cut-off
    │   ├── risk.py                  # bands, load rules, known risk, weather status
    │   ├── aggregation.py           # level miles, weighted average, coverage, preliminary flag
    │   ├── recommendation.py        # ranking key, status precedence, reason text
    │   └── corridor.py              # heatmap cells, cell-size ladder (BA-9)
    ├── providers/
    │   ├── __init__.py
    │   ├── base.py                  # RoutingProvider / WeatherProvider / GeocodingProvider Protocols
    │   ├── errors.py                # ProviderError hierarchy
    │   ├── http.py                  # httpx wrapper: timeouts, transient-only retry, Retry-After, redaction, logging
    │   ├── here_routing.py          # ⚠ T2.00 HERE adapter (request build · DTO parse · normalize) (BIA-12)
    │   ├── open_meteo.py            # Open-Meteo adapter (batching · parallel · normalize)
    │   └── mapbox_geocoding.py      # Mapbox forward geocoding (US only)
    └── tests/
        ├── conftest.py              # FixedClock, fake providers, AppConfig factory, container override
        ├── fakes/                   # FakeRoutingProvider, FakeWeatherProvider, FakeGeocodingProvider
        ├── domain/                  # unit tests (bulk)
        ├── services/                # orchestration tests with fakes
        ├── providers/               # adapter tests with recorded fixtures + respx
        ├── api/                     # DRF APIClient tests
        ├── contracts/               # ＋ (BIA-13) JSON-Schema tests of presenter output vs API_CONTRACTS
        ├── integration/             # ＋ (BIA-14) full stack with respx-stubbed providers
        ├── architecture/            # import-boundary tests (BA-1)
        └── fixtures/
            ├── here/                # from T2.00 artifacts ⚠ T2.00
            ├── open_meteo/          # recorded in T4.08
            └── mapbox/              # recorded in T4.19
```

### 3.2 What belongs where

| Kind of code | Location | Never in |
|---|---|---|
| Thresholds, load rules, allocation, ranking, dedup, corridor, timing validity | `domain/` | services, adapters, views, serializers |
| Order of operations, notices, provider-error → outcome translation | `services/` | domain, views |
| HTTP calls, provider request building, provider JSON parsing, unit/time normalization | `providers/` | services, domain |
| Input shape/range validation, time-window check | `api/serializers.py` | domain (domain *asserts* invariants only) |
| JSON response construction, display rounding, GeoJSON building (polyline6 encoding via the pure `domain.polyline6` codec) | `api/presenters.py` | services, domain |
| Env parsing, defaults, startup validation | `config/settings.py` + `trips/config.py` | anywhere else |
| Object construction (which adapter, which clock) | `trips/wiring.py` | anywhere else |

### 3.3 Import boundaries (BA-1, enforced by `tests/architecture/`)

| Package | Allowed imports | Forbidden imports |
|---|---|---|
| `trips.domain.*` | Python stdlib; other `trips.domain` modules | `django`, `rest_framework`, `httpx`, `polyline`, `flexpolyline`, `trips.providers`, `trips.services`, `trips.api`, `trips.config`, `trips.wiring`, `trips.observability` |
| `trips.providers.base`, `trips.providers.errors` | stdlib, `trips.domain.types` (incl. `Clock`, `Deadline`) | adapters, `http`, Django, DRF, services |
| `trips.providers.http` | stdlib, `httpx`, `trips.domain.types` (`Clock`, `Deadline`), `trips.providers.errors` | adapters, services, api, Django, DRF |
| `trips.providers.<adapter>` | stdlib (incl. `contextvars`, `concurrent.futures`), `httpx` (types only), `flexpolyline` (HERE only, ⚠ T2.00), `trips.domain.types`, `trips.domain.units`, `trips.providers.base/errors/http` | `trips.services`, `trips.api`, `trips.observability`, Django, DRF, other adapters |
| `trips.services.*` | stdlib, `trips.domain.*`, `trips.providers.base`, `trips.providers.errors`, `trips.errors`, `trips.config` (types only) | concrete adapters, `trips.providers.http`, `httpx`, Django, DRF |
| `trips.api.*` | Django, DRF, `trips.services` (types & classes), `trips.errors`, `trips.wiring`, `trips.config` (types only), **pure domain modules listed in BIA-17**: `domain.types`, `domain.vehicle`, `domain.polyline6`, `domain.us_regions`, `domain.geometry` (simplify) | concrete adapters, `trips.providers.*`, `httpx`, third-party polyline libraries |
| `trips.observability` | stdlib, Django (middleware API) | layer packages (`domain`, `services`, `providers`, `api`). It is referenced only by dotted path from `config/settings.py` (middleware, logging config) |
| `trips.wiring` | everything | — |

**Notes on the approved list (BACKEND_ARCHITECTURE §2.1), from the review (§18):**
- The approved table allows `services/` to import `domain/`, `providers/base` and `config`. BA-4 (services translate `ProviderError` → `AppError`) **requires** importing `providers/errors` and `trips/errors` as well. This document makes those two imports explicit. It completes the approved rule and does not loosen it.
- The approved table allows `api/` to import `domain/types`. Serializers and presenters also need a few **pure** domain helpers (weight building, polyline6 codec, US-region checks, geometry simplification). Allowing exactly these is proposal **BIA-17**. The direction (api → domain) is already the approved one-way flow.
- `polyline` (third-party) is no longer used anywhere. Polyline6 encode/decode is a pure domain module (**BIA-18**), so the API layer gains no third-party dependency and malformed input is rejected strictly.
- Log context propagation to executor threads uses stdlib `contextvars.copy_context()` inside the Open-Meteo adapter. The adapter never imports `trips.observability`.

> **React analogy:** an ESLint `no-restricted-imports` rule that forbids `lib/` from importing React or `fetch`. Here a pytest test parses every module's imports (using Python's built-in `ast`, no extra dependency) and fails the build on violation.

---

## 4. Request lifecycle (generic)

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant MW as Middleware (security · CORS · gzip · request-id)
    participant V as DRF View
    participant TH as Throttle
    participant S as Request Serializer
    participant W as wiring.get_container()
    participant SV as Application Service
    participant PR as Presenter
    participant EH as Exception Handler

    C->>MW: HTTP request
    MW->>MW: assign/accept X-Request-ID, bind to log context
    MW->>V: dispatch
    V->>TH: check scope rate (plan/heatmap/geocode)
    alt rate exceeded
        TH-->>EH: Throttled
        EH-->>C: 429 RATE_LIMITED
    end
    V->>S: is_valid(raise_exception=True) with context {config, clock}
    alt invalid
        S-->>EH: ValidationError
        EH-->>C: 400 VALIDATION_ERROR (field details)
    end
    S-->>V: domain request object (aware UTC, typed)
    V->>W: services (built once per process)
    V->>SV: execute(request)
    alt AppError raised
        SV-->>EH: AppError(code, status)
        EH-->>C: error envelope (4xx/5xx)
    end
    SV-->>V: domain result
    V->>PR: present(result)
    PR-->>V: dict (API_CONTRACTS shape)
    V-->>MW: Response 200
    MW-->>C: JSON (+ X-Request-ID header, gzip)
```

**Plain language:** middleware tags the request with an ID. The view checks the rate limit, validates the input into a typed domain object, gets ready-built services from the wiring module, and calls exactly one service method. The result goes through a presenter to become JSON. Any error at any step goes to one exception handler that produces the standard error envelope.

> **Django vs Express:** middleware ≈ `app.use(...)`; a DRF `APIView` ≈ a route handler; the exception handler ≈ Express's final `(err, req, res, next)` error middleware.

---

## 5. Core components: responsibilities & contracts

### 5.1 API views (`api/views.py`)

| View | Method & path | Throttle scope | Serializer | Service call | Presenter |
|---|---|---|---|---|---|
| `PlanTripView` | `POST /api/v1/trips/plan` | `plan` | `PlanRequestSerializer` | `TripPlanner.plan(req)` | `present_plan` |
| `HeatmapView` | `POST /api/v1/trips/heatmap` | `heatmap` | `HeatmapRequestSerializer` | `HeatmapService.build(req)` | `present_heatmap` |
| `GeocodeView` | `GET /api/v1/geocode` | `geocode` | `GeocodeQuerySerializer` | `GeocodeService.search(q, limit)` | `present_geocode` |
| `HealthView` | `GET /api/v1/health` | none | — | — (no provider calls) | `{"status":"ok"}` |

Rules: about 10 lines per view; no `try/except` except where the service contract requires it (none expected); no business rules; no provider access; authentication classes empty, permission `AllowAny` (public demo).

### 5.2 Request serializers (`api/serializers.py`)

| Serializer | Validates | Produces |
|---|---|---|
| `LatLonField` (nested) | `lat ∈ [-90,90]`, `lon ∈ [-180,180]`, optional `label` ≤ 200 chars | `LatLon` + label |
| `PlanRequestSerializer` | origin, destination; `departure_time` ISO-8601 **with offset** (naive → error); window `now − grace ≤ t ≤ now + max_days` using the injected clock (A-13, BA-5); `cargo_weight_lb ∈ [0, max_cargo]` where `max_cargo = max_gross − empty` from AppConfig (A-10, D-015); `checkpoint_spacing_mi ∈ {10,25,50}` (A-1) | `PlanRequest` (via `domain.vehicle` builders: `WeightBreakdown`, `VehicleProfile`, `RiskContext`) |
| `HeatmapRequestSerializer` | 1–3 polyline6 strings, each ≤ `HEATMAP_MAX_POLYLINE_CHARS` **before** decoding; strict decode via `domain.polyline6` (malformed → field error); each polyline ≥ 2 points; total decoded points ≤ `HEATMAP_MAX_POLYLINE_POINTS`; geographic rules of §7.9 via `domain.us_regions` (BIA-10 rev.); same departure & cargo rules | `HeatmapRequest` |
| `GeocodeQuerySerializer` | `q` 3–100 chars (trimmed), `limit ∈ [1,10]` default 5 | `(q, limit)` |

The serializer receives `context={"config": AppConfig, "clock": Clock}` from the view, so it never reads Django settings or calls `datetime.now()` directly (BA-5, BA-6). Serializers call only the pure domain helpers allowed by BIA-17. The same-location check is **not** done here (BIA-16; threshold unresolved, OD-1).

> **Analogy:** `serializer.is_valid()` + `serializer.validated_data` ≈ `schema.safeParse(body)` in zod.

### 5.3 Application services (`services/`)

| Service | Constructor dependencies | Public method | Raises |
|---|---|---|---|
| `TripPlanner` | `RoutingProvider`, `WeatherProvider`, `Clock`, `PlanningConfig` | `plan(req: PlanRequest) -> PlanResult` | `SameLocation`, `RoutingUnavailable`, `NoTruckRoute`, `NoTruckValidRoute`, `RouteTimingUnavailable` |
| `HeatmapService` | `WeatherProvider`, `Clock`, `HeatmapConfig` | `build(req: HeatmapRequest) -> HeatmapResult` | `HeatmapAreaTooLarge`, `WeatherUnavailable` |
| `GeocodeService` | `GeocodingProvider`, `GeocodeConfig` | `search(q: str, limit: int) -> list[Place]` | `GeocodingUnavailable` |

Responsibilities: sequence the workflow, create the request `Deadline` (a `domain.types` value, built from the injected `Clock`; BIA-3), call providers, call domain functions, **translate `ProviderError` into `AppError` or into degradation** (BA-4), and collect `Notice`s. Services never contain thresholds or ranking logic.

### 5.4 Domain modules (`domain/`)

Contracts follow BACKEND_ARCHITECTURE §6. Additions:

| Module | Functions (conceptual) | Notes |
|---|---|---|
| `vehicle.py` (BIA-2) | `build_weights(cargo_lb, empty_lb, max_gross_lb) -> WeightBreakdown`; `build_vehicle_profile(weights, dims) -> VehicleProfile`; `build_risk_context(weights) -> RiskContext` | Single place for "gross = empty + cargo" (D-011). `RiskContext` gets **cargo only** |
| `route_validation.py` (BIA-1) | `partition_truck_valid(routes) -> (valid, discarded)` | Discards routes carrying a normalized `RESTRICTION_VIOLATION` notice, **regardless of severity** (A-12, D-017). The adapter maps only the verified codes in §6.2.1 to that kind |
| `weather_alignment.py` | `snap_key(point, snap_deg) -> GridKey` (BIA-6); `nearest_hour(t)` (BIA-5); `sample_at(series, t)` | Returns `None` beyond horizon or when the fetch failed (A-13) |
| `types.py` (time primitives, BIA-3 rev.) | `Clock` Protocol: `now_utc() -> datetime`, `monotonic() -> float`, `sleep(seconds)`; `Deadline(expires_at_monotonic)` with `remaining(clock) -> float`, `expired(clock) -> bool`, and constructor `Deadline.after(clock, seconds)` | Pure value + interface only. No implementation of the clock lives in the domain; `SystemClock` is in `services/clock.py` and `FixedClock` in tests |
| `polyline6.py` (BIA-18) | `encode(points, precision=6) -> str`; `decode(text, precision=6) -> list[LatLon]` raising `PolylineError` | Strict: rejects characters outside ASCII 63–126, truncated varints, odd value counts and out-of-range lat/lon. Pure stdlib |
| `us_regions.py` (BIA-10 rev.) | `region_of(point) -> Region \| None`; `in_supported_extent(point) -> bool`; region data (bounding boxes, and simplified boundary polygons if approved, OD-2) | Data + pure geometry; used by serializers (§7.9) |
| `recommendation.py` (precision, review D) | `ranking_key(route)` applies the **approved comparison quantization** (§7.6) to full-precision values; `quantize_miles(x)`, `quantize_avg(x)` exported so presenters display exactly the compared values | The ranking is computed once in the domain; presentation can't change it |

All domain functions are deterministic and assert their invariants (e.g. aware-UTC datetimes, non-negative lengths). A violated assertion is a programming error → `500 INTERNAL_ERROR`, never a silent fallback.

### 5.5 Providers (`providers/`)

| Item | Responsibility |
|---|---|
| `base.py` | `typing.Protocol` interfaces (§6.1). Imported by services and fakes |
| `errors.py` | `ProviderError` family (§10.1) |
| `http.py` | One `HttpTransport` per provider wrapping that provider's `httpx.Client`. Constructed by `wiring.py` with the provider's timeouts/retry settings **and an injected `Clock`** (Protocol from `domain.types`). Provides: per-provider timeouts capped by `deadline.remaining(clock)`; **transient-only retry**, with `Retry-After` waits (`clock.sleep`) only if within the backoff cap **and** the `Deadline` (BA-7, BIA-3); **URL/credential redaction**; structured logging of provider, status, latency and retries; mapping of httpx exceptions/status codes to `ProviderError`; `close()` |
| Adapters | Build provider requests, parse provider JSON into **private DTOs**, normalize into domain types, classify provider notices, raise `ProviderError`s. No business decisions |

### 5.6 Presenters (`api/presenters.py`)

Pure functions `present_plan(result, config) -> dict`, `present_heatmap(result) -> dict`, `present_geocode(places) -> dict`. Responsibilities:
- the exact JSON shape of API_CONTRACTS
- ISO-8601 `Z` timestamps
- enum → lowercase strings (`RiskLevel.NO_TRAVEL → "no_travel"`)
- **display-only** numeric formatting (BIA-9 rev.):
  - miles and average risk are output using the **same quantization functions as the ranking key** (`recommendation.quantize_*`), so displayed numbers equal the compared numbers
  - weather values are output **unrounded**, as normalized; how they are formatted on screen is an open decision (OD-3)
- polyline6 encoding (`domain.polyline6`) of the **simplified** display geometry (`domain.geometry.simplify`, BIA-9 tolerance). Checkpoints are always computed on full geometry
- GeoJSON polygons with flat `r0..r48` and `c0..c48` for the heatmap (D-007, C-8)

Presenters never re-classify or re-rank anything (BA-3). `rank`, `ranking`, `deciding_criterion` and `reason` are copied from the domain `Recommendation`, never recomputed.

### 5.7 Configuration (`config/settings.py`, `trips/config.py`)

`settings.py` reads the environment once (django-environ) and builds an `AppConfig` (frozen dataclass composed of sub-configs). `trips/config.py` defines the dataclasses and a `load_app_config(env) -> AppConfig` that **validates** values: positive timeouts, `max_gross > empty`, cell steps ascending, retry max ∈ {0, 1}. It **fails fast** at startup if required secrets are missing in production (§11).

```text
AppConfig
  vehicle:   VehicleConfig(max_gross_lb, empty_truck_lb, height_in, width_in, length_in)
  planning:  PlanningConfig(departure_max_days, departure_grace_min, timing_tolerance_pct,
                            weather_snap_deg, display_simplify_m, plan_budget_s)
  heatmap:   HeatmapConfig(max_cells, cell_deg_steps, buffer_mi, hours=48, heatmap_budget_s)
  here:      HereConfig(api_key [secret], url, connect_s, read_s, retry_max, backoff_cap_s)
  open_meteo: OpenMeteoConfig(url, connect_s, read_s, retry_max, backoff_cap_s, batch_size, max_workers)
  mapbox:    MapboxGeocodingConfig(token [secret], url, connect_s, read_s, retry_max=0, country="us")
```

Secrets are stored in a small `Secret` wrapper whose `repr()` is `"***"`, so a config object accidentally logged never prints a key (part of BIA-11).

### 5.8 Composition root (`trips/wiring.py`) — BA-2, BIA-4

```text
Container (built lazily on first use in each worker process; guarded by a lock; owner pid recorded)
  pid              = os.getpid()
  clock            = SystemClock()                                   # services/clock.py
  here_transport   = HttpTransport(httpx.Client(...), here_cfg, clock)
  om_transport     = HttpTransport(httpx.Client(...), om_cfg, clock)
  mb_transport     = HttpTransport(httpx.Client(...), mb_cfg, clock)
  weather_executor = ThreadPoolExecutor(max_workers=open_meteo.max_workers,
                                        thread_name_prefix="weather")  # shared, bounded
  routing          = HereTruckRoutingProvider(here_cfg, here_transport)
  weather          = OpenMeteoWeatherProvider(om_cfg, om_transport, weather_executor)
  geocoding        = MapboxGeocodingProvider(mb_cfg, mb_transport)
  trip_planner     = TripPlanner(routing, weather, clock, planning_cfg)
  heatmap_service  = HeatmapService(weather, clock, heatmap_cfg)
  geocode_service  = GeocodeService(geocoding, geocode_cfg)
  close()          = idempotent: executor.shutdown(wait=True, cancel_futures=True); each transport.close()

get_container() -> Container     # used by views; rebuilds if container.pid != os.getpid() (fork guard)
shutdown()                       # closes the current container (idempotent); called by atexit + gunicorn worker_exit
override_container(container)    # context manager for tests; restores and closes on exit
reset_container()                # test helper: close + forget (autouse fixture)
```

- **Only `wiring.py` names concrete adapter classes.**
- Exactly one routing adapter is wired. There is no fallback provider and no car mode (A-12).
- **Nothing is created at import time.** HTTP clients and the executor exist only after `get_container()` runs inside a worker. Lifecycle details: §12.2.

> **Node analogy:** a module that exports `getContainer()` returning singletons created at first use, like a hand-rolled version of NestJS's DI container.

### 5.9 Error handling

Covered in §10.

### 5.10 Logging & request IDs

Covered in §13.

---

## 6. External integrations

### 6.1 Provider interfaces (`providers/base.py`)

```text
class RoutingProvider(Protocol):
    def get_routes(self, origin: LatLon, destination: LatLon, departure_utc: datetime,
                   vehicle: VehicleProfile, max_alternatives: int, deadline: Deadline
                  ) -> RoutingResult: ...

class WeatherProvider(Protocol):
    def get_hourly(self, points: Sequence[GridKey], start_utc: datetime, end_utc: datetime,
                   deadline: Deadline) -> WeatherBatchResult: ...
    # never raises for partial failure; per-key series carry fetch_failed

class GeocodingProvider(Protocol):
    def search(self, query: str, limit: int, deadline: Deadline) -> list[Place]: ...
```

Only normalized **domain types** cross these interfaces. Provider JSON never leaves the adapter.

### 6.2 HERE Routing v8 truck adapter (`here_routing.py`), verified in T2.00 (2026-11-26)

Evidence: [T2.00 findings](tasks/T2.00-here-routing-verification.md#findings-executed-2026-11-26) and artifacts in `docs/tasks/T2.00-artifacts/`.

| Concern | Design | Verification |
|---|---|---|
| Endpoint & auth | `GET {HERE_ROUTING_URL}` with `apiKey` query parameter, server-side only; redacted from all logs | ✅ Works (F-0) |
| Request | `transportMode=truck`, origin/destination, `departureTime` (ISO with offset or `Z`), `alternatives=2`, **`return=polyline,summary,routeLabels`**, **`spans=length,duration,dynamicSpeedInfo`** (D-016). `actions` are not requested; they aren't used | ✅ All parameters accepted (F-1, F-12) |
| Vehicle | `VehicleProfile` → `vehicle[grossWeight]` kg (ceil), `vehicle[height/width/length]` cm (ceil) via `domain.units`. Use the `vehicle[...]` namespace (legacy `truck[...]` also accepted, not used) | ✅ Units confirmed; weight and height honoured (F-1, F-5, F-6) |
| Geometry | Flexible polyline per section (v1, **precision 6**, no 3rd dimension) → `list[LatLon]` | ✅ (F-2) |
| Sections | Each HERE section → `RouteSection` (points, per-span lengths/durations expanded to segments, `summary.duration`, `summary.length`, departure/arrival UTC). Multiple sections are concatenated in order | ✅ One section per route in all US tests; multi-section not observed |
| Segment timing | **HERE speed spans only** (D-016): each span `{offset, length, duration, dynamicSpeedInfo{trafficSpeed, baseSpeed (m/s), turnTime (s)}}`. `span.duration` (integer s, includes `turnTime`) is the span's travel time. Within a span, time is interpolated by length (constant-speed unit). Validation per BA-12 / BACKEND_ARCHITECTURE §6.1 (coverage, finite ≥ 0, sum within 5% of `summary.duration`). **No fallback to `actions`**; failure → route discarded (`timing_unavailable`) | ✅ R-4b: per-span durations sum to the total at 0.000% across 3 alternatives (F-12) |
| Timestamps | `departure.time` / `arrival.time` carry the **local offset of each place** (e.g. `-06:00` origin, `-07:00` destination) → parse → aware UTC | ✅ (F-2) |
| Notices | Map HERE notices → `RouteNotice(kind, severity, code, detail)`. `kind = RESTRICTION_VIOLATION` **only** for codes in the verified list (D-017, §6.2.1), **whatever the severity**; everything else → `OTHER` (logged) | ✅ (F-6) |
| Empty result | HTTP 200 with `routes: []` and notice `noRouteFound` (severity critical) → `RoutingResult(routes=[])` → service raises `NO_TRUCK_ROUTE`. No special error-body handling needed (resolves C-10) | ✅ (F-7) |
| Errors | timeouts/5xx → `ProviderUnavailable` (after transient retry); 401/403 → `ProviderAuthError` (observed 401 body: `{"error":"Unauthorized","error_description":"…"}`, key not echoed); 429 → `ProviderRateLimited`; 400 → `ProviderRequestRejected`; malformed → `ProviderBadResponse` | ✅ 401 verified (F-8); 400/429 shapes not observed |
| Retry guidance | Generic BA-7 policy | None observed in HERE responses |
| Quota / display terms | — | ❌ V-5, V-6 open (owner to check the HERE portal/terms) |

#### 6.2.1 Verified restriction-violation codes (D-017)

| Code | Evidence | Meaning | Handling |
|---|---|---|---|
| `violatedAdminWideVehicleRestriction` | **Observed** in R-6 (height 500 cm in NYC), severity `info`, details `{type:"adminWideRestriction", cause:"…height limit of 413 cm", country, state, maxHeight}` | The route breaks a region-wide (state/country) vehicle restriction for our vehicle (e.g. NY height limit 413 cm) | `RESTRICTION_VIOLATION` → route discarded |
| `violatedVehicleRestriction` | **Documented** by HERE (notice reference: "Violated vehicle restriction", severity `critical`, details such as `maxGrossWeight` / `maxWeight`); not triggered in our tests | Part of the route breaks a specific vehicle restriction (weight, height, …) | `RESTRICTION_VIOLATION` → route discarded |

Explicitly **not** restrictions (observed): `tollTransponder` (info: toll needs a transponder) and `noRouteFound` (top-level: no route). Any other code → `OTHER`, logged with its code, route kept. New codes are added to this table only with evidence and owner approval. Matching uses this explicit list, never a broad pattern.

### 6.3 Open-Meteo adapter (`open_meteo.py`) ⚠ V-8, V-11

| Concern | Design | Verification |
|---|---|---|
| Request | Multi-location `latitude=…&longitude=…` lists; `hourly=wind_speed_10m,wind_gusts_10m,rain,showers,snowfall`; `wind_speed_unit=mph`; `precipitation_unit=inch`; `timezone=UTC`; time window via start/end hour parameters | ⚠ V-8 (window params, units), V-11 (locations per request) |
| Batching | `GridKey`s chunked by `batch_size` (initial 100); chunks run on the shared executor (initial 4 workers) (BA-8). Each submission is wrapped in `contextvars.copy_context().run`, so the request ID reaches log lines written in executor threads | ⚠ V-11 limits; defaults lowered if needed |
| Normalization | `HourlyWeather(time_utc, sustained_wind_mph, gust_mph, rain_in_per_hr = rain + showers, snow_in_per_hr)`; units read from `hourly_units` and converted; unknown unit → `None` (A-9); naive times tagged UTC; negatives clamped to 0 and logged | ⚠ V-8 (`snowfall` unit label) |
| Horizon | `horizon_end_utc` = last hour returned per series (A-13) | — |
| Partial failure | A failed chunk (after transient retry) → its series `fetch_failed=True`. The adapter never raises for partial failure | — |
| Errors | All chunks failed → still returns all `fetch_failed`; the **service** decides (degrade in plan, 503 in heatmap) | — |

### 6.4 Mapbox geocoding adapter (`mapbox_geocoding.py`) ⚠ V-7

| Concern | Design |
|---|---|
| Request | Forward geocoding with `country=us`, `autocomplete=true`, `limit`, server token (secret) |
| Normalization | `Place(label, point)` |
| Retry | None (BA-7: interactive) |
| Errors | Any failure → `ProviderError` → service raises `GeocodingUnavailable` (503) |
| Storage | Results are not stored (stateless; respects temporary-geocoding terms ⚠ V-7) |
| Version | Geocoding API version (v5 vs v6) and quotas to confirm in T4.19 ⚠ V-7 |

**Maps-related backend functionality:** none. Map tiles are loaded by the browser directly from Mapbox with the public, URL-restricted token. The backend neither proxies tiles nor uses the public token.

### 6.5 Provider isolation guarantees

1. Provider JSON is parsed into **private DTOs** inside the adapter (BIA-12) and converted to domain types before returning.
2. Provider units and time formats never leave the adapter.
3. Provider error formats never leave the adapter (→ `ProviderError`).
4. Replacing a provider = new adapter + one line in `wiring.py` (+ an owner decision for routing).

---

## 7. Core workflows

### 7.1 Route planning — overview sequence

```mermaid
sequenceDiagram
    autonumber
    participant V as PlanTripView
    participant T as TripPlanner
    participant DV as domain.vehicle / geometry
    participant R as RoutingProvider (HERE ⚠ T2.00)
    participant RV as domain.route_validation
    participant RP as domain.route_profile
    participant DD as domain.route_dedup
    participant CP as domain.checkpoints
    participant WE as Weather evaluation (§7.5)
    participant RC as domain.recommendation

    V->>T: plan(PlanRequest)
    T->>T: deadline = Deadline.after(clock, plan_budget_s)
    T->>DV: haversine(origin, destination) < SAME_LOCATION_THRESHOLD? (OD-1: value unresolved)
    alt same location
        T-->>V: raise SameLocation (422)
    end
    T->>R: get_routes(..., VehicleProfile[gross], max_alternatives=2, deadline)
    alt ProviderError
        R-->>T: ProviderUnavailable / Auth / RateLimited / Rejected / BadResponse
        T-->>V: raise RoutingUnavailable (503) — no car fallback
    end
    R-->>T: RoutingResult(routes 0..3 with normalized notices)
    alt zero routes
        T-->>V: raise NoTruckRoute (422)
    end
    T->>RV: partition_truck_valid(routes)
    alt none valid
        T-->>V: raise NoTruckValidRoute (422)
    end
    T->>RP: validate_timing(route) for each valid route
    alt none with reliable timing
        T-->>V: raise RouteTimingUnavailable (502)
    end
    T->>DD: dedupe(timed routes)
    T->>RP: build_profile(route) (scale to route total, BA-12)
    T->>CP: place_checkpoints(profile, spacing, departure_utc)
    T->>WE: evaluate(all checkpoints, RiskContext[cargo], deadline)
    WE-->>T: CheckpointRisk per checkpoint + weather notices
    T->>T: summarize each route (domain.aggregation)
    T->>RC: recommend(evaluated routes)
    T-->>V: PlanResult(routes, recommendation, notices)
```

**Plain language:**
1. Reject trips whose origin and destination are the same place.
2. Ask HERE for truck routes using the **gross** weight.
3. Remove any route HERE says breaks a truck restriction.
4. Remove any route without trustworthy timing.
5. Remove duplicates.
6. Place checkpoints every 10, 25 or 50 miles and compute arrival times.
7. Evaluate weather at those times using the **cargo** weight.
8. Summarize each route and rank them.

Any routing problem stops the request with a clear error; weather problems only degrade the result.

### 7.2 Generating & validating up to three truck routes

| Step | Owner | Rule | Outcome |
|---|---|---|---|
| Request alternatives | adapter | `alternatives=2` (⚠ T2.00 max); never assumes 3 come back | 0–3 `RawRoute`s |
| Zero routes | service | — | `422 NO_TRUCK_ROUTE` |
| Restriction filter | `domain.route_validation` | discard routes with a `RESTRICTION_VIOLATION` notice of **any severity** (A-12, D-017; verified codes in §6.2.1) | notice `TRUCK_ROUTE_DISCARDED{reason:"restriction_violation"}` per route; none left → `422 NO_TRUCK_VALID_ROUTE`. This stays distinct from `422 NO_TRUCK_ROUTE` (HERE returned no routes at all) |
| Timing filter | `domain.route_profile.validate_timing` | BA-12 rules (route-level duration valid **and** reliable segment timing within tolerance) | notice `TRUCK_ROUTE_DISCARDED{reason:"timing_unavailable"}`; none left → `502 ROUTE_TIMING_UNAVAILABLE` |
| De-duplication | `domain.route_dedup` | ≥ 90% of the shorter route within ~100 m (D-012); keep the provider's earlier route | dropped silently counted |
| Count check | service | fewer than 3 remain | notice `FEWER_ROUTES_AVAILABLE{requested:3, returned:n}` (D-005) |
| Never | — | no via-waypoints, no synthetic routes, no car routing (D-005, A-12) | — |

Filter order: restriction → timing → dedup. Dedup runs last, so a valid route is never dropped as a "duplicate" of a route that is itself invalid.

### 7.3 Route geometry & checkpoint generation

1. **Flatten sections** (`RouteSection`s in order) into one point list with parallel `segment_length_m` and `segment_duration_s` arrays. Section joins share the boundary point, which is counted once.
2. `build_profile` → `cum_miles[i]`, `cum_seconds[i]`, scaled to the route-level duration only after `validate_timing` passed (BA-12).
3. `mile_markers(length, spacing)` → `0, N, 2N, …, length` (destination always included, not duplicated).
4. `place_checkpoints` → binary search in `cum_miles`, linear interpolation of position **and** elapsed seconds; `eta_utc = departure_utc + seconds` (aware UTC).
5. Midpoint ownership `owned_start_mi/owned_end_mi` (A-5), with guaranteed full coverage of the route length.

### 7.4 ETA calculation at checkpoints

`eta_utc(m) = departure_utc + interp(cum_seconds, cum_miles, m)`. Timing comes **only** from provider data (BA-12). There is no average-speed estimate anywhere. The destination ETA equals `departure_utc + route-level duration`, consistent with HERE's own arrival time (⚠ T2.00 confirms the arrival-time semantics).

### 7.5 Weather sampling & risk evaluation — sequence

```mermaid
sequenceDiagram
    autonumber
    participant T as TripPlanner
    participant WA as domain.weather_alignment
    participant W as WeatherProvider (Open-Meteo ⚠ V-8/V-11)
    participant RK as domain.risk
    participant AG as domain.aggregation

    T->>WA: snap_key(checkpoint.point) for all checkpoints of all routes
    WA-->>T: unique GridKeys (deduplicated across routes)
    T->>T: window = [floor_hour(departure_utc), ceil_hour(max ETA)]
    T->>W: get_hourly(keys, window, deadline)
    Note over W: chunks of batch_size run in parallel on the shared executor<br/>transient-only retry (BA-7) · units normalized (A-9) · times → aware UTC
    W-->>T: WeatherBatchResult {key → WeatherSeries(hours, horizon_end_utc, fetch_failed)}
    loop each checkpoint
        T->>WA: sample_at(series[key], eta_utc)
        WA-->>T: HourlyWeather (nearest hour, BIA-5) or None (failed / beyond horizon)
        T->>RK: assess(sample, RiskContext[cargo])
        RK-->>T: CheckpointRisk(known level, status complete/incomplete/unavailable)
    end
    T->>AG: summarize(route checkpoints, risks, length)
    AG-->>T: RouteRiskSummary (level miles, weighted avg, coverage %, preliminary)
    T->>T: notices: WEATHER_PROVIDER_DEGRADED (any fetch_failed),<br/>FORECAST_HORIZON_REACHED (any ETA > horizon), INCOMPLETE_WEATHER (any coverage < 100%)
```

Rules preserved:
- sustained wind only, gusts display-only (A-8)
- hourly intensity in in/hr, normalized units (A-9)
- `[lower, upper)` bands (A-2)
- max of known conditions (A-3)
- load rules on **cargo** (D-011)
- missing ≠ Low / No Travel (A-11)
- known risk + Incomplete status (D-014)
- never extrapolated past the horizon (A-13)

### 7.6 Ranking & recommendation

`domain.recommendation.recommend(routes)`:
- sort key `(no_travel_mi, severe_mi, high_mi, avg_risk, duration_s, provider_index)` (A-4)
- status precedence: `no_safe_route` (the winner has known No-Travel miles) > `provisional` (any route coverage < 100%) > `recommended` (D-014)
- `deciding_criterion` and `reason` come from comparing the winner with the runner-up, using the same key

Completeness never changes the sort order (D-014).

#### 7.6.1 Ranking precision (review D)

**What the approved documents require.** ROUTE_RECOMMENDATION §2 (approved with A-4) and BACKEND_ARCHITECTURE §6 (approved) **explicitly** quantize the comparison: miles to 0.1 mi and average risk to 0.01 *inside the ranking key*. The stated reason is to stop floating-point noise (12.500000001 vs 12.499999998) from deciding criteria 1–3, so that ties are real ties. Duration is compared in seconds and the provider index exactly. This is a **comparison tolerance required by an approved document**, not display rounding, so this document keeps it unchanged.

| Value | Stored internally | Used for ranking | Used for display |
|---|---|---|---|
| No-Travel / Severe / High miles | full float precision | `quantize_miles(x)` (0.1 mi, the approved key) | the **same** `quantize_miles(x)` |
| Average risk | full float precision | `quantize_avg(x)` (0.01, the approved key) | the same `quantize_avg(x)` |
| Duration | full float seconds | full precision (approved: duration in seconds, no rounding stated) | integer seconds in the API; formatted by the UI |
| Provider index | int | exact | `provider_index` |

**Guarantees:**
1. Internal values are never overwritten by rounded values. Quantization exists only inside `ranking_key` and the helper functions.
2. The ranking is computed **once**, in the domain. Presenters copy `rank`, `ranking`, `deciding_criterion` and `reason`; they never sort.
3. Because API miles/average values use the *same* quantization functions as the ranking key, a user reading the API sees exactly the numbers that were compared. A difference that decided the ranking is always visible, and numbers that display equal were treated as tied.
4. The quantization method is defined once: decimal **half-up** on the value's decimal representation, so floats like `12.25` behave predictably. It must be identical in the key and in the presenter. This method detail is not specified by the approved documents and is listed as minor open item OD-4.
5. Duration ties under one display unit (e.g. 40 s): the reason text states the exact difference ("about 1 min faster" or "40 s faster"), so a decision by duration is never invisible.

If you'd prefer *no* quantization (pure full precision) for criteria 1–4, that would change the approved ROUTE_RECOMMENDATION §2 and needs a separate decision. It is not done here.

### 7.7 Heatmap generation — sequence

```mermaid
sequenceDiagram
    autonumber
    participant V as HeatmapView
    participant S as HeatmapRequestSerializer
    participant H as HeatmapService
    participant CO as domain.corridor
    participant W as WeatherProvider (⚠ V-8/V-11)
    participant WA as domain.weather_alignment
    participant RK as domain.risk
    participant P as present_heatmap

    V->>S: validate polylines (§7.9: size caps → strict decode → point caps → US geography), departure, cargo
    S-->>V: HeatmapRequest(route_points, departure_utc, RiskContext[cargo])
    V->>H: build(request)
    H->>H: deadline = Deadline.after(clock, heatmap_budget_s)
    H->>CO: choose_cell_size(routes, steps, max_cells, buffer_mi)
    alt no step fits
        CO-->>H: AreaTooLarge(required, max)
        H-->>V: raise HeatmapAreaTooLarge (422)
    end
    CO-->>H: cell_deg (+ reduced? flag)
    H->>CO: build_cells(routes, cell_deg, buffer_mi)
    H->>W: get_hourly(cell centres, floor_hour(departure) → ceil_hour(departure + 48 h), deadline)
    W-->>H: series per cell
    alt every series fetch_failed
        H-->>V: raise WeatherUnavailable (503)
    end
    loop h = 0..48, each cell
        H->>WA: sample_at(series, departure_utc + h hours)
        H->>RK: assess(sample, RiskContext)
        RK-->>H: score 0–4 (known risk) or -1 (Weather Unavailable)
    end
    H-->>V: HeatmapResult(hours, horizon, cell_deg, cells, stats, notices)
    V->>P: present_heatmap(result)
    P-->>V: GeoJSON cells with flat r0..r48
```

- Coverage is never truncated. A reduced resolution adds the `HEATMAP_RESOLUTION_REDUCED` notice; a corridor too large even at the coarsest step is a `422` (BA-9).
- The heatmap workflow is **independent** of the plan workflow (D-006). It needs no plan state, only the polylines the client sends back.
- The frontend loads the response once; the slider never calls the backend.
- Time window (consistency fix): the fetch ends at `ceil_hour(departure + 48 h)`, not `departure + 48 h`. With a non-hour departure such as 08:30, frame 48 maps to the *later* hour under BIA-5, and that hour must be inside the requested window. Otherwise it would wrongly become Weather Unavailable.

### 7.8 Geocoding

`GeocodeView` → `GeocodeQuerySerializer` → `GeocodeService.search` → `MapboxGeocodingProvider` (`country=us`, no retry) → `present_geocode` → `{results:[…]}`. An empty list means no US match (A-15). Any provider failure → `503 GEOCODING_PROVIDER_UNAVAILABLE`.

### 7.9 Heatmap input & geographic validation (review F, BIA-10 rev.)

**What the approved documents say.** A-15 restricts **address search** to the US, and its approved edge-case note states: *"Coordinates near borders (e.g. a route dipping into Canada between US points) are allowed; only search is restricted."* A rule rejecting every polyline point outside US territory would therefore **contradict A-15**: a legitimate HERE route such as Detroit → Buffalo through Ontario would be refused. The design below prevents points outside the supported regions while honouring A-15. Where it goes further than A-15, it is marked as an open decision.

**Validation pipeline (serializer, in this order; first failure → 400 `VALIDATION_ERROR` with field details):**

| # | Check | Limit (initial, configurable) | Why first |
|---|---|---|---|
| 1 | Request body size | `REQUEST_MAX_BODY_BYTES` 1 MiB, checked against `Content-Length` before parsing **and** enforced by Django's `DATA_UPLOAD_MAX_MEMORY_SIZE` (⚠ verify in T3 that DRF's JSON parser path is covered; add an explicit `Content-Length` guard if not) | Cheapest; stops oversized payloads before any work |
| 2 | JSON shape | `routes` is a list of 1–3 strings | — |
| 3 | Per-polyline string length | `HEATMAP_MAX_POLYLINE_CHARS` 200,000 | Bounds decode CPU before decoding |
| 4 | Strict decode (`domain.polyline6`, BIA-18) | chars in ASCII 63–126; no truncated varint; even number of values; each lat ∈ [-90, 90], lon ∈ [-180, 180] | Malformed input is rejected, never "best-effort" decoded |
| 5 | Point counts | each polyline ≥ 2 points; total ≤ `HEATMAP_MAX_POLYLINE_POINTS` 20,000 | Bounds corridor/cell work |
| 6 | **Supported extent** (every point) | point must lie inside one of the three region extents below | Rejects far-away / foreign-continent coordinates |
| 7 | **US endpoints** (first and last point of each polyline) | must lie inside a US region (contiguous US, Alaska or Hawaii) per `domain.us_regions` | Mirrors A-15: trips start and end in the US |

**Region extents (`domain.us_regions`, data only, pure checks):**

| Region | Supported extent (lat, lon) | Notes |
|---|---|---|
| Contiguous US | 24.0 … 50.0 N, −125.5 … −66.5 | Generous box. It deliberately includes border strips of southern Canada and northern Mexico so that A-15 "dipping" routes pass |
| Alaska | 51.0 … 71.6 N, −179.99 … −129.5 | Aleutian points beyond the antimeridian (lon > 172 E) are not supported (no road network) |
| Hawaii | 18.8 … 22.4 N, −160.4 … −154.7 | Inter-island trips are not routable by truck anyway |

**Limitations of this design (to approve or change, OD-2):**
- Bounding boxes accept non-US land and sea inside the boxes (e.g. Toronto, Tijuana). This is acceptable for route points under A-15, but it means the **endpoint** check is only as strict as the region model:
  - With **boxes only**, an endpoint in Toronto would pass.
  - Strict endpoint checking needs **simplified US boundary polygons** (static public-domain data, e.g. Natural Earth, embedded in `us_regions`; no dependency). This adds a data file and a point-in-polygon check, with a tolerance (~10 km) for coastline and border simplification.
- Routes between the contiguous US and Alaska transit Canada for 1,500+ mi, outside every extent, so they would be **rejected**. A-15 doesn't address full transits; this needs an owner decision (OD-2).
- Whether `/trips/plan` origin/destination must also pass the US-endpoint check is **not specified** by the approved documents. A-15 restricts search only. Proposed: same endpoint rule for `/trips/plan` (OD-2).

**Resolved (OD-2, 2026-11-25):** bounding boxes only, for all points and endpoints, on both `/trips/heatmap` and `/trips/plan`. Contiguous-US ↔ Alaska transits are rejected. No boundary-polygon data file. The known consequence: endpoints inside the boxes but outside the US (e.g. Toronto) pass validation. That is accepted, because address search is US-only (A-15).

**Malformed-input handling.** Every failure in steps 1–7 is a 400 with a field-level message such as `"routes[1]: invalid polyline encoding at character 1532"` or `"routes[0]: point 17 outside supported US regions"`. Input is never truncated, auto-corrected or partially accepted.

---

## 8. Domain models & data contracts

### 8.1 Three kinds of models

| Kind | Where | Purpose | Example |
|---|---|---|---|
| **Domain objects** | `domain/types.py` | Internal, provider-independent, immutable (frozen dataclasses / enums) | `RawRoute`, `Checkpoint`, `CheckpointRisk` |
| **API schemas** | `api/serializers.py` (requests) + `api/presenters.py` (responses), mirrored by `tests/contracts/` JSON Schemas | The public contract of API_CONTRACTS | `PlanRequestSerializer`, plan response dict |
| **Provider DTOs** | Private inside each adapter (TypedDicts / parse functions) | Exact provider JSON shape; never exported | `_HereSection`, `_OpenMeteoLocation` |

> **TS analogy:** domain objects ≈ your app's internal `type`s; API schemas ≈ zod schemas at the API boundary; provider DTOs ≈ the raw `fetch` response types you convert immediately.

### 8.2 Domain object catalogue

The fields refine BACKEND_ARCHITECTURE §5 (conceptual). Final names are fixed in T2.02.

| Requested concept | Domain type | Key fields | Notes |
|---|---|---|---|
| Coordinates | `LatLon` | `lat, lon` | — |
| Weights | `WeightBreakdown` | `cargo_weight_lb, empty_truck_weight_lb, gross_vehicle_weight_lb` | Three separate values (D-015) |
| Vehicle (router) | `VehicleProfile` | `gross_vehicle_weight_lb, height_in, width_in, length_in` | **No cargo field** |
| Risk input | `RiskContext` | `cargo_weight_lb` | **No gross field** |
| Requests | `PlanRequest`, `HeatmapRequest` | see BACKEND_ARCHITECTURE §5.1 | Aware UTC times |
| **Route section** | `RouteSection` (BIA-7) | `points, segment_length_m[], segment_duration_s[] (None = missing), summary_duration_s?, summary_length_m?, departure_utc?, arrival_utc?` | Provider-normalized |
| **Route segment** | *(implicit)* index `i` = `points[i] → points[i+1]` with `segment_length_m[i]`, `segment_duration_s[i]` | Arrays, not one object per segment (performance: tens of thousands of segments) | BIA-7 |
| Provider notice | `RouteNotice` | `kind: RESTRICTION_VIOLATION \| OTHER, severity: CRITICAL \| INFO, code, detail` | Normalized (BIA-1) |
| **Route** | `RawRoute` | `provider_index, sections[], notices[], label?, duration_source` (always `"speed_spans"`, D-016) + flattened views `points, segment_length_m, segment_duration_s, total_length_m, total_duration_s` | Matches approved `RawRoute` fields plus `sections`/`notices` (BIA-7) |
| Routing result | `RoutingResult` | `routes: list[RawRoute]` | — |
| Route profile | `RouteProfile` | `points, cum_miles[], cum_seconds[], length_mi` | Built only after timing validation |
| **Checkpoint** | `Checkpoint` | `index, mile, point, eta_utc, owned_start_mi, owned_end_mi` | A-5 |
| Weather key | `GridKey` | `(lat_idx, lon_idx, snap_deg)` + `centre: LatLon` | BIA-6 |
| **Weather observation** | `HourlyWeather` | `time_utc, sustained_wind_mph?, gust_mph?, rain_in_per_hr?, snow_in_per_hr?` | A **forecast** value for one hour (named "observation" in the brief) |
| Weather series | `WeatherSeries` | `key, hours[], horizon_end_utc?, fetch_failed` | — |
| Weather batch | `WeatherBatchResult` | `series: dict[GridKey, WeatherSeries]` | — |
| **Weather risk** | `CheckpointRisk` | `level? (known), weather_status, wind_level, wind_level_base, rain_level, snow_level, load_rule_applied?, missing_variables, dominant_factors, reasons` | D-014 |
| **Risk distribution** | `RouteRiskSummary` | `miles_by_level, no_travel_miles, severe_miles, high_miles, incomplete_miles, unavailable_miles, coverage_pct, average_risk?, max_level?, metrics_preliminary` | A-5, A-6, A-11 |
| Evaluated route | `EvaluatedRoute` | `route_id, name, raw, profile, checkpoints, risks, summary` | — |
| **Route recommendation** | `Recommendation` | `status, route_id, ranking, deciding_criterion, reason` | A-4, D-014 |
| Notice | `Notice` | `code, severity, message, details` | API notice codes |
| Plan result | `PlanResult` | `request echo, weights, vehicle, routes, recommendation, notices` | — |
| **Heatmap cell** | `GridCell` | `key, polygon[], centre, scores[49] (-1..4)` | D-007 |
| Heatmap result | `HeatmapResult` | `hours_utc[49], horizon_end_utc?, cell_size_deg, cells, stats, notices` | BA-9 |
| Place | `Place` | `label, point` | Geocoding |
| Time interface | `Clock` (Protocol) | `now_utc()`, `monotonic()`, `sleep(s)` | Interface only; implemented by `services/clock.SystemClock` and test `FixedClock` (BIA-3 rev.) |
| Time budget | `Deadline` | `expires_at_monotonic` | Monotonic, so wall-clock jumps don't affect it (BIA-3 rev.) |
| US region | `Region` (enum) + extents | `CONTIGUOUS`, `ALASKA`, `HAWAII` | §7.9 (BIA-10 rev.) |

### 8.3 Error models

| Family | Location | Types |
|---|---|---|
| **Provider errors** (technical) | `providers/errors.py` | `ProviderError(provider, retryable: bool)` → `ProviderTimeout`, `ProviderConnectionError`, `ProviderUnavailable` (5xx after retry), `ProviderAuthError` (401/403), `ProviderRateLimited(retry_after_s?)` (429), `ProviderRequestRejected` (400/404/422), `ProviderBadResponse` (unparseable / schema mismatch) |
| **Application errors** (user outcome) | `trips/errors.py` | `AppError(code, http_status, message, details)` → `SameLocation`, `NoTruckRoute`, `NoTruckValidRoute`, `RouteTimingUnavailable`, `RoutingUnavailable`, `GeocodingUnavailable`, `WeatherUnavailable`, `HeatmapAreaTooLarge` |
| **Domain outcomes** | `domain/types.py` | Plain result values, not exceptions: `TimingUnavailable`, `AreaTooLarge` |
| **Domain input errors** | `domain/polyline6.py` | `PolylineError(position, reason)`. Raised by the pure codec and converted by the serializer into a 400 field error (never escapes as a 500) |

Provider errors never cross the API boundary; services always translate them (BA-4).

---

## 9. API design

### 9.1 Endpoint → service mapping

| Endpoint | Serializer | Service | Presenter | Success | Possible errors |
|---|---|---|---|---|---|
| `POST /api/v1/trips/plan` | `PlanRequestSerializer` | `TripPlanner.plan` | `present_plan` | 200 | 400 `VALIDATION_ERROR`, 422 `SAME_LOCATION`, 422 `NO_TRUCK_ROUTE`, 422 `NO_TRUCK_VALID_ROUTE`, 429 `RATE_LIMITED`, 502 `ROUTE_TIMING_UNAVAILABLE`, 503 `ROUTING_PROVIDER_UNAVAILABLE`, 500 `INTERNAL_ERROR` |
| `POST /api/v1/trips/heatmap` | `HeatmapRequestSerializer` | `HeatmapService.build` | `present_heatmap` | 200 | 400, 422 `HEATMAP_AREA_TOO_LARGE`, 429, 503 `WEATHER_PROVIDER_UNAVAILABLE`, 500 |
| `GET /api/v1/geocode` | `GeocodeQuerySerializer` | `GeocodeService.search` | `present_geocode` | 200 (possibly empty list) | 400, 429, 503 `GEOCODING_PROVIDER_UNAVAILABLE`, 500 |
| `GET /api/v1/health` | — | — | inline | 200 `{"status":"ok"}` | — |

Response bodies follow [API_CONTRACTS.md](API_CONTRACTS.md) **v1.0** (T2.01 rev. 3). Non-fatal conditions are **notices in a 200 response**:
- `FEWER_ROUTES_AVAILABLE`
- `TRUCK_ROUTE_DISCARDED`
- `INCOMPLETE_WEATHER`
- `FORECAST_HORIZON_REACHED`
- `WEATHER_PROVIDER_DEGRADED`
- `HEATMAP_RESOLUTION_REDUCED`

### 9.2 Validation split

| Check | Where | Error |
|---|---|---|
| Types, ranges, enums, offsets required, departure window, cargo bounds, polyline size/decode/points/geography (§7.9) | serializer | 400 `VALIDATION_ERROR` |
| Origin ≈ destination | `TripPlanner` via `domain.geometry` (straight-line haversine) | 422 `SAME_LOCATION`. The 422 mapping and the "< 1 mi" figure appear in approved BACKEND_ARCHITECTURE §8.2, but the **threshold was never decided as a business rule** (it originated as a Phase 0 edge-case assumption, and PROJECT_REQUIREMENTS §8 calls it a "validation error"). Threshold **unresolved: OD-1**; placement BIA-16 |
| Route existence / validity / timing | `TripPlanner` | 422 / 502 |
| Corridor too large | `HeatmapService` | 422 |

### 9.3 Response headers

- `X-Request-ID` on every response (BA-10)
- `Content-Type: application/json`
- gzip when the client accepts it
- `Retry-After` on 429 (DRF default)

---

## 10. Error handling

### 10.1 Translation flow

```mermaid
flowchart LR
    A["Adapter call"] -->|"httpx exception / status"| H["http.py<br/>transient? retry once within cap & deadline"]
    H -->|still failing / non-transient| PE["ProviderError subclass"]
    PE --> S{"Service: which use case?"}
    S -- "routing (plan)" --> E1["RoutingUnavailable 503"]
    S -- "geocoding" --> E2["GeocodingUnavailable 503"]
    S -- "weather (plan)" --> DG["degrade: series fetch_failed → Weather Unavailable<br/>+ WEATHER_PROVIDER_DEGRADED · provisional"]
    S -- "weather (heatmap), all failed" --> E3["WeatherUnavailable 503"]
    S -- "weather (heatmap), some failed" --> DG2["cells -1 for failed keys"]
    E1 & E2 & E3 --> EH["exception_handler → {error:{code,message,details}}"]
```

### 10.2 Retry classification in `http.py` (BA-7, owner clarification)

| Condition | `retryable` | Behaviour |
|---|---|---|
| Connect/read timeout, connection error | yes | ≤ `retry_max` (initial 1) |
| 500, 502, 503, 504 | yes | ≤ `retry_max`; honour `Retry-After` **only if** ≤ backoff cap (initial 2 s) **and** ≤ deadline remaining; otherwise no retry |
| 400, 404, 422 | no | `ProviderRequestRejected` |
| 401, 403 | no | `ProviderAuthError` |
| 429 | no | `ProviderRateLimited` (`Retry-After` logged) |
| Unparseable body | no | `ProviderBadResponse` |
| Mapbox geocoding | — | `retry_max = 0` |

### 10.3 Exception handler

- `AppError` → its status and code.
- DRF `ValidationError` → 400 `VALIDATION_ERROR` with per-field details.
- `Throttled` → 429 `RATE_LIMITED`.
- `ParseError` (malformed JSON) → 400 `VALIDATION_ERROR`.
- Anything else → 500 `INTERNAL_ERROR`, logged once with stack trace and `request_id`.

User messages are fixed strings per code. Provider URLs, keys, bodies and stack traces never appear in a response.

---

## 11. Configuration, secrets & environment

### 11.1 Variables

The approved variables (BACKEND_ARCHITECTURE §9.2) are kept as they are, with the same defaults. **New, proposed** variables:

| Variable | Initial default | Purpose | Proposal |
|---|---|---|---|
| `PLAN_TIME_BUDGET_S` | `25` | Deadline for one plan request (BA-7 "time budget") | BIA-3 |
| `HEATMAP_TIME_BUDGET_S` | `20` | Deadline for one heatmap request | BIA-3 |
| `WEATHER_SNAP_DEG` | `0.1` | Weather coordinate snapping (SYSTEM_ARCHITECTURE §3.5) | BIA-6 |
| `HEATMAP_BUFFER_MI` | `20` | Corridor half-width around routes | BIA-15 |
| `DISPLAY_SIMPLIFY_TOLERANCE_M` | `15` | Douglas–Peucker tolerance for display geometry (10–20 m in SYSTEM_ARCHITECTURE §4.3) | BIA-9 |
| `HEATMAP_MAX_POLYLINE_POINTS` | `20000` | Total decoded points across the heatmap request's polylines | BIA-10 |
| `HEATMAP_MAX_POLYLINE_CHARS` | `200000` | Per-polyline string length, checked before decoding | BIA-10 |
| `REQUEST_MAX_BODY_BYTES` | `1048576` | Django `DATA_UPLOAD_MAX_MEMORY_SIZE` + `Content-Length` guard | BIA-10 |
| `SAME_LOCATION_THRESHOLD_MI` | `1` (straight-line; OD-1 resolved) | Same-location check distance → 422 `SAME_LOCATION` | OD-1 |
| `TRUSTED_PROXY_COUNT` | `1` in production, `0` locally | DRF `NUM_PROXIES`, so throttling keys on the real client IP behind the host's proxy | BIA-19 |
| `GUNICORN_WORKERS` / `GUNICORN_THREADS` | `1` / `8` | Process/thread model (§12.1) | BIA-19 |
| `SHUTDOWN_GRACE_S` | `10` | Max wait for executor shutdown at worker exit | BIA-4 |
| `LOG_LEVEL` / `LOG_FORMAT` | `INFO` / `json` | Logging | BIA-11 |

All limits, timeouts, retries and concurrency values are **initial configurable values**, tuned in Phase 6 within verified provider limits (BA-7, BA-8, BA-9).

### 11.2 Secrets protection

| Secret | Holder | Protection |
|---|---|---|
| `DJANGO_SECRET_KEY` | settings | env only; required when `DEBUG=false` |
| `HERE_API_KEY` | `HereConfig.api_key: Secret` | env only; never sent to the browser; redacted from URLs in logs; `repr` masked |
| `MAPBOX_GEOCODING_TOKEN` | `MapboxGeocodingConfig.token: Secret` | Same; distinct from the frontend's public map token |
| — | `.env` | git-ignored; `.env.example` holds placeholders only |
| — | test fixtures | Recorded responses contain no credentials; a test scans fixtures for `apiKey` / `access_token` |

### 11.3 Startup validation

With `DEBUG=false`, startup fails if any required secret is missing, if `ALLOWED_HOSTS` is empty, if `max_gross ≤ empty`, or if the cell steps are not ascending.

---

## 12. Concurrency, time budget & performance

| Topic | Design |
|---|---|
| Server model | Sync Django under gunicorn `gthread` workers. Proposed baseline: **1 worker process × 8 request threads** (BIA-19, §12.1) |
| Parallel weather | Shared bounded `ThreadPoolExecutor` (initial 4) created lazily by `wiring.py` (BIA-4). It is shared by all request threads, so total parallel Open-Meteo calls per process ≤ `max_workers` (protects quota, BA-8) |
| HTTP connections | One `httpx.Client` per provider per process (keep-alive pooling; thread-safe) |
| Deadline (BIA-3 rev.) | `Deadline.after(clock, budget)` (monotonic) at the start of a service call; passed into provider calls. `http.py` caps each read timeout at `deadline.remaining(clock)`, skips retries that would exceed it, and treats an expired deadline as a timeout (`ProviderTimeout`, not retried) |
| Gunicorn timeouts | `timeout` > `PLAN_TIME_BUDGET_S` + margin (proposed 35 s); `graceful_timeout` ≥ the same, so in-flight plans can finish on shutdown |
| CPU work | Domain computations are linear in points/checkpoints; dedup uses the grid-bucket index (D-012). Expected < 1 s per plan |
| Payload | Display geometry simplified (BIA-9); heatmap coordinates rounded to 5 decimals; gzip |
| Statelessness | No cache in baseline (D-001); a Phase 6 cache would be a decorator around a Protocol in `wiring.py` |

### 12.1 Rate limiting across Gunicorn workers (review B, BA-11, BIA-19)

**How DRF throttling works.** `ScopedRateThrottle` keeps a per-client history of request timestamps in **Django's cache** (by default `LocMemCache`), keyed by scope and client IP. On each request it reads the history, drops old entries, compares against the rate (e.g. `20/min`), then writes the history back.

> **Node analogy:** like `express-rate-limit` with its default in-memory store. Each Node process (or PM2 cluster worker) counts separately unless you plug in a shared store such as Redis.

**Limitations of per-process in-memory throttling:**

| Limitation | Effect |
|---|---|
| One counter store **per process** | With *W* workers, a client can make up to *W* × rate requests, depending on which worker serves it |
| One store **per instance** | *I* hosted instances multiply again: up to *W* × *I* × rate |
| Lost on worker restart | Recycling (`max_requests`), deploys and crashes reset counters |
| Not atomic | Read-modify-write. Concurrent threads in one process can overshoot slightly |
| Wrong client identity behind a proxy | Behind a hosting proxy, `REMOTE_ADDR` is the proxy's address, so **all users would share one bucket**, unless `NUM_PROXIES` / `X-Forwarded-For` handling is configured correctly (`TRUSTED_PROXY_COUNT`) |

**Options compared:**

| Option | Accuracy | New infrastructure | Fits approved decisions? | Notes |
|---|---|---|---|---|
| **A. 1 Gunicorn process × N threads + LocMem** (proposed BIA-19) | Exact per instance (small race overshoot) | **None** | Yes. No cache layer introduced; D-001's "no cache" concerns plan/provider data, and LocMem is DRF's built-in throttle store | Workload is I/O-bound, so threads suit it; one process limits CPU parallelism (expected compute < 1 s/plan). Scaling to more processes/instances re-introduces multiplication |
| B. N processes + LocMem | Approximate (× N) | None | Yes | Simple; the documented limit is "rate × N" |
| C. Shared file-based cache (`FileBasedCache`) | Shared across processes on **one** host | None (disk) | Needs approval (a backend cache, D-001) | Slower, non-atomic, file-locking races; ephemeral disk on most PaaS |
| D. Redis cache | Shared across processes **and** instances | **Yes**: a Redis service | Needs approval (new infra + D-001) | Most accurate for DRF; operational cost; not introduced here |
| E. Reverse proxy / platform rate limiting (nginx `limit_req`, CDN/WAF) | Enforced before Django, all workers | Depends on host (Phase 8) | Needs approval with the hosting decision | Best for abuse protection; availability on free tiers uncertain |

**Proposal BIA-19:**
- Baseline **A**: `GUNICORN_WORKERS=1`, `GUNICORN_THREADS=8`, DRF LocMem throttles at the BA-11 rates, and `TRUSTED_PROXY_COUNT` set for the hosting proxy.
- Document that limits hold **per instance** and run a single instance for the demo.
- Any move to B (with documented multiplication), D or E is a separate owner decision. **Redis is not introduced.**

### 12.2 HTTP client & executor lifecycle (review C, BIA-4 rev.)

```mermaid
sequenceDiagram
    autonumber
    participant M as Gunicorn master
    participant W as Worker process
    participant D as Django app (wsgi)
    participant C as wiring Container
    M->>W: fork()
    Note over M,W: Nothing from wiring exists in the master:<br/>no clients, sockets or threads are created at import time
    W->>D: load WSGI app (or inherit if preload_app; still no container)
    W->>C: first request → get_container(): lock, build clients + executor, record pid
    C-->>W: atexit.register(shutdown)
    loop requests
        W->>C: get_container() → same instance (pid matches)
    end
    M->>W: SIGTERM (stop / reload / max_requests recycle)
    W->>W: finish in-flight requests (≤ graceful_timeout)
    W->>C: gunicorn worker_exit hook → wiring.shutdown()
    C->>C: executor.shutdown(wait=True, cancel_futures=True) · transports.close()
    Note over W: If killed (SIGKILL after graceful_timeout), the OS reclaims sockets/threads.<br/>No state is lost: the backend is stateless
```

| Concern | Rule |
|---|---|
| **When created** | Lazily, on the first `get_container()` call **inside a worker process**. Never at import time, never in `AppConfig.ready()` (which also runs in the master under `preload_app`). An optional gunicorn `post_worker_init` hook may call `get_container()` to warm up; that still happens after fork |
| **Safe per-worker init** | Double-checked locking with a `threading.Lock`, so concurrent first requests build exactly one container. The container records `os.getpid()`. If `get_container()` sees a different pid (a container inherited through fork), it **discards the reference without closing it** (closing would touch the parent's sockets) and builds a fresh one |
| **Fork effects** | `httpx` connection pools and executor threads don't survive `fork()` correctly (threads aren't copied; sockets would be shared). That is why nothing is created before fork, and why the pid guard exists. Application code never forks |
| **Shutdown** | `wiring.shutdown()` is idempotent and called from both the gunicorn `worker_exit` hook (in the worker process) and `atexit` (covers `runserver` and other WSGI servers). It runs `executor.shutdown(wait=True, cancel_futures=True)`: queued weather chunks are cancelled, and running ones finish within their HTTP timeout and request deadline (≤ plan budget). Then each `HttpTransport.close()` closes the pooled connections |
| **Bounded shutdown** | Because running chunks are bounded by timeouts ≤ `PLAN_TIME_BUDGET_S`, `graceful_timeout` (≥ 35 s) covers them. `SHUTDOWN_GRACE_S` limits any extra wait in the hook; past that, the process exits and the OS reclaims resources |
| **Worker recycling** | `max_requests` (if used) follows the same SIGTERM → `worker_exit` path |
| **Thread budget per process** | request threads (8) + weather executor (4) + main ≈ 13 threads |
| **Tests** | An autouse pytest fixture calls `wiring.reset_container()` after every test (close + forget). Tests that build real transports/executors do so in `yield` fixtures that call `close()` / `shutdown()` in teardown. respx's router asserts no real network calls. A session-end check asserts no `weather-*` threads remain alive (leak detection). Django's test client runs in-process, so no gunicorn is involved |

---

## 13. Logging, request IDs & observability (BA-10, BIA-11)

| Component | Location | Behaviour |
|---|---|---|
| `RequestIdMiddleware` | `trips/observability.py` | Accepts an inbound `X-Request-ID` if it is a safe token (≤ 64 chars, `[A-Za-z0-9-]`), else generates a UUID4. Stores it in a `contextvars.ContextVar` and echoes it in the response header |
| `RequestContextFilter` | same | Adds `request_id` to every log record (including logs from executor threads, which copy the context when work is submitted) |
| JSON formatter | same | One-line JSON logs to stdout |
| Provider logging | `providers/http.py` | `provider, method, redacted_url_path, status, latency_ms, attempt, retried, batch_size` |
| Service logging | services | counts: routes returned/discarded/deduped, checkpoints, unique weather keys, failed keys, cells, cell size |
| Redaction | `providers/http.py` | Drops `apiKey`, `access_token`, `token`, `key` query parameters before logging; never logs full query strings or provider bodies at INFO |
| Access log | middleware | method, path, status, duration_ms, request_id (no bodies) |

---

## 14. Testing architecture

### 14.1 Layers

| Layer | Folder | Real | Replaced | Examples |
|---|---|---|---|---|
| **Domain unit** | `tests/domain/` | all domain code | nothing | Band edges (A-2); L1–L3 with cargo (D-011); D-014 statuses; midpoint allocation properties (A-5); weighted average (A-6); ranking with every criterion (A-4), including **float-noise ties** and **quantization boundary** cases (§7.6.1); dedup (D-012); corridor ladder and `AreaTooLarge` (BA-9); `validate_timing` cases (BA-12); nearest-hour ties (BIA-5); polyline6 round-trip + **malformed inputs** (bad chars, truncation, odd counts, out-of-range); `us_regions` extents and endpoints incl. border-dipping routes (§7.9); `Deadline` with `FixedClock` |
| **Application service** | `tests/services/` | services + domain | providers → `tests/fakes/*` implementing the Protocols; `FixedClock` | No car fallback (only one routing call; a provider error → 503); discard notices; `ROUTE_TIMING_UNAVAILABLE`; weather degrade vs heatmap 503; horizon notices; deadline expiry |
| **Provider adapter** | `tests/providers/` | adapter + `http.py` | network → **respx** with recorded fixtures | HERE parsing ⚠ T2.00 fixtures; Open-Meteo units/UTC tagging/partial chunks; Mapbox US results; retry classification table (§10.2); `Retry-After` handling; **redaction**; error mapping |
| **API / serializer** | `tests/api/` | DRF stack, serializers, presenters, services, domain | providers via `override_container(fakes)` | 400 field errors; departure window with `FixedClock`; cargo 0 and 45,000 accepted, 45,000.1 rejected; heatmap body/char/point limits and geography (§7.9); error envelope; throttling incl. client IP behind `TRUSTED_PROXY_COUNT`; `X-Request-ID`; **presenter output order and `rank` equal the domain ranking** (display can't change the recommendation) |
| **Contract** (BIA-13) | `tests/contracts/` | presenters | — | Presenter output validated against JSON Schemas derived from API_CONTRACTS (`jsonschema` library); schemas updated in T2.01 |
| **Integration** (BIA-14) | `tests/integration/` | everything incl. real adapters + `http.py` | network → respx with recorded fixtures | End-to-end plan and heatmap through real adapters; proves wiring + parsing + business rules together |
| **Dependency boundary** | `tests/architecture/` | `ast` import scan | — | §3.3 rules; "only `wiring.py` imports concrete adapters"; providers never import `trips.services`; api imports only the BIA-17 domain modules; no `datetime.now(` / `time.time(` / `time.monotonic(` / `time.sleep(` outside `services/clock.py`; no module-level construction of `httpx.Client` / `ThreadPoolExecutor` |
| Live smoke (manual, not CI) | `tests/smoke/` (marker `live`) | real providers | — | Detect provider drift; needs keys; run deliberately |

### 14.2 How external providers are replaced

| Technique | Used in | Why |
|---|---|---|
| **Fake classes** implementing the Protocols (in-memory, configurable responses/errors) | service, API tests | Fast; test business orchestration, not HTTP |
| **respx** (httpx mocking) + recorded JSON fixtures | adapter, integration tests | Tests real parsing against real provider shapes |
| **`override_container`** | API, integration tests | Swap the wiring without monkey-patching |
| **`FixedClock` / fake sleeper** | all time-dependent tests | Deterministic departure windows, deadlines, retry waits |

> **Node analogy:** fakes ≈ hand-written mock services injected into handlers; respx ≈ `msw`/`nock` intercepting HTTP; `FixedClock` ≈ `vi.useFakeTimers()`, but injected rather than patched globally.

### 14.3 Test data rules

- Fixtures never contain credentials, and a test enforces it.
- HERE fixtures come only from T2.00 artifacts ⚠ T2.00. Until then, HERE adapter tests are not written.
- No database: pytest runs without `django_db` (D-008).

---

## 15. Traceability: approved decisions → sections

### 15.1 BA decisions

| BA | Approved decision (summary) | Owner clarification | Implemented in this document |
|---|---|---|---|
| BA-1 | Strict dependency rule, enforced by tests | — | §3.3, §14.1 (architecture tests), §2.2 |
| BA-2 | `wiring.py` composition root, constructor injection | — | §5.8, §14.2 (`override_container`) |
| BA-3 | Presenters for responses, DRF serializers for requests | — | §5.2, §5.6, §8.1, §9.1 |
| BA-4 | `ProviderError` → `AppError` translation by services | — | §5.3, §8.3, §10.1 |
| BA-5 | Injectable clock, aware UTC, offsets required | — | §5.2 (serializer context), §5.4 (`Clock`/`Deadline` in `domain.types`), §5.8, §7.4, §13, §14.2. `SystemClock` stays in the approved `services/clock.py` |
| BA-6 | `AppConfig` frozen dataclass; domain never reads settings | — | §5.7, §11, §3.3 (domain may not import config) |
| BA-7 | Timeouts/retries | Configurable defaults; transient-only; never 401/403/400/422/429; honour provider guidance | §5.5, §10.2, §11.1, §12 (deadline, gunicorn timeouts) |
| BA-8 | Weather batching + thread pool | Configurable; within **verified** Open-Meteo limits (V-11) | §6.3, §12, §12.2 (executor lifecycle) |
| BA-9 | Heatmap cell size/cap | Never truncate; coarser documented step + notice, or 422 | §7.7, §9.1, §11.1 |
| BA-10 | Request IDs, structured logs, redaction | — | §13, §5.5 |
| BA-11 | Per-endpoint throttles | — | §5.1, §4, §9.1, **§12.1** (behaviour across workers, client IP behind proxy) |
| BA-12 | Timing source + scaling to provider total | Only with valid route duration **and** reliable segment timing; never fabricate; discard / 502 | §6.2, §7.2, §7.3, §7.4, §14.1 |

### 15.2 Phase 0–1 decisions

| Decision | Section(s) |
|---|---|
| A-1 spacing 10/25/50 | §5.2, §7.3 |
| A-2 bands, A-3 max, A-8 sustained wind, A-9 hourly intensity | §6.3, §7.5 |
| A-4 ranking | §7.6 |
| A-5 midpoint allocation, A-6 weighted average | §7.3, §7.5 |
| A-7 slider hours from departure, A-14 discrete categories | §7.7 |
| A-10 / D-015 weights | §5.2, §5.4 (`vehicle.py`), §8.2 |
| A-11 / D-014 missing weather, known risk, provisional | §7.5, §7.6 |
| A-12 HERE truck, no car fallback | §5.8, §6.2, §7.1, §7.2 |
| A-13 departure window vs horizon | §5.2, §6.3, §7.5 |
| A-15 US geocoding (and its "routes may dip into Canada" edge case) | §6.4, §7.8, §7.9 |
| D-001 stateless / D-008 no DB | §5.8, §12, §14.3 |
| D-002 layered | §3 |
| D-005 no synthetic routes / D-012 dedup | §7.2 |
| D-006 separate endpoints / D-007 grid cells | §7.7, §9.1 |
| D-011 gross vs cargo | §5.4, §6.2, §7.1, §8.2 |

---

## 16. Unresolved questions, assumptions & verification dependencies

### 16.1 Verification dependencies (nothing here is treated as confirmed)

| ID | Unverified item | Affects | Blocked by |
|---|---|---|---|
| V-1 | HERE parameter names, `vehicle[...]` vs `truck[...]`, units | §6.2 request builder | ✅ **Verified** T2.00 F-1 (2026-11-26) |
| V-2 | HERE alternatives max and typical counts | §7.2 (design already handles 0–3) | ✅ **Verified** F-4: 3/3/2 observed (maximum value not tested) |
| V-3 | HERE segment-timing source; `summary.duration` presence; segment-vs-total agreement (5% tolerance) | §6.2, §7.3, BA-12 | ✅ **Verified & revised** F-3/F-12 → D-016 (speed spans, sum = total) |
| V-4 | HERE restriction notice codes/severities | §6.2 notice classification, `route_validation` | ✅ **Verified & revised** F-6 → D-017 (code-based, any severity) |
| V-5 | HERE free-tier quota | throttles, budget | T2.00 (owner) |
| V-6 | HERE display terms on a Mapbox basemap | whole routing choice → owner escalation | T2.00 |
| — | HERE error/empty-result formats; timestamp offsets; flexible polyline decoding; `routeLabels`; multi-section frequency | §6.2 | ✅ Verified T2.00 (F-2, F-7, F-8), except multi-section (not observed) and 400/429 bodies (not observed) |
| V-5 / V-6 | HERE quota / display terms on a Mapbox basemap | Throttles; A-12 | ❌ Open: owner to check the HERE portal/terms |
| V-7 | Mapbox geocoding version, quotas, storage terms | §6.4 | T4.19 |
| V-8 | Open-Meteo window parameters, `snowfall` unit label, actual horizon | §6.3 | T4.08 |
| V-11 | Open-Meteo locations per request, rate/quota accounting | §6.3, BA-8 defaults | T4.08 |
| V-9 | Mapbox GL nested-property stringification (flat `r0..r48`) | presenter shape | T5.15 |
| **V-12** (new) | Open-Meteo's effective model resolution over the US. Approved SYSTEM_ARCHITECTURE §3.5 justifies 0.1° snapping with "model resolution is coarser anyway", but Open-Meteo may serve higher-resolution models over the US, so that claim is **unverified**. If finer, snapping moves samples up to ~4 mi from the checkpoint | BIA-6 default | T4.08 |
| — | DRF JSON parsing path honours `DATA_UPLOAD_MAX_MEMORY_SIZE` (else add the explicit `Content-Length` guard) | §7.9 step 1 | T3/T4 tests |

### 16.2 Open decisions (owner input needed; none is assumed)

| ID | Question | Why it is open | Options |
|---|---|---|---|
| **OD-1** | Same-location threshold | "< 1 mi" appears in PROJECT_REQUIREMENTS §8 (as an edge-case **assumption**, "validation error"), API_CONTRACTS draft, and approved BACKEND_ARCHITECTURE §8.2 (422). It was **never recorded as a decision** (no A-/D- ID). The distance measure (straight line vs. route) is also unspecified | (a) confirm 1 mi straight-line, 422; (b) another value; (c) only reject identical coordinates; (d) let HERE decide (no check) |
| **OD-2** | US geographic scope for inputs (§7.9) | A-15 restricts search only and explicitly allows routes dipping into Canada. Endpoint strictness, contiguous↔Alaska transits and `/trips/plan` endpoints aren't covered | (a) boxes only (simple; endpoints in border strips of CA/MX pass); (b) boxes for all points + simplified US polygons for endpoints (strict; adds a public-domain data file); (c) also apply the endpoint rule to `/trips/plan`; (d) allow or reject contiguous↔Alaska transits |
| **OD-3** | Display precision of weather values | Approved A-2 note says "display truncates to one decimal (54.96 → 54.9)". That works for wind but **not** for rain: 0.25 in/hr (High) would display "0.2" (looks Moderate), and 1.004 (No Travel) would display "1.0" (looks Severe). A fixed 2-decimal truncation (BIA-9 rev. 1) also fails at 1.004 → "1.00" | (a) API returns unrounded values (BIA-9 rev. 2) and the UI formatter is band-aware (e.g. wind 1 dp truncated, rain/snow 2 dp, values in the No-Travel open interval shown as "> 1.00"); (b) API sends a pre-formatted display string per value; (c) keep the A-2 note as is (known edge contradiction). Needs owner decision; the A-2 note itself is not modified here |
| **OD-4** | Quantization method in the ranking key | Approved key uses `round(x, 1)` / `round(x, 2)`. Python's `round` on floats is half-to-even on the binary value, so `12.25` may go either way. Proposal: decimal half-up, used identically in key and presenter | (a) decimal half-up (proposed); (b) keep Python `round` |
| **OD-5** | Heatmap total weather failure | Existing open point | 503 (draft) or all-`-1` grid (T2.01) |
| **OD-6** | Rate limiting beyond one process/instance | Baseline BIA-19 is accurate per instance only | Later: Redis (new infra) or proxy/platform limits; owner decision with hosting (Phase 8) |

### 16.3 Resolutions (owner, 2026-11-25)

| ID | Decision |
|---|---|
| OD-1 | Same location = straight-line (haversine) distance **< 1 mile** → **422 `SAME_LOCATION`**, checked in `TripPlanner` (BIA-16) |
| OD-2 | **Bounding boxes** (contiguous US, Alaska, Hawaii; §7.9) for **all points and endpoints**, applied to **both** `/trips/heatmap` and `/trips/plan` (origin/destination). Routes dipping into Canada/Mexico inside the boxes pass (A-15). Contiguous-US ↔ Alaska transits fall outside the boxes and are **rejected** (400). No boundary-polygon data file |
| OD-3 | The API returns weather values **unrounded**. The frontend formatter is **threshold-aware**: wind 1 decimal (truncated), rain/snow 2 decimals, and values inside a No-Travel open interval shown as `> 1.00` (rain) / `> 3.0` (snow), so a displayed value never contradicts its level. This replaces the approved A-2 "truncate to one decimal" display note |
| OD-4 | Ranking-key quantization uses **decimal half-up**, with the same function in the key and the presenters |
| OD-5 | Heatmap with no weather at all → **503 `WEATHER_PROVIDER_UNAVAILABLE`** |
| OD-6 | Rate limiting beyond one process/instance is **deferred**; any Redis or proxy limiting needs a future decision |

### 16.2b Other open questions

1. **Which Django contrib apps DRF needs** without a DB (`contenttypes`/`auth`), resolved in T3.02.
2. **Gunicorn sizing** beyond the BIA-19 baseline, set in Phase 8 with measurements.
3. **Initial numeric values** (budgets, snapping, buffer, caps, polyline limits) are starting points for Phase 6 tuning.

### 16.3 Assumptions

- Provider responses fit in memory (largest expected: a few MB for HERE with 3 long routes ⚠ T2.00 sizes).
- One plan request makes exactly one routing call (no retries beyond BA-7, no fallbacks).
- Clients send back simplified polylines from `/trips/plan` to `/trips/heatmap`.

---

## 17. Proposed decisions needing approval (BIA-1 … BIA-19), with review assessment

**✅ All BIA-1 … BIA-19 approved 2026-11-25 with the "Recommended final wording" below.** BIA-10 and BIA-16 are applied with the OD-2 and OD-1 resolutions (§16.3). Columns:
- **Consistent?** Consistent with approved BA-1 … BA-12, A-1 … A-15, D-001 … D-015.
- **New choice?** Does it introduce a new architectural choice?
- **Modified in review?** Changed in rev. 2.
- **Depends on / assumes**.
- **Recommended final wording**: what would be recorded in DECISIONS.md on approval.

| ID | Consistent? | New choice? | Modified in review? | Depends on / assumes | Recommended final wording |
|---|---|---|---|---|---|
| **BIA-1** | Yes. It resolves a tension *inside* approved BACKEND_ARCHITECTURE (§7.1 diagram vs §4.4) in favour of §4.4 | Small: moves the discard decision from adapter to domain | **Revised 2026-11-26 by D-017** (T2.00 F-6) | Verified codes in §6.2.1 | "The routing adapter normalizes provider notices into `RouteNotice(kind, severity)` and returns all routes. `domain.route_validation` discards routes with a `RESTRICTION_VIOLATION` notice **of any severity**. Only the verified codes in §6.2.1 map to that kind." |
| **BIA-2** | Yes (D-011, D-015) | Small: new pure module | No; usable from api via BIA-17 | — | "`domain/vehicle.py` is the only place that derives gross = empty + cargo and builds `WeightBreakdown`, `VehicleProfile` (gross only) and `RiskContext` (cargo only)." |
| **BIA-3** | **Rev. 1 conflicted with BA-1** (providers would import `services/deadline`). Rev. 2 is consistent | Yes: request time budget mechanism | **Yes**: moved to `domain/types.py`; `Clock` Protocol moved there too; monotonic deadline | Budget values are initial (Phase 6) | "`Clock` (Protocol: `now_utc`, `monotonic`, `sleep`) and `Deadline` (monotonic expiry) are pure types in `domain/types.py`. `SystemClock` lives in `services/clock.py`. `wiring.py` injects the clock into services and `providers/http.py`. Services create `Deadline.after(clock, budget)` (`PLAN_TIME_BUDGET_S` 25, `HEATMAP_TIME_BUDGET_S` 20, initial, configurable); providers cap timeouts and skip retries beyond it." |
| **BIA-4** | Yes (BA-2, BA-8) | Yes: lifecycle rules | **Yes**: no import-time construction, pid fork guard, `shutdown()` via `worker_exit` + `atexit`, test cleanup | Gunicorn config (BIA-19) | "The container is built lazily inside each worker process (lock-guarded, pid-checked; never at import time or in `AppConfig.ready()`). It owns one `httpx.Client` per provider and one bounded weather executor, closed by an idempotent `wiring.shutdown()` from gunicorn `worker_exit` and `atexit`. Tests use `override_container()` / `reset_container()`, with teardown that closes resources." |
| **BIA-5** | Yes (refines "nearest hour") | Yes: tie rule | No; heatmap window end fixed to `ceil_hour(departure+48h)` for consistency (§7.7) | — | "Nearest forecast hour; an exact half-hour maps to the later hour. Fetch windows end at the ceiling hour so the later hour is always available." |
| **BIA-6** | Yes (configurable form of approved ~0.1° snapping) | Small | No; **new verification V-12** flags the approved accuracy justification as unverified | V-11, V-12 | "`WEATHER_SNAP_DEG` (initial 0.1°) sets checkpoint forecast snapping; forecasts are fetched at snapped cell centres. The value is revisited after V-12 confirms Open-Meteo's effective resolution." |
| **BIA-7** | Yes; extends the approved conceptual `RawRoute` (names final in T2.02) | Yes: representation | No | Section structure ⚠ T2.00 | "`RawRoute` holds `RouteSection`s (with section-level duration/length) and flat per-segment arrays where `None` marks missing provider timing. Segments are implicit indices." |
| **BIA-8** | Yes | Small | No | — | "Route IDs `r1..r3` and names Route A/B/C follow provider order after filtering and de-duplication; `rank` is separate." |
| **BIA-9** | **Rev. 1 was flawed**: 2-decimal truncation can still contradict levels (rain 1.004 → "1.00"). The approved A-2 one-decimal note has the same edge problem (OD-3) | Yes | **Yes**: miles/average use the **ranking quantization functions** (§7.6.1); weather values unrounded; on-screen precision deferred to OD-3 | OD-3, OD-4 | "Presenters output miles and average risk via the same quantization functions as the ranking key, coverage to 0.1 %, durations as integer seconds, and weather values unrounded. Display geometry is simplified at `DISPLAY_SIMPLIFY_TOLERANCE_M` (15 m); checkpoints use full geometry. Presenters never recompute rank or recommendation." |
| **BIA-10** | **Rev. 1 conflicted with A-15** (all points inside the US would reject approved border-dipping routes). Rev. 2 is consistent | Yes: input limits & geography | **Yes**: ordered pipeline, char cap, strict decode, region extents, endpoint rule | OD-2 (strictness, AK transits, plan endpoints); DRF body-limit verification | "Heatmap requests: body ≤ 1 MiB; 1–3 polylines; each ≤ 200,000 chars; strict polyline6 decode; ≥ 2 points each; ≤ 20,000 points total; every point within the contiguous-US, Alaska or Hawaii extent; first/last points inside a US region per OD-2. Failures → 400 with field details; nothing truncated or auto-corrected." |
| **BIA-11** | Yes (BA-10) | Small | **Yes**: executor context propagation via `contextvars.copy_context()` in the adapter; observability never imported by layers | — | "`trips/observability.py` holds request-ID middleware (contextvars), log filter and JSON formatter, wired only from settings. Secrets use a masked `Secret` type. Executor tasks run in a copied context so request IDs reach their logs." |
| **BIA-12** | Yes | Small | No | — | "Provider DTOs and `parse_*` functions are private to each adapter; an adapter may become a package with no interface change." |
| **BIA-13** | Yes | Yes: test layer + **new dev dependency** (`jsonschema`, installed only with approval in T3.02) | No | T2.01 schemas | "Contract tests validate presenter output against JSON Schemas derived from API_CONTRACTS." |
| **BIA-14** | Yes | Yes: test layer | No | Recorded fixtures (T2.00, T4.08, T4.19) | "Integration tests run the full stack with real adapters and respx-stubbed HTTP; no live network in CI." |
| **BIA-15** | Yes (configurable form of approved ±~20 mi corridor) | Small | No | BA-9 cap interplay (Phase 6) | "`HEATMAP_BUFFER_MI` (initial 20 mi half-width) defines the corridor around all displayed routes." |
| **BIA-16** | Placement yes. **The threshold is not an approved business rule** | Placement only | **Yes**: threshold split out as **OD-1**; no value assumed | OD-1 | "The same-location check runs in `TripPlanner` using `domain.geometry` and returns 422 `SAME_LOCATION`. The threshold and distance measure are set by OD-1 (`SAME_LOCATION_THRESHOLD_MI`, no default until decided)." |
| **BIA-17** (new) | Yes. Follows the approved api → domain direction; widens the approved "domain/types" list by four named pure modules | Yes: explicit import allow-list | — | — | "`api/` may import only these domain modules: `types`, `vehicle`, `polyline6`, `us_regions`, `geometry` (simplify). All are pure; this is enforced by architecture tests." |
| **BIA-18** (new) | Yes. Keeps the domain stdlib-only and removes the third-party `polyline` package from the api layer | Yes | — | — | "Polyline6 encoding/decoding is a strict pure-Python module `domain/polyline6.py`; malformed input raises `PolylineError` → 400." |
| **BIA-19** (new) | Yes. No new infrastructure; no cache layer for plan data (D-001) | Yes: process model + throttle topology | — | Hosting (Phase 8); OD-6 | "Baseline: one gunicorn `gthread` worker × 8 threads per instance, DRF LocMem throttles at BA-11 rates, `TRUSTED_PROXY_COUNT` for real client IPs; limits are exact per instance and documented as such. Any shared store (Redis) or proxy rate limiting requires a separate decision." |

---

## 18. Architecture review log (rev. 2)

### 18.1 Issues requested by the owner

| # | Issue | Finding | Resolution | Section |
|---|---|---|---|---|
| A | Deadline dependency conflict | `providers/base.py` would import `services/deadline.py`, violating BA-1. `http.py` would also need the clock, whose Protocol lived in `services/clock.py` | `Clock` Protocol and `Deadline` moved to `domain/types.py` (pure, importable by providers and services). `SystemClock` stays in `services/clock.py`. `wiring.py` injects the clock into `http.py`. Deadline made monotonic | §2.2, §3.1, §3.3, §5.4, §5.5, §8.2, BIA-3 |
| B | Rate limiting across workers | DRF throttles store counters in a per-process LocMem cache: limits multiply by workers and instances, reset on restart, aren't atomic, and key on the proxy IP unless configured | Options compared (LocMem/1 process, LocMem/N processes, file cache, Redis, proxy). Proposed baseline BIA-19: 1 process × 8 threads + LocMem + `TRUSTED_PROXY_COUNT`; no Redis | §12.1, §11.1, BIA-19, OD-6 |
| C | Client/executor lifecycle | Not specified | Lazy per-worker creation, lock + pid fork guard, nothing at import time, `worker_exit` + `atexit` shutdown, bounded shutdown, gunicorn timeouts, test cleanup + leak check | §5.8, §12, §12.2, §14.1, BIA-4 |
| D | Ranking precision | The approved ROUTE_RECOMMENDATION §2 / BACKEND_ARCHITECTURE §6 **explicitly require** quantizing miles (0.1) and average (0.01) **in the ranking key** to neutralize float noise | Kept as approved. Internal values stay full precision; quantization only inside the key; presenters use the **same** quantization functions; ranking computed once and copied. Rounding method → OD-4 | §5.4, §5.6, §7.6.1, §14.1 |
| E | Same-location threshold | "< 1 mi" is an **assumption** (PROJECT_REQUIREMENTS §8 edge case), repeated in the API_CONTRACTS draft and approved BACKEND_ARCHITECTURE §8.2, but never decided as a business rule. Inconsistent error class (validation error vs 422) | Marked **OD-1**; no default value; BIA-16 limited to placement | §7.1, §9.2, §11.1, OD-1, BIA-16 |
| F | Heatmap geographic validation | Rev. 1 ("all points inside US bounds") **contradicted approved A-15**, which allows routes dipping into Canada | Ordered validation pipeline (body → shape → chars → strict decode → points → supported extent → US endpoints). Region extents for contiguous US, Alaska, Hawaii. Strictness, AK transits and plan endpoints → OD-2 | §5.2, §7.9, §11.1, BIA-10, BIA-18, OD-2 |

### 18.2 Consistency check findings

| # | Check | Finding | Resolution |
|---|---|---|---|
| C-1 | Contradictory import boundaries | Deadline/Clock (see A) | Fixed |
| C-2 | Components importing prohibited layers | `api` used third-party `polyline` and `domain.vehicle`, outside the approved api list (`domain/types`) | BIA-17 (explicit list) + BIA-18 (pure codec); architecture test |
| C-3 | Approved list incompleteness | Approved services list omits `providers/errors` and `trips/errors`, which BA-4 requires | Made explicit (§3.3 note), no loosening |
| C-4 | Unused allowance | Adapters were allowed `polyline` but don't need it | Removed; HERE uses `flexpolyline` only ⚠ T2.00 |
| C-5 | Missing interface/implementation links | `http.py` needed a clock with no injection path; executor threads lost the request-ID context | Clock injected by wiring; `contextvars.copy_context()` per task |
| C-6 | Business-logic ownership | Restriction-based discard sat in the adapter in approved §7.1's diagram | BIA-1: decision in `domain.route_validation` |
| C-7 | Business-logic ownership | None found elsewhere: thresholds, ranking, timing validity, dedup and corridor are all in `domain/` | — |
| C-8 | Domain ↔ API consistency | Heatmap fetch window ended at `departure+48h`, but BIA-5 can map frame 48 to the next hour | Window end = `ceil_hour(departure+48h)` |
| C-9 | Domain ↔ API consistency | BIA-9 rev. 1 truncation could contradict levels at the rain/snow upper-inclusive edges; the approved A-2 display note has the same issue | BIA-9 rev. 2 (unrounded weather values) + OD-3 (owner decision; A-2 note not modified here) |
| C-10 | Error mapping | If HERE signals "no route" via a 4xx body ⚠ T2.00, a generic mapping would return 503 instead of 422 | Adapter must recognise that body → empty result (§6.2) |
| C-11 | Unverified provider assumptions | All HERE items remain ⚠ T2.00; Open-Meteo V-8/V-11; Mapbox V-7; **new V-12** (model resolution vs snapping); DRF body-limit path | Listed in §16.1; none treated as confirmed |
| C-12 | Conflicts with BA-1 … BA-12 | Only C-1 (now fixed) | — |
| C-13 | Conflicts with A-1 … A-15 / D-001 … D-015 | BIA-10 rev. 1 vs A-15 (fixed); same-location threshold not decided (OD-1); A-2 display note edge (OD-3, pre-existing, escalated) | Fixed / escalated |
| C-14 | Statelessness | Throttle LocMem and the shared executor hold per-process *operational* state only, no plan data, so D-001/D-008 are honoured | — |

### 18.2b T2.00 revisions (approved 2026-11-26)

| Change | Sections | Evidence |
|---|---|---|
| Timing source = HERE speed spans (`spans=length,duration,dynamicSpeedInfo`); `actions` removed from the request and never used for ETAs (D-016) | §6.2, §8.2 (`duration_source`) | F-3, F-12 |
| Restriction violations by verified code, any severity (D-017); BIA-1 wording revised | §5.4, §6.2, §6.2.1, §7.2, §17 | F-6 |
| "No route" is HTTP 200 + empty `routes` → C-10 resolved | §6.2 | F-7 |
| V-1 … V-4 verified; V-5/V-6 still open | §16.1 | F-0 … F-11 |

### 18.3 Change scope

Rev. 2 changes **only this document**. No approved document (BACKEND_ARCHITECTURE, DECISIONS, DEVELOPMENT_ROADMAP, BUSINESS_LOGIC, ROUTE_RECOMMENDATION, API_CONTRACTS, …) was modified. Pre-existing issues found in approved documents (the same-location threshold's status, the A-2 display note's edge case, the snapping accuracy claim) are **reported** here as OD-1, OD-3 and V-12 for the owner to decide.

---

*On approval, DEVELOPMENT_ROADMAP.md would gain an entry for this task, and accepted BIA items and OD outcomes would be recorded in DECISIONS.md. Both updates need your go-ahead.*

## API v1.0 consistency update (T2.01 §11, applied 2026-11-27)

| Section | Update |
|---|---|
| §5.2 serializers | All request serializers reject unknown keys at every level, and `GET /geocode` / `GET /health` reject unknown query parameters: `400 VALIDATION_ERROR` with `"Unknown field."` per path (C-11) |
| §8.2 domain catalogue | `GridCell` results carry per-hour risk (`-1…4`) **and** per-hour completeness flags (C-8) |
| §9 heatmap | `hours` = 49 entries generated from the departure anchor (nearest hour, half hour → later), independent of provider data. `200` requires ≥ 1 usable cell-hour; zero usable cell-hours (all requests failed, or no usable values, or horizon before `hours[0]`) → `503 WEATHER_PROVIDER_UNAVAILABLE` (OD-5 as clarified in T2.01 §7.5) |
| §9 public fields | `provider_index` is internal only (ranking tie-break), not in responses (C-1) |
| MVP | T3.01-MVP S-1 (reduced test layers), S-5 (plain-text logs), S-6 (cell ladder 0.25° → 0.5°) apply |
