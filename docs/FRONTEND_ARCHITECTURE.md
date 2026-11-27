# Frontend Architecture

> **Status: ✅ Approved 2026-11-25. Rev. 2 is the explicitly approved frontend architecture baseline (task T1.D).** Individual decision statuses (**Approved**, **Conditionally approved**, **Proposed**) are in §O.2. Integration dependencies IDP-1 … IDP-9 remain **Unresolved** (§O.3). Revision log: §Q. Documentation only: no code, no dependencies, no configuration files.
> **Location:** `docs/FRONTEND_ARCHITECTURE.md`. The repository keeps every architecture document flat in `docs/` with UPPERCASE names; there is no `docs/architecture/` folder, so the existing convention is followed.
> **Authoritative inputs (not changed by this document):** [DECISIONS](DECISIONS.md) (A-1 … A-15, D-001 … D-015, BA/BIA approvals, OD-1 … OD-6) · [BACKEND_ARCHITECTURE](BACKEND_ARCHITECTURE.md) · [BACKEND_IMPLEMENTATION_ARCHITECTURE](BACKEND_IMPLEMENTATION_ARCHITECTURE.md) · [API_CONTRACTS](API_CONTRACTS.md) (**v1.0**) · [BUSINESS_LOGIC](BUSINESS_LOGIC.md) · [ROUTE_RECOMMENDATION](ROUTE_RECOMMENDATION.md) · [SYSTEM_ARCHITECTURE §4](SYSTEM_ARCHITECTURE.md) · [SYSTEM_ARCHITECTURE §7, §10](SYSTEM_ARCHITECTURE.md) (time handling, technology stack)
> **Decision labels:** **FA-n** = frontend decision (status per §O.2) · **IDP-n** = backend/frontend integration dependency · **OQ-n** = open question (all decided, §O.4).

---

## Contents

A. Architecture overview · B. Pages & navigation · C. Component architecture · D. Folder structure · E. State management · F. API integration · G. Route-planning form · H. Map & route visualization · I. Heatmap & forecast timeline · J. Risk & recommendation presentation · K. Error handling & edge cases · L. Performance & accessibility · M. Testing · N. Environment & deployment · O. Decisions & open questions · P. Backend integration consistency check

---

## 0. What already exists and what is approved

| Topic | Already decided (approved) | Source |
|---|---|---|
| Stack | React + TypeScript, **Vite**, **Tailwind CSS**, **Mapbox GL JS via `react-map-gl`**, **TanStack Query**, **Zustand**, **React Hook Form + Zod**, **Vitest + React Testing Library** | SYSTEM_ARCHITECTURE §10, D-003a, D-009 |
| Responsibility split | Backend owns all risk rules, ranking and recommendation; the frontend only visualizes | D-001 |
| Two-phase loading | `POST /trips/plan` first, then `POST /trips/heatmap` with the plan's route geometries | D-006 |
| Heatmap rendering | Grid **cells** with exact category colours via a `fill` layer; slider recolours locally (`['get', 'r' + h]`), with **no network** | D-007 v2, D-006 |
| Slider | 49 positions, hour 0 = selected departure, ≤ departure + 48 h; beyond the forecast horizon → Weather Unavailable | A-7, A-13 |
| Categories | Low · Moderate · High · Severe · No Travel · **Weather Unavailable** | A-14, A-11 |
| Incomplete weather | Show **known risk** + a separate **Incomplete** badge; never "at least X"; never Low; coverage %; provisional recommendation | A-11, D-014 |
| Spacing | User selects 10 / 25 / 50 mi, default 25 | A-1 |
| Weights | Form field "Load weight" = **cargo** 0–45,000 lb; gross weight never sent by the client | A-10, D-011, D-015 |
| Search | US-only, via the backend `/geocode` proxy; UI states "US addresses only" | A-15 |
| Time | User picks a time in the **browser time zone**; sent as ISO-8601 **with offset**; ETAs returned in UTC and shown in the viewer's time zone with a label | SYSTEM_ARCHITECTURE §7, BA-5 |
| Weather number display | API returns **unrounded** values; the **frontend formatter is threshold-aware** (wind 1 dp truncated; rain/snow 2 dp; No-Travel open intervals shown as "> 1.00" / "> 3.0") | OD-3 |
| Map performance | WebGL layers only (no React DOM marker per checkpoint); selection via feature-state/filters; memoized sources; fit bounds once | SYSTEM_ARCHITECTURE §4.3 |

> ⚠ **Note on the task brief:** the brief's list of user inputs doesn't mention **checkpoint spacing**, but approved **A-1** makes it a required form control (10/25/50, default 25). This document includes it.

---

## A. Architecture overview

### A.1 Style

A **single-page application** with a **feature-based** structure and four clear layers:

| Layer | Contains | Knows about |
|---|---|---|
| **UI (presentation)** | React components: layout, form, route cards, map layers, slider, banners | Hooks, store selectors, formatters. No `fetch`, no business rules |
| **Application logic** | Feature hooks (`useTripPlan`, `useHeatmap`, `useGeocodeSearch`), Zustand store and actions, form schema | API layer, store |
| **API communication** | `apiClient` (fetch wrapper), endpoint functions, error normalization, TS types mirroring API_CONTRACTS | Only our backend `/api/v1` |
| **Domain-specific display utilities** | Pure functions: polyline6 decoder, threshold-aware weather formatter, risk colour/label maps, time formatting, GeoJSON builders, Mapbox paint expressions | Nothing (pure TS) |

**Not in the frontend:** risk classification, load rules, ranking, coverage maths, dedup, timing validation (all backend, D-001). The frontend never re-sorts routes or recomputes a level.

### A.2 Diagram

```mermaid
flowchart TB
    subgraph Browser["Browser — React SPA (Vite build)"]
        subgraph UI["UI layer (components)"]
            FORM[Trip form]
            CARDS[Route comparison]
            MAPV[Map view + layers]
            SLIDER[Forecast slider]
            BANNERS[Notices · errors · states]
        end
        subgraph APP["Application layer"]
            HOOKS["Feature hooks<br/>useTripPlan · useHeatmap · useGeocodeSearch"]
            STORE["Zustand UI store<br/>submittedRequest · selectedRouteId · forecastHour · layers"]
            RHF["React Hook Form + Zod schema"]
        end
        subgraph DATA["API layer"]
            QC[("TanStack Query cache")]
            CLIENT["apiClient (fetch)<br/>error normalization · AbortSignal"]
            TYPES["API types (mirror API_CONTRACTS)"]
        end
        UTIL["Pure utilities<br/>polyline6 · formatters · risk styles · map expressions"]
    end
    subgraph BE["Django + DRF backend (stateless)"]
        GEO["GET /api/v1/geocode"]
        PLAN["POST /api/v1/trips/plan"]
        HEAT["POST /api/v1/trips/heatmap"]
    end
    MBT[("Mapbox tiles<br/>(public token)")]

    FORM --> RHF --> STORE
    STORE --> HOOKS
    HOOKS --> QC --> CLIENT
    CLIENT -- "HTTPS JSON" --> GEO & PLAN & HEAT
    HOOKS --> CARDS & MAPV & BANNERS
    STORE --> CARDS & MAPV & SLIDER
    SLIDER --> STORE
    MAPV --> UTIL
    CARDS --> UTIL
    MAPV -- "tiles only" --> MBT
```

**In plain language:** the form validates input and, on submit, saves the submitted request in a small store. Hooks watch that store and ask TanStack Query to fetch the plan (and then the heatmap) from **our** backend only. Components read server data from the hooks and UI choices (selected route, slider hour) from the store. The map talks to Mapbox only to download map tiles.

### A.3 Integration boundary with Django REST Framework

- The frontend calls **only** `/api/v1/geocode`, `/api/v1/trips/plan` and `/api/v1/trips/heatmap` (`/health` is not used by the UI).
- **Never** HERE, Open-Meteo or Mapbox Geocoding directly. Their credentials live only on the server (A-12, D-003a, BA §9.3).
- The browser holds exactly one third-party credential: the **Mapbox public, URL-restricted tile token** (D-003a).

---

## B. Pages & navigation

**FA-1: one page, no router library.** The whole experience is one screen with three regions. Separate routes would add a dependency (React Router) and navigation state without user value for this assessment.

```text
┌──────────────────────────── App header (title · status) ────────────────────────────┐
│ ┌──── Sidebar (scrolls) ────────────┐ ┌────────────── Map panel ──────────────────┐ │
│ │ TripPlanForm                      │ │ MapView: routes · checkpoints · risk grid │ │
│ │ RecommendationBanner              │ │                                            │ │
│ │ NoticeList                        │ │  RiskLegend          MapStatusOverlay      │ │
│ │ RouteComparison (1–3 RouteCards)  │ │                                            │ │
│ │ RouteDetails (selected route)     │ │ ForecastTimeline (slider, 0–48 h)          │ │
│ └───────────────────────────────────┘ └────────────────────────────────────────────┘ │
└──────────────────────────────────────────────────────────────────────────────────────┘
Mobile (< 768 px): map on top (≈ 55 vh), sidebar content below; slider docked under the map.
```

| Section | Shown when |
|---|---|
| Form | Always |
| Empty state ("Plan a trip to compare routes") | No plan submitted |
| Loading state (skeleton cards + map spinner) | Plan request pending |
| Results (banner, notices, cards, details) | Plan succeeded |
| Error panel (code-specific message + retry) | Plan failed |
| Heatmap + slider | Heatmap loaded. A separate loading/error state is shown on the map panel only; route results stay usable |

Route details are a **section** that updates with the selected route, not a separate page.

---

## C. Component architecture

### C.1 Hierarchy

```mermaid
flowchart TD
    App --> Providers["AppProviders<br/>(QueryClientProvider · ErrorBoundary)"]
    Providers --> Shell[AppShell]
    Shell --> Header[AppHeader]
    Shell --> Sidebar
    Shell --> MapPanel

    Sidebar --> Form[TripPlanForm]
    Form --> LocO["LocationCombobox (origin)"]
    Form --> LocD["LocationCombobox (destination)"]
    Form --> Dep[DepartureInput]
    Form --> Cargo[CargoWeightInput]
    Form --> Spacing[CheckpointSpacingSelect]
    Sidebar --> Results[PlanResults]
    Results --> Rec[RecommendationBanner]
    Results --> Notices[NoticeList]
    Results --> Compare[RouteComparison]
    Compare --> Card["RouteCard × 1–3"]
    Card --> Dist[RiskDistributionBar]
    Card --> Cov[CoverageIndicator]
    Results --> Details[RouteDetails]
    Details --> CPList[CheckpointList]
    Sidebar --> States["EmptyState · PlanLoading · PlanError"]

    MapPanel --> MapView
    MapView --> RL[RouteLinesLayer]
    MapView --> CL[CheckpointsLayer]
    MapView --> HL[RiskGridLayer]
    MapView --> EP[EndpointMarkersLayer]
    MapView --> Pop[CheckpointPopup]
    MapView --> Legend[RiskLegend]
    MapView --> MStatus[MapStatusOverlay]
    MapPanel --> Timeline[ForecastTimeline]
```

### C.2 Component catalogue

"Store" = Zustand selector; "query" = TanStack Query hook. **No component calls `fetch`.**

| Component | Responsibility | Inputs → Outputs | Reusable? | State |
|---|---|---|---|---|
| `AppProviders` | QueryClient, top-level error boundary | children | — | none |
| `AppShell` | Responsive two-region layout | children | — | none |
| `TripPlanForm` | Collects and validates inputs; on submit calls the store action `submitPlan(request)` | → `PlanRequest` (validated) | Feature | **RHF local** form state |
| `LocationCombobox` | US place autocomplete via `useGeocodeSearch`; "US addresses only" helper | `label`, `value`, `onChange(Place)` | **Yes** | local input text + query |
| `DepartureInput` | `datetime-local` in the browser TZ, shows the TZ abbreviation | RHF field | Yes | RHF |
| `CargoWeightInput` | Number in lb, 0–45,000, helper text with the assumption note (A-10) | RHF field | Yes | RHF |
| `CheckpointSpacingSelect` | Segmented 10 / 25 / 50, default 25 (A-1) | RHF field | Yes | RHF |
| `PlanResults` | Chooses empty / loading / error / results views from `useTripPlan` | query | Feature | query |
| `RecommendationBanner` | Recommended / Provisional / No Safe Route message and reason | `recommendation`, routes | Feature | props |
| `NoticeList` | Renders backend `notices[]` (plan + heatmap) as info/warning alerts | `Notice[]` | Yes | props |
| `RouteComparison` | Lists cards **in `recommendation.ranking` order** | routes, recommendation | Feature | store (`selectedRouteId`) |
| `RouteCard` | Name, label, distance, duration, ETA, rank, badges, risk-miles, coverage; click/Enter selects | `RouteView`, `selected` → `onSelect(id)` | Feature | props |
| `RiskDistributionBar` | Stacked bar of `miles_by_level` + unavailable/incomplete segments, with text labels | summary | **Yes** | props |
| `CoverageIndicator` | "Weather coverage N%" + warning when < 100 / preliminary | summary | Yes | props |
| `RouteDetails` | Selected route: totals, No-Travel/Severe/High miles, average risk, checkpoint list | selected route | Feature | store + query |
| `CheckpointList` | Accessible table of checkpoints (mile, ETA, known risk, status, factors, weather) | checkpoints | Yes | props; hover → store |
| `MapView` | Map container (lazy-loaded), sources, camera fitting, event wiring | plan + heatmap data | Feature | store (selection, hover, hour, layers) |
| `RouteLinesLayer` | Line layers for 1–3 routes; selected route emphasized | GeoJSON (memoized) | Feature | feature-state |
| `CheckpointsLayer` | One circle layer for all checkpoints; colour by known level; outline for incomplete; grey for unavailable | GeoJSON | Feature | feature-state |
| `EndpointMarkersLayer` | Origin/destination symbols | submitted request | Feature | props |
| `RiskGridLayer` | Heatmap cells; `fill-color` keyed by `r{hour}` | heatmap GeoJSON, hour | Feature | store (hour) |
| `CheckpointPopup` | Details for a clicked/focused checkpoint | checkpoint | Feature | store (`activeCheckpointId`) |
| `RiskLegend` | Six categories with colour **and** pattern/icon **and** text; cell size note | — | Yes | none |
| `MapStatusOverlay` | Map loading/failure, heatmap loading/error, reduced-resolution notice | statuses | Feature | query |
| `ForecastTimeline` | Range slider 0–48 with labels from `hours[]`, horizon marker, destination-ETA marker | heatmap meta | Feature | store (hour) |
| `EmptyState`, `Spinner`, `Alert`, `Badge`, `Button`, `Card` | UI primitives | — | **Yes** | none |

---

## D. Folder structure (proposed, FA-2)

```text
frontend/
├── index.html
├── package.json · tsconfig.json · vite.config.ts · tailwind config · .env.example   (created in setup tasks)
└── src/
    ├── main.tsx                     # bootstraps React
    ├── app/                         # AppProviders, AppShell, ErrorBoundary, queryClient config
    ├── features/
    │   ├── trip-planning/           # TripPlanForm, inputs, schema.ts (Zod), useSubmitPlan
    │   ├── geocoding/               # LocationCombobox, useGeocodeSearch
    │   ├── routes/                  # PlanResults, RecommendationBanner, RouteComparison, RouteCard,
    │   │                            # RouteDetails, CheckpointList, RiskDistributionBar, CoverageIndicator, useTripPlan
    │   ├── map/                     # MapView, RouteLinesLayer, CheckpointsLayer, EndpointMarkersLayer,
    │   │                            # CheckpointPopup, RiskLegend, MapStatusOverlay, geojson builders
    │   └── heatmap/                 # RiskGridLayer, ForecastTimeline, useHeatmap
    ├── shared/
    │   ├── ui/                      # Button, Card, Badge, Alert, Spinner, EmptyState, VisuallyHidden
    │   └── components/              # NoticeList
    ├── api/
    │   ├── client.ts                # fetch wrapper: base URL, JSON, AbortSignal, X-Request-ID capture
    │   ├── errors.ts                # ApiError normalization (codes from API_CONTRACTS §6)
    │   ├── endpoints.ts             # geocode(), planTrip(), getHeatmap()
    │   └── types.ts                 # TS mirror of API_CONTRACTS (provisional until T2.01)
    ├── store/
    │   └── uiStore.ts               # Zustand: submittedRequest, selectedRouteId, forecastHour, hover, layers
    ├── lib/                         # pure utilities (no React)
    │   ├── polyline6.ts             # thin wrapper around the polyline6 decoder (FA-8: maintained library preferred)
    │   ├── formatWeather.ts         # OD-3 threshold-aware formatter (FA-10)
    │   ├── formatTime.ts            # Intl-based UTC → local with TZ label; local → ISO with offset
    │   ├── riskStyles.ts            # level → colour, pattern, icon, label (FA-18)
    │   └── mapExpressions.ts        # Mapbox paint expressions (grid match, checkpoint colours)
    ├── config/
    │   ├── env.ts                   # reads & validates VITE_* vars
    │   └── limits.ts                # mirrored input limits with source references (FA-14)
    └── test/                        # setup, MSW handlers, fixtures, render helpers
```

| Directory | Rule |
|---|---|
| `features/*` | Owns its components and hooks; may import `api`, `store`, `lib`, `shared`, `config`. Features don't import each other's internals, except through an `index.ts` |
| `shared/` | Generic UI with no feature knowledge |
| `api/` | Only place that performs HTTP |
| `store/` | Only client UI state, **no server data** |
| `lib/` | Pure functions, unit-tested, no React imports |
| `config/` | Env and constants; nothing else reads `import.meta.env` |

> **Why feature folders?** As in a Django app split by responsibility, each feature is self-contained, so a reviewer can find "everything about the map" in one place.

---

## E. State management strategy

### E.1 Where each piece of state lives (FA-6)

| State | Owner | Why |
|---|---|---|
| Form inputs, validation errors, dirty/touched | **React Hook Form** (local to `TripPlanForm`) | Uncontrolled inputs → minimal re-renders |
| `submittedRequest: PlanRequest \| null` | **Zustand** | The user's *intent* (what was submitted). Drives queries; survives form edits that haven't been submitted |
| Plan response | **TanStack Query** cache key `['plan', submittedRequest]` | Server data |
| Heatmap response | **TanStack Query** `['heatmap', planKey, routeIds]` | Server data |
| Geocode suggestions | **TanStack Query** `['geocode', q]` | Server data |
| `selectedRouteId: string \| null` | Zustand | UI choice; `null` = "use the recommended route" |
| `forecastHour: 0..48` | Zustand | Shared by slider, grid layer, popup |
| `activeCheckpointId`, `hoveredCheckpointId` | Zustand | Shared by list, popup and map |
| Layer toggles (heatmap on/off, unselected routes on/off) | Zustand | UI preference, **not persisted across visits** (OQ-3 decided); reset on page load |
| Combobox open state, input text | component `useState` | Local only |

**Derived values are computed, not stored:**
- `effectiveSelectedRouteId = selectedRouteId ?? plan.recommendation.route_id`
- the selected route object, card order (from `recommendation.ranking`), slider labels (from heatmap `hours[]`)

### E.2 Data flow

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant F as TripPlanForm (RHF + Zod)
    participant S as uiStore (Zustand)
    participant P as useTripPlan (Query)
    participant H as useHeatmap (Query)
    participant API as Backend
    participant M as Map / Cards / Slider

    U->>F: fill inputs, submit
    F->>F: Zod validate + normalize (ISO with offset)
    F->>S: submitPlan(request) → resets selectedRouteId=null, forecastHour=0, activeCheckpoint=null
    S-->>P: submittedRequest changed → new query key
    P->>API: POST /trips/plan (AbortSignal)
    Note over P: previous in-flight plan query loses its observer → aborted
    API-->>P: 200 plan
    P-->>M: routes, checkpoints, recommendation, notices
    P-->>H: enabled (plan success)
    H->>API: POST /trips/heatmap (route geometries, departure, cargo)
    API-->>H: 200 grid r0..r48
    H-->>M: risk grid + hours[]
    U->>M: drag slider
    M->>S: setForecastHour(h)
    S-->>M: RiskGridLayer updates paint expression (no request)
```

### E.3 Avoiding duplicate sources of truth & re-renders

- Server data is **never copied** into Zustand. Components read it from query hooks with `select` to subscribe to slices.
- Zustand is read with **atomic selectors** (`useUiStore(s => s.forecastHour)`), so moving the slider re-renders only the slider and the grid layer, not the cards or form.
- Map sources are built once per response with `useMemo` (keyed by response identity). Hover and selection use Mapbox **feature-state**, not new GeoJSON.
- The form doesn't trigger requests while typing. Only submit does.

### E.4 Reset & update

| Action | Effect |
|---|---|
| Submit new plan | `submitPlan` replaces `submittedRequest`; resets selection, hour, active checkpoint; the old query is aborted if still running |
| Re-submit identical inputs | Same key → cached result (within `staleTime`) or one refetch; the submit button is disabled while pending |
| "Clear" | `clearPlan()` sets `submittedRequest = null`; form `reset()` to defaults (spacing 25) |
| Edit form after results | Results stay visible (they belong to the last submitted request). A subtle "Inputs changed — submit to update" hint is shown when the form is dirty relative to the submission |

---

## F. API integration architecture

### F.1 Layers

| Piece | Responsibility |
|---|---|
| `api/client.ts` | `request<T>(path, {method, body, signal})`: prefixes `VITE_API_BASE_URL`, JSON encode/decode, passes `AbortSignal` to `fetch`, converts non-2xx into `ApiError`. A request ID is captured **only if** the backend makes one available to browsers (IDP-2, unresolved) |
| `api/errors.ts` | `ApiError { status, code, message, details, requestId }`. Network failure → `code: "NETWORK_ERROR"` (**client-side only**, not a backend code); non-JSON error body → `code: "UNKNOWN_ERROR"` (client-side only) |
| `api/endpoints.ts` | `geocode(q, limit, signal)`, `planTrip(req, signal)`, `getHeatmap(req, signal)` |
| `api/types.ts` | TS types + Zod schemas **mirroring API_CONTRACTS v1.0** |
| Feature hooks | Wrap TanStack Query with keys, `enabled`, `staleTime`, `retry`, `select` |

### F.2 Endpoints used (from API_CONTRACTS draft v0.1, no invented fields)

| Operation | Request | Response fields used by the UI |
|---|---|---|
| `GET /api/v1/geocode?q=&limit=` | `q` 3–100 chars, `limit` 1–10 | `results[].label/lat/lon` |
| `POST /api/v1/trips/plan` | `origin{lat,lon,label}`, `destination{…}`, `departure_time` (ISO with offset), `cargo_weight_lb`, `checkpoint_spacing_mi` | `request`, `vehicle`, `routes[]` (id, name, label, rank, distance_mi, duration_s, arrival_time_utc, geometry, checkpoints[], summary), `recommendation`, `notices[]` |
| `POST /api/v1/trips/heatmap` | `routes[]` (polyline6 from the plan's `routes[].geometry`), `departure_time`, `cargo_weight_lb` | `hours[]`, `forecast_horizon_utc`, `cell_size_deg`, `grid` (FeatureCollection, `r0..r48`), `stats`, `notices[]` |

### F.3 Query policies (FA-4, FA-5)

| Hook | Kind | Key | `enabled` | `staleTime` | `retry` | Other |
|---|---|---|---|---|---|---|
| `useGeocodeSearch(q)` | `useQuery` | `['geocode', q.trim().toLowerCase()]` | `q.length ≥ 3`, debounced 300 ms | 5 min | 0 | `placeholderData: keepPrevious` |
| `useTripPlan()` | `useQuery` (POST, keyed by the submitted request) | `['plan', submittedRequest]` | `submittedRequest !== null` | 5 min | **0** (avoid burning HERE quota; user retries explicitly) | `refetchOnWindowFocus: false`, `gcTime` 30 min |
| `useHeatmap()` | `useQuery` | `['heatmap', submittedRequest, routeIds]` | plan success and ≥ 1 route | 5 min | 0 | same |

- **Why `useQuery` for a POST?** The plan is a deterministic read of "routes for these inputs", not a change on the server (the backend is stateless). Keying by the request gives caching, back-to-previous-results and automatic cancellation of stale requests. A `useMutation` would need manual stale-response guards.
- **Cancellation: the AbortSignal chain (approved review item 3).**
  1. TanStack Query calls the query function with a context containing `signal` (an `AbortSignal`).
  2. The hook's query function **must** pass it on: `queryFn: ({ signal }) => planTrip(req, signal)`.
  3. The endpoint function passes it to `apiClient.request(path, { …, signal })`.
  4. `apiClient` passes it to `fetch(url, { …, signal })`. No layer may drop it; a unit test asserts the same signal reaches `fetch`.
  5. Because the query function *consumed* the signal, TanStack Query aborts the in-flight request when the query is cancelled. That happens when its key changes (a new submit), when it loses all observers (component unmount), or when it is explicitly cancelled with `queryClient.cancelQueries`.
  6. An aborted `fetch` rejects with an `AbortError`. `apiClient` re-throws it unchanged (it is **not** turned into `NETWORK_ERROR`), so TanStack Query treats it as a cancellation, not an error. No error UI appears.
- **Which result is displayed.** Components always read `useTripPlan()` for the **current** `submittedRequest` key:
  - A response that arrives for an old key (if the server had already sent it before the abort) is written only to the *old* key's cache entry. It is never displayed for the new request.
  - While a new submission is pending, the UI shows the loading state for the new request. Previous results aren't shown as if they belonged to the new inputs; at most they stay dimmed under the label "Previous results" (FA-4).
  - The heatmap query key includes the submitted request, so a heatmap can never be paired with routes from a different plan.
- **429 handling.** Show "Too many requests, try again in N s", using `Retry-After` if it is readable (IDP-3).

### F.4 Integration dependencies on the backend

See §O.3 (IDP-1 … IDP-8).

---

## G. Route-planning form & validation

### G.1 Fields

| Field | Control | Rules (UX mirror; **backend is authoritative**) | Source |
|---|---|---|---|
| Origin / destination | `LocationCombobox` (must pick a suggestion → `{lat, lon, label}`) | required; picked from US suggestions | A-15 |
| Departure | `datetime-local` in the **browser's local time zone** (OQ-1 decided; matches SYSTEM_ARCHITECTURE §7) + TZ abbreviation shown | required; between now − 15 min and now + 7 days (browser clock; backend authoritative) | A-13 |
| Cargo ("Load weight", lb) | number input, step 1, helper "0–45,000 lb · assessment assumption: 80,000 lb gross − 35,000 lb empty truck" | required; 0 ≤ x ≤ 45,000; 0 allowed | A-10, D-015 |
| Checkpoint spacing | segmented 10 / 25 / 50 | required; default 25 | A-1 |

Same-location (< 1 mi → 422 `SAME_LOCATION`, OD-1) and US-region checks (400, OD-2) are **not** duplicated in Zod. They are business/geography rules owned by the backend, and the UI shows the backend's response. **Proposed exception for UX (FA-14):** if origin and destination are the identical picked place, disable submit with a hint. That isn't a distance rule.

### G.2 Normalization

- Departure → `toIsoWithOffset(localValue)`: build a `Date` from the `datetime-local` value (browser TZ) and format as `YYYY-MM-DDTHH:mm:ss±HH:MM` from `getTimezoneOffset()` **at that instant**, so DST is handled. A non-existent local time in a DST gap is normalized by the browser; the confirmation line shows the final time.
- Cargo → number (trimmed, no thousands separators accepted in the value; the display may format).
- Labels trimmed; coordinates passed exactly as returned by `/geocode`.

### G.3 Feedback, submission, duplicates

- Errors are shown per field (`aria-describedby`) on blur and on submit; a summary at the top on submit focuses the first invalid field.
- **Backend 400 `VALIDATION_ERROR`:** `details` per field is mapped to RHF `setError` **once its shape is finalized** (IDP-4). Until then, the message is shown in the form-level alert.
- The submit button is disabled while the plan query is fetching; double submits with identical inputs hit the same key.
- Reset → defaults (spacing 25, departure "now + 1 h rounded" as a suggestion only).

---

## H. Map & route visualization

### H.1 Map stack (FA-7)

`react-map-gl` + `mapbox-gl` (approved D-003a, SYSTEM_ARCHITECTURE §10), **lazy-loaded** with `React.lazy` so the form is interactive before the large map bundle arrives. The Mapbox attribution control stays visible (Mapbox terms). HERE attribution requirements are pending (IDP-7).

### H.2 Layers (bottom → top)

| Layer | Type | Data | Styling |
|---|---|---|---|
| `risk-grid` | `fill` | heatmap GeoJSON | `fill-color = match(get('r'+hour))`, opacity ~0.45, hidden if toggled off |
| `routes-unselected` | `line` | routes (decoded polyline6) | grey/neutral, 3 px |
| `route-selected` | `line` | selected route (filter by id) | accent colour, 6 px, casing |
| `checkpoints` | `circle` | checkpoints of the **selected route only** (OQ-4 decided) | fill = known level colour from the API; **dashed/white ring = incomplete**; grey + hatched-style icon = unavailable |
| `endpoints` | `symbol` | origin/destination | "A"/"B" icons with labels |

- **Geometry:** the backend sends route geometry as **polyline6** (API_CONTRACTS conventions, BIA-9 simplified display geometry). It is decoded through the `lib/polyline6.ts` wrapper (FA-8: maintained library preferred, encoding confirmed in T2.01), giving `[lon, lat]` for GeoJSON.
- **Selection sync:** clicking a route line or card sets `selectedRouteId`. The cards and map both read it. The keyboard path goes through the cards/list (the map isn't the only way to select).
- **Checkpoint interaction:** click/Enter on a marker or list row sets `activeCheckpointId`, which opens `CheckpointPopup` with mile, ETA (local + TZ), forecast hour, known risk, Incomplete badge + missing parameters, dominant factors, reasons, sustained wind, gust (info), rain, snow (OD-3 formatter).
- **Viewport:** `fitBounds` over all route geometries once per new plan (padding for the sidebar/slider). The camera isn't moved on selection changes, except "Zoom to route" on explicit request.
- **Large geometries:** already simplified server-side (15 m). One source per layer; no per-feature React components.
- **Responsive:** on mobile the legend collapses into a toggle; popups become a bottom sheet.
- **Failure:** if WebGL is unavailable, the token is invalid or the tiles fail → `MapStatusOverlay` shows "Map unavailable". The **sidebar results remain fully usable** (cards + checkpoint table).

---

## I. Weather heatmap & forecast timeline

| Aspect | Design |
|---|---|
| Source | `useHeatmap` result: `grid` (cells with `r0..r48` and `c0..c48`), `hours[49]`, `forecast_horizon_utc`, `cell_size_deg`, `stats`, `notices` |
| Discrete categories | One `fill` layer; `match` on the integer score → six exact colours (-1 = Weather Unavailable grey). **No density heatmap** (D-007, A-14) |
| Slider | Native `<input type="range" min=0 max=48 step=1>` (accessible by default), styled. `aria-valuetext` = "+6 h · Thu 14:00 CST" from `hours[h]` |
| Hour change | `setForecastHour(h)` → `RiskGridLayer` calls `map.setPaintProperty('risk-grid','fill-color', expr(h))` (wrapped by react-map-gl `paint` prop). **No API request** (D-006), **but only under the data condition below** |
| **Data condition for local recolouring (approved review item 5)** | Local recolouring is valid **only if** one heatmap response contains, for **every** forecast hour 0–48, a backend-computed category for **every** cell, plus the hour labels. The draft contract describes exactly this: `hours[49]` and flat per-cell properties `r0 … r48` (API_CONTRACTS §5.2, draft v0.1). This is **not final** (IDP-1, IDP-9), and the flat-property approach depends on V-9. The frontend checks the condition on each response: `hours.length === 49` and every feature has numeric `r0…r48`. If the check fails, the slider is disabled with "Forecast timeline unavailable", and **no** per-hour refetching, interpolation or client-side risk computation is done as a substitute. If T2.01 finalizes a different shape, this section is revised with your approval |
| Smooth scrubbing | Store update on `input` events. Paint updates are cheap; if profiling shows jank, coalesce with `requestAnimationFrame` (no premature optimization) |
| Synchronization | The popup/checkpoint list show their own **ETA-based** risk (from the plan). The slider shows **corridor** risk at departure + h. A note clarifies the difference. Optional marker on the track at the selected route's destination ETA (if ≤ 48 h) |
| Forecast horizon | Track segments after `forecast_horizon_utc` are shaded "Forecast not yet available"; those frames render grey (-1). Nothing is extrapolated (A-13) |
| Reduced resolution | `HEATMAP_RESOLUTION_REDUCED` notice → map badge "Coarser grid (≈ N × M mi cells) for this long trip" from `cell_size_deg` (BA-9) |
| Too large | `422 HEATMAP_AREA_TOO_LARGE` → map overlay "Weather grid not available for a corridor this large". Routes/checkpoints still shown |
| Incomplete data | Cells use known risk colours; `stats.incomplete_cell_hours` / `unavailable_cell_hours` > 0 → legend note "Some cells have incomplete weather data" |
| Trip > 48 h | Slider ends at +48 h; a note says checkpoints beyond +48 h are still evaluated in the route details (A-7) |

---

## J. Risk & recommendation presentation

The backend's values are displayed **as received**. The frontend never re-ranks, re-classifies or recomputes coverage.

**Authority rule (approved review item 4):**
- The risk level shown for a checkpoint, cell or route always comes from the API fields: `risk.level`, `weather_status`, `r{h}`, `summary.*`, `recommendation.*`.
- Formatting functions take a **value** and return **text**. They never return, choose or change a level.
- The threshold-aware weather formatter (OD-3) only decides how a number is *written* (e.g. "0.24", "> 1.00"). It doesn't recompute the level and isn't used for colours, badges or ordering.
- If a formatted number ever looked inconsistent with the backend's level, the backend's level is still what's shown. A unit test asserts that formatters are never imported by the colour/badge/ranking code.

### J.1 Levels (FA-18: colour **plus** icon **plus** text)

| Level | Colour (proposed, colour-blind-checked) | Icon / pattern | Text |
|---|---|---|---|
| Low | green | ✓ circle | "Low" |
| Moderate | yellow | ! triangle (light) | "Moderate" |
| High | orange | ! triangle | "High" |
| Severe | red | ⚠ octagon | "Severe" |
| No Travel | dark purple | ⛔ | "No Travel" |
| Weather Unavailable | grey, diagonal hatch | ? | "Weather unavailable" |
| Incomplete (status, not a level) | outline badge | ◐ | "Incomplete — sustained wind unavailable" |

### J.2 Recommendation states

| `recommendation.status` | Banner | Card badge | Wording rules |
|---|---|---|---|
| `recommended` | Neutral/positive: "Recommended: Route B — {reason}" | "Recommended" | — |
| `provisional` | Amber: "Provisional recommendation — weather data is incomplete for X% of Route B; risk metrics are preliminary." | "Lowest known risk (provisional)" | **Never "safe"/"clear"** (A-11) |
| `no_safe_route` | Red: "No route is safe at this departure time — consider a different departure." | "Least risky (not safe)" on the winner | Takes precedence over provisional (D-014) |

`reason` and `deciding_criterion` come straight from the API.

### J.3 Route card metrics (from `summary`)

- **No-Travel / Severe / High miles** as numbers (already quantized by the backend, BIA-9 / §7.6.1).
- **Average risk** (`average_risk`, 0–4) with the label "Average risk score (0 = Low … 4 = No Travel)"; "—" if `null`.
- **Risk distribution bar** over `miles_by_level` + `incomplete_miles` (striped overlay) + `unavailable_miles` (grey hatch). The text legend lists the miles per level.
- **Coverage:** "Weather coverage 92%" + warning icon when < 100; "preliminary" tag when `metrics_preliminary`.
- Distance (mi), duration (h min from `duration_s`), arrival (local time + TZ).

### J.4 Missing data rules

- A checkpoint with `weather_status = "unavailable"` → grey, "Weather unavailable", never Low.
- `incomplete` → known-level colour **plus** a separate Incomplete badge and the list of `missing_variables`. Never "at least X" (D-014).
- Weather values that are `null` show "—" with the text "not available". They are not hidden and not shown as 0.

---

## K. Error handling & edge cases

Backend codes are from API_CONTRACTS §4.3 / §6 (**no new backend codes**). `NETWORK_ERROR` and `UNKNOWN_ERROR` are client-side labels only.

| Situation | Signal | UI behaviour |
|---|---|---|
| Invalid inputs | Zod | Field errors, submit blocked |
| Backend validation | 400 `VALIDATION_ERROR` | Field errors if `details` is mappable (IDP-4), else a form alert |
| Same place | 422 `SAME_LOCATION` | Form alert: "Origin and destination are too close (under 1 mile)." |
| No truck route | 422 `NO_TRUCK_ROUTE` | Results error panel: "No truck route found between these locations." |
| All routes violate truck restrictions | 422 `NO_TRUCK_VALID_ROUTE` | "No truck-legal route found for this vehicle's weight/dimensions." |
| Missing segment timing | 502 `ROUTE_TIMING_UNAVAILABLE` | "Route timing data unavailable, so arrival times can't be computed. Try again later." |
| Routing provider down | 503 `ROUTING_PROVIDER_UNAVAILABLE` | "Truck routing service is unavailable. Please try again." + Retry button. **No other routing is offered** (A-12) |
| Geocoding down | 503 `GEOCODING_PROVIDER_UNAVAILABLE` | Inline under the combobox: "Address search is unavailable" |
| Heatmap no weather | 503 `WEATHER_PROVIDER_UNAVAILABLE` | Map overlay only; plan results unaffected |
| Heatmap too large | 422 `HEATMAP_AREA_TOO_LARGE` | Map overlay (§I) |
| Rate limited | 429 `RATE_LIMITED` | "Too many requests — please try again shortly" (a wait time is shown only once IDP-3 is resolved) |
| Server error | 500 `INTERNAL_ERROR` | Generic message (a request ID is shown only once IDP-2 is resolved) |
| Network down / CORS | fetch rejects → `NETWORK_ERROR` | "Can't reach the server" + Retry |
| Fewer than 3 routes | notice `FEWER_ROUTES_AVAILABLE` | Info alert; cards render 1–2 without empty slots |
| Discarded routes | notice `TRUCK_ROUTE_DISCARDED` (`details.reason`) | Info alert: "1 route removed: violates truck restrictions" / "timing data unavailable" |
| Incomplete weather | notice `INCOMPLETE_WEATHER` + coverage < 100 | Provisional banner, coverage warnings |
| Forecast horizon | notice `FORECAST_HORIZON_REACHED` | Alert + grey checkpoints/frames |
| Weather degraded | notice `WEATHER_PROVIDER_DEGRADED` | Warning alert |
| Reduced grid | notice `HEATMAP_RESOLUTION_REDUCED` | Map badge |
| No safe route | `recommendation.status = no_safe_route` | Red banner (§J.2) |
| Map failure | Mapbox load/WebGL error | `MapStatusOverlay`; sidebar remains usable |
| Stale requests | key change aborts the old fetch | Only the latest submission's data is ever shown |
| Unknown notice code (future) | — | Shown generically using `message` and `severity` |

---

## L. Performance & accessibility

**Performance (no premature optimization):**
- Map bundle lazy-loaded; first paint shows the form.
- WebGL layers only; one source per layer; feature-state for hover/selection; `useMemo` sources.
- Atomic Zustand selectors; `React.memo` only on measured hot spots (cards, checkpoint list rows).
- `CheckpointList` up to ~280 rows (10 mi spacing, 2,800 mi). Plain rendering is fine; virtualize only if profiling shows a need.
- Query caching prevents duplicate requests; geocode debounced 300 ms (protects the 60/min throttle, BA-11).

**Accessibility:**
- Labelled inputs; errors linked via `aria-describedby`; `aria-invalid`; an error summary on submit.
- Combobox follows the WAI-ARIA combobox pattern (FA-11).
- Native range slider with `aria-valuetext`; keyboard steps ±1 h, PageUp/PageDown ±6 h.
- Route cards are buttons/radio group (arrow keys); a selected state that isn't colour-only (✓ and border).
- Risk is never conveyed by colour alone (icon + text + pattern, §J.1).
- The map is supplementary: all information is also available in cards and the checkpoint table.
- `aria-live="polite"` region announces "Routes loaded", "Heatmap loaded", errors.
- Responsive: ≥ 1024 two columns; 768–1023 narrower sidebar; < 768 stacked.

---

## M. Testing strategy (tools proposed, not installed)

| Level | Tool | Covers |
|---|---|---|
| Unit | **Vitest** (approved) | `polyline6` (round-trips, malformed input), `formatWeather` (OD-3 edges: 54.96 → "54.9", 0.25 → "0.25", 0.2499 → "0.24", rain > 1.00 → "> 1.00", snow > 3.0 → "> 3.0", null → "—"), `formatTime` (offset/DST, UTC → local), `riskStyles`, map expressions, Zod schema |
| Store | Vitest | `submitPlan` resets selection/hour; `clearPlan`; derived selection fallback to the recommended route |
| Component | **React Testing Library** + `@testing-library/user-event` (approved family) | Form validation & accessible errors; cards order = `ranking`; banners per status; Incomplete badge never shows "Low"; notices; slider labels/aria |
| API integration | **MSW** (*new dev dependency, FA-15*) | Hooks against mocked endpoints: success, every error code, abort on re-submit, heatmap enabled only after plan |
| Map interaction | Component tests with `react-map-gl` mocked (jsdom has no WebGL): layer props, paint expression per hour, selection sync. Real rendering in E2E |
| Contract | Fixtures validated against the backend's JSON Schemas (BIA-13) **if shared** (IDP-1) | Keeps `api/types.ts` and MSW fixtures honest |
| End-to-end | **Playwright** (*new dev dependency, FA-15*) with a stubbed backend (MSW or recorded JSON) | Plan → compare → select → slider → popup; incomplete/provisional flow; error flows; mobile viewport |

---

## N. Environment & deployment

| Variable | Exposed to browser? | Purpose |
|---|---|---|
| `VITE_API_BASE_URL` | Yes (not secret) | e.g. `http://localhost:8000/api/v1`, production backend URL |
| `VITE_MAPBOX_PUBLIC_TOKEN` | Yes, **by design** (public token, **URL-restricted** in the Mapbox dashboard) | Map tiles |
| — | **Never** | HERE key, Mapbox geocoding (server) token, Django secret, anything from Open-Meteo |

- **Rule:** every `VITE_*` value is compiled into the bundle and visible to anyone. Only the two values above may be prefixed `VITE_`. `config/env.ts` validates them at startup (missing → visible configuration error).
- **Build:** `vite build` → static assets; `.env.example` lists both variables with placeholders.
- **Hosting:** static host (Vercel/Netlify previewed in SYSTEM_ARCHITECTURE §10; decided in Phase 8). SPA fallback isn't needed (one route) but is harmless.
- **CORS dependencies (backend):** the frontend origin must be in the backend's `CORS_ALLOWED_ORIGINS` (documented in BACKEND_ARCHITECTURE §9.2). Whether the request ID or rate-limit wait time is readable by the browser is **unresolved** (IDP-2, IDP-3). The frontend doesn't assume any exposed headers.

---

## O. Decisions, integration dependencies & open questions

### O.1 Confirmed (already approved elsewhere; restated, not re-decided)

SYSTEM_ARCHITECTURE §10 frontend stack; D-001; D-003a; D-006; D-007 v2; D-009; A-1; A-7; A-10; A-11; A-13; A-14; A-15; D-014; D-015; OD-3; SYSTEM_ARCHITECTURE §7 time handling.

### O.2 Frontend decisions: status after explicit owner approval (2026-11-25)

Status legend:
- **Approved**: approved by the owner.
- **Conditionally approved**: approved subject to the stated condition.
- **Proposed**: not yet decided.

| ID | Topic | Decision | Reasoning | Alternatives | Dependencies | Status |
|---|---|---|---|---|---|---|
| FA-1 | Navigation | One page, no router library | Single workflow; less code | React Router with `/plan`, `/route/:id` | — | **Approved** |
| FA-2 | Structure | Feature folders + `api/`, `store/`, `lib/`, `shared/`, `config/` | Cohesion, findability | Type-based folders (components/hooks/…) | — | **Approved** |
| FA-3 | HTTP | Thin `fetch` wrapper; `ApiError` normalization; no axios. **Must pass Query's `AbortSignal` through to `fetch` and re-throw `AbortError` unchanged** (§F.3) | Small; native `AbortSignal` | axios (~13 KB gz), ky | IDP-2 (request-ID capture only) | **Approved** |
| FA-4 | Plan fetching | TanStack Query `useQuery` keyed by the submitted request; `retry: 0`; `staleTime` 5 min; stale responses only ever stored under their own key (§F.3) | Caching + automatic stale-request cancellation; protects quota | `useMutation` + manual guards | — | **Approved** |
| FA-5 | Heatmap fetching | Dependent `useQuery`, enabled after plan success, using the plan's `routes[].geometry`; key includes the submitted request | Respects D-006 two-phase loading | Parallel fetch (impossible: needs plan geometry) | IDP-1 | **Approved** |
| FA-6 | UI store | Zustand **only** for transient UI state: `submittedRequest`, `selectedRouteId` (null = recommended), `forecastHour`, active/hover checkpoint, non-persisted layer toggles; atomic selectors; **no server data** | No duplicate sources of truth; minimal re-renders | Context; URL search-param state | — | **Approved** |
| FA-7 | Map | `react-map-gl` + `mapbox-gl`, **lazy-loaded**; WebGL layers only; feature-state | Approved stack; performance | MapLibre (fallback per D-003a) | IDP-7 | **Approved** (lazy-loaded map) |
| FA-8 | Polyline | **Prefer a maintained polyline6-compatible library** (e.g. `@mapbox/polyline` with precision 6, ~2 KB), wrapped by `lib/polyline6.ts` so the rest of the app doesn't depend on the library directly | Maintained, battle-tested decoding instead of custom code | Own decoder (≈ 30 lines, tested; mirrors BIA-18) | IDP-1: geometry encoding and precision must be confirmed in **T2.01** before the choice is final; library choice subject to the setup-task dependency approval | Proposed |
| FA-9 | Heatmap hour | Local paint-expression swap on slider change; no refetch | D-006, D-007 | Re-upload per-hour GeoJSON; per-hour API calls | **IDP-9**, IDP-1, V-9 | **Conditionally approved**, subject to IDP-9 and the **final heatmap contract** (T2.01): only if the heatmap response contains backend-computed categories for every cell and every hour 0–48, plus hour labels (§I). Otherwise the slider is disabled; no client-side substitute |
| FA-10 | Weather numbers | `formatWeather` per OD-3: wind 1 dp, **rain/snow 2 dp, truncated** with decimal-safe truncation (not `Math.floor(x*100)`, which mis-truncates 0.29 → 0.28); "> 1.00" / "> 3.0" for No-Travel open intervals. **Display only**: never alters or derives risk levels (§J) | Display never contradicts level; backend stays authoritative | `toFixed` rounding (can cross bands) | — | **Approved** (via OQ-2) |
| FA-11 | Combobox | `@headlessui/react` Combobox (*new runtime dependency*) | Correct WAI-ARIA combobox keyboard behaviour without hand-rolling | Hand-built ARIA combobox (more code + a11y risk); Downshift (~10 KB); native `<datalist>` (inconsistent a11y, no async states) | — | **Conditionally approved** (see conditions below) |
| FA-12 | Charts | No chart library; CSS/flex stacked bar for risk distribution | Only one simple, static chart (miles per level) is needed; a library adds ~50–100 KB+ for no extra value | Recharts, Chart.js, Visx | — | **Approved** |
| FA-13 | Dates | No date library; `datetime-local` + `Intl.DateTimeFormat` + small tested utils | Only a few operations are needed (local → ISO with offset, UTC → local with TZ label, hour labels); `Intl` handles time zones and DST natively; avoids ~20–70 KB | date-fns(-tz), Day.js, Luxon | — | **Approved** |
| FA-14 | Client validation | React Hook Form + Zod (retained). Zod mirrors only input-shape limits (required, cargo 0–45,000, spacing enum, departure window) in `config/limits.ts` with source refs; geography and same-location left to the backend; identical-place submit disabled | UX without redefining business rules | Mirror everything (duplication); validate nothing | IDP-5 | **Conditionally approved**: React Hook Form + Zod retained; mirrored limits remain subject to IDP-5 |
| FA-15 | Test tools | Vitest + RTL + user-event (approved family); **MSW** and **Playwright** as new dev dependencies | Realistic API mocking at the network boundary; real-browser checks for WebGL map behaviour | Hand-mocked `fetch` / `vi.fn` (brittle); Cypress (heavier, weaker multi-browser); Puppeteer (lower level) | — | **Conditionally approved** (see conditions below) |
| FA-16 | Error UX | Code → message map in §K; unknown codes/notices shown generically | Uses only documented codes | — | IDP-4, IDP-6 | **Approved** |
| FA-17 | Env | Only `VITE_API_BASE_URL` and `VITE_MAPBOX_PUBLIC_TOKEN`; validated at startup | Secret boundary | — | — | **Approved** |
| FA-18 | Risk visuals | Fixed palette + icon + pattern + text per level; Incomplete as a separate badge | A-11/D-014; accessibility | Colour only | — | **Approved** |

**Conditions for the conditional library approvals (FA-11, FA-15; OQ-5):**

| Library | Purpose | Kind | Conditions before installation |
|---|---|---|---|
| `@headlessui/react` | Accessible address combobox (keyboard navigation, ARIA roles, async option lists) | Runtime | (1) Installed only in the frontend setup task, with that task's approval; exact version pinned. (2) Licence (MIT expected) confirmed. (3) Measured bundle cost for the combobox import is acceptable (target ≤ ~15 KB gz). Otherwise fall back to Downshift or a hand-built ARIA combobox. (4) Compatible with the React version chosen at setup |
| `msw` | Mock Service Worker: intercepts `fetch` in tests (and optionally in dev) to simulate backend responses and errors | Dev only | (1) Installed only in the setup/testing task with approval; pinned version. (2) Never included in the production bundle. (3) Fixtures follow the **final** API contract (IDP-1) |
| `@playwright/test` | End-to-end tests in real browsers (needed for WebGL map behaviour) | Dev only | (1) Installed only with approval; pinned version. (2) Browser binaries downloaded only locally or in CI after approval. (3) Tests run against a stubbed backend; no live HERE/Open-Meteo calls |

**Bundle impact (approximate gzipped sizes, to verify at setup):** React + ReactDOM ≈ 45 KB · TanStack Query ≈ 13 KB · Zustand ≈ 1 KB · React Hook Form ≈ 9 KB · Zod ≈ 13 KB · react-map-gl ≈ 10–30 KB · **mapbox-gl: several hundred KB (lazy-loaded)** · Headless UI ≈ 10–15 KB (only the combobox imported).

### O.3 Backend/frontend integration dependencies: **all Unresolved**

These stay **unresolved** until the named backend documentation or verification task answers them. The frontend design doesn't invent API fields, response structures, notice codes, CORS configuration or HERE display requirements to fill these gaps. Where a feature depends on one, the dependent behaviour is stated (e.g. FA-9).

| ID | Dependency | Exact clarification needed | Owner / task | Status |
|---|---|---|---|---|
| IDP-1 | API_CONTRACTS was **draft v0.1** | Final field names/types/nullability for plan, heatmap and geocode (including the route geometry encoding); whether the backend's JSON Schemas (BIA-13) will be shared for frontend fixtures/types | T2.01 | Unresolved |
| IDP-2 | Request ID readable by the browser | Whether the backend exposes `X-Request-ID` to browsers (CORS expose list) or includes a request ID in error bodies. Until answered, the UI shows no request ID | T2.01 / backend CORS settings | Unresolved |
| IDP-3 | Rate-limit wait time readable by the browser | Whether the 429 wait time is readable by the browser (exposed header or error body field). Until answered, the UI shows a generic "try again shortly" | T2.01 | Unresolved |
| IDP-4 | `VALIDATION_ERROR.details` shape | Exact structure and field paths (including nested origin/destination and heatmap polyline indices) to map onto form fields. Until answered, the UI shows a form-level message | T2.01 | Unresolved |
| IDP-5 | Duplicated limits | Cargo max (45,000, derived from server settings), departure window (7 days / 15 min), spacing set. No config endpoint exists; confirm that mirroring in `config/limits.ts` is acceptable, or decide on a backend-provided source (a new endpoint would need its own approval) | Owner | Unresolved |
| IDP-6 | Notice catalogue for `/trips/heatmap` | API_CONTRACTS §4.3 tabulates plan notices only; §5.2 mentions `HEATMAP_RESOLUTION_REDUCED`. The full list of heatmap notice codes is not documented. Until answered, unknown codes are shown generically by `message`/`severity` | T2.01 | Unresolved |
| IDP-7 | HERE attribution / display terms | Whether HERE requires visible attribution or other display conditions when its routes are drawn on a Mapbox map (V-6). Until answered, only Mapbox's standard attribution is planned | T2.00 (blocked on key) | Unresolved |
| IDP-8 | Origin/destination in the plan response | The documented response `request` echoes departure and spacing only. Confirm the UI should use its own submitted origin/destination for endpoint markers | T2.01 | Unresolved |
| IDP-9 *(added rev. 2, review item 5)* | Time-indexed heatmap data | The final contract must guarantee, in **one** response, a backend-computed category for **every** cell × **every** hour 0–48, and the hour labels. The draft describes `hours[49]` + flat `r0…r48`; flat per-feature properties also depend on V-9. If not guaranteed, the slider is disabled (FA-9) | T2.01, T5.15 (V-9) | Unresolved |

### O.4 Open questions: decided by the owner (review, rev. 2)

| ID | Question | Decision |
|---|---|---|
| OQ-1 | Departure time zone | **Browser's local time zone** (consistent with SYSTEM_ARCHITECTURE §7); the TZ abbreviation is shown next to the input and all displayed times |
| OQ-2 | Rain/snow display precision | **Two decimal places, truncated** (decimal-safe), per FA-10. **Display formatting does not affect backend risk calculations**: levels always come from the API |
| OQ-3 | Persist layer toggles? | **No**, reset on every visit |
| OQ-4 | Checkpoints on the map | **Selected route only** |
| OQ-5 | New libraries | Headless UI, MSW, Playwright **conditionally approved** (conditions in §O.2) |

### O.5 Remaining open items

- All IDP-1 … IDP-9 (§O.3): **Unresolved**.
- **Proposed:** FA-8 (polyline6 library choice, pending T2.01).
- **Conditionally approved** (conditions still open): FA-9 (IDP-9, final heatmap contract), FA-11 and FA-15 (library conditions in §O.2), FA-14 (IDP-5).

---

## P. Backend integration consistency check

| Backend property | Documented? | Where | Frontend handling |
|---|---|---|---|
| Stateless backend | ✅ | D-001, D-008 | No server session; heatmap request re-sends geometry |
| Backend owns risk & ranking | ✅ | D-001, BA §1 | Display only; card order = `ranking` |
| Separate plan & heatmap operations | ✅ | D-006, API_CONTRACTS §4–5 | Dependent queries (FA-5) |
| Timestamps need an offset | ✅ | BA-5, BACKEND_ARCHITECTURE §11, API_CONTRACTS §4.1 | `toIsoWithOffset` |
| UTC-aware responses | ✅ | API_CONTRACTS §1 ("responses are always UTC") | `formatTime` converts to the viewer's TZ |
| Incomplete weather coverage | ✅ | A-11, D-014, API summary fields | Coverage indicator, Incomplete badges |
| Provisional recommendation | ✅ | D-014, ROUTE_RECOMMENDATION §4 | Amber banner |
| Reduced heatmap resolution | ✅ | BA-9, API_CONTRACTS §5.2 | Map badge. ⚠ Heatmap notices not tabulated (IDP-6) |
| No guarantee of 3 routes | ✅ | D-005 | 1–3 cards, notice |
| No fabricated alternatives | ✅ | D-005 | Nothing to do |
| Routes rejected for missing timing | ✅ | BA-12, API_CONTRACTS §6 (`ROUTE_TIMING_UNAVAILABLE`, `TRUCK_ROUTE_DISCARDED`) | Error panel / info notice |
| Errors translated to user-facing codes | ✅ | BA-4, API_CONTRACTS §6 | §K mapping |
| Provider integrations server-side | ✅ | A-12, D-003a, BA §9.3 | Only `/api/v1` + Mapbox tiles |
| Request ID visible to the browser | ⚠ Partly | BA-10 sets the header; CORS exposure not documented | IDP-2 |
| Final contract | ⚠ Draft | API_CONTRACTS v0.1 | IDP-1 |

**Conflicts found:** none with approved decisions. Discrepancies are limited to unfinalized contract details (IDP-1 … IDP-8) and the brief's omission of checkpoint spacing (§0, kept per A-1).

---

---

## Q. Revision log

| Rev. | Date | Changes |
|---|---|---|
| 1 | 2026-11-25 | Initial proposal |
| 2 | 2026-11-25 | Owner review recorded: FA-1, FA-2, FA-4, FA-6, FA-7 (lazy map), FA-10 (via OQ-2), FA-12, FA-13 approved; React Hook Form + Zod retained; FA-9, FA-11, FA-15 conditionally approved with documented conditions/alternatives; AbortSignal chain and stale-result handling specified (§F.3); backend authority rule for formatting (§J); local heatmap recolouring made conditional on time-indexed data (§I, new IDP-9); OQ-1 … OQ-5 decided; IDP-1 … IDP-8 explicitly unresolved and reworded to avoid presuming backend answers |
| 2 (approved) | 2026-11-25 | **Explicit owner approval: rev. 2 is the frontend architecture baseline (T1.D approved).** Status updates: FA-3, FA-5, FA-16, FA-17, FA-18 → Approved (FA-4 remains Approved); FA-8 stays Proposed, now preferring a maintained polyline6-compatible library subject to T2.01 verification; FA-9 conditionally approved subject to IDP-9 and the final heatmap contract; FA-14 conditionally approved, with mirrored limits subject to IDP-5; FA-11 and FA-15 conditions unchanged. IDP-1 … IDP-9 unchanged and Unresolved |

*Task T1.D: **✅ Approved 2026-11-25 (rev. 2 baseline).** No source code, dependencies, scripts or configuration files were created, and no backend documentation was modified. T1.E and implementation tasks have not been started.*

## API v1.0 consistency update (T2.01 §11, applied 2026-11-27)

| Item | Update |
|---|---|
| §I heatmap | Cells carry `r0…r48` (category, −1 = Weather Unavailable) **and** `c0…c48` (completeness, C-8). `c…` is available for tooltips/legend notes; rendering stays the six categories (A-14). The 49 `hours` are generated by the backend; frames after `forecast_horizon_utc` are −1/false |
| §O.3 IDPs | **Resolved by T2.01 / API v1.0:** IDP-1 (final contract), IDP-2 (`X-Request-ID` exposed, `request_id` in errors), IDP-3 (`retry_after_s`), IDP-4 (`details.fields` paths), IDP-6 (notice catalogue per endpoint), IDP-8 (`request` echo), IDP-9 (time-indexed heatmap guaranteed). **Still unresolved:** IDP-5 (mirrored input limits), IDP-7 (↔ V-6) |
| FA-9 | Condition met by the v1.0 contract; local recolouring implemented (M10). V-9 checked in the browser during M11 |
