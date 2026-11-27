# System Architecture

> **Phase 1 deliverable: High-Level System Architecture**
> Status: **Approved** (2026-11-25). All Phase 0–1 decisions resolved, including HERE truck routing (A-12) and D-001 … D-015. HERE specifics are verified in T2.00.
> Related: [PROJECT_REQUIREMENTS](PROJECT_REQUIREMENTS.md) · [BUSINESS_LOGIC](BUSINESS_LOGIC.md) · [ROUTE_RECOMMENDATION](ROUTE_RECOMMENDATION.md) · [THIRD_PARTY_INTEGRATIONS](THIRD_PARTY_INTEGRATIONS.md) · [DECISIONS](DECISIONS.md) · technology stack in §10

---

## 1. Architecture at a Glance

```mermaid
flowchart LR
    User([Truck driver / dispatcher])

    subgraph Browser["Browser — React + TypeScript SPA"]
        UI[Trip form · Route cards · Forecast slider]
        MAP[Mapbox GL map<br/>routes · checkpoints · heatmap]
    end

    subgraph Server["Django + DRF API (stateless)"]
        API[REST endpoints]
        SVC[Trip planning service]
        DOM[Domain logic<br/>geometry · checkpoints · risk · ranking · heatmap]
        PRV[Provider adapters]
        CACHE[("Short-lived cache<br/>(optional, later — D-001)")]
    end

    MBT[Mapbox tiles]
    MBG[Mapbox Geocoding]
    MBD["HERE Routing v8<br/>truck mode"]
    OM[Open-Meteo Forecast]

    User --> UI
    UI -- "JSON over HTTPS" --> API
    API --> SVC --> DOM
    SVC --> PRV
    PRV <--> CACHE
    PRV --> MBG & MBD & OM
    MAP -- "public token" --> MBT
```

**Key idea:** the backend is a **stateless computation service**. It takes a trip request, calls external providers, runs the business rules, and returns a fully computed result. The frontend is a **visualizer**: it never re-implements risk rules or ranking — it only renders what the backend computed.

### Why this split?

| Concern | Lives in | Why |
|---|---|---|
| Risk thresholds, load rules, ranking | Backend | 40% of the grade; one authoritative, unit-tested implementation. Frontend can't drift from it. |
| API keys for routing/geocoding | Backend | Never exposed to the browser (NFR-07) |
| Weather fan-out (hundreds of points) | Backend | De-duplication, batching, parallelism, rate-limit control |
| Map rendering, slider, interactions | Frontend | Must be instant; no network on slider move |
| Mapbox *public* tile token | Frontend | Required by Mapbox GL; URL-restricted public token (safe by design) |

## 2. Request Lifecycle (two-phase loading)

We split the work into **two endpoints** so the user sees routes quickly while the heavier heatmap loads in the background:

1. `POST /api/v1/trips/plan` → 3 routes, checkpoints, ETAs, risk, ranking. *(critical path)*
2. `POST /api/v1/trips/heatmap` → corridor grid × 49 forecast hours of risk. *(fires as soon as #1 returns, renders progressively)*

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant FE as React SPA
    participant API as Django API
    participant G as Mapbox Geocoding
    participant D as HERE Routing (truck)
    participant W as Open-Meteo

    U->>FE: Types "Chicago"
    FE->>API: GET /geocode?q=Chicago (debounced)
    API->>G: forward geocode, country=us (A-15)
    G-->>API: candidates
    API-->>FE: [{label, lat, lon}]

    U->>FE: Submit (origin, dest, departure, cargo weight, spacing)
    FE->>API: POST /trips/plan
    API->>D: ONE truck request: gross weight + dimensions, up to 2 alternatives
    alt HERE unavailable / error
        D-->>API: timeout / 5xx / auth error
        API-->>FE: 503 ROUTING_PROVIDER_UNAVAILABLE (no car fallback)
    else routes returned
        D-->>API: 1–3 routes (+ notices)
    end
    API->>API: discard routes with verified restriction-violation codes, any severity (D-017)<br/>(none left → 422 NO_TRUCK_VALID_ROUTE)
    API->>API: normalize + de-duplicate (no synthetic routes, D-005)
    API->>API: build checkpoints (user spacing 10/25/50) + ETAs per route
    API->>W: batched hourly forecasts (deduped coords)
    W-->>API: hourly series
    API->>API: classify risk → aggregate → rank
    API-->>FE: routes + checkpoints + summaries + recommendation + notices
    FE->>U: Map + route cards render (banner if fewer than 3 routes)

    FE->>API: POST /trips/heatmap (route polylines, departure, cargo weight)
    API->>W: batched forecasts for corridor grid, departure → departure+48h
    W-->>API: 49 hourly values per point (hour 0 = departure, A-7)
    API->>API: classify each point × hour
    API-->>FE: GeoJSON grid cells with r0…r48 (6 categories)
    FE->>U: Heatmap + slider enabled
    U->>FE: Drags slider (no network)
```

## 3. Backend Architecture

> **Detailed backend design:** [BACKEND_ARCHITECTURE.md](BACKEND_ARCHITECTURE.md) (module contracts, dependency rule, request lifecycles, errors, settings, security, performance, testing). This section is the summary.

### 3.1 Layers

```mermaid
flowchart TB
    subgraph L1["API layer  (trips/api/)"]
        V[DRF views] --> S[Serializers<br/>validate input / shape output]
    end
    subgraph L2["Service layer  (trips/services/)"]
        TP[TripPlanner<br/>orchestrates one plan]
        HM[HeatmapService]
    end
    subgraph L3["Domain layer  (trips/domain/) — pure Python"]
        GEO[geometry.py<br/>haversine · cumulative distance · interpolate]
        CP[checkpoints.py<br/>spacing · ETA]
        RISK[risk.py<br/>classify · load rules · combine]
        AGG[aggregation.py<br/>mile attribution · stats]
        REC[recommendation.py<br/>lexicographic ranking]
        GRID[corridor.py<br/>heatmap grid cells]
    end
    subgraph L4["Provider layer  (trips/providers/)"]
        RP["RoutingProvider → HereTruckRouting (A-12)"]
        WP[WeatherProvider → OpenMeteo]
        GP[GeocodingProvider → MapboxGeocoding]
    end
    V --> TP & HM
    TP --> GEO & CP & RISK & AGG & REC
    TP --> RP & WP
    HM --> GRID & RISK & WP
    V --> GP
```

| Layer | Responsibility | Knows about Django? | Knows about HTTP? |
|---|---|---|---|
| **API** | Parse/validate request, call service, serialize response, map errors to HTTP codes | Yes | Yes (inbound) |
| **Service** | Orchestrate a use case: call providers, call domain functions in order | No (plain Python) | No |
| **Domain** | All business rules and math. Pure functions over dataclasses | **No** | **No** |
| **Provider** | Talk to one external API, normalize its response into our dataclasses, handle timeouts/retries (caching deferred, D-001) | No | Yes (outbound) |

**Why this matters (interview point):** the domain layer can be tested with plain `pytest` in milliseconds — no database, no network, no mocks. Providers are behind small interfaces (Python `Protocol`s), so the service can be tested with fake providers, and Mapbox could be swapped for HERE without touching risk logic. This is the *ports and adapters* (hexagonal) idea, used lightly.

### 3.2 For a React/Node developer — Django concepts we use

| Django / Python concept | What it is | Node/React equivalent |
|---|---|---|
| **Project** (`config/`) | Global settings, root URL table, WSGI entry point | `server.js` + config |
| **App** (`trips/`) | A feature module with its own views/urls/tests | An Express router module / feature folder |
| `settings.py` | Central config read at startup (env vars via `django-environ`) | `config.ts` + `dotenv` |
| `urls.py` | Maps URL patterns → views | `app.use('/api', router)` |
| **DRF `APIView`** | Class handling HTTP methods for one endpoint | Express route handler |
| **DRF Serializer** | Declares fields, validates input, formats output | `zod` schema (parse + infer) |
| `dataclass` | Typed plain data object | TS `interface` / `type` |
| `typing.Protocol` | Structural interface ("anything with these methods") | TS `interface` (structurally typed!) |
| Django cache framework *(deferred, D-001)* | Key/value cache with TTL; only if justified in Phase 6 | `node-cache` / Redis client |
| `pytest` + fixtures | Test runner + dependency-injected test setup | Vitest/Jest + `beforeEach` |
| `requirements.txt` + venv | Dependencies + isolated environment | `package.json` + `node_modules` |

### 3.3 Backend pipeline for `POST /trips/plan`

```mermaid
flowchart TD
    A["Validated request<br/>cargo → RiskContext · gross → VehicleProfile"] --> B["HERE truck routing<br/>(one call, max 2 alternatives)"]
    B -- "error / timeout" --> X1["503 ROUTING_PROVIDER_UNAVAILABLE<br/>no car fallback"]
    B --> V{"Critical restriction<br/>violation notices?"}
    V -- "discard those routes" --> V2{Any route left?}
    V -- none --> B2
    V2 -- no --> X2[422 NO_TRUCK_VALID_ROUTE]
    V2 -- yes --> B2[Normalize to RawRoute]
    B2 --> C["De-duplicate (D-012 overlap rule)"]
    C --> C1{Fewer than 3 left?}
    C1 -- yes --> C2[Add FEWER_ROUTES_AVAILABLE notice<br/>no synthetic routes]
    C2 --> D
    C1 -- no --> D[For each route:<br/>decode geometry → cumulative distance & time profile]
    D --> E[Generate checkpoints every N miles<br/>+ origin + destination]
    E --> F[ETA per checkpoint = departure + time-at-distance]
    F --> G[Collect all checkpoints of all routes<br/>dedupe coords on ~0.1° grid]
    G --> H[WeatherProvider.get_hourly — batched, parallel]
    H --> I[Pick forecast hour nearest each ETA<br/>beyond horizon → unavailable]
    I --> J[risk.classify_checkpoint — known risk + weather status]
    J --> K[aggregation.summarize_route — level miles, avg, coverage]
    K --> L[recommendation.rank_routes + status]
    L --> M[Serialize response]
```

### 3.4 Routing & checkpoint generation (how it works)

1. **Geometry profile.** The HERE routing adapter normalizes the response (HERE speed spans: `spans=length,duration,dynamicSpeedInfo`, no fallback; D-016, verified T2.00) into a polyline plus per-segment `distance` (m) and `duration` (s) arrays. From these we build two parallel arrays:
   `cum_miles[i]` and `cum_seconds[i]` for every vertex `i`.
2. **Checkpoint positions.** Target mile markers: `0, N, 2N, … , total` (destination always included; avoid a duplicate if `total` is a multiple of `N`).
3. **Locating a mile marker.** Binary-search `cum_miles` to find the segment containing mile `m`, then linearly interpolate lat/lon *and* elapsed seconds inside that segment.
4. **ETA.** `eta = departure_utc + cum_seconds_at(m)`. Per-segment times come only from provider data and are scaled to the route total only when both are valid. Otherwise the route is discarded; durations are never fabricated (BA-12, BACKEND_ARCHITECTURE §6.1). Because we use per-segment durations, slow city segments and fast interstate segments are reflected correctly — better than `distance / average_speed`.

```text
Example: N = 25 mi, total = 60 mi
markers = [0, 25, 50, 60]
cum_miles  = [0, 3.2, 10.1, 24.0, 26.5, ...]
mile 25 lies between vertices 3 (24.0) and 4 (26.5) → t = (25-24)/(26.5-24) = 0.4
lat/lon = lerp(v3, v4, 0.4); seconds = lerp(sec3, sec4, 0.4)
```

### 3.5 Weather forecast processing

- **Provider:** Open-Meteo hourly forecast, requested with `wind_speed_unit=mph`, `precipitation_unit=inch`, `timezone=UTC`, variables `wind_speed_10m, wind_gusts_10m, rain, showers, snowfall`.
- **Time alignment:** for each checkpoint we choose the hourly record **nearest to the ETA** (e.g. ETA 14:20 → 14:00, 14:40 → 15:00). Simple, explainable, and matches forecast resolution.
- **De-duplication:** checkpoint coordinates are snapped to a ~0.1° key (~7 mi) for fetching. Overlapping routes (common for the first/last 50 miles) share forecasts. Forecast model resolution is coarser than that anyway, so accuracy is not lost.
- **Batching:** Open-Meteo accepts many coordinates per request; we chunk (≈50–100 points per call) and run chunks in parallel with a small thread pool.
- **Caching (deferred, D-001):** the baseline processes each request independently, with no cache. Within one request, coordinates are still de-duplicated and batched. A short-lived weather cache (key = snapped coordinate + forecast window, TTL ≈ 30–60 min) is a **candidate optimization for Phase 6**, to be adopted only if measurements justify it.
- **Normalization (A-8, A-9):** the adapter converts the provider's columnar JSON into `HourlyWeather(time, sustained_wind_mph, gust_mph, rain_in_hr, snow_in_hr)` records. `rain_in_hr = rain + showers` for the forecast hour (hourly intensity, never daily totals). Units are checked against the provider's declared `hourly_units` and converted before any threshold is applied; unrecognized units → `None`. Nulls stay `None`. Gusts never replace sustained wind.
- **Forecast horizon (A-13):** the adapter reports the **last hour actually returned**. Checkpoint ETAs or heatmap frames beyond it become **Weather Unavailable**; nothing is extrapolated. This is separate from the departure scheduling window (≤ 7 days ahead), which is an input-validation rule.
- **Coverage (A-11):** route summaries carry `coverage_pct` (miles with complete weather). Incomplete coverage produces warnings, preliminary metrics and a `provisional` recommendation. Incomplete checkpoints show **known risk** and an **Incomplete** badge separately (D-014).

### 3.6 Weather-risk engine & load adjustments

Fully specified in [BUSINESS_LOGIC.md](BUSINESS_LOGIC.md). In one sentence: classify sustained wind / rain / snow into ordinal bands using `[lower, upper)` intervals, escalate wind by load rules L1–L3 using **cargo** weight, take the highest of the three (A-3, no summing), then allocate route miles to checkpoints by midpoint (A-5) and aggregate level miles, distance-weighted average (A-6) and coverage (A-11).

**Weight separation (D-011):**

```mermaid
flowchart LR
    IN["Form: Load weight<br/>(cargo, 0–45,000 lb)"] --> CW[cargo_weight_lb]
    CFG["Setting: EMPTY_TRUCK_WEIGHT_LB<br/>35,000"] --> GW
    CW --> GW["gross_vehicle_weight_lb<br/>= empty + cargo"]
    CW --> RC["RiskContext<br/>→ load rules L1–L3"]
    GW --> VP["VehicleProfile<br/>→ truck routing provider"]
```

The two values travel in **different types**, so gross weight can never reach the risk rules and cargo can never be sent to the router by mistake. Max cargo 45,000 lb is derived from an assumed 80,000 lb max gross (A-10): an assessment assumption, not a universal legal limit.

### 3.7 Route recommendation engine

Fully specified in [ROUTE_RECOMMENDATION.md](ROUTE_RECOMMENDATION.md). Python tuple sort over `(no_travel_mi, severe_mi, high_mi, avg_risk, duration, provider_index)`. Order accepted in A-4. Works for 1–3 routes (D-005).

### 3.8 Heatmap corridor generation

```mermaid
flowchart LR
    A[All route polylines] --> B[Sample every ~15 mi along each route]
    B --> C[Add lateral offsets<br/>±~20 mi perpendicular]
    C --> D[Snap to grid & dedupe]
    D --> E["Cell limit ≈ 400: coarser documented size + notice,<br/>or 422 HEATMAP_AREA_TOO_LARGE (never truncated, BA-9)"]
    E --> F[Fetch hourly forecasts<br/>departure+0h … +48h]
    F --> G[Classify each cell × hour<br/>same risk engine + cargo weight]
    G --> H[GeoJSON cell polygons with r0..r48<br/>-1 = Weather Unavailable]
```

- The grid covers a band around *all* displayed routes, so the user can see weather the alternatives avoid.
- Output is a GeoJSON `FeatureCollection` of **grid-cell polygons** (fixed lat/lon grid, so cells tile without overlap). Each feature has flat properties `r0 … r48`: score 0–4, or `-1` for Weather Unavailable (missing data or beyond the forecast horizon).
- **Why cells, not a density heatmap (D-007 v2, approved)?** A-14 requires six *categories*. A density heatmap adds up overlapping points, so it can display "Severe" where only Moderate points overlap, and it can't draw "Unavailable" at all.
- **Why flat `r0..r48` and not an array?** Mapbox GL serializes nested arrays in feature properties to strings internally, so expressions can't index them reliably. Flat numeric properties work with `['get', 'r17']`.

## 4. Frontend Architecture

### 4.1 Component hierarchy (high level — detailed in Phase 2)

```mermaid
flowchart TD
    App --> Layout[AppLayout]
    Layout --> Sidebar
    Layout --> MapPanel

    Sidebar --> TripForm
    TripForm --> LocationInput1[LocationAutocomplete — origin]
    TripForm --> LocationInput2[LocationAutocomplete — destination]
    TripForm --> DepartureInput
    TripForm --> LoadWeightInput
    TripForm --> SpacingSelect[CheckpointSpacingSelect 10/25/50, default 25]

    Sidebar --> Results[RouteComparisonPanel]
    Results --> Banner[RecommendationBanner]
    Results --> Notice["NoticeBanner (e.g. fewer than 3 routes)"]
    Results --> Cards[RouteCard × 1–3<br/>distance · duration · miles per level · avg risk]

    MapPanel --> MapView
    MapView --> RouteLayer[RouteLinesLayer]
    MapView --> CheckpointLayer[CheckpointsLayer — circle layer]
    MapView --> HeatLayer[WeatherHeatmapLayer]
    MapView --> Popup[CheckpointPopup]
    MapView --> Legend[RiskLegend]
    MapPanel --> Slider[ForecastSlider 0–48h]
```

### 4.2 State management

| State kind | Examples | Tool | Why |
|---|---|---|---|
| **Server state** | plan result, heatmap, geocode suggestions | **TanStack Query** | Built-in loading/error/caching/dedup/cancellation — exactly the async lifecycle we need |
| **Shared UI state** | selected route id, hovered checkpoint, slider hour, layer toggles | **Zustand** (one small store) | Map and sidebar are siblings; avoids prop drilling and re-rendering the whole tree (selector subscriptions) |
| **Form state** | inputs, validation errors | **react-hook-form + zod** | Uncontrolled inputs (few re-renders), schema mirrors backend validation |
| Local component state | dropdown open, tooltip | `useState` | — |

No Redux: the app has one main async flow and ~5 pieces of shared UI state.

### 4.3 Map visualization & performance strategy

This is 40% of the grade, so these choices are deliberate:

1. **Everything is a WebGL layer, nothing is a React DOM marker.** Routes = `line` layers, checkpoints = one `circle` layer from a GeoJSON source, risk heatmap = one `fill` layer of grid cells (D-007 v2). Hundreds of checkpoints render in one draw call. (DOM markers — one React component per checkpoint — are the most common cause of janky maps.)
2. **Selection without re-uploading data.** Selected/hovered route and checkpoint are applied via `feature-state` or a layer `filter`, not by rebuilding GeoJSON.
3. **Slider = paint-property change only.** On slider move we call
   `map.setPaintProperty('risk-grid', 'fill-color', ['match', ['get', 'r' + hour], 0, LOW, 1, MODERATE, 2, HIGH, 3, SEVERE, 4, NO_TRAVEL, /* -1 */ UNAVAILABLE])`.
   No fetch, no new GeoJSON, no React re-render of the map — the GPU recolours existing cells. This is why scrubbing is smooth.
4. **Memoized sources.** GeoJSON objects are created once per API response (`useMemo`), so React re-renders don't cause Mapbox to re-parse data.
5. **Geometry simplification server-side.** Route polylines are simplified (Douglas–Peucker, ~10–20 m tolerance) before sending, cutting payload size several-fold with no visual difference.
6. **Fit bounds once** when results arrive; no camera fights with the user.

### 4.4 Weather heatmap & forecast slider

- Slider: 0–48 integer hours (49 frames). **Hour 0 = selected departure time** (A-7, accepted); frame `h` = forecast hour nearest to departure + `h`. Label shows `+Nh · Tue 14:00`.
- If the trip lasts longer than 48 h, checkpoints beyond +48 h still have forecasts, but the heatmap stops at +48 h.
- A marker on the slider track can show "destination ETA" for the selected route, helping the driver connect the heatmap to the trip.
- Heatmap uses **six discrete categories** (A-14): Low, Moderate, High, Severe, No Travel, Weather Unavailable. Same colours as checkpoints; one shared legend. Hours past the provider's forecast horizon show as Weather Unavailable (A-13).
- **Weather coverage UI (A-11):** each route card shows "Weather coverage: N% of miles", with a warning when < 100%. The recommendation banner switches to "Provisional — lowest known risk" when incomplete. The words "safe"/"clear" are never used for incomplete routes.
- **US-only search (A-15):** helper text under the inputs: "US addresses only".
- Optional "play" button stepping hours (cheap, since it's only paint changes) — included only if time permits; not required.

## 5. API Communication (summary — draft contracts in [API_CONTRACTS.md](API_CONTRACTS.md), finalized in T2.01)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/geocode?q=` | US location autocomplete (proxy to Mapbox) |
| `POST` | `/api/v1/trips/plan` | Routes + checkpoints + risk + recommendation |
| `POST` | `/api/v1/trips/heatmap` | Corridor risk grid for hours 0–48 |
| `GET` | `/api/v1/health` | Liveness for hosting platform |

Draft request for `/trips/plan`:

```json
{
  "origin":      { "lat": 41.8781, "lon": -87.6298, "label": "Chicago, IL" },
  "destination": { "lat": 39.7392, "lon": -104.9903, "label": "Denver, CO" },
  "departure_time": "2026-11-26T08:00:00-06:00",
  "cargo_weight_lb": 41000,
  "checkpoint_spacing_mi": 25
}
```

(`cargo_weight_lb` is the form's "Load weight", 0–45,000. Gross weight is derived server-side and never sent by the client.)

Draft response shape (abridged):

```json
{
  "routes": [{
    "id": "r1", "name": "Route A", "rank": 1,
    "distance_mi": 1003.4, "duration_s": 54120,
    "geometry": "<encoded polyline>",
    "checkpoints": [{
      "mile": 25.0, "lat": 41.7, "lon": -88.1,
      "eta": "2026-11-26T14:31:00Z",
      "weather": { "sustained_wind_mph": 41.2, "gust_mph": 51.0, "rain_in_hr": 0.02, "snow_in_hr": 0.0, "forecast_time": "2026-11-26T15:00:00Z" },
      "risk": { "level": "severe", "weather_status": "complete",
                "wind": "severe", "wind_base": "high", "rain": "low", "snow": "low",
                "load_rule": "L3", "missing_variables": [],
                "reasons": ["Sustained wind 41 mph with cargo 41,000 lb > 40,000 lb → Severe (L3)"] }
    }],
    "summary": { "miles_by_level": { "low": 900.1, "moderate": 50, "high": 28.3, "severe": 25, "no_travel": 0 },
                 "unavailable_miles": 0, "incomplete_miles": 0, "coverage_pct": 100,
                 "average_risk": 0.21, "max_level": "severe" }
  }],
  "vehicle": { "cargo_weight_lb": 41000, "empty_truck_weight_lb": 35000, "gross_vehicle_weight_lb": 76000 },
  "recommendation": { "status": "recommended | provisional | no_safe_route", "route_id": "r2", "ranking": ["r2","r1","r3"],
                      "deciding_criterion": "severe_miles", "reason": "…" },
  "notices": [{ "code": "FEWER_ROUTES_AVAILABLE | INCOMPLETE_WEATHER | FORECAST_HORIZON_REACHED", "message": "…" }]
}
```

Errors use one envelope: `{ "error": { "code": "NO_TRUCK_ROUTE", "message": "…", "details": {…} } }`. Full code list: [API_CONTRACTS §6](API_CONTRACTS.md).

## 6. Proposed Folder Structure

```text
Spotter/
├── README.md
├── docs/
│   ├── PROJECT_REQUIREMENTS.md … DECISIONS.md   (central docs)
│   └── tasks/                                    (one .md per task, e.g. T4.05-checkpoint-generation.md)
├── backend/
│   ├── manage.py
│   ├── requirements.txt / requirements-dev.txt
│   ├── pytest.ini
│   ├── .env.example
│   ├── config/                 # Django project: settings.py, urls.py, wsgi.py
│   └── trips/                  # the single Django app
│       ├── api/                # serializers.py, views.py, urls.py, errors.py
│       ├── services/           # trip_planner.py, heatmap_service.py
│       ├── domain/             # types.py (dataclasses), geometry.py, checkpoints.py,
│       │                       # risk.py, aggregation.py, recommendation.py, corridor.py
│       ├── providers/          # base.py (Protocols), here_routing.py (A-12),
│       │                       # mapbox_geocoding.py, open_meteo.py, http.py
│       └── tests/
│           ├── domain/         # pure unit tests (the bulk)
│           ├── providers/      # adapter tests with recorded JSON fixtures
│           ├── services/       # orchestration tests with fake providers
│           ├── api/            # endpoint tests via DRF APIClient
│           └── fixtures/       # sample Mapbox / Open-Meteo responses
└── frontend/
    ├── index.html, vite.config.ts, tailwind config, tsconfig.json
    ├── .env.example
    └── src/
        ├── main.tsx, App.tsx
        ├── api/                # http client, endpoint functions
        ├── types/              # api.ts — TS mirror of API contracts
        ├── hooks/              # useTripPlan, useHeatmap, useGeocode
        ├── store/              # uiStore.ts (Zustand)
        ├── components/
        │   ├── ui/             # Button, Card, Badge, Spinner, Alert…
        │   ├── trip-form/
        │   ├── routes/         # RouteComparisonPanel, RouteCard, RecommendationBanner
        │   ├── map/            # MapView, layers, popup, legend
        │   └── forecast/       # ForecastSlider
        ├── lib/                # risk colours, formatters (time, miles), map expressions
        └── test/               # setup, test utils
```

**Why one Django app (`trips`)?** All endpoints serve one domain (planning a trip). Splitting into `routing`, `weather`, `risk` apps would add Django ceremony without benefit; the *internal* folders give the separation instead.

**Why no database models?** See [DECISIONS D-008](DECISIONS.md). Nothing in the assessment needs to be persisted; Django still uses SQLite for its own internals only.

## 7. Cross-Cutting Concerns

| Concern | Approach |
|---|---|
| Configuration | `django-environ` on backend; `VITE_*` env vars on frontend; `.env.example` committed, `.env` git-ignored |
| CORS | `django-cors-headers`, allow only the frontend origin(s) |
| Time | The user picks the departure in the **browser's local time zone**; it is sent as ISO-8601 **with offset**. The backend works in **UTC only** and returns UTC times; the frontend formats them with `Intl.DateTimeFormat` in the viewer's time zone and labels it |
| Units | Imperial at the API boundary (mi, mph, in/hr, lb) since all rules are imperial; conversion inside provider adapters |
| Timeouts / retries | Outbound HTTP via `httpx` with explicit timeouts, 1 retry on 5xx/timeout |
| Partial failure | Weather failures → Weather Unavailable checkpoints, coverage < 100%, provisional recommendation, `notices[]`; routing failure → error response |
| Logging | Structured logs with request ID, provider latency/status/retries; API keys redacted (see BACKEND_ARCHITECTURE §12) |
| Rate limiting | Light per-IP throttle with DRF throttling to protect free-tier quotas |
| Security | No secrets in frontend; `DEBUG=False`, `ALLOWED_HOSTS`, HTTPS in production |

## 8. Deployment (preview of Phase 8)

```mermaid
flowchart LR
    GH[GitHub repo] --> FEH[Frontend host<br/>Vercel / Netlify — static build]
    GH --> BEH[Backend host<br/>Render / Railway — gunicorn + Django]
    FEH -- HTTPS JSON --> BEH
    BEH --> Ext[Mapbox · Open-Meteo]
```

## 9. Likely Interview Questions on this Architecture

- *Why compute risk on the backend rather than in React?* — single source of truth for graded rules, keys stay secret, weather fan-out is a server concern.
- *Why two endpoints instead of one?* — perceived performance: routes in front of the user before the heavier heatmap is ready.
- *Why doesn't the slider hit the API?* — all 49 hours are pre-computed; slider changes only a GPU paint expression.
- *How do you get ETA at a checkpoint?* — cumulative per-segment durations from routing annotations + interpolation, not average speed.
- *How do you handle a 34.5 mph wind?* — half-open intervals; documented and tested.
- *Why lexicographic sort and not a weighted score?* — the spec orders priorities; weights would let speed trade against safety.
- *What if the routing API returns only one route?* — We show it and say so. We deliberately don't fabricate detours: every displayed route is one the routing engine considers reasonable, which matters for a *safety* recommendation (D-005).
- *Why a truck-aware router?* — Weight/height limits and truck speeds change both legality and ETAs, and ETAs decide which forecast hour each checkpoint uses (A-12).
- *Why no fallback to car routing when HERE is down?* — A car route can be illegal for a truck (low bridges, weight limits). Failing clearly is safer than silently showing an invalid route.
- *Why put No-Travel miles first when the spec doesn't list it?* — Otherwise a route with No-Travel segments could beat one with a single Severe mile; in the normal case it changes nothing (A-4).

## 10. Technology stack (consolidated 2026-11-26; formerly `TECH_STACK.md`)

Updated to the current approved decisions. Exact versions are pinned in the Phase 3 setup tasks, with approval.

### Frontend

| Choice | Role | Why | Alternatives | Decision |
|---|---|---|---|---|
| **React 18 + TypeScript** | UI | Required; types mirror the API contract | React 19 (stack change) | Phase 1 stack |
| **Vite** | Dev server / build | Fast, standard, first-class Vitest integration | CRA (deprecated), Next.js (SSR unnecessary) | Phase 1 stack |
| **Tailwind CSS** | Styling | Required; consistent design tokens | — | Phase 1 stack (major version FIA-9) |
| **Mapbox GL JS + `react-map-gl`** | Map, layers, risk grid (lazy-loaded) | WebGL performance; data-driven expressions for instant slider recolouring | MapLibre (fallback), Leaflet, deck.gl | D-003a, FA-7 |
| **TanStack Query** | Server state | Loading/error/caching/cancellation | SWR | D-009, FA-4/5 |
| **Zustand** | Transient UI state | ~1 KB; selector subscriptions avoid map re-renders | Context, Redux Toolkit | D-009, FA-6 |
| **React Hook Form + Zod** | Form + validation | Minimal re-renders; schema-inferred types | Formik | D-009, FA-14 |
| **Vitest + React Testing Library** | Tests | Vite-native | Jest | FA-15 |

### Backend

| Choice | Role | Why | Alternatives | Decision |
|---|---|---|---|---|
| **Python 3.12** | Runtime | Modern typing, dataclasses, long support | — | Phase 1 stack |
| **Django 5 + DRF** | Web framework / API | Serializers for request validation, throttling, consistent errors | — | Phase 1 stack, BA-3 |
| **httpx** | Outbound HTTP | Explicit timeouts; easy mocking with `respx` | requests | BA-7 |
| **`concurrent.futures.ThreadPoolExecutor`** | Parallel weather batches | I/O-bound; simple in sync Django | async views | BA-8, BIA-4 |
| **`flexpolyline`** | Decode HERE flexible polylines | Official HERE decoder | — | ⚠ T2.00 |
| **Pure-Python geometry + polyline6 codec** | Distance maths, encoding | No heavy GIS deps; strict decoding | shapely/pyproj; `polyline` library | BIA-18 |
| **django-environ**, **django-cors-headers** | Config, CORS | 12-factor config; standard CORS | python-decouple | BA §9 |
| **pytest + pytest-django**, **respx** | Tests | Fixtures, parametrize; HTTP stubbing | unittest | BA §13 |
| **ruff** | Lint + format | One fast tool | flake8 + black | Phase 1 stack |
| **gunicorn (`gthread`) + whitenoise** | Production serving | Standard on PaaS hosts | — | BIA-19 |
| *Django cache framework* | *Optional Phase 6 cache* | Only if justified | — | D-001 (deferred) |
| **No database** | — | Stateless; SQLite only for framework internals | PostgreSQL | D-008 |

### External services & hosting

HERE Routing v8 truck mode (A-12, no car fallback) · Open-Meteo (D-004) · Mapbox tiles + US geocoding (D-003a, A-15). Hosting preview: frontend on Vercel/Netlify (static), backend on Render/Railway. Decided in Phase 8.
