# Frontend Implementation Architecture

> **Status: ✅ Approved 2026-11-25 (rev. 1, task T1.E)**, including FIA-1 … FIA-14 and the proposed defaults for FQ-2 (clear previous results while a new plan loads) and FQ-3 (collapsed "Vehicle assumptions" line). Dependencies named in §B are still installed **only** in their setup tasks with approval. FA-8 remains Proposed, FA-9/11/14/15 remain conditional, IDP-1 … IDP-9 remain Unresolved. FQ-1 (missing brief sections) stays open. Documentation only: no code, no dependencies, no configuration, no `frontend/` folder.
> **Purpose:** turn the approved [FRONTEND_ARCHITECTURE.md](FRONTEND_ARCHITECTURE.md) (rev. 2 baseline) into an implementation-ready blueprint: files, types, hooks, store, map wiring, validation and errors, tests, configuration and build order.
> **Authority & conflict rule:** FRONTEND_ARCHITECTURE rev. 2 wins over this document. Backend documents (BACKEND_ARCHITECTURE, BACKEND_IMPLEMENTATION_ARCHITECTURE rev. 2, DECISIONS) are authoritative for anything the backend owns. New choices here are labelled **FIA-n** and are **not approved**.
> **Unresolved inputs respected:** API_CONTRACTS is now **v1.0** (T2.01 rev. 3); IDP-1, 2, 3, 4, 6, 8, 9 are resolved by it, IDP-5 and IDP-7 remain **Unresolved**. FA-8 (polyline6 decoder choice) is **Proposed**. FA-9, FA-11, FA-14 and FA-15 are **conditionally approved**. Types built on the draft contract are marked **PROVISIONAL**.
> ⚠ **Brief note:** the task brief received was cut off in section H ("…Unavailable route timing"). Sections A–H follow the brief. Sections I–O complete the document in the same pattern as the backend blueprint. Please send any missing brief sections and they'll be incorporated.

---

## Contents

0. Inputs reviewed · A. Application structure · B. Technology & dependencies · C. TypeScript model · D. API integration · E. Feature implementation breakdown · F. State ownership · G. Map & visualization · H. Validation & error handling · I. Testing implementation · J. Configuration, environment & build · K. Implementation sequence · L. Traceability · M. Proposed decisions (FIA) · N. Dependencies & open questions · O. Revision log

---

## 0. Inputs reviewed

| Document | Status | Used for |
|---|---|---|
| FRONTEND_ARCHITECTURE.md | ✅ Approved rev. 2 baseline | Everything here elaborates it |
| BACKEND_ARCHITECTURE.md | ✅ Approved (BA-1 … BA-12) | Error policy, statelessness, throttles, timeouts |
| BACKEND_IMPLEMENTATION_ARCHITECTURE.md | ✅ Approved rev. 2 (BIA-1 … BIA-19, OD-1 … OD-6) | Plan/heatmap lifecycles, notices, error codes, ranking quantization, validation pipeline |
| API_CONTRACTS.md | ✅ **v1.0** (T2.01 rev. 3) | Field names for wire types |
| DECISIONS.md | ✅ A-1 … A-15, D-001 … D-015, OD-1 … OD-6 | Business rules the UI must respect |
| SYSTEM_ARCHITECTURE.md §10 | Technology stack | **React 18** + TypeScript, Vite, Tailwind, react-map-gl/Mapbox GL, Vitest + RTL |
| DEVELOPMENT_ROADMAP.md | — | Phase 3/5 task IDs used in §K |

**FA status carried in (unchanged):**
- **Approved:** FA-1, 2, 3, 4, 5, 6, 7, 10, 12, 13, 16, 17, 18
- **Conditionally approved:** FA-9 (IDP-9 + final heatmap contract), FA-11 and FA-15 (library conditions), FA-14 (IDP-5)
- **Proposed:** FA-8

---

## A. Frontend application structure

### A.1 Directory & file tree (proposed)

Folder layout per approved FA-2. File names are proposals (FIA-1 … FIA-14 where noted).

```text
frontend/
├── index.html                         # root <div id="root">, <noscript> message
├── package.json                       # created in T3.05 (dependencies need approval, §B)
├── tsconfig.json                      # strict mode, path alias "@/*" → "src/*"
├── vite.config.ts                     # React plugin, alias, test config (Vitest), env prefix VITE_
├── tailwind.config.* / CSS entry      # per Tailwind version chosen in T3.05 (FIA-9)
├── .env.example                       # VITE_API_BASE_URL, VITE_MAPBOX_PUBLIC_TOKEN (placeholders)
├── playwright.config.ts               # only if FA-15 conditions met
└── src/
    ├── main.tsx                       # createRoot → <App/>; imports global CSS; validates env (fail visibly)
    ├── app/
    │   ├── App.tsx                    # <AppProviders><AppShell/></AppProviders>
    │   ├── AppProviders.tsx           # QueryClientProvider (+ dev-only Devtools), AppErrorBoundary
    │   ├── AppShell.tsx               # responsive layout: header · sidebar · map panel
    │   ├── AppErrorBoundary.tsx       # catches unexpected render errors → "Something went wrong" + reload
    │   └── queryClient.ts             # QueryClient with defaults (FIA-4)
    ├── features/
    │   ├── trip-planning/
    │   │   ├── TripPlanForm.tsx
    │   │   ├── DepartureInput.tsx
    │   │   ├── CargoWeightInput.tsx
    │   │   ├── CheckpointSpacingSelect.tsx
    │   │   ├── schema.ts              # Zod form schema + transform → ApiPlanRequest (FA-14)
    │   │   ├── useSubmitPlan.ts       # RHF submit handler → store.submitPlan
    │   │   └── index.ts               # public exports of the feature
    │   ├── geocoding/
    │   │   ├── LocationCombobox.tsx   # Headless UI Combobox (FA-11, conditional)
    │   │   ├── useGeocodeSearch.ts
    │   │   └── index.ts
    │   ├── routes/
    │   │   ├── useTripPlan.ts         # plan query hook
    │   │   ├── PlanResults.tsx        # empty / loading / error / results switch
    │   │   ├── RecommendationBanner.tsx
    │   │   ├── RouteComparison.tsx
    │   │   ├── RouteCard.tsx
    │   │   ├── RiskDistributionBar.tsx
    │   │   ├── CoverageIndicator.tsx
    │   │   ├── RouteDetails.tsx
    │   │   ├── CheckpointList.tsx
    │   │   ├── selectors.ts           # pure: orderedRoutes(plan), effectiveSelectedRoute(plan, id)
    │   │   └── index.ts
    │   ├── map/
    │   │   ├── MapPanel.tsx           # Suspense boundary + lazy(MapView) + MapStatusOverlay
    │   │   ├── MapView.tsx            # LAZY CHUNK: react-map-gl <Map>, sources, layers, events
    │   │   ├── RouteLinesLayer.tsx
    │   │   ├── CheckpointsLayer.tsx
    │   │   ├── EndpointMarkersLayer.tsx
    │   │   ├── CheckpointPopup.tsx
    │   │   ├── RiskLegend.tsx
    │   │   ├── MapStatusOverlay.tsx
    │   │   ├── geojson.ts             # pure builders: routesToFeatures, checkpointsToFeatures
    │   │   ├── ids.ts                 # source/layer id constants (FIA-6)
    │   │   └── index.ts
    │   └── heatmap/
    │       ├── useHeatmap.ts
    │       ├── RiskGridLayer.tsx      # rendered inside MapView (lazy chunk)
    │       ├── ForecastTimeline.tsx
    │       └── index.ts
    ├── shared/
    │   ├── ui/                        # Button, Card, Badge, Alert, Spinner, EmptyState, VisuallyHidden, Skeleton
    │   ├── components/                # NoticeList, LiveRegion (aria-live announcer)
    │   └── hooks/                     # useDebouncedValue (FIA-7), useMediaQuery
    ├── api/
    │   ├── client.ts                  # request<T>() fetch wrapper (FA-3)
    │   ├── errors.ts                  # ApiError + isApiError + code catalogue
    │   ├── endpoints.ts               # geocode(), planTrip(), getHeatmap()
    │   ├── types.ts                   # wire types + Zod schemas (mirror API_CONTRACTS v1.0)
    │   ├── schemas.ts                 # Zod response schemas (FIA-2, PROVISIONAL)
    │   ├── normalize.ts               # wire → view models (FIA-1), timeline completeness check (FIA-13)
    │   └── queryKeys.ts               # query key factory (FIA-4)
    ├── store/
    │   └── uiStore.ts                 # Zustand UI store (FA-6, FIA-5)
    ├── lib/                           # pure TypeScript, no React
    │   ├── polyline6.ts               # wrapper; implementation per FA-8 (PROPOSED)
    │   ├── formatWeather.ts           # OD-3 / FA-10
    │   ├── formatTime.ts              # local ⇄ ISO with offset; UTC → local with TZ label
    │   ├── formatNumbers.ts           # miles, duration h:mm, percentages (display only)
    │   ├── riskStyles.ts              # level/status → colour, icon, pattern, label (FA-18)
    │   └── mapExpressions.ts          # Mapbox expressions: grid match by hour, checkpoint colours
    ├── config/
    │   ├── env.ts                     # read + validate import.meta.env (FA-17)
    │   └── limits.ts                  # mirrored input limits with source refs (FA-14, IDP-5)
    ├── styles/
    │   └── index.css                  # Tailwind entry + CSS vars for risk palette
    └── test/
        ├── setup.ts                   # jest-dom matchers, MSW server lifecycle
        ├── renderWithProviders.tsx    # fresh QueryClient + store reset per test
        ├── msw/handlers.ts            # (FA-15 conditional)
        └── fixtures/                  # plan/heatmap/geocode JSON (PROVISIONAL, IDP-1)
```

### A.2 Responsibilities & import rules

| Area | Responsibility | May import | Must not import |
|---|---|---|---|
| `app/` | Bootstrap, providers, layout, error boundary | `features/*` (via `index.ts`), `shared`, `config` | `api/client` directly |
| `features/<x>/` | Feature UI + feature hooks | `api`, `store`, `lib`, `shared`, `config`; other features **only via their `index.ts`** | Other features' internal files |
| `shared/` | Generic UI/hooks | `lib` | `features`, `api`, `store` |
| `api/` | HTTP, wire types, schemas, normalization, query keys | `lib` (polyline6), `config` | React, `features`, `store` |
| `store/` | Client UI state | `api/types` (types only) | `api/client`, React components |
| `lib/` | Pure functions | nothing app-specific | React, `api`, `store`, `features` |
| `config/` | Env + constants | — | everything else |

These rules are enforced by ESLint `no-restricted-imports` patterns (FIA-8, dev dependency subject to approval).

### A.3 Bootstrap, providers, layout, routing

```mermaid
flowchart TB
    MAIN["main.tsx<br/>env.ts validation · CSS · createRoot"] --> APP[App.tsx]
    APP --> PROV["AppProviders<br/>QueryClientProvider(queryClient) · AppErrorBoundary · LiveRegion"]
    PROV --> SHELL[AppShell]
    SHELL --> SIDE["Sidebar<br/>TripPlanForm · PlanResults"]
    SHELL --> MAPP["MapPanel<br/>Suspense → lazy(MapView) · ForecastTimeline"]
```

- **Routing:** none (FA-1). One page, no router library.
- **Env failure:** if `VITE_API_BASE_URL` is missing, `main.tsx` renders a configuration-error screen instead of the app. If `VITE_MAPBOX_PUBLIC_TOKEN` is missing, the app runs and only the map panel shows "Map unavailable" (results stay usable, FRONTEND_ARCHITECTURE §H).
- **Error boundary:** only for unexpected render errors. API errors are handled inline by components (§H), never by throwing to the boundary.

---

## B. Technology & dependency design

### B.1 Runtime dependencies (installed **only** in setup tasks with approval, pinned versions)

| Package | Purpose | Status / approval | Alternatives |
|---|---|---|---|
| `react`, `react-dom` (**18.x**, per SYSTEM_ARCHITECTURE §10) | UI | Approved stack | React 19 (would need a stack change and react-map-gl v8 check) |
| `@tanstack/react-query` (v5) | Server state | Approved (FA-4/5) | SWR |
| `zustand` | UI state | Approved (FA-6) | Context |
| `react-hook-form` | Form state | Approved (FA-14 conditional on IDP-5 for limits) | Formik |
| `zod` | Form + response validation | Approved (FA-14); response validation is FIA-2 | Valibot |
| `@hookform/resolvers` | `zodResolver` bridge between RHF and Zod | **New, FIA-3** (small official adapter) | Hand-written resolver (~20 lines) |
| `mapbox-gl` + `react-map-gl` | Map (lazy chunk) | Approved (D-003a, FA-7) | MapLibre (D-003a fallback) |
| `@headlessui/react` | Accessible combobox | **Conditionally approved** (FA-11) | Downshift, hand-built ARIA |
| polyline6 decoder library | Route geometry | **FA-8 Proposed**: maintained library preferred, pending T2.01 | Own decoder |

### B.2 Dev dependencies (installed only with approval)

| Package | Purpose | Status |
|---|---|---|
| `vite`, `@vitejs/plugin-react`, `typescript` | Build/dev server/types | Approved stack |
| `tailwindcss` (+ its Vite/PostCSS integration for the chosen major version) | Styling | Approved stack; version → FIA-9 |
| `vitest`, `jsdom`, `@testing-library/react`, `@testing-library/user-event`, `@testing-library/jest-dom` | Unit/component tests | Approved family (FA-15); `jsdom` and `jest-dom` are **FIA-12** |
| `msw` | API mocking | Conditionally approved (FA-15) |
| `@playwright/test` | E2E | Conditionally approved (FA-15) |
| `eslint`, `typescript-eslint`, `eslint-plugin-react-hooks` | Lint + import boundaries | **New, FIA-8** |
| `@tanstack/react-query-devtools` | Dev-only cache inspector (excluded from prod build) | **New, FIA-4 (optional)** |

### B.3 Polyline6 decoding strategy (respects FA-8 = Proposed)

- The whole app depends only on `lib/polyline6.ts`:
  ```ts
  export function decodePolyline6(encoded: string): Array<[lon: number, lat: number]>  // throws PolylineDecodeError
  ```
  Output is **`[lon, lat]`** (GeoJSON order). Many polyline libraries return `[lat, lon]`, so the wrapper owns the swap.
- **The implementation behind it is not chosen.** FA-8 prefers a maintained library at precision 6; the choice is finalized once T2.01 confirms the encoding and precision (IDP-1).
- The wrapper's contract is fixed regardless of the choice:
  - throws `PolylineDecodeError` on malformed input
  - rejects out-of-range coordinates
  - is tested with known vectors (§I)
- A decode failure inside a plan response is treated as an invalid response (`INVALID_RESPONSE`, client-only, §H), never as an empty route.

### B.4 Bundle strategy

- **Main chunk:** React, Query, Zustand, RHF, Zod, form + results UI, Headless UI combobox.
- **Lazy map chunk:** `mapbox-gl`, `react-map-gl`, `MapView`, layers, `RiskGridLayer` (FA-7).
- Sizes are verified at T3.05 (FRONTEND_ARCHITECTURE §O.2 table). The heatmap code lives in the map chunk, because it only renders on the map.

---

## C. TypeScript model

### C.1 Three kinds of types

| Kind | Location | Naming | Source of truth |
|---|---|---|---|
| **Wire types** (API contract) | `api/types.ts` | `Api*`, **snake_case fields exactly as on the wire** | API_CONTRACTS (**draft v0.1 → PROVISIONAL**, IDP-1) |
| **View models** (frontend) | `api/normalize.ts` exports; used by features | `*View`, camelCase, decoded geometry | This document (FIA-1) |
| **Form/UI types** | `features/trip-planning/schema.ts`, `store/uiStore.ts` | `PlanFormValues`, `UiState` | This document |

The **backend domain models** (Python dataclasses, BIA §8) are **not** mirrored. The frontend only knows the API contract.

### C.2 Wire types (mirror API_CONTRACTS v1.0; no invented fields — see the v1.0 update at the end of this document)

```ts
// api/types.ts — PROVISIONAL until T2.01 (IDP-1)
export type ApiRiskLevel = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel';
export type ApiWeatherStatus = 'complete' | 'incomplete' | 'unavailable';
export type ApiRecommendationStatus = 'recommended' | 'provisional' | 'no_safe_route';
export type ApiDecidingCriterion =
  'no_travel_miles' | 'severe_miles' | 'high_miles' | 'average_risk' | 'duration' | 'tie' | 'single_route';
export type ApiSpacingMi = 10 | 25 | 50;

export interface ApiLocationInput { lat: number; lon: number; label?: string }

export interface ApiPlanRequest {
  origin: ApiLocationInput;
  destination: ApiLocationInput;
  departure_time: string;           // ISO-8601 WITH offset (BA-5)
  cargo_weight_lb: number;          // 0–45,000 (A-10, D-015); gross is never sent (D-011)
  checkpoint_spacing_mi: ApiSpacingMi;
}

export interface ApiNotice {
  code: string;                     // known codes in §H.2; unknown codes tolerated (IDP-6)
  severity: string;                 // draft example: "info"; full set PROVISIONAL
  message: string;
  details?: Record<string, unknown>;
}

export interface ApiCheckpointWeather {
  forecast_time_utc: string | null; // nullability for unavailable checkpoints PROVISIONAL (IDP-1)
  sustained_wind_mph: number | null;
  gust_mph: number | null;
  rain_in_per_hr: number | null;
  snow_in_per_hr: number | null;
}

export interface ApiCheckpointRisk {
  level: ApiRiskLevel | null;       // KNOWN risk (D-014); null = Weather Unavailable
  weather_status: ApiWeatherStatus;
  wind_level: ApiRiskLevel | null;
  wind_level_base: ApiRiskLevel | null;
  rain_level: ApiRiskLevel | null;
  snow_level: ApiRiskLevel | null;
  load_rule_applied: 'L1' | 'L2' | 'L3' | null;
  missing_variables: string[];      // e.g. "sustained_wind" | "rain" | "snow"
  dominant_factors: string[];
  reasons: string[];
}

export interface ApiCheckpoint {
  index: number;
  mile: number;
  lat: number;
  lon: number;
  eta_utc: string;
  owned_miles: { start: number; end: number };
  weather: ApiCheckpointWeather;    // whether this can be null itself: PROVISIONAL (IDP-1)
  risk: ApiCheckpointRisk;
}

export interface ApiRouteSummary {
  miles_by_level: Record<ApiRiskLevel, number>;
  no_travel_miles: number;
  severe_miles: number;
  high_miles: number;
  incomplete_miles: number;
  unavailable_miles: number;
  coverage_pct: number;
  average_risk: number | null;
  max_level: ApiRiskLevel | null;
  metrics_preliminary: boolean;
}

export interface ApiRoute {
  id: string;                       // "r1".."r3" (BIA-8)
  name: string;                     // "Route A".."Route C"
  label: string | null;             // ⚠ depends on HERE routeLabels (T2.00); nullability PROVISIONAL
  rank: number;
  distance_mi: number;
  duration_s: number;
  arrival_time_utc: string;
  geometry: string;                 // polyline6 per draft conventions (FA-8, IDP-1)
  checkpoints: ApiCheckpoint[];
  summary: ApiRouteSummary;
}

export interface ApiPlanResponse {
  request: { departure_time_utc: string; checkpoint_spacing_mi: ApiSpacingMi };  // no origin/destination echo (IDP-8)
  vehicle: {
    cargo_weight_lb: number;
    empty_truck_weight_lb: number;
    gross_vehicle_weight_lb: number;
    dimensions: { height_in: number; width_in: number; length_in: number };
    assumptions_note: string;
  };
  routes: ApiRoute[];
  recommendation: {
    status: ApiRecommendationStatus;
    route_id: string;
    ranking: string[];
    deciding_criterion: ApiDecidingCriterion;
    reason: string;
  };
  notices: ApiNotice[];
}

export interface ApiHeatmapRequest {
  routes: string[];                 // the plan's routes[].geometry, unmodified
  departure_time: string;           // same value as the submitted plan request
  cargo_weight_lb: number;
}

export type ApiGridScore = -1 | 0 | 1 | 2 | 3 | 4;            // -1 = Weather Unavailable (A-14)
export interface ApiHeatmapCellProperties { [key: `r${number}`]: ApiGridScore; [key: `c${number}`]: boolean }   // r0..r48 + c0..c48 (C-8)

export interface ApiHeatmapResponse {
  hours: string[];                  // expected length 49 (A-7); verified at runtime (FIA-13)
  forecast_horizon_utc: string | null;   // nullability PROVISIONAL
  cell_size_deg: number;
  grid: GeoJSON.FeatureCollection<GeoJSON.Polygon, ApiHeatmapCellProperties>;
  stats: { cells: number; unavailable_cell_hours: number; incomplete_cell_hours: number };
  notices: ApiNotice[];
}

export interface ApiGeocodeResponse { results: Array<{ label: string; lat: number; lon: number }> }

export interface ApiErrorEnvelope {
  error: { code: string; message: string; details?: Record<string, unknown> };  // details shape: IDP-4
}
```

### C.3 View models (FIA-1)

The view models are produced **once per response** inside the query function, so the cache holds them. They are camelCase, carry decoded geometry, and keep **every backend value unchanged**: levels, ranks, summaries and recommendation are copied, never recomputed.

```ts
export type RiskLevel = ApiRiskLevel;                        // same literals; no re-mapping of meaning
export interface Place { label: string; lat: number; lon: number }

export interface CheckpointView {
  id: string;                        // `${routeId}:${index}` (stable feature id, FIA-6)
  index: number; mile: number; lat: number; lon: number; etaUtc: string;
  ownedMiles: { start: number; end: number };
  weather: { forecastTimeUtc: string | null; sustainedWindMph: number | null; gustMph: number | null;
             rainInPerHr: number | null; snowInPerHr: number | null };
  risk: { level: RiskLevel | null; weatherStatus: ApiWeatherStatus; windLevel: RiskLevel | null;
          windLevelBase: RiskLevel | null; rainLevel: RiskLevel | null; snowLevel: RiskLevel | null;
          loadRuleApplied: 'L1' | 'L2' | 'L3' | null; missingVariables: string[];
          dominantFactors: string[]; reasons: string[] };
}

export interface RouteView {
  id: string; name: string; label: string | null; rank: number; providerIndex: number;
  distanceMi: number; durationS: number; arrivalTimeUtc: string;
  geometryEncoded: string;           // kept verbatim to send back to /trips/heatmap (FA-5)
  path: Array<[number, number]>;     // decoded [lon, lat]
  checkpoints: CheckpointView[];
  summary: { milesByLevel: Record<RiskLevel, number>; noTravelMiles: number; severeMiles: number;
             highMiles: number; incompleteMiles: number; unavailableMiles: number; coveragePct: number;
             averageRisk: number | null; maxLevel: RiskLevel | null; metricsPreliminary: boolean };
}

export interface PlanView {
  departureUtc: string; spacingMi: ApiSpacingMi;
  vehicle: ApiPlanResponse['vehicle'];          // displayed as-is
  routes: RouteView[];                          // provider order as received
  recommendation: { status: ApiRecommendationStatus; routeId: string; ranking: string[];
                    decidingCriterion: ApiDecidingCriterion; reason: string };
  notices: ApiNotice[];
}

export interface HeatmapView {
  hours: string[]; forecastHorizonUtc: string | null; cellSizeDeg: number;
  grid: ApiHeatmapResponse['grid'];             // passed to Mapbox untouched (flat r0..r48)
  stats: ApiHeatmapResponse['stats']; notices: ApiNotice[];
  timelineAvailable: boolean;                   // FIA-13 guard for FA-9 / IDP-9
}
```

### C.4 Form & UI types

```ts
// features/trip-planning/schema.ts
export interface PlanFormValues {
  origin: Place | null;
  destination: Place | null;
  departureLocal: string;            // "YYYY-MM-DDTHH:mm" from <input type="datetime-local"> (browser TZ, OQ-1)
  cargoWeightLb: number | null;
  spacingMi: ApiSpacingMi;           // default 25 (A-1)
}
// Zod schema validates PlanFormValues and transforms to ApiPlanRequest (§H.1)

// store/uiStore.ts — see §F.2
```

---

## D. API integration

### D.1 `api/client.ts` (FA-3, approved)

```ts
export interface RequestOptions { method?: 'GET' | 'POST'; query?: Record<string, string | number>;
                                  body?: unknown; signal?: AbortSignal }
export async function request<T>(path: string, opts: RequestOptions): Promise<T>
```

Steps:
1. Build the URL from `env.apiBaseUrl` + path + query.
2. `fetch(url, { method, headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify(body), signal })`.
3. On abort, **re-throw the `AbortError` unchanged** (approved §F.3).
4. On a network failure (TypeError from fetch), throw `ApiError{ code: 'NETWORK_ERROR' }`.
5. On non-2xx: parse JSON. If it matches `ApiErrorEnvelope` → `ApiError{ status, code, message, details }`, else `ApiError{ code: 'UNKNOWN_ERROR' }`.
6. On 2xx: return the parsed JSON (validated by the caller, §D.4).
7. A request ID is read **only if** the backend makes one available to browsers (IDP-2, unresolved). Until then `requestId` is `undefined`.

`api/errors.ts`:

```ts
export type BackendErrorCode =          // from API_CONTRACTS §6 — no new codes
  | 'VALIDATION_ERROR' | 'SAME_LOCATION' | 'NO_TRUCK_ROUTE' | 'NO_TRUCK_VALID_ROUTE'
  | 'HEATMAP_AREA_TOO_LARGE' | 'RATE_LIMITED' | 'ROUTE_TIMING_UNAVAILABLE'
  | 'ROUTING_PROVIDER_UNAVAILABLE' | 'GEOCODING_PROVIDER_UNAVAILABLE'
  | 'WEATHER_PROVIDER_UNAVAILABLE' | 'INTERNAL_ERROR';
export type ClientErrorCode = 'NETWORK_ERROR' | 'UNKNOWN_ERROR' | 'INVALID_RESPONSE';  // client-only (FIA-10)
export class ApiError extends Error {
  status: number | null; code: BackendErrorCode | ClientErrorCode | string;  // unknown backend codes kept
  details?: Record<string, unknown>; requestId?: string;
}
```

### D.2 Endpoints & query keys (FIA-4)

```ts
// api/endpoints.ts
geocode(q: string, limit: number, signal?: AbortSignal): Promise<Place[]>
planTrip(req: ApiPlanRequest, signal?: AbortSignal): Promise<PlanView>
getHeatmap(req: ApiHeatmapRequest, signal?: AbortSignal): Promise<HeatmapView>

// api/queryKeys.ts
export const queryKeys = {
  geocode: (q: string) => ['geocode', q.trim().toLowerCase()] as const,
  plan:    (req: ApiPlanRequest) => ['plan', req] as const,
  heatmap: (req: ApiPlanRequest, routeIds: string[]) => ['heatmap', req, routeIds] as const,
};
```

TanStack Query hashes object keys deterministically, so equal requests share a cache entry.

### D.3 Hooks

| Hook | Implementation | Policies (approved FA-4/FA-5 unless marked) |
|---|---|---|
| `useGeocodeSearch(text)` | `q = useDebouncedValue(text, 300)`; `useQuery({ queryKey: queryKeys.geocode(q), queryFn: ({signal}) => geocode(q, 5, signal), enabled: q.trim().length >= 3 })` | `staleTime` 5 min, `retry` 0, `placeholderData: keepPreviousData` |
| `useTripPlan()` | `req = useUiStore(s => s.submittedRequest)`; `useQuery({ queryKey: queryKeys.plan(req!), queryFn: ({signal}) => planTrip(req!, signal), enabled: req !== null })` | `retry` 0, `staleTime` 5 min, `gcTime` 30 min, `refetchOnWindowFocus` false |
| `useHeatmap()` | reads `submittedRequest` + `useTripPlan().data`; body `{ routes: plan.routes.map(r => r.geometryEncoded), departure_time: req.departure_time, cargo_weight_lb: req.cargo_weight_lb }`; `enabled: !!plan && plan.routes.length > 0` | same as plan |

`queryClient.ts` defaults: `retry: 0`, `refetchOnWindowFocus: false`, `staleTime: 5 min` (FIA-4).

### D.4 Response validation & normalization (FIA-1, FIA-2, FIA-13)

```mermaid
flowchart LR
    F["fetch JSON"] --> Z{"Zod schema<br/>(api/schemas.ts, passthrough)"}
    Z -- invalid --> E["ApiError INVALID_RESPONSE<br/>(client-only)"]
    Z -- valid --> N["normalize.ts<br/>camelCase · decode polyline6 · checkpoint ids<br/>timelineAvailable check"]
    N --> C[("Query cache<br/>PlanView / HeatmapView")]
```

- Schemas mirror the draft contract and use `.passthrough()`, so **additional** fields from the final contract don't break parsing. Missing required fields do fail, surfacing contract drift early (IDP-1).
- **FIA-13, timeline check** (the FA-9 / IDP-9 guard):
  ```ts
  timelineAvailable = hours.length === 49 && grid.features.every(f => all r0..r48 are integers in -1..4)
  ```
  If false, `ForecastTimeline` is disabled with "Forecast timeline unavailable". No refetching, interpolation or client-side risk computation.
- Normalization **never** changes a level, rank, summary value or recommendation field.

### D.5 Lifecycles

```mermaid
sequenceDiagram
    autonumber
    participant Form as TripPlanForm
    participant St as uiStore
    participant P as useTripPlan
    participant H as useHeatmap
    participant C as api/client
    participant B as Backend

    Form->>St: submitPlan(ApiPlanRequest)  (resets selection · hour · checkpoint)
    St-->>P: new key ['plan', req]
    P->>C: planTrip(req, signal)
    C->>B: POST /trips/plan
    alt user resubmits before response
        P-->>C: signal.abort() (old key loses observer)
        C-->>P: AbortError re-thrown → treated as cancellation (no error UI)
    end
    B-->>C: 200 JSON
    C-->>P: Zod validate → normalize → PlanView
    P-->>H: enabled
    H->>C: getHeatmap({routes: geometryEncoded[], departure_time, cargo_weight_lb}, signal)
    C->>B: POST /trips/heatmap
    B-->>C: 200 JSON
    C-->>H: validate → normalize → HeatmapView (timelineAvailable)
```

- **Retry:** no automatic retries (quota protection, FA-4). Error panels offer an explicit **Retry** button that calls `refetch()`.
- **Loading:** plan pending → skeleton cards + map spinner. Heatmap pending → only the map overlay "Loading weather grid…", while results stay interactive.
- **Server vs UI state:** query results are read with hooks (optionally with `select`). They are never copied into the store or component state (§F).

---

## E. Feature implementation breakdown

| Feature | Files | Responsibilities | Key rules | Roadmap |
|---|---|---|---|---|
| **Trip planning form** | `TripPlanForm.tsx`, `schema.ts`, `useSubmitPlan.ts` | RHF `useForm({ resolver: zodResolver(schema), defaultValues })`; on valid submit → transform → `submitPlan`; error summary; "Inputs changed — submit to update" hint when dirty after a submission; Clear button | Submit disabled while the plan is fetching; identical-place guard (FA-14) | T5.07 |
| **Location autocomplete** | `LocationCombobox.tsx`, `useGeocodeSearch.ts` | Headless UI Combobox (FA-11 conditional): input text local; options from the query; select → `Place` into the RHF field via `Controller`; helper "US addresses only"; empty → "Only US locations are supported"; 503 → inline "Address search is unavailable" | Debounce 300 ms; min 3 chars; a value must be chosen from suggestions (free text isn't accepted as a location) | T5.03 |
| **Departure** | `DepartureInput.tsx`, `lib/formatTime.ts` | `datetime-local`; shows the browser TZ abbreviation; window hints from `config/limits.ts` | `toIsoWithOffset` on submit (DST-correct); browser clock is a hint, backend authoritative | T5.04 |
| **Cargo weight** | `CargoWeightInput.tsx` | Integer lb input; helper with the A-10 assumption note | 0 ≤ x ≤ 45,000 (mirrored, IDP-5); 0 valid | T5.05 |
| **Spacing** | `CheckpointSpacingSelect.tsx` | Radio group styled as segmented control (10/25/50) | Default 25 (A-1) | T5.06 |
| **Route comparison** | `RouteComparison.tsx`, `RouteCard.tsx`, `RiskDistributionBar.tsx`, `CoverageIndicator.tsx`, `selectors.ts` | Cards in `recommendation.ranking` order; radio-group keyboard selection → `selectRoute(id)`; badges per §H.3 | No client sorting/ranking; numbers displayed as received (quantized by backend) | T5.09, T5.14 |
| **Route details** | `RouteDetails.tsx`, `CheckpointList.tsx` | Selected route totals; accessible checkpoint table; row focus/click → `setActiveCheckpoint` | Incomplete badge separate from level (D-014) | T5.12, T5.14 |
| **Map init & routes** | `MapPanel.tsx`, `MapView.tsx`, `RouteLinesLayer.tsx`, `EndpointMarkersLayer.tsx`, `geojson.ts`, `ids.ts` | Lazy chunk; sources/layers; fit bounds once per plan; route click → `selectRoute` | WebGL layers only (FA-7) | T5.10, T5.11 |
| **Checkpoints & popups** | `CheckpointsLayer.tsx`, `CheckpointPopup.tsx` | Selected route's checkpoints only (OQ-4); hover/active via feature-state; popup content per FRONTEND_ARCHITECTURE §H | Colours from the API level via `riskStyles` | T5.12 |
| **Risk legend** | `RiskLegend.tsx` | Six categories + Incomplete status + current grid cell size | Colour + icon + text (FA-18) | T5.13 |
| **Weather heatmap** | `RiskGridLayer.tsx`, `useHeatmap.ts`, `lib/mapExpressions.ts` | `fill` layer; `fill-color` = `gridColorExpression(hour)`; visibility toggle | Only when `timelineAvailable` (FA-9 conditional) | T5.15, T5.17 |
| **Forecast timeline** | `ForecastTimeline.tsx` | Native range 0–48; `aria-valuetext` from `hours[h]`; horizon shading; destination-ETA marker | Updates the store only; no requests (FA-9) | T5.16 |
| **Recommendation & coverage** | `RecommendationBanner.tsx`, `CoverageIndicator.tsx`, `NoticeList.tsx` | Status banners, coverage warnings, notices | Wording rules: never "safe" when provisional/incomplete (A-11) | T5.09 |
| **Layout, responsive, a11y** | `AppShell.tsx`, `LiveRegion.tsx`, `useMediaQuery.ts` | ≥1024 two columns; <768 stacked; live announcements | FRONTEND_ARCHITECTURE §L | T5.01, T5.18, T5.19 |

---

## F. State ownership

### F.1 Table

| State | Owner | Notes |
|---|---|---|
| Plan response (`PlanView`) | **TanStack Query** `['plan', req]` | Only source. Never copied |
| Heatmap response (`HeatmapView`) | **TanStack Query** `['heatmap', req, routeIds]` | Only source |
| Geocode results (`Place[]`) | **TanStack Query** `['geocode', q]` | Only source |
| Loading/error/fetching flags | **TanStack Query** | Read from hooks |
| `submittedRequest` (`ApiPlanRequest \| null`) | **Zustand** | User intent; drives the query keys |
| `selectedRouteId` (`string \| null`; null = recommended) | **Zustand** | Effective selection derived in `selectors.ts` |
| `forecastHour` (0–48) | **Zustand** | |
| `activeCheckpointId`, `hoveredCheckpointId` | **Zustand** | Shared by list, map and popup |
| `layers: { heatmap: boolean; unselectedRoutes: boolean }` | **Zustand** | Not persisted (OQ-3) |
| Form values, errors, dirty/touched | **React Hook Form** | Local to `TripPlanForm` |
| Combobox input text, open state | **Component-local** (`useState` / Headless UI) | |
| Map instance ref, "has fitted bounds for plan X" ref | **Component-local** (`useRef` in `MapView`) | Not React state (avoids re-renders) |
| Map load status / map error | **Component-local** (`MapPanel`) | Feeds `MapStatusOverlay` |

**Duplicate-state prohibitions (reviewed in code review and by tests):**
- No `PlanView`/`HeatmapView`/`Place[]` in Zustand or `useState`.
- No `useEffect` that copies query data into state.
- Derived values (effective selection, ordered routes, slider labels, `timelineAvailable`) are computed, not stored.

### F.2 Store shape (FIA-5)

```ts
interface UiState {
  submittedRequest: ApiPlanRequest | null;
  selectedRouteId: string | null;
  forecastHour: number;               // 0..48
  activeCheckpointId: string | null;
  hoveredCheckpointId: string | null;
  layers: { heatmap: boolean; unselectedRoutes: boolean };
  // actions
  submitPlan(req: ApiPlanRequest): void;   // sets request; resets selection, hour→0, checkpoints→null
  clearPlan(): void;                       // submittedRequest → null + same resets
  selectRoute(id: string): void;           // also clears activeCheckpointId
  setForecastHour(h: number): void;        // clamps to 0..48, integer
  setActiveCheckpoint(id: string | null): void;
  setHoveredCheckpoint(id: string | null): void;
  toggleLayer(layer: 'heatmap' | 'unselectedRoutes'): void;
}
```

Components subscribe with **atomic selectors** (`useUiStore(s => s.forecastHour)`); actions are selected once and are stable.

---

## G. Map & visualization architecture

### G.1 Sources & layers (`features/map/ids.ts`, FIA-6)

| Source id | Data (memoized by response identity) | Feature id (`promoteId`) |
|---|---|---|
| `routes` | One LineString per route from `RouteView.path`; props `routeId` | `routeId` |
| `checkpoints` | Points of the **selected route only** (OQ-4); props `id`, `level`, `status` | `id` (`${routeId}:${index}`) |
| `endpoints` | Origin/destination from `submittedRequest` (IDP-8) | — |
| `risk-grid` | `HeatmapView.grid` passed untouched | — |

| Layer id (bottom → top) | Type | Key paint/layout |
|---|---|---|
| `risk-grid-fill` | fill | `fill-color: gridColorExpression(hour)`, `fill-opacity` ≈ 0.45; `visibility` per `layers.heatmap` and `timelineAvailable` |
| `routes-unselected` | line | filter `routeId != selected`; neutral, 3 px; visibility per `layers.unselectedRoutes` |
| `route-selected-casing`, `route-selected` | line | filter `routeId == selected`; casing + accent, 6 px |
| `checkpoints-circle` | circle | `circle-color: levelColorExpression` (API level; `null` → grey); `circle-stroke` dashed-style ring when `status == 'incomplete'`; radius grows on `feature-state.hover/active` |
| `endpoints-symbol` | symbol | "A"/"B" icons |

**Expressions (`lib/mapExpressions.ts`, pure):**
```ts
gridColorExpression(h) = ['match', ['get', `r${h}`], 0, LOW, 1, MODERATE, 2, HIGH, 3, SEVERE, 4, NO_TRAVEL, /* -1 & other */ UNAVAILABLE]
levelColorExpression   = ['match', ['get', 'level'], 'low', LOW, 'moderate', MODERATE, 'high', HIGH, 'severe', SEVERE, 'no_travel', NO_TRAVEL, UNAVAILABLE]
```
The colours come from `riskStyles.ts` (shared with cards and legend), so map and UI can't disagree. The expressions map backend values to colours only; they never compute a level.

### G.2 Interaction

| Event | Handler | Effect |
|---|---|---|
| Click on `routes-*` | `selectRoute(routeId)` | Cards, layers and details update |
| Mouse move on `checkpoints-circle` | `setHoveredCheckpoint(id)` + `setFeatureState` | Hover ring; list row highlight |
| Click on `checkpoints-circle` | `setActiveCheckpoint(id)` | `CheckpointPopup` opens (bottom sheet on mobile) |
| Slider input | `setForecastHour(h)` | `RiskGridLayer` re-renders → new `fill-color` paint value; **no request** |
| Keyboard | Via cards and the checkpoint table (the map isn't the only path) | — |

### G.3 Lifecycle & cleanup

- `MapView` mounts **once** per page session. Sources are updated with new data on new plans; the map isn't re-created.
- `react-map-gl` removes the map instance and its handlers on unmount. Imperative listeners (if any) are registered in `useEffect` with cleanup.
- **Fit bounds:** `useEffect` keyed by the plan's identity (query `dataUpdatedAt` + key). A `useRef` records which plan has been fitted, so selection changes never move the camera.
- **Feature-state** is cleared for the previous plan's ids when a new plan loads.
- **WebGL context loss / map `error` events** → `MapStatusOverlay` "Map unavailable — results remain available in the list". No automatic remount loop.
- When the user resubmits, the old heatmap source is replaced only when the new heatmap arrives; in between, the grid layer is hidden to avoid mixing plans.

### G.4 Performance

| Concern | Measure |
|---|---|
| Large route geometry | Backend already simplifies (BIA-9, 15 m). Decode once in normalization; `useMemo` GeoJSON by response identity |
| Up to ~280 checkpoints (selected route) | One circle layer; feature-state for hover; no React marker components |
| ≤ 400 cells × 49 properties | One `fill` layer; hour change = one paint update; the source isn't re-uploaded |
| Slider scrubbing | Store update per `input` event; `requestAnimationFrame` coalescing only if profiling shows jank |
| Re-renders | Atomic selectors; `MapView` children subscribe to only what they need; `React.memo` on `RouteCard` / `CheckpointList` rows if profiling warrants |
| Bundle | Map stack in the lazy chunk (§B.4) |

---

## H. Validation & error handling

### H.1 Client-side vs backend validation

| Rule | Client (Zod, UX only) | Backend (authoritative) |
|---|---|---|
| Origin/destination chosen | ✅ required Place | ✅ lat/lon valid |
| US region boxes (OD-2) | ❌ not duplicated | ✅ 400 |
| Same location < 1 mi (OD-1) | ❌ (only identical picked place blocked, FA-14) | ✅ 422 `SAME_LOCATION` |
| Departure offset present | ✅ produced by `toIsoWithOffset` | ✅ naive → 400 |
| Departure window now − 15 min … + 7 days | ✅ mirrored hint (browser clock), IDP-5 | ✅ 400 |
| Cargo 0–45,000 | ✅ mirrored (IDP-5) | ✅ 400 |
| Spacing ∈ {10, 25, 50} | ✅ | ✅ 400 |

**Backend `VALIDATION_ERROR`:** shown as a form-level alert. Mapping `details` onto fields happens only after IDP-4 defines the shape.

### H.2 Error & notice mapping (FA-16 approved; codes only from API_CONTRACTS)

| Code / condition | Where shown | Message (draft wording) |
|---|---|---|
| `VALIDATION_ERROR` (400) | Form alert | "Some inputs were rejected by the server. Please review and try again." |
| `SAME_LOCATION` (422) | Form alert | "Origin and destination are too close (under 1 mile)." |
| `NO_TRUCK_ROUTE` (422) | Results error panel | "No truck route found between these locations." |
| `NO_TRUCK_VALID_ROUTE` (422) | Results error panel | "No truck-legal route found for this vehicle's weight and dimensions." |
| **`ROUTE_TIMING_UNAVAILABLE` (502)** | Results error panel + Retry | "Route timing data is unavailable, so arrival times can't be calculated. Please try again later." (BA-12: the backend never fabricates timing; the UI never estimates ETAs) |
| `ROUTING_PROVIDER_UNAVAILABLE` (503) | Results error panel + Retry | "Truck routing service is unavailable. Please try again." No alternative routing offered (A-12) |
| `GEOCODING_PROVIDER_UNAVAILABLE` (503) | Under the combobox | "Address search is unavailable." |
| `WEATHER_PROVIDER_UNAVAILABLE` (503, heatmap) | Map overlay | "Weather grid unavailable." Plan results unaffected |
| `HEATMAP_AREA_TOO_LARGE` (422) | Map overlay | "Weather grid isn't available for a corridor this large." |
| `RATE_LIMITED` (429) | Active panel | "Too many requests — please try again shortly." (no wait time until IDP-3) |
| `INTERNAL_ERROR` (500) | Active panel + Retry | "Something went wrong on the server." (no request ID until IDP-2) |
| `NETWORK_ERROR` (client) | Active panel + Retry | "Can't reach the server. Check your connection." |
| `INVALID_RESPONSE` (client, FIA-10) | Active panel + Retry | "The server sent data this app couldn't read." |
| `UNKNOWN_ERROR` / unknown code | Active panel | Backend `message` if present, else generic |
| Notices (`FEWER_ROUTES_AVAILABLE`, `TRUCK_ROUTE_DISCARDED`, `INCOMPLETE_WEATHER`, `FORECAST_HORIZON_REACHED`, `WEATHER_PROVIDER_DEGRADED`, `HEATMAP_RESOLUTION_REDUCED`) | `NoticeList` / map badge | Per FRONTEND_ARCHITECTURE §K; unknown notice codes → generic by `message` + `severity` (IDP-6) |

### H.3 Incomplete weather, provisional and no-safe-route presentation

| Condition (from API fields) | UI |
|---|---|
| `recommendation.status === 'recommended'` | Banner "Recommended: {name} — {reason}"; card badge "Recommended" |
| `'provisional'` | Amber banner "Provisional recommendation — weather data is incomplete…; risk metrics are preliminary"; badge "Lowest known risk (provisional)"; **never "safe"** |
| `'no_safe_route'` | Red banner "No route is safe at this departure time — consider a different departure"; badge "Least risky (not safe)". Takes precedence over provisional |
| `summary.coverage_pct < 100` / `metrics_preliminary` | `CoverageIndicator` warning + "preliminary" tag |
| Checkpoint `weather_status === 'incomplete'` | Known-level colour + separate "Incomplete — {missing_variables}" badge (never "at least") |
| Checkpoint `weather_status === 'unavailable'` / `level === null` | Grey "Weather unavailable"; never Low |
| `null` weather values | "—" + "not available" (never 0) |

### H.4 Other edge cases

- Forecast horizon reached → notice + grey frames; slider shading after `forecast_horizon_utc`.
- Fewer than 3 routes → 1–2 cards, no empty slots.
- Stale requests → only the current key's data is displayed (approved §F.3).
- Map failure → overlay; list/table remains the full source of information.

---

## I. Testing implementation

| Suite | Location (co-located `*.test.ts(x)` or `src/test`) | Key cases |
|---|---|---|
| `lib/polyline6` | `lib/polyline6.test.ts` | Known vectors (precision 6), `[lon, lat]` order, malformed → `PolylineDecodeError`. Runs against whichever implementation FA-8 selects |
| `lib/formatWeather` | unit | 54.96 → "54.9"; 0.25 → "0.25"; 0.2499 → "0.24"; 0.29 → "0.29" (decimal-safe); rain > 1.00 → "> 1.00"; snow > 3.0 → "> 3.0"; null → "—" |
| `lib/formatTime` | unit | `toIsoWithOffset` across DST; UTC → local with TZ label (tests set a fixed TZ) |
| `lib/mapExpressions`, `riskStyles` | unit | Every level/score maps to its colour; -1 → Unavailable; no level computation |
| `api/client` | unit (MSW, conditional FA-15) | Signal reaches fetch; AbortError re-thrown; envelope → ApiError; non-JSON → UNKNOWN_ERROR; network → NETWORK_ERROR |
| `api/normalize` + `schemas` | unit | Fixture → view model unchanged values; invalid → INVALID_RESPONSE; `timelineAvailable` true/false cases (FIA-13) |
| `store/uiStore` | unit | `submitPlan` resets; `setForecastHour` clamps; `selectRoute` clears the active checkpoint |
| Form | RTL + user-event | Required fields, cargo 0 and 45,000 accepted, 45,000.5 rejected, spacing default 25, error summary focus, submit disabled while pending |
| Results | RTL | Cards follow `ranking`; banners per status; Incomplete badge never "Low"; notices incl. unknown code |
| Heatmap/slider | RTL with `react-map-gl` mocked | Paint value per hour; slider disabled when `timelineAvailable` is false; no fetch on slider change (MSW request counter) |
| Hooks | RTL `renderHook` + MSW | Plan → heatmap dependency; resubmit aborts the old request; retry 0 |
| E2E | Playwright (conditional FA-15) | Plan → compare → select → slider → popup; provisional flow; error flows; mobile viewport. Backend stubbed; no live providers |

Test isolation: every test gets a fresh `QueryClient` and a reset store (`renderWithProviders`).

---

## J. Configuration, environment & build

| Item | Design |
|---|---|
| `config/env.ts` | Reads `import.meta.env.VITE_API_BASE_URL` (required) and `VITE_MAPBOX_PUBLIC_TOKEN` (required for the map only); validates with Zod; exports `env` (FA-17) |
| `config/limits.ts` | `CARGO_MAX_LB = 45000` (A-10, derived server-side), `DEPARTURE_MAX_DAYS = 7`, `DEPARTURE_GRACE_MIN = 15` (A-13), `SPACING_OPTIONS = [10, 25, 50]`, `SPACING_DEFAULT = 25` (A-1). Each has a comment citing its source; changes must follow backend settings (IDP-5) |
| Secrets | Only the two `VITE_*` values exist. No HERE/Open-Meteo/Mapbox-geocoding credentials anywhere in the frontend |
| Dev | `vite` dev server; `VITE_API_BASE_URL=http://localhost:8000/api/v1`; backend CORS must allow the dev origin |
| Build | `tsc --noEmit` + `vite build` → static `dist/`; source maps per Phase 8 decision |
| Hosting | Static host (Phase 8). No SPA rewrite needed (FA-1) |

---

## K. Implementation sequence (each step = its own documented, approved task)

| Order | Task | Depends on |
|---|---|---|
| 1 | T3.05 Frontend init (Vite, TS strict, Tailwind, ESLint, Vitest), installing **only** approved dependencies | Approval of the §B dependency list (FIA-3, 8, 9, 12) |
| 2 | T3.06 `config/env.ts`, `api/client.ts`, `api/errors.ts` | — |
| 3 | `lib/*` pure utilities + tests (formatters, riskStyles, mapExpressions, formatTime) | — |
| 4 | `lib/polyline6.ts` | **FA-8 decision + T2.01** |
| 5 | `api/types.ts`, `schemas.ts`, `normalize.ts`, `queryKeys.ts` | **T2.01** for final shapes (can start PROVISIONAL) |
| 6 | Store + `app/` shell | — |
| 7 | T5.03–T5.07 Form & geocoding | FA-11 conditions |
| 8 | T5.08–T5.09, T5.14 Results | 5 |
| 9 | T5.10–T5.13 Map, routes, checkpoints, legend | 4 |
| 10 | T5.15–T5.17 Heatmap + slider | **IDP-9** for local recolouring |
| 11 | T5.18–T5.19 States, responsive, a11y polish | — |
| 12 | E2E | FA-15 conditions |

---

## L. Traceability

| Approved item | Implemented in |
|---|---|
| FA-1 one page | §A.3 |
| FA-2 feature folders | §A.1, §A.2 |
| FA-3 fetch wrapper + signal pass-through | §D.1, §D.5 |
| FA-4 plan query policies | §D.2, §D.3 |
| FA-5 dependent heatmap query | §D.3, §D.5 |
| FA-6 Zustand UI-only | §F |
| FA-7 lazy map | §A.1 (`MapPanel`/`MapView`), §B.4, §G |
| FA-8 *(Proposed)* | §B.3 wrapper; implementation deferred |
| FA-9 *(conditional)* | §D.4 `timelineAvailable`, §G.2 |
| FA-10 weather formatting | §I tests, §H.3 |
| FA-11 *(conditional)* Headless UI | §E location autocomplete |
| FA-12 no charts / FA-13 no dates | `RiskDistributionBar` CSS; `lib/formatTime.ts` |
| FA-14 *(conditional)* RHF + Zod | §C.4, §H.1, `config/limits.ts` |
| FA-15 *(conditional)* MSW/Playwright | §I |
| FA-16 error UX | §H.2 |
| FA-17 env | §J |
| FA-18 risk visuals | `lib/riskStyles.ts`, §G.1 |
| OQ-1 … OQ-4 | §E, §F, §G |
| A-1, A-7, A-10, A-11, A-13, A-14, A-15, D-014, OD-1, OD-2, OD-3 | §E, §G, §H |
| BA-4 / API error codes, BA-12 timing | §H.2 |

---

## M. Proposed decisions (FIA-n), **none approved**

| ID | Proposal | Why | Alternatives | Depends on |
|---|---|---|---|---|
| FIA-1 | Wire types mirror the contract in snake_case (`api/types.ts`); camelCase **view models** produced once in the query function (`normalize.ts`) and cached | Idiomatic TS in components; decode geometry once; one place absorbs contract changes | Use snake_case everywhere (no mapping layer); normalize in `select` (runs per observer) | IDP-1 |
| FIA-2 | Runtime validation of API responses with Zod `passthrough` schemas; failure → client `INVALID_RESPONSE` | Catches contract drift immediately; reuses approved Zod | Trust TypeScript types only (no runtime check) | IDP-1 |
| FIA-3 | `@hookform/resolvers` for `zodResolver` | Official, tiny bridge | Hand-written resolver | Dependency approval |
| FIA-4 | `queryKeys` factory; QueryClient defaults (`retry` 0, `refetchOnWindowFocus` false, `staleTime` 5 min); optional dev-only React Query Devtools | Consistent keys/policies | Inline keys | — |
| FIA-5 | Store shape and actions in §F.2 (resets on submit/clear; clamped hour) | Single, testable UI state | Multiple small stores | — |
| FIA-6 | Fixed source/layer ids; `promoteId` with checkpoint id `${routeId}:${index}` for feature-state | Stable hover/active state without new GeoJSON | Numeric generated ids | — |
| FIA-7 | `useDebouncedValue` hook (no debounce library) | ~10 lines | lodash.debounce | — |
| FIA-8 | ESLint + typescript-eslint + react-hooks plugin with `no-restricted-imports` boundary rules | Enforces §A.2 automatically | Code review only | Dependency approval |
| FIA-9 | Tailwind **major version** chosen at T3.05 (v3 PostCSS vs v4 Vite plugin) | Avoid committing before setup | — | T3.05 |
| FIA-10 | Client-only error label `INVALID_RESPONSE` (in addition to approved `NETWORK_ERROR`, `UNKNOWN_ERROR`) | Distinguishes contract/decoding failures | Fold into `UNKNOWN_ERROR` | — |
| FIA-11 | `react-map-gl` major version compatible with React 18 and the pinned `mapbox-gl` | SYSTEM_ARCHITECTURE §10 says React 18 | React 19 + newer wrapper | T3.05 |
| FIA-12 | `jsdom` + `@testing-library/jest-dom` dev deps | Component test environment & matchers | `happy-dom` | Dependency approval |
| FIA-13 | `timelineAvailable` completeness check in normalization gates the slider | Implements the FA-9 condition and IDP-9 explicitly | Assume completeness | IDP-9 |
| FIA-14 | Co-located tests (`*.test.ts(x)`) + shared helpers in `src/test` | Locality; Vitest default | Separate `tests/` tree | — |

---

## N. Integration dependencies & open questions

**Unresolved (unchanged from FRONTEND_ARCHITECTURE §O.3):**

| IDP | What it blocks here |
|---|---|
| IDP-1 | Final `api/types.ts` / `schemas.ts` (currently PROVISIONAL), geometry encoding for FA-8 |
| IDP-2 | Request ID in `ApiError` |
| IDP-3 | Rate-limit wait time in messages |
| IDP-4 | Field-level mapping of backend validation errors |
| IDP-5 | `config/limits.ts` values remain mirrors |
| IDP-6 | Full heatmap notice list (unknown codes handled generically) |
| IDP-7 | HERE attribution on the map |
| IDP-8 | Endpoint markers use `submittedRequest` |
| IDP-9 | Local recolouring (slider) via `timelineAvailable` |

**Open questions for you:**

| ID | Question | Proposed default |
|---|---|---|
| FQ-1 | Missing brief sections after H ("…Unavailable route timing") | Send them; this rev. 1 covers I–O in the same pattern |
| FQ-2 | Show previous results dimmed while a new plan loads, or clear them? | Clear to the loading skeleton (simpler; avoids any confusion between plans) |
| FQ-3 | Should the frontend show the vehicle assumptions block (`vehicle.*`) on results? | Yes, collapsed "Vehicle assumptions" line under the banner |

---

## O. Revision log

| Rev. | Date | Changes |
|---|---|---|
| 1 | 2026-11-25 | Initial proposal (T1.E) |
| 1 (approved) | 2026-11-25 | Owner approval: document, FIA-1 … FIA-14, FQ-2 and FQ-3 defaults. Unchanged: FA-8 Proposed; FA-9/11/14/15 conditional; IDP-1 … IDP-9 Unresolved; FQ-1 open |

*Task T1.E: **✅ Approved 2026-11-25.** No source code, dependencies, scripts, configuration or `frontend/` files were created.*

## API v1.0 consistency update (T2.01 §11, applied 2026-11-27)

| Area | Update |
|---|---|
| §C.2 wire types | `routes[].provider_index` removed (C-1); `request` echo added (C-2); `checkpoints[].weather` always an object with nullable values (C-3); notice `severity: "info" \| "warning"` and `details: object` (C-4); error `details` always an object plus `request_id` (C-5, C-6); `routes[].label: string \| null` (C-9); heatmap cells carry `r0…r48` **and** `c0…c48` (C-8) |
| §D.4 timeline check | `timelineAvailable` requires `hours.length === 49` and, for every feature, integer `r0…r48` in −1…4 **and** boolean `c0…c48`; otherwise the slider is disabled (implemented in `features/heatmap/heatmap.ts`) |
| §D.1 request IDs | The backend exposes `X-Request-ID` via CORS and returns `request_id` in errors (C-6), so `ApiError.requestId` is populated |
| Env name | The public map token variable is `VITE_MAPBOX_ACCESS_TOKEN` (owner correction in T3.01-MVP rev. 2), replacing `VITE_MAPBOX_PUBLIC_TOKEN` |
| MVP simplifications | T3.01-MVP S-2 … S-4: no MSW/Playwright, no Headless UI, shape-only form limits (IDP-5 unresolved) |
