# Frontend — Weather-Aware Truck Routing (React + TypeScript + Vite)

> **Status:** implemented (T3.01-MVP M1, M8–M10). Setup, environment variables and commands: see the [root README](../README.md).
> **Source of truth:** [FRONTEND_ARCHITECTURE.md](../docs/FRONTEND_ARCHITECTURE.md) (rev. 2, approved) and [FRONTEND_IMPLEMENTATION_ARCHITECTURE.md](../docs/FRONTEND_IMPLEMENTATION_ARCHITECTURE.md) (rev. 1, approved).
> API types mirror [API_CONTRACTS](../docs/API_CONTRACTS.md) **v1.0** (Zod-validated). Polyline6 decoding uses `@mapbox/polyline` (FA-8). The public map token is `VITE_MAPBOX_ACCESS_TOKEN`.

---

## 1. The big picture

```mermaid
flowchart LR
    U([Driver / dispatcher])
    subgraph FE["React SPA (this folder)"]
        UI[Form · route cards · slider]
        MAP["Map (lazy-loaded Mapbox GL)"]
    end
    subgraph BE["Django backend (../backend)"]
        API["/api/v1: geocode · trips/plan · trips/heatmap"]
    end
    MBT[(Mapbox tiles)]

    U --> UI
    UI -- "HTTPS JSON (only our API)" --> API
    MAP -- "tiles only, public token" --> MBT
```

The frontend **only displays** what the backend computed: risk levels, ranking and recommendation are never recalculated in the browser. It calls only our own API; HERE and Open-Meteo are never contacted from the browser, and no secret keys exist here.

---

## 2. Layers

```mermaid
flowchart TB
    subgraph UI["Components (features/*, shared/ui)"]
        F[TripPlanForm]
        R[Route cards · banners · details]
        M[MapView + layers]
        S[ForecastTimeline]
    end
    subgraph APP["Application logic"]
        H["Hooks: useTripPlan · useHeatmap · useGeocodeSearch"]
        ST["Zustand uiStore<br/>submittedRequest · selectedRouteId · forecastHour"]
        RHF["React Hook Form + Zod"]
    end
    subgraph DATA["api/"]
        Q[("TanStack Query cache")]
        C["client.ts (fetch + AbortSignal)"]
        N["schemas · normalize · types"]
    end
    L["lib/ — pure helpers<br/>polyline6 · formatters · risk styles · map expressions"]

    F --> RHF --> ST
    ST --> H --> Q --> C
    C --> N
    H --> R & M
    ST --> R & M & S
    S --> ST
    M & R --> L
```

| Rule | Meaning |
|---|---|
| Server data lives **only** in TanStack Query | Never copied into Zustand or `useState` |
| Zustand holds **only** UI choices | Submitted request, selected route, slider hour, hovered/active checkpoint, layer toggles |
| Components never call `fetch` | All HTTP goes through `api/client.ts` |
| `lib/` is pure | No React, no API calls; unit-tested |
| Features import each other only via `index.ts` | Enforced by ESLint rules (FIA-8) |

> **Django analogy:** `api/` ≈ the providers layer (talks to the outside), `lib/` ≈ the pure domain helpers, `features/` ≈ views + presentation, and the Query cache ≈ the server data the backend returned.

---

## 3. Planning a trip (data flow)

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant F as TripPlanForm
    participant S as uiStore
    participant P as useTripPlan
    participant H as useHeatmap
    participant B as Backend

    U->>F: origin, destination, departure (browser time zone), cargo lb, spacing 10/25/50
    F->>S: submitPlan(request)  (resets selection · hour)
    S-->>P: new query key
    P->>B: POST /trips/plan (old request aborted if still running)
    B-->>P: routes · checkpoints · recommendation · notices
    P-->>H: enabled after plan succeeds
    H->>B: POST /trips/heatmap (plan's route geometries)
    B-->>H: grid cells with categories for hours 0–48
    U->>S: drag slider → forecastHour
    Note over S: map recolours cells locally: no request<br/>(only if the response has all 49 hours, FA-9 / IDP-9)
```

---

## 4. Map layers (bottom → top)

| Layer | What it shows |
|---|---|
| `risk-grid-fill` | Weather risk cells, six discrete categories (no density blending) |
| `routes-unselected` | Other routes, neutral colour |
| `route-selected` | Selected route, highlighted |
| `checkpoints-circle` | Selected route's checkpoints, coloured by the backend's risk level; ring = incomplete weather; grey = unavailable |
| `endpoints-symbol` | Origin "A" and destination "B" |

---

## 5. Folder map

```text
frontend/
├── README.md                ← this file
└── src/
    ├── app/                 App, providers (QueryClient, error boundary), layout shell
    ├── features/
    │   ├── trip-planning/   form, departure / cargo / spacing inputs, Zod schema
    │   ├── geocoding/       US address combobox, useGeocodeSearch
    │   ├── routes/          useTripPlan, results, banner, route cards, details, checkpoint table
    │   ├── map/             lazy MapView, route/checkpoint/endpoint layers, popup, legend
    │   └── heatmap/         useHeatmap, risk grid layer, forecast timeline
    ├── shared/              ui/ primitives · components/ (NoticeList, LiveRegion) · hooks/
    ├── api/                 client, errors, endpoints, types (provisional), schemas, normalize, queryKeys
    ├── store/               uiStore (Zustand)
    ├── lib/                 polyline6 wrapper, formatWeather, formatTime, riskStyles, mapExpressions
    ├── config/              env (VITE_API_BASE_URL, VITE_MAPBOX_PUBLIC_TOKEN), mirrored input limits
    ├── styles/              Tailwind entry
    └── test/                msw/ handlers · fixtures/ (test helpers)
```

Still to be created, each in its own documented and approved task (T3.05, T3.06, Phase 5):
- `package.json`, `vite.config.ts`, `tsconfig.json`, the Tailwind config, `.env.example`, `index.html`, `src/main.tsx`
- every file listed in FRONTEND_IMPLEMENTATION_ARCHITECTURE §A.1
