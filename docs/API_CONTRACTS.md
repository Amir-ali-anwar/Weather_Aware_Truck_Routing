# API Contracts — v1.0

> **Status: v1.0 (2026-11-27), authoritative.** Built from the approved task document [T2.01 rev. 3](tasks/T2.01-api-contracts.md) §3–§8 (C-1 … C-14 approved; OD-5 clarified in §7.5). Supersedes draft v0.1 (C-14).
> Implemented by the backend (`backend/trips/api/serializers.py`, `presenters.py`, `exception_handler.py`) and mirrored by the frontend Zod schemas (`frontend/src/api/types.ts`, `frontend/src/features/heatmap/heatmap.ts`).
> Related: [BUSINESS_LOGIC](BUSINESS_LOGIC.md) · [ROUTE_RECOMMENDATION](ROUTE_RECOMMENDATION.md) · [DECISIONS](DECISIONS.md) · [BACKEND_IMPLEMENTATION_ARCHITECTURE](BACKEND_IMPLEMENTATION_ARCHITECTURE.md)

**Classification marks** (kept from T2.01): ✅ verified / required by an approved decision · 🟢 approved T2.01 proposal · 🟡 revised in T2.01 rev. 2 and approved · ⚠ provider-dependent (kept optional/nullable).

Sections are numbered 3–8 to match T2.01 for traceability.

**Provider independence:** no provider names, IDs, notice codes, units or geometry formats appear in requests or responses. Geometry is an encoded polyline (precision 6, lat/lon order); heatmap cells are GeoJSON; units are imperial; times are UTC ISO-8601 with `Z`.

---

## 3. Common conventions

| Topic | Rule | Status |
|---|---|---|
| Base path & versioning | `/api/v1`. Within v1, only **additive response** changes (new optional response fields, new notice codes); anything else means `/api/v2`. Adding a new **accepted request** field is also additive, because older clients don't send it | 🟢 C-12 |
| Format | JSON, UTF-8, `snake_case` keys; requests with `Content-Type: application/json` | ✅ |
| **Unknown request fields** | **Rejected** with `400 VALIDATION_ERROR`. Every unexpected key is reported in `details.fields` under its own path with the message `"Unknown field."`. This applies at every nesting level (e.g. `origin.altitude`) and to unknown **query parameters** of `GET /geocode`. Misspelled or unsupported properties are never silently ignored | 🟡 **C-11 (revised)** |
| Times | Requests: ISO-8601 **with offset** (`-06:00` or `Z`); naive → 400. Responses: always UTC with `Z` | ✅ BA-5 |
| Units | `_mi`, `_mph`, `_in_per_hr`, `_lb`, `_s`, `_pct`; `cell_size_deg` in degrees | ✅ |
| Risk level enum | `"low" \| "moderate" \| "high" \| "severe" \| "no_travel"`; `null` = Weather Unavailable | ✅ A-14, D-014 |
| Weather status enum | `"complete" \| "incomplete" \| "unavailable"` | ✅ D-014 |
| **Numeric presentation** | See §3.1 | 🟡 **C-10 (revised)** |
| Geometry | `geometry`: encoded polyline, precision 6, **lat/lon order** (Google polyline algorithm), simplified for display at 15 m | ✅ BIA-9, BIA-18, FA-8 |
| Response headers | `X-Request-ID` on every response; `Retry-After` on 429 | ✅ BA-10, BA-11 |
| Browser-readable headers | Backend CORS adds `Access-Control-Expose-Headers: X-Request-ID, Retry-After` | 🟢 C-6 |
| Body limits | `POST` bodies ≤ 1 MiB | ✅ BIA-10 |
| Auth | None (public demo); per-IP throttles: plan 20/min, heatmap 20/min, geocode 60/min | ✅ BA-11, BIA-19 |

### 3.1 Numeric rules (C-10, revised)

| Value | Rule | Source |
|---|---|---|
| Miles (`distance_mi`, `mile`, `owned_miles.*`, all `*_miles`, `miles_by_level.*`) | Quantized to **0.1 mi, decimal half-up**, using the **same function as the ranking key** | ✅ ROUTE_RECOMMENDATION §2, BIA §7.6.1, OD-4 |
| `average_risk` | 0.01, decimal half-up (same function as the ranking key); `null` if no checkpoint has a level | ✅ A-6, OD-4 |
| `coverage_pct` | 0.1, decimal half-up | ✅ BIA-9 |
| Durations | Integer seconds | ✅ |
| Coordinates | 6 decimals in checkpoints; 5 in heatmap GeoJSON | ✅ BIA-9 |
| Weather values | **Unrounded** | ✅ OD-3 |

**Formulas** (computed on **unquantized** values; quantized only for output):

```text
owned miles per checkpoint      : midpoint allocation (A-5); Σ owned = route length exactly
miles_by_level[L]               : Σ owned miles of checkpoints whose known level = L
                                  (includes "incomplete" checkpoints at their known level, D-014)
unavailable_miles               : Σ owned miles of checkpoints with level = null
incomplete_miles                : Σ owned miles of checkpoints with weather_status = "incomplete"
                                  (a subset of miles_by_level, not an extra bucket)
INVARIANT                       : Σ miles_by_level + unavailable_miles = route length
coverage_pct                    : 100 × (length − incomplete_miles − unavailable_miles) / length
average_risk                    : Σ(score(L) × owned) / Σ owned over checkpoints with a level,
                                  scores Low 0 · Moderate 1 · High 2 · Severe 3 · No Travel 4 (A-6)
metrics_preliminary             : coverage_pct < 100
```

**Rounding and the invariant:** each value is quantized independently, so after quantization `Σ miles_by_level + unavailable_miles` may differ from `distance_mi` by at most **0.05 mi × the number of non-zero terms**. Unquantized values satisfy the invariant exactly. Ranking uses the same quantized values as the output (ROUTE_RECOMMENDATION §2), so displayed numbers and the decision never disagree.

---

## 4. `GET /api/v1/health`

| | |
|---|---|
| Purpose | Liveness for the hosting platform. No provider calls, no throttle |
| Request | No parameters (unknown query parameters → `400`, C-11) |
| `200` | `{"status": "ok"}` |
| Errors | `400 VALIDATION_ERROR` (unknown query parameter) · `500 INTERNAL_ERROR` |
| Status | ✅ VERIFIED (BA §7.4) |

---

## 5. `GET /api/v1/geocode`

### 5.1 Request

| Query param | Type | Rule | Status |
|---|---|---|---|
| `q` | string | Required; trimmed length 3–100 | ✅ |
| `limit` | integer | Optional, 1–10, default 5 | ✅ |
| any other parameter | — | `400 VALIDATION_ERROR` (`details.fields.<name>: ["Unknown field."]`) | 🟡 C-11 |

### 5.2 Response `200`

```json
{ "results": [ { "label": "Chicago, Illinois, United States", "lat": 41.8781, "lon": -87.6298 } ] }
```

| Field | Type | Status |
|---|---|---|
| `results[]` | array (possibly empty: no **US** match, A-15) | ✅ |
| `results[].label` | string | ✅ ⚠ wording/format depends on the geocoding provider (V-7) |
| `results[].lat`, `.lon` | number (WGS84) | ✅ |

### 5.3 Errors

`400 VALIDATION_ERROR` · `429 RATE_LIMITED` · `503 GEOCODING_PROVIDER_UNAVAILABLE` · `500 INTERNAL_ERROR`

---

## 6. `POST /api/v1/trips/plan`

### 6.1 Request

```json
{
  "origin":      { "lat": 41.8781, "lon": -87.6298, "label": "Chicago, IL" },
  "destination": { "lat": 39.7392, "lon": -104.9903, "label": "Denver, CO" },
  "departure_time": "2026-11-27T08:00:00-06:00",
  "cargo_weight_lb": 42000,
  "checkpoint_spacing_mi": 25
}
```

| Field | Type | Validation | Error if violated | Status |
|---|---|---|---|---|
| (any key not listed here, at any level) | — | Not allowed | 400, `"Unknown field."` at its path | 🟡 C-11 |
| `origin`, `destination` | object | Required | 400 | ✅ |
| `.lat` | number | −90 … 90 | 400 | ✅ |
| `.lon` | number | −180 … 180 | 400 | ✅ |
| `.label` | string | Optional, ≤ 200 chars (display only; never used for routing) | 400 | ✅ |
| (both points) | — | Inside a supported US region box (contiguous US 24.0–50.0 N / −125.5 – −66.5; Alaska 51.0–71.6 N / −179.99 – −129.5; Hawaii 18.8–22.4 N / −160.4 – −154.7) | 400 | ✅ OD-2 |
| (both points) | — | Straight-line distance ≥ 1 mi | **422 `SAME_LOCATION`** | ✅ OD-1 |
| `departure_time` | string | ISO-8601 **with offset**; `now − 15 min ≤ t ≤ now + 7 days` | 400 | ✅ A-13, BA-5 |
| `cargo_weight_lb` | number | `0 ≤ x ≤ 45,000` (0 valid). Max derived server-side from 80,000 lb gross − 35,000 lb empty truck | 400 | ✅ A-10, D-015 |
| `checkpoint_spacing_mi` | integer | One of `10, 25, 50` | 400 | ✅ A-1 |

The client **never** sends empty-truck or gross weight (D-011).

**Example: unknown field rejected**

```json
// request contains "cargo_weight_lbs": 42000 (typo) and "origin": {"lat": 41.8, "lon": -87.6, "alt": 180}
{ "error": { "code": "VALIDATION_ERROR", "message": "Some inputs are invalid.",
  "details": { "fields": {
    "cargo_weight_lbs": ["Unknown field."],
    "origin.alt": ["Unknown field."],
    "cargo_weight_lb": ["This field is required."]
  } }, "request_id": "3f6c9a1e-…" } }
```

### 6.2 Route identity, rank and ranking (clarified)

| Field | Meaning | Order / source |
|---|---|---|
| `routes[].id` | Identifier of a route **within this response only** (`"r1"`, `"r2"`, `"r3"`). Not stable across requests (stateless backend, D-001) | Assigned in **provider order after restriction filtering, timing filtering and de-duplication** (BIA-8). Says nothing about quality |
| `routes[].name` | Display name (`"Route A"`, `"Route B"`, `"Route C"`), always paired with `id` (r1 ↔ A, r2 ↔ B, r3 ↔ C) | Same provider order |
| `routes[]` array order | Provider order (= `id` order) | Clients must **not** treat array position as a recommendation order |
| `routes[].rank` | 1-based position of this route in the **recommendation order** | Computed by the backend ranking (A-4) |
| `recommendation.ranking` | Route `id`s ordered **best → worst** by the approved ranking | Authoritative order for display |
| `recommendation.route_id` | The best route = `ranking[0]` | — |

**Invariants:** for every route, `routes[i].rank = 1 + ranking.indexOf(routes[i].id)`; `ranking` is a permutation of all `routes[].id`; `route_id = ranking[0]`. In the example below, the provider order is r1, r2, r3, but the ranking is r1, **r3**, r2. That shows the two orders differ.

### 6.3 Response `200` (numerically consistent example)

The example is built from the **real T2.00 route R-1/0**: 1,616,899 m = 1,004.69446 mi, duration 53,106 s. With 25 mi spacing there are 42 checkpoints owning 12.5 + 40 × 25 + 14.8472 + 2.3472 = 1,004.69446 mi. Two routes are abbreviated (`…`).

```json
{
  "request": {
    "origin":      { "lat": 41.8781, "lon": -87.6298, "label": "Chicago, IL" },
    "destination": { "lat": 39.7392, "lon": -104.9903, "label": "Denver, CO" },
    "departure_time_utc": "2026-11-27T14:00:00Z",
    "checkpoint_spacing_mi": 25
  },
  "vehicle": {
    "cargo_weight_lb": 42000,
    "empty_truck_weight_lb": 35000,
    "gross_vehicle_weight_lb": 77000,
    "dimensions": { "height_in": 162, "width_in": 102, "length_in": 840 },
    "assumptions_note": "Empty-truck weight and dimensions are configurable assessment assumptions, not verified vehicle specifications."
  },
  "routes": [
    {
      "id": "r1",
      "name": "Route A",
      "label": "via I-80, I-76",
      "rank": 1,
      "distance_mi": 1004.7,
      "duration_s": 53106,
      "arrival_time_utc": "2026-11-28T04:45:06Z",
      "geometry": "<encoded polyline, precision 6>",
      "checkpoints": [
        {
          "index": 1,
          "mile": 25.0,
          "lat": 41.702114, "lon": -88.102345,
          "eta_utc": "2026-11-27T14:31:00Z",
          "owned_miles": { "start": 12.5, "end": 37.5 },
          "weather": {
            "forecast_time_utc": "2026-11-27T15:00:00Z",
            "sustained_wind_mph": 41.2,
            "gust_mph": 51.0,
            "rain_in_per_hr": 0.02,
            "snow_in_per_hr": 0.0
          },
          "risk": {
            "level": "severe",
            "weather_status": "complete",
            "wind_level": "severe",
            "wind_level_base": "high",
            "rain_level": "low",
            "snow_level": "low",
            "load_rule_applied": "L3",
            "missing_variables": [],
            "dominant_factors": ["wind"],
            "reasons": ["Sustained wind 41.2 mph with cargo 42,000 lb > 40,000 lb → Severe (rule L3)"]
          }
        }
      ],
      "summary": {
        "miles_by_level": { "low": 892.2, "moderate": 37.5, "high": 50.0, "severe": 25.0, "no_travel": 0.0 },
        "no_travel_miles": 0.0,
        "severe_miles": 25.0,
        "high_miles": 50.0,
        "incomplete_miles": 0.0,
        "unavailable_miles": 0.0,
        "coverage_pct": 100.0,
        "average_risk": 0.21,
        "max_level": "severe",
        "metrics_preliminary": false
      }
    },
    { "id": "r2", "name": "Route B", "rank": 3, "…": "…" },
    { "id": "r3", "name": "Route C", "rank": 2, "…": "…" }
  ],
  "recommendation": {
    "status": "recommended",
    "route_id": "r1",
    "ranking": ["r1", "r3", "r2"],
    "deciding_criterion": "severe_miles",
    "reason": "Route A has 25.0 fewer Severe miles than Route C."
  },
  "notices": []
}
```

**How the Route A numbers are derived (all checkpoints complete):**

| Level | Checkpoints (owned miles) | Unquantized | Output |
|---|---|---|---|
| Moderate | origin (12.5) + mile 50 (25) | 37.5 | 37.5 |
| Severe | mile 25 (25), shown above | 25.0 | 25.0 |
| High | miles 75, 100 (25 + 25) | 50.0 | 50.0 |
| Low | remaining 35 × 25 + 14.8472 + 2.3472 | 892.19446 | 892.2 |
| No Travel | — | 0 | 0.0 |
| **Σ levels + unavailable (0)** | | **1,004.69446** | **1,004.7 = `distance_mi`** ✓ |

- `average_risk` = (0 × 892.19446 + 1 × 37.5 + 2 × 50 + 3 × 25) / 1,004.69446 = 212.5 / 1,004.69446 = 0.21151 → **0.21**
- `coverage_pct` = 100 × (1,004.69446 − 0 − 0) / 1,004.69446 = **100.0** → `metrics_preliminary = false`, so with all routes at 100% the status can be `recommended` (D-014)
- `arrival_time_utc` = 14:00:00Z + 53,106 s = **04:45:06Z** next day. This matches HERE's real arrival (`21:45:06-07:00`, T2.00 F-2)
- Ranking: Route A has 25.0 Severe miles vs Route C's 50.0, so `deciding_criterion = "severe_miles"` between `ranking[0]` and `ranking[1]`

**Worked example: incomplete/unavailable consistency (abbreviated route, 200.0 mi):**

| Item | Unquantized | Output |
|---|---|---|
| `miles_by_level` | low 150.0 (of which 12.5 incomplete), moderate 25.0, others 0 | `{low: 150.0, moderate: 25.0, high: 0.0, severe: 0.0, no_travel: 0.0}` |
| `unavailable_miles` | 25.0 | 25.0 |
| Check | 150 + 25 + 25 = **200.0** = length ✓ | |
| `incomplete_miles` | 12.5 (inside `low`, not added again) | 12.5 |
| `coverage_pct` | 100 × (200 − 12.5 − 25) / 200 = 81.25 | **81.3** (decimal half-up; Python's default banker's rounding would give 81.2, which is why OD-4 fixes the method) |
| `average_risk` | (0 × 150 + 1 × 25) / 175 = 0.142857 (unavailable miles excluded) | **0.14** |
| `metrics_preliminary` | 81.25 < 100 | `true` → recommendation `provisional` unless `no_safe_route` applies (D-014) |

#### Field table

| Path | Type | Status / source |
|---|---|---|
| `request.origin`, `request.destination` | `{lat, lon, label\|null}` echo | 🟢 C-2 (resolves IDP-8) |
| `request.departure_time_utc` | string (UTC) | ✅ |
| `request.checkpoint_spacing_mi` | 10 \| 25 \| 50 | ✅ |
| `vehicle.*` | numbers / string | ✅ D-011, D-015, A-10 |
| `routes[]` | 1–3 items in **provider order** (§6.2) | ✅ D-005, BIA-8 |
| `routes[].id` / `.name` | §6.2 | ✅ BIA-8 |
| `routes[].label` | **string \| null**: human-readable road summary, formatted by the backend | ✅ available from HERE route labels (T2.00 F-2) · ⚠ nullable for provider independence 🟢 C-9 |
| `routes[].rank` | integer 1–3 (§6.2) | ✅ A-4 |
| `routes[].distance_mi` | number (§3.1) | ✅ |
| `routes[].duration_s` | integer | ✅ provider route total (T2.00 F-2) |
| `routes[].arrival_time_utc` | string | ✅ provider arrival converted to UTC (F-2) |
| `routes[].geometry` | encoded polyline (precision 6) | ✅ |
| ~~`routes[].provider_index`~~ | removed from the public contract (internal tie-break only) | 🟢 C-1 |
| `checkpoints[].index` | integer, 0 = origin | ✅ |
| `checkpoints[].mile`, `.lat`, `.lon`, `.eta_utc`, `.owned_miles{start,end}` | numbers / string | ✅ A-5, D-016 (ETAs from verified speed-span timing) |
| `checkpoints[].weather` | **object, always present**; every value nullable (`forecast_time_utc` null when unavailable / beyond horizon) | 🟢 C-3 (resolves IDP-1 nullability) |
| `weather.sustained_wind_mph`, `.gust_mph`, `.rain_in_per_hr`, `.snow_in_per_hr` | number \| null, unrounded | ✅ A-8, A-9, OD-3 · ⚠ availability depends on the weather provider (V-8) |
| `checkpoints[].risk.*` | as in the example; `level` = known risk (D-014) | ✅ |
| `risk.missing_variables[]` | subset of `"sustained_wind" \| "rain" \| "snow"` | ✅ A-8 |
| `risk.load_rule_applied` | `"L1" \| "L2" \| "L3" \| null` | ✅ |
| `summary.*` | §3.1 formulas and invariant | ✅ A-5, A-6, A-11, D-014 · 🟡 C-10 |
| `recommendation.status` | `"recommended" \| "provisional" \| "no_safe_route"` | ✅ D-014 |
| `recommendation.ranking`, `.route_id` | §6.2 | ✅ A-4 |
| `recommendation.deciding_criterion` | `"no_travel_miles" \| "severe_miles" \| "high_miles" \| "average_risk" \| "duration" \| "tie" \| "single_route"` | ✅ A-4 |
| `notices[]` | §8.3 | 🟢 C-4 |

### 6.4 Plan outcomes

| Situation | Result |
|---|---|
| Provider returns ≥ 1 valid, timed route | `200` (+ notices) |
| Provider returns **no routes** | `422 NO_TRUCK_ROUTE` |
| Routes returned but **all** violate verified restrictions (D-017) | `422 NO_TRUCK_VALID_ROUTE` |
| Restriction filter leaves ≥ 1 route, but **all remaining** fail timing validation (D-016) | `502 ROUTE_TIMING_UNAVAILABLE` (the restriction filter runs first; BIA §7.2 order) |
| Routing provider timeout / 5xx / auth / quota / 429 | `503 ROUTING_PROVIDER_UNAVAILABLE` (no car fallback) |
| Weather partially or wholly unavailable | `200` with Weather-Unavailable checkpoints, coverage < 100 %, `provisional`, notices |

---

## 7. `POST /api/v1/trips/heatmap`

### 7.1 Request

```json
{ "routes": ["<encoded polyline>", "<encoded polyline>"], "departure_time": "2026-11-27T08:00:00-06:00", "cargo_weight_lb": 42000 }
```

| Field / check (in order) | Rule | Error | Status |
|---|---|---|---|
| Body | ≤ 1 MiB | 400 | ✅ BIA-10 |
| Unknown keys | Not allowed | 400 `"Unknown field."` | 🟡 C-11 |
| `routes` | Array of 1–3 strings (the plan's `routes[].geometry`) | 400 | ✅ |
| Each polyline | ≤ 200,000 chars; strict precision-6 decode; ≥ 2 points | 400 | ✅ BIA-10, BIA-18 |
| All polylines | ≤ 20,000 decoded points in total | 400 | ✅ |
| Every point | Inside a supported US region box (same boxes as §6.1) | 400 | ✅ OD-2 |
| First/last point of each polyline | Inside a US region box | 400 | ✅ OD-2 |
| `departure_time`, `cargo_weight_lb` | Same rules as §6.1 | 400 | ✅ |

### 7.2 The 49-hour frame structure (C-8, revised)

```text
anchor_utc  = nearest whole UTC hour to departure_time   (an exact half-hour → the later hour; BIA-5)
hours[h]    = anchor_utc + h hours,   h = 0, 1, …, 48     (exactly 49 entries)
```

- `hours` is **generated by the backend from the departure time alone**, independently of what the forecast provider returns. Every `200` response has exactly 49 entries, in order, one hour apart.
- `forecast_horizon_utc` reports the **actual last forecast hour** returned by the weather provider for this request (A-13).
- For every hour `hours[h]` **after** `forecast_horizon_utc`, every cell has `r{h} = -1` and `c{h} = false`. **No forecast values are fabricated, extrapolated or copied** (A-13).
- Departure examples: `08:20-06:00` → anchor `14:00Z`; `08:30-06:00` → anchor `15:00Z`; `08:40-06:00` → anchor `15:00Z`.

### 7.3 Per-cell, per-hour values (C-8, revised)

Each cell has **two flat properties per hour**:

| Property | Type | Meaning |
|---|---|---|
| `r0 … r48` | integer `-1 \| 0 \| 1 \| 2 \| 3 \| 4` | Risk level for hour h: 0 Low … 4 No Travel (**known risk**, D-014); **`-1` = no usable weather data** (Weather Unavailable, including beyond the horizon) |
| `c0 … c48` | boolean | **`true`** = all required weather variables (sustained wind, rain, snow) were available, so the risk is complete. **`false`** = data is incomplete for that cell-hour |

| `rN` | `cN` | Interpretation (cell, hour N) |
|---|---|---|
| 0…4 | `true` | Complete: risk level N is final |
| 0…4 | `false` | **Incomplete**: some required variables are missing; `rN` is the known risk from the available ones (the true risk may be higher) |
| −1 | `false` | **Unavailable**: no usable weather (fetch failed or beyond the horizon) |
| −1 | `true` | **Never occurs** (contract violation) |

Every feature carries **all 98 keys** (`r0…r48`, `c0…c48`). `stats` (aggregate counts) is kept but **isn't a substitute** for the per-cell flags.

### 7.4 Response `200`

```json
{
  "hours": ["2026-11-27T14:00:00Z", "2026-11-27T15:00:00Z", "…47 more, one hour apart…", "2026-11-29T14:00:00Z"],
  "forecast_horizon_utc": "2026-12-10T23:00:00Z",
  "cell_size_deg": 0.15,
  "grid": {
    "type": "FeatureCollection",
    "features": [
      {
        "type": "Feature",
        "geometry": { "type": "Polygon", "coordinates": [[[-88.2, 41.7], [-88.05, 41.7], [-88.05, 41.85], [-88.2, 41.85], [-88.2, 41.7]]] },
        "properties": { "r0": 0, "c0": true, "r1": 1, "c1": false, "…": "…", "r48": -1, "c48": false }
      }
    ]
  },
  "stats": { "cells": 312, "unavailable_cell_hours": 49, "incomplete_cell_hours": 12 },
  "notices": []
}
```

| Path | Type | Status |
|---|---|---|
| `hours` | exactly 49 UTC strings, generated as in §7.2 | ✅ A-7, BIA-5 · 🟡 **C-8 (revised)** |
| `forecast_horizon_utc` | string: actual last forecast hour returned; may be earlier than `hours[48]`; in a `200` never earlier than `hours[0]` (§7.5) | ✅ A-13 · 🟡 C-8 |
| `cell_size_deg` | number: size actually used (0.15, 0.25 or 0.5) | ✅ BA-9 |
| `grid` | GeoJSON FeatureCollection of `Polygon` cells, coordinates `[lon, lat]`, 5 decimals | ✅ D-007 |
| `features[].properties.r0 … r48` | §7.3 | ✅ D-007 · 🟡 C-8 |
| `features[].properties.c0 … c48` | §7.3 (**new**) | 🟡 **C-8 (revised)** |
| `stats.cells`, `.unavailable_cell_hours`, `.incomplete_cell_hours` | integers. `unavailable_cell_hours` = count of (cell, h) with `rN = -1`; `incomplete_cell_hours` = count with `rN ≥ 0 ∧ cN = false` | ✅ (kept) |
| `notices[]` | §8.3 | 🟢 C-4 |

**Payload note:** 49 extra booleans per cell add about 0.5 KB per cell before compression, so ≤ ~200 KB for the 400-cell maximum. Gzip compresses the repetition well.

### 7.5 Heatmap outcomes

**Definition: usable cell-hour.** A cell-hour (cell, h) is *usable* when at least one required variable (sustained wind, rain, snow) has a finite value for that cell at `hours[h]`, i.e. `rN ≥ 0`. A provider response that contains the hour but only `null`/non-finite values for it is **not** usable. Missing values are never replaced, extrapolated or treated as Low (A-13, D-014).

**Deciding rule (preserves OD-5):** OD-5 reads *"Heatmap with no weather at all → 503 `WEATHER_PROVIDER_UNAVAILABLE`"*. In v1.0 "no weather at all" means **zero usable cell-hours across the whole grid and all 49 hours**, whatever the cause. If **at least one** cell-hour is usable, the response is `200`.

| # | Situation | Usable cell-hours | Result |
|---|---|---|---|
| 1 | Provider responds successfully, but its forecast horizon ends before `hours[48]` | ≥ 1 (hours up to the horizon) | `200`. Frames after `forecast_horizon_utc` are `-1`/`false` in every cell; notice `FORECAST_HORIZON_REACHED`. This is **not** a provider failure |
| 2 | **All** weather requests fail after the approved retry policy (BA-7: transient-only, configurable) | 0 | `503 WEATHER_PROVIDER_UNAVAILABLE` (OD-5) |
| 3 | Provider requests succeed, but **no usable value** exists anywhere in the corridor for any of the 49 hours (all values `null`/non-finite, or the horizon ends before `hours[0]`) | 0 | `503 WEATHER_PROVIDER_UNAVAILABLE` (OD-5). **Not** a `200` with an all-`-1` grid |
| 4 | Some batches fail after retry, others succeed with usable data | ≥ 1 | `200`; affected cells `-1`/`false`; notice `WEATHER_PROVIDER_DEGRADED` |
| 5 | Corridor too large at the coarsest cell size | — | `422 HEATMAP_AREA_TOO_LARGE` (checked before any weather request) |

**Why case 3 returns `503`:**
- It is the literal reading of OD-5 ("no weather at all"), so OD-5 is preserved, not changed.
- An all-`-1` grid has no information the client can display. Clients see the same outcome for cases 2 and 3: weather is currently unavailable for this trip, try again later.
- It agrees with the weather-availability rules: unavailable data is shown as unavailable and never as Low (D-014, A-14), and nothing is fabricated (A-13). The `503` withholds a map rather than showing an empty one.
- Under A-13 (departure ≤ now + 7 days), case 3 is not expected in normal operation. It covers provider anomalies. The internal cause (`all_requests_failed` / `no_usable_data` / `horizon_before_window`) is logged with the request ID (BA-10). The public `details` stays `{}` (C-5, provider independence).

**Consequence for `200` responses:** every `200` heatmap contains at least one usable cell-hour, so `forecast_horizon_utc ≥ hours[0]`.

**Trip plan is unaffected:** OD-5 applies to the heatmap only. `POST /trips/plan` still returns `200` when weather is partly or wholly unavailable (§6.4). The routes themselves are valid; the checkpoints are Weather Unavailable, coverage < 100 % and status `provisional` (D-014).

---

## 8. Errors & notices

### 8.1 Error envelope

```json
{ "error": { "code": "NO_TRUCK_VALID_ROUTE", "message": "No truck-legal route was found for this vehicle's weight and dimensions.", "details": { "discarded_routes": 2 }, "request_id": "3f6c9a1e-…" } }
```

| Field | Rule | Status |
|---|---|---|
| `code` | From §8.2 | ✅ |
| `message` | Fixed user-facing string per code; never contains provider URLs, keys or bodies | ✅ BA §8 |
| `details` | **Always an object** (`{}` if nothing); shape per code | 🟢 C-5 |
| `request_id` | Same value as the `X-Request-ID` header | 🟢 C-6 |

### 8.2 Error codes

| HTTP | Code | Endpoints | When | `details` | Status |
|---|---|---|---|---|---|
| 400 | `VALIDATION_ERROR` | all | Input fails validation, **including unknown fields** (C-11) | `{"fields": {"<path>": ["message", …]}}`; dotted/indexed paths (`"origin.lat"`, `"routes.1"`, `"origin.alt"`); cross-field errors under `"_"` | ✅ code · 🟢 shape C-5 · 🟡 unknown-field rule C-11 |
| 422 | `SAME_LOCATION` | plan | Origin–destination < 1 mi | `{"distance_mi": 0.4}` | ✅ OD-1 · 🟢 C-13 |
| 422 | `NO_TRUCK_ROUTE` | plan | Provider returned no routes | `{}` | ✅ T2.00 F-7 |
| 422 | `NO_TRUCK_VALID_ROUTE` | plan | All returned routes violate verified restrictions | `{"discarded_routes": 2}` | ✅ D-017 · 🟢 C-13 |
| 422 | `HEATMAP_AREA_TOO_LARGE` | heatmap | Corridor exceeds the cell limit at the coarsest size | `{"required_cells": 812, "max_cells": 400}` | ✅ BA-9 |
| 429 | `RATE_LIMITED` | all except health | Throttle exceeded | `{"retry_after_s": 12}` (plus the `Retry-After` header) | ✅ code · 🟢 C-7 |
| 502 | `ROUTE_TIMING_UNAVAILABLE` | plan | No remaining route has valid speed-span timing | `{"discarded_routes": 3}` | ✅ D-016 · 🟢 C-13 |
| 503 | `ROUTING_PROVIDER_UNAVAILABLE` | plan | Routing provider timeout / 5xx / auth / quota / 429 | `{}` | ✅ A-12 |
| 503 | `GEOCODING_PROVIDER_UNAVAILABLE` | geocode | Geocoding provider failure | `{}` | ✅ |
| 503 | `WEATHER_PROVIDER_UNAVAILABLE` | heatmap | **Zero usable cell-hours** in the whole grid and window: all requests failed after retry, or responses contained no usable values (§7.5 cases 2–3) | `{}` | ✅ OD-5 |
| 500 | `INTERNAL_ERROR` | all | Unexpected | `{}` | ✅ |

### 8.3 Notices (non-fatal, in `200` responses) — 🟢 C-4

`notice = {code, severity: "info" | "warning", message, details: object}`. Clients must tolerate **unknown** codes (render `message` by `severity`).

| Code | Endpoint(s) | Severity | When | `details` |
|---|---|---|---|---|
| `FEWER_ROUTES_AVAILABLE` | plan | info | < 3 distinct routes after filtering/dedup | `{"requested": 3, "returned": 2}` |
| `TRUCK_ROUTE_DISCARDED` | plan | warning | ≥ 1 route removed | `{"reason": "restriction_violation" \| "timing_unavailable", "count": 1}`; one notice per reason. No provider codes |
| `INCOMPLETE_WEATHER` | plan | warning | Any route coverage < 100 % | `{"route_ids": ["r2"], "min_coverage_pct": 81.3}` |
| `FORECAST_HORIZON_REACHED` | plan, heatmap | warning | Some ETAs / frames lie beyond the forecast horizon | `{"forecast_horizon_utc": "…Z"}` |
| `WEATHER_PROVIDER_DEGRADED` | plan, heatmap | warning | Some weather batches failed after retry | `{"unavailable_points": 14}` |
| `HEATMAP_RESOLUTION_REDUCED` | heatmap | info | Coarser documented cell size used | `{"requested_cell_deg": 0.15, "used_cell_deg": 0.25}` |

---


---

## 9. Unresolved provider-dependent items (no contract change expected)

| ID | Item | Contract effect |
|---|---|---|
| V-5 | HERE quota / billing | None; may affect throttle values |
| V-6 | HERE routes on a Mapbox basemap (production provider-selection blocker) | None; an attribution field could be added additively if required |
| V-7 | Mapbox geocoding quotas/terms | `label` wording only |
| V-11 | Open-Meteo quota counting for multi-location requests | None; may affect heatmap cell limits |

## 10. Changelog

| Version | Date | Changes |
|---|---|---|
| v0.1 | 2026-11-25 | Draft collecting Phase 0–1 decisions |
| **v1.0** | 2026-11-27 | Final contract from T2.01 rev. 3: `provider_index` removed (C-1); `request` echo (C-2); weather object always present, values nullable (C-3); notice catalogue with `severity` (C-4); `VALIDATION_ERROR.details.fields` paths (C-5); `request_id` + exposed headers (C-6); `retry_after_s` (C-7); heatmap 49 backend-generated hours with per-cell `r0…r48` + `c0…c48` (C-8); nullable `label` (C-9); numeric rules, formulas and invariant (C-10); unknown fields rejected (C-11); additive-only v1 (C-12); error `details` (C-13); heatmap 200 vs 503 rule (OD-5 clarification) |
