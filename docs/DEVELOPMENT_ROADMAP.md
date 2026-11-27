# Development Roadmap & Task Tracking

Legend: ⬜ Not started · 📝 Docs in review · 🟡 Drafted (needs its own task approval) · ✅ Approved/Done · 🚧 In progress

Every task follows: **doc (`docs/tasks/<ID>-<slug>.md`) → your approval → implement/execute → tests/evidence → report → your approval**.

## Phase status

| Phase | Name | Status |
|---|---|---|
| 0 | Requirement Analysis | ✅ All decisions resolved 2026-11-25 |
| 1 | High-Level System Architecture | ✅ All decisions resolved 2026-11-25 (HERE truck routing approved) |
| 2 | Detailed Technical Design | ✅ T2.00, T2.01 approved; remaining T2.02–T2.06 folded into T3.01-MVP |
| 3 | Project Setup & Infrastructure | ⬜ |
| 4 | Backend Development | ⬜ |
| 5 | Frontend Development | ⬜ |
| 6 | Integration & Optimization | ⬜ |
| 7 | Testing & QA | ⬜ |
| 8 | Deployment & Delivery | ⬜ |

## Phase 2 — Detailed Technical Design (docs only)

| ID | Task | Status |
|---|---|---|
| T1.B | [BACKEND_ARCHITECTURE.md](BACKEND_ARCHITECTURE.md): detailed backend design (BA-1 … BA-12) | ✅ Approved 2026-11-25 with clarifications to BA-7/8/9/12. HERE items still ⚠ T2.00 |
| T1.C | [BACKEND_IMPLEMENTATION_ARCHITECTURE.md](BACKEND_IMPLEMENTATION_ARCHITECTURE.md) rev. 2: implementation blueprint (BIA-1 … BIA-19, OD-1 … OD-6) | ✅ Approved 2026-11-25. HERE items still ⚠ T2.00 |
| T1.D | [FRONTEND_ARCHITECTURE.md](FRONTEND_ARCHITECTURE.md): frontend architecture (FA-1 … FA-18, IDP-1 … IDP-9, OQ-1 … OQ-5) | ✅ **Approved 2026-11-25 (rev. 2 baseline).** FA-8 Proposed; FA-9, FA-11, FA-14, FA-15 conditionally approved; IDP-1 … IDP-9 unresolved |
| T1.E | [FRONTEND_IMPLEMENTATION_ARCHITECTURE.md](FRONTEND_IMPLEMENTATION_ARCHITECTURE.md): frontend implementation blueprint (FIA-1 … FIA-14) | ✅ **Approved 2026-11-25.** FQ-1 (missing brief sections) open |
| T2.00 | [HERE Routing API provider verification](tasks/T2.00-here-routing-verification.md): parameters, alternatives, spans/ETA path, notices, errors, terms | ✅ **Approved 2026-11-26** (completed verification; findings F-0 … F-15). D-016 and D-017 approved. ⚠ Limitations: V-5 open; **V-6 open, production provider-selection blocker**; `violatedVehicleRestriction` documented but not observed; unknown codes don't invalidate routes |
| T2.01 | Finalize [API_CONTRACTS.md](API_CONTRACTS.md) using T2.00 findings: [task doc](tasks/T2.01-api-contracts.md) | ✅ **Approved (rev. 3)**; [API_CONTRACTS.md](API_CONTRACTS.md) **v1.0** written and §11 consistency updates applied (2026-11-27) |
| T2.02 | Python dataclasses (`RiskContext` / `VehicleProfile` / three weight fields) & DRF serializers | ⬜ |
| T2.03 | TypeScript interfaces & frontend component/hook design (no duplicated state: server data in Query only) | ⬜ |
| T2.04 | Database design (stateless rationale) | ✅ Covered by DECISIONS D-008 and SYSTEM_ARCHITECTURE §10. `DATABASE_DESIGN.md` removed 2026-11-26 (kept in Git history) |
| T2.05 | Error handling, loading strategy & settings design (`MAX_GROSS_VEHICLE_WEIGHT_LB`, `EMPTY_TRUCK_WEIGHT_LB`, dimensions, departure window, HERE timeouts) | ⬜ |
| T2.06 | `TESTING_STRATEGY.md` | ⬜ |

## Phase 3 — Setup (draft task list)

**T3.00 ✅ (2026-11-25, owner-approved):** `backend/` folder skeleton per BACKEND_IMPLEMENTATION_ARCHITECTURE §3.1 (directories, empty `__init__.py` markers, fixture `.gitkeep`s) plus `backend/README.md` with the architecture diagrams. No modules, no Django files, no dependencies.

**T3.01 ✅** [Git repo & .gitignore](tasks/T3.01-git-repository-setup.md) (2026-11-26: repo initialised, commit dae4fec; no remote) · T3.02 Backend init (venv, Django, DRF; minimal installed apps per BACKEND_IMPLEMENTATION_ARCHITECTURE §16.2b) · T3.03 Env config (HERE key, Mapbox tokens, weight/dimension settings) · T3.04 CORS · T3.05 Frontend init (Vite, TS, Tailwind) · T3.06 Frontend env & API client base · T3.07 Health-check round trip · T3.08 Test runners (pytest, Vitest) green

**T3.01-MVP ✅ plan approved 2026-11-26** [Assessment MVP implementation, 16-hour plan](tasks/T3.01-assessment-mvp-implementation.md): rev. 2. **M0–M11, M13 done** on branch `mvp` (2026-11-27); 217 backend + 37 frontend tests passing. **M12a** deployment preparation pending (needs GitHub remote, Render/Vercel accounts). **M12b blocked by V-6.** A new task, separate from the completed T3.01 Git setup. On approval, its milestones M0–M13 carry out the remaining T2.02–T2.06, T3.02–T3.08, Phase 4 and Phase 5 items.

## Phase 4 — Backend (draft task list)

| ID | Task |
|---|---|
| T4.01 | Domain types (`RiskLevel`, weather status, `RiskContext`, `VehicleProfile`, separate weight fields) |
| T4.02 | Geometry utils: haversine, cumulative distance |
| T4.03 | Geometry utils: interpolate point/time at distance |
| T4.04 | HERE truck routing adapter: flexible-polyline decode (v1, precision 6), per-segment durations from **speed spans** (`spans=length,duration,dynamicSpeedInfo`, D-016, no actions fallback), restriction violations by **verified code, any severity** (D-017), **timing validation & discard (BA-12, never fabricate)**, error mapping (`ROUTING_PROVIDER_UNAVAILABLE`, `NO_TRUCK_ROUTE`, `NO_TRUCK_VALID_ROUTE`, `ROUTE_TIMING_UNAVAILABLE`), **API-key redaction in logs**, **no car fallback** |
| T4.05 | Checkpoint generation (user spacing 10/25/50) |
| T4.06 | ETA calculation per checkpoint |
| T4.07 | Route de-duplication (D-012) & `FEWER_ROUTES_AVAILABLE` notice |
| T4.08 | Open-Meteo adapter + batching (configurable batch size/concurrency within **verified** limits, V-11, BA-8) |
| T4.09 | Weather normalization (unit checks, sustained vs gust, hourly intensity) & nearest-hour alignment |
| T4.10 | Coordinate snapping/dedupe & forecast-horizon reporting (no cache in baseline) |
| T4.11 | Wind classification (sustained only; unavailable handling) |
| T4.12 | Rain classification |
| T4.13 | Snow classification |
| T4.14 | Load-based wind adjustment (cargo weight only) |
| T4.15 | Checkpoint risk: known risk + complete/incomplete/unavailable status (D-014) |
| T4.16 | Midpoint allocation, level miles (preliminary when incomplete), weighted average, coverage % |
| T4.17 | Ranking (A-4 unchanged) & status (`no_safe_route` > `provisional` > `recommended`) + reason |
| T4.18 | TripPlanner service orchestration |
| T4.19 | Geocode endpoint (Mapbox, US only) |
| T4.20 | Plan endpoint (serializers + view; cargo 0–45,000; departure window) |
| T4.21 | Corridor grid generation (cells) |
| T4.22 | Heatmap service & endpoint (6 categories, horizon-aware, all 49 frames in one response; full coverage or explicit coarser-size notice / `422 HEATMAP_AREA_TOO_LARGE`, BA-9) |
| T4.23 | Error envelope, throttling, timeouts, **transient-only retry policy** (BA-7) |

## Phase 5 — Frontend (draft task list)

T5.01 Layout · T5.02 UI primitives (NoticeBanner, CoverageWarning, IncompleteBadge) · T5.03 Location autocomplete ("US addresses only") · T5.04 Departure input (7-day window) · T5.05 Cargo weight input (0–45,000 lb + assumption hint) · T5.06 Spacing select (10/25/50, default 25) · T5.07 Form validation (React Hook Form + Zod) · T5.08 API layer + TanStack Query hooks · T5.09 Route comparison panel (coverage %, preliminary metrics, provisional / no-safe-route banners, routing-failure state) · T5.10 Map setup (Mapbox GL) · T5.11 Route layers · T5.12 Checkpoint layer + popup (known risk + Incomplete badge, missing parameters, gust as info) · T5.13 Risk legend (6 categories) · T5.14 ETA & summaries · T5.15 Risk grid layer (fill cells) · T5.16 Forecast slider (hour 0 = departure; Zustand) · T5.17 Slider → local recolour (no network) · T5.18 Loading/empty/error states · T5.19 Responsive layout

## Phase 6 — Integration & Optimization (candidate items)

- Measure provider latency and quota usage. **Only if justified**, add a short-lived backend cache (D-001), as a separately documented and approved task.

Phases 7–8 task lists will be drafted when Phase 5 completes.
