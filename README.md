# Weather-Aware Truck Routing

A React + Django web app that helps a truck driver choose the safest route based on **weather forecasts at the truck's arrival time**, **load weight**, and **travel time**.

> **Status (2026-11-27):** MVP implemented on branch `mvp` (milestones M0–M11, M13 of [T3.01-MVP](docs/tasks/T3.01-assessment-mvp-implementation.md)). 217 backend + 37 frontend automated tests pass; owner browser check (M11) passed. **Not publicly hosted yet:** public deployment is blocked until **V-6** (HERE terms for displaying HERE routes on a Mapbox basemap) is verified — see [Known limitations](#known-limitations--open-verification-items).

**Stack:** React 19 + TypeScript + Vite + Tailwind · TanStack Query · Zustand · Mapbox GL (react-map-gl) · Django 5.2 + DRF (stateless, no database) · HERE Routing v8 (truck mode, no car fallback) · Mapbox Geocoding v6 (US only) · Open-Meteo hourly forecast.

## What it does

1. You enter **origin & destination** (US address search or `lat, lon`), **departure date/time** and **cargo (load) weight**, and choose a checkpoint spacing of **10 / 25 / 50 miles**.
2. The backend asks **HERE truck routing** for up to **3 routes** using the truck's gross weight and dimensions. Routes that break a truck restriction or lack verifiable timing are removed; it never invents routes.
3. It places checkpoints along each route and computes each checkpoint's **ETA from HERE's own per-segment timing**.
4. It looks up the **Open-Meteo forecast for the hour the truck will be there** and classifies wind, rain and snow with the assessment's thresholds plus the **load-weight wind rules**.
5. It **ranks** the routes (fewest No-Travel → Severe → High miles → lowest average risk → shortest time) and recommends one, with a reason.
6. The map shows all routes and checkpoints (popups with ETA, weather, risk), a route summary on hover/click, and a **corridor weather heatmap with a 0–48 h slider** that recolours instantly without new requests.

### Risk rules (from the assessment)

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Sustained wind (mph) | < 25 | 25–< 35 | 35–< 45 | 45–< 55 | ≥ 55 |
| Rain (in/hr) | < 0.10 | 0.10–< 0.25 | 0.25–< 0.50 | 0.50–1.00 | > 1.00 |
| Snow (in/hr) | < 0.5 | 0.5–< 1.0 | 1.0–< 2.0 | 2.0–3.0 | > 3.0 |

Load rules (cargo weight): ≥ 55 mph → No Travel; 45–54 mph and > 30,000 lb → No Travel; 35–44 mph and > 40,000 lb → Severe. A checkpoint's level is the highest of its conditions. Shared band edges belong to the higher category (A-2). Gusts are shown but never classified.

### Assessment assumptions

- US addresses only. Cargo 0–45,000 lb, derived from an assumed 80,000 lb max gross weight and a 35,000 lb empty truck. Truck dimensions 13 ft 6 in × 8 ft 6 in × 70 ft. All are configurable, not verified vehicle specs.
- **Missing weather is never treated as Low.** Checkpoints with partial data show their *known* risk with an **Incomplete** badge. Checkpoints with no data, or beyond the forecast horizon, are **Weather Unavailable**. Recommendations become **provisional** when any route's weather coverage is below 100 %.
- A **No-Travel miles** criterion is ranked before the assessment's four criteria (approved A-4). When no route has No-Travel miles, the ranking is exactly the assessment's.

Full list: [DECISIONS](docs/DECISIONS.md).

## Architecture overview

```text
Browser (React SPA, Vite)                      Django API (DRF, stateless)                   Providers
┌────────────────────────────┐  JSON /api/v1  ┌──────────────────────────────────────┐
│ Form · Route cards · Map   │ ─────────────► │ api/      serializers · views ·      │
│ (lazy Mapbox GL) · Slider  │ ◄───────────── │           presenters · error envelope │
│ TanStack Query (server     │                │ services/ TripPlanner · Heatmap ·    │ ──► HERE Routing v8 (truck)
│ data) · Zustand (UI state) │                │           Geocode (one call each)    │ ──► Open-Meteo (hourly)
└────────────┬───────────────┘                │ domain/   pure Python: risk, ranking,│ ──► Mapbox Geocoding v6
             │ map tiles only (public token)  │           checkpoints, corridor, …   │
             ▼                                │ providers/ adapters + HTTP transport │
        Mapbox tiles                          └──────────────────────────────────────┘
```

- **Backend layers** ([BACKEND_IMPLEMENTATION_ARCHITECTURE](docs/BACKEND_IMPLEMENTATION_ARCHITECTURE.md)): `api` → `services` → `domain` (pure, no Django), with `providers` behind interfaces. `trips/wiring.py` is the only place that names concrete providers. There is no database and no cache.
- **Frontend** ([FRONTEND_ARCHITECTURE](docs/FRONTEND_ARCHITECTURE.md)): server data lives only in TanStack Query, UI choices only in Zustand. All responses are validated with Zod against the contract, and the browser never recomputes risk or ranking.
- **Secrets stay server-side.** The HERE key and the Mapbox geocoding token are read only by the backend. The browser bundle contains only the URL-restricted public map token (a build-time check confirmed no other credential is present).

## Local development

### Prerequisites
- **Python 3.12** (e.g. `uv python install 3.12`), **Node.js ≥ 20** (tested with 24) and npm.
- A HERE API key (Routing v8), and two Mapbox tokens: a server token for geocoding and a URL-restricted public token for map tiles.

### Backend (http://localhost:8000)
```bash
cd backend
python -m venv .venv            # or: <path-to-python3.12> -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # then fill in HERE_API_KEY and MAPBOX_GEOCODING_TOKEN; set DJANGO_DEBUG=true
python manage.py runserver 8000
```

### Frontend (http://localhost:5173)
```bash
cd frontend
npm ci
cp .env.example .env.local      # set VITE_API_BASE_URL and VITE_MAPBOX_ACCESS_TOKEN
npm run dev
```
Open **http://localhost:5173** (use `localhost`, which matches the backend's default CORS origin).

### Tests and checks
```bash
cd backend  && python -m pytest          # 217 tests, all mocked (no provider calls)
cd frontend && npm test                  # Vitest, 37 tests
cd frontend && npm run typecheck && npm run build
```

## Environment variables

**Backend** (`backend/.env`, git-ignored; full list with defaults in [`backend/.env.example`](backend/.env.example)):

| Variable | Required | Notes |
|---|---|---|
| `DJANGO_DEBUG` | — | `true` locally, `false` in production (default `false`) |
| `DJANGO_SECRET_KEY` | production | Required when `DJANGO_DEBUG=false` |
| `DJANGO_ALLOWED_HOSTS` | production | Comma-separated hostnames |
| `CORS_ALLOWED_ORIGINS` | — | Frontend origin(s); default `http://localhost:5173` |
| `TRUSTED_PROXY_COUNT` | production | `1` behind Render's proxy (correct client IP for throttling) |
| `HERE_API_KEY` | ✅ | **Secret.** HERE Routing v8 key (the legacy name `Api_key` is also accepted) |
| `MAPBOX_GEOCODING_TOKEN` | ✅ | **Secret.** Server-side token for geocoding; must **not** be URL-restricted |
| `MAX_GROSS_VEHICLE_WEIGHT_LB`, `EMPTY_TRUCK_WEIGHT_LB`, `TRUCK_*_IN` | — | Vehicle assumptions (80,000 / 35,000 / 162 × 102 × 840 in) |
| `HEATMAP_MAX_CELLS`, `HEATMAP_CELL_DEG_STEPS`, `WEATHER_BATCH_SIZE`, `THROTTLE_*` | — | Tuning (400; `0.25,0.5`; 100; 20/20/60 per min) |

**Frontend** (`frontend/.env.local`, git-ignored; bundled into the browser build, so public by design):

| Variable | Required | Notes |
|---|---|---|
| `VITE_API_BASE_URL` | ✅ | e.g. `http://localhost:8000/api/v1` |
| `VITE_MAPBOX_ACCESS_TOKEN` | for the map | **URL-restricted public** token. Without it the app still works and the map shows "Map unavailable" |

## API usage

Contract: [API_CONTRACTS.md](docs/API_CONTRACTS.md) **v1.0**. Errors share one envelope: `{"error": {"code", "message", "details", "request_id"}}`. Unknown fields are rejected with `400`.

```bash
curl http://localhost:8000/api/v1/health
curl "http://localhost:8000/api/v1/geocode?q=Chicago&limit=5"

curl -X POST http://localhost:8000/api/v1/trips/plan -H "Content-Type: application/json" -d '{
  "origin": {"lat": 41.8781, "lon": -87.6298, "label": "Chicago, IL"},
  "destination": {"lat": 39.7392, "lon": -104.9903, "label": "Denver, CO"},
  "departure_time": "2026-11-28T08:00:00-06:00",
  "cargo_weight_lb": 42000,
  "checkpoint_spacing_mi": 25
}'

# heatmap: send back the plan's routes[].geometry values
curl -X POST http://localhost:8000/api/v1/trips/heatmap -H "Content-Type: application/json" -d '{
  "routes": ["<routes[0].geometry>", "<routes[1].geometry>"],
  "departure_time": "2026-11-28T08:00:00-06:00",
  "cargo_weight_lb": 42000
}'
```

| Endpoint | Success | Main errors |
|---|---|---|
| `GET /health` | `{"status":"ok"}` | — |
| `GET /geocode?q=&limit=` | `{"results":[{label,lat,lon}]}` (US only) | 400, 429, 503 |
| `POST /trips/plan` | routes (rank, distance, duration, arrival, geometry, checkpoints with ETA/weather/risk, summary), recommendation, notices | 400, 422 `SAME_LOCATION` / `NO_TRUCK_ROUTE` / `NO_TRUCK_VALID_ROUTE`, 502 `ROUTE_TIMING_UNAVAILABLE`, 503, 429 |
| `POST /trips/heatmap` | 49 `hours`, `forecast_horizon_utc`, GeoJSON grid with `r0…r48` (risk, −1 = unavailable) and `c0…c48` (complete) | 400, 422 `HEATMAP_AREA_TOO_LARGE`, 503, 429 |

## Deployment (prepared, not published)

- **Backend → Render:** [`render.yaml`](render.yaml) (root `backend`, `gunicorn config.wsgi` with [`gunicorn.conf.py`](backend/gunicorn.conf.py): 1 worker × 8 threads, as approved in BIA-19). Enter the secrets in the Render dashboard.
- **Frontend → Vercel:** root directory `frontend`, build `npm run build`, output `dist`. Set `VITE_API_BASE_URL=https://<render-app>/api/v1` and `VITE_MAPBOX_ACCESS_TOKEN` (restricted to the Vercel domain), then add the Vercel origin to the backend's `CORS_ALLOWED_ORIGINS`.
- **Public publishing is blocked** until V-6 is verified (below).

## Known limitations & open verification items

| ID | Item | Status / implication |
|---|---|---|
| **V-6** | HERE terms for displaying HERE routes on a Mapbox basemap | **Unresolved; production blocker.** The app is not publicly published until this is verified against the applicable HERE terms or confirmed in writing by HERE |
| **V-5** | HERE quota / billing plan | **Unresolved.** Each plan request = 1 HERE call. Tests never call HERE; throttle 20 plans/min per IP |
| **V-11** | Open-Meteo quota counting | **Partly verified:** ≤ 1,000 locations per request; batches of 100 work. Free tier < 10,000 calls/day, 5,000/h, 600/min, non-commercial use. **Open:** if each location counts as a call, one heatmap ≈ 134–400 calls (≈ 25–75 heatmaps/day) |
| V-7 | Mapbox geocoding quotas / terms | Geocoding v6 verified live; quotas/terms not reviewed. Results are not stored |
| — | Rate limits are per server process | Correct for the approved single-worker deployment only |
| — | Frontend UI is verified manually | No DOM test library is installed; UI behaviour was checked in the browser (M11) |
| — | Heatmap resolution | Long multi-route corridors use 0.5° cells (with a notice) so every cell fits the 400-cell limit |

## Documentation

| Doc | Contents |
|---|---|
| [PROJECT_REQUIREMENTS](docs/PROJECT_REQUIREMENTS.md) | Requirement analysis, ambiguities, edge cases |
| [DECISIONS](docs/DECISIONS.md) | Every approved decision (A-, D-, BA-, BIA-, OD-, C-) and verification items |
| [SYSTEM_ARCHITECTURE](docs/SYSTEM_ARCHITECTURE.md) | Whole-system architecture, time handling, technology stack |
| [BACKEND_ARCHITECTURE](docs/BACKEND_ARCHITECTURE.md) · [BACKEND_IMPLEMENTATION_ARCHITECTURE](docs/BACKEND_IMPLEMENTATION_ARCHITECTURE.md) | Backend design and implementation blueprint |
| [FRONTEND_ARCHITECTURE](docs/FRONTEND_ARCHITECTURE.md) · [FRONTEND_IMPLEMENTATION_ARCHITECTURE](docs/FRONTEND_IMPLEMENTATION_ARCHITECTURE.md) | Frontend design and implementation blueprint |
| [BUSINESS_LOGIC](docs/BUSINESS_LOGIC.md) · [ROUTE_RECOMMENDATION](docs/ROUTE_RECOMMENDATION.md) | Risk rules, missing weather, ranking |
| [API_CONTRACTS](docs/API_CONTRACTS.md) | API contract **v1.0** |
| [THIRD_PARTY_INTEGRATIONS](docs/THIRD_PARTY_INTEGRATIONS.md) | HERE, Mapbox, Open-Meteo |
| [DEVELOPMENT_ROADMAP](docs/DEVELOPMENT_ROADMAP.md) · [docs/tasks/](docs/tasks/) | Task tracking; T2.00 HERE verification, T2.01 contract, T3.01-MVP plan |
