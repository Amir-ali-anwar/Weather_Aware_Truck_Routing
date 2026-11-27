# Backend — Weather-Aware Truck Routing (Django + DRF)

> **Status:** implemented (T3.01-MVP M0, M2–M7, M10). Setup, environment variables and API usage: see the [root README](../README.md).
> **Source of truth:** [BACKEND_ARCHITECTURE.md](../docs/BACKEND_ARCHITECTURE.md) (BA-1 … BA-12) and [BACKEND_IMPLEMENTATION_ARCHITECTURE.md](../docs/BACKEND_IMPLEMENTATION_ARCHITECTURE.md) (BIA-1 … BIA-19), both approved 2026-11-25.
> HERE routing verified in T2.00 (D-016 speed-span timing, D-017 restriction codes). API contract: [API_CONTRACTS](../docs/API_CONTRACTS.md) v1.0.

---

## 1. The big picture

```mermaid
flowchart LR
    U([Driver / dispatcher])
    subgraph FE["React SPA (browser)"]
        UI[Form · route cards · forecast slider]
        MAP["Mapbox GL map<br/>(tiles direct from Mapbox)"]
    end
    subgraph BE["Django + DRF backend (stateless, no DB)"]
        API["/api/v1/*"]
        CORE["Services → Domain"]
        ADP["Provider adapters"]
    end
    HERE["HERE Routing v8<br/>truck mode ⚠ T2.00"]
    OM["Open-Meteo<br/>hourly forecast"]
    MBG["Mapbox Geocoding<br/>US only"]

    U --> UI
    UI -- "HTTPS JSON" --> API
    API --> CORE --> ADP
    ADP --> HERE & OM & MBG
    MAP -.-> MBT[(Mapbox tiles)]
```

The browser asks the backend for everything except map tiles. The backend calls HERE (truck routes, using **gross** weight), Open-Meteo (weather) and Mapbox (US address search), applies every business rule itself (risk uses **cargo** weight), and returns finished results. Nothing is stored between requests.

---

## 2. Layers and the one-way dependency rule

```mermaid
flowchart TB
    subgraph API["① api/ — HTTP in, JSON out"]
        V[views] --> S[serializers<br/>validate input]
        V --> P[presenters<br/>build JSON]
        EH[exception_handler<br/>error envelope]
    end
    subgraph SVC["② services/ — use cases"]
        TP[TripPlanner]
        HS[HeatmapService]
        GS[GeocodeService]
        CLK[SystemClock]
    end
    subgraph DOM["③ domain/ — pure business rules (stdlib only)"]
        T[types<br/>+ Clock Protocol · Deadline]
        R[risk · aggregation · recommendation]
        G[geometry · checkpoints · route_profile]
        X[route_validation · route_dedup · corridor<br/>weather_alignment · vehicle · units<br/>polyline6 · us_regions]
    end
    subgraph PRV["④ providers/ — external APIs"]
        B[base.py<br/>Protocols]
        H[http.py<br/>timeouts · retry · redaction]
        HA[here_routing ⚠]
        OA[open_meteo]
        MA[mapbox_geocoding]
    end
    W{{wiring.py<br/>composition root}}

    API --> SVC
    SVC --> DOM
    SVC --> B
    HA & OA & MA --> B & H
    HA & OA & MA --> T
    H --> T
    API -.->|"pure helpers only (BIA-17)"| DOM
    W --> API
    W --> SVC
    W --> PRV
```

| Rule | Meaning |
|---|---|
| Arrows point **down only** | `api → services → domain`; adapters → `domain/types`. Nothing imports "upward" |
| `domain/` imports **nothing** but the Python standard library | No Django, DRF, httpx or providers. Easy, fast unit tests |
| Services see providers only through **Protocols** (`providers/base.py`) | Tests pass fakes; HERE can be replaced in one place |
| Only `wiring.py` knows the concrete classes | One composition root (BA-2) |
| Checked automatically | `trips/tests/architecture/` scans imports (BA-1) |

> **React/Node analogy:** `domain/` is your pure `lib/` (no React, no `fetch`); `services/` are like hooks orchestrating work; `api/` views are route handlers; `providers/` are your API clients; `wiring.py` is the place where you `new` everything and pass it in.

---

## 3. A plan request, end to end (`POST /api/v1/trips/plan`)

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant V as View + Serializer
    participant T as TripPlanner
    participant R as HERE adapter ⚠
    participant D as Domain
    participant W as Open-Meteo adapter
    participant P as Presenter

    C->>V: origin, destination, departure (with offset), cargo lb, spacing 10/25/50
    V->>V: validate (US boxes, time window, cargo 0–45,000)
    V->>T: PlanRequest (cargo → RiskContext · gross → VehicleProfile)
    T->>D: same location? (< 1 mi → 422)
    T->>R: truck routes, gross weight, ≤ 2 alternatives
    alt HERE fails
        T-->>C: 503 ROUTING_PROVIDER_UNAVAILABLE (no car fallback)
    end
    T->>D: discard restriction violations → validate timing → de-duplicate
    T->>D: checkpoints every N miles + ETAs
    T->>W: hourly forecasts (batched, parallel)
    T->>D: risk per checkpoint (cargo weight) → route summaries → ranking
    T-->>V: PlanResult (+ notices)
    V->>P: build JSON
    P-->>C: 200 routes · checkpoints · recommendation
```

---

## 4. Heatmap request (`POST /api/v1/trips/heatmap`)

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant V as View + Serializer
    participant H as HeatmapService
    participant D as Domain
    participant W as Open-Meteo adapter

    C->>V: route polylines, departure, cargo lb
    V->>V: body/char/point limits · strict decode · US boxes
    V->>H: HeatmapRequest
    H->>D: corridor cells (coarser size + notice, or 422 if too large)
    H->>W: hourly forecasts departure → +48 h
    H->>D: risk for each cell × 49 hours
    H-->>C: GeoJSON cells with r0…r48 (loaded once; slider never calls the API)
```

---

## 5. Folder map

```text
backend/
├── README.md                ← this file
├── config/                  Django PROJECT: settings.py, urls.py, wsgi.py            (T3.02)
└── trips/                   the single Django APP
    ├── api/                 views · serializers · presenters · exception_handler · throttling
    ├── services/            trip_planner · heatmap_service · geocode_service · clock
    ├── domain/              types · vehicle · units · geometry · polyline6 · us_regions
    │                        route_validation · route_profile · checkpoints · route_dedup
    │                        weather_alignment · risk · aggregation · recommendation · corridor
    ├── providers/           base · errors · http · here_routing ⚠ · open_meteo · mapbox_geocoding
    └── tests/
        ├── fakes/           fake providers implementing the Protocols
        ├── domain/          pure unit tests (the bulk)
        ├── services/        orchestration tests with fakes
        ├── providers/       adapter tests with recorded fixtures (respx)
        ├── api/             DRF APIClient tests
        ├── contracts/       JSON-Schema checks against API_CONTRACTS
        ├── integration/     full stack, HTTP stubbed
        ├── architecture/    import-boundary tests
        └── fixtures/        here/ ⚠ · open_meteo/ · mapbox/ (recorded responses)
```

Files still to be created, each in its own documented and approved task: `manage.py`, `requirements*.txt`, `pytest.ini`, `gunicorn.conf.py`, `.env.example`, `config/settings.py|urls.py|wsgi.py`, `trips/apps.py|config.py|wiring.py|errors.py|observability.py`, and every module listed above.
