# Third-Party Integrations

> Status: **All providers approved 2026-11-25**: HERE truck routing (A-12), Mapbox map + US geocoding (D-003a, A-15), Open-Meteo (D-004).
> Vendor facts marked *(verify)* come from documentation/search on 2026-11-25 and are confirmed in T2.00 ([task doc](tasks/T2.00-here-routing-verification.md)) or in the relevant adapter task.

---

## 1. Summary

| Purpose | Provider | Called from | Auth | Status |
|---|---|---|---|---|
| Map tiles & rendering | **Mapbox GL JS** | Browser | Public token (URL-restricted) | Approved |
| Geocoding / autocomplete (US) | **Mapbox Geocoding** | Backend (proxy) | Token in env | Approved |
| Truck routing + alternatives | **HERE Routing API v8, truck mode** | Backend only | API key in env (never in browser) | Approved; **no car-routing fallback** |
| Hourly weather forecast | **Open-Meteo** | Backend | None | Approved |

Mapbox and HERE are independent. Mapbox never routes; HERE never renders or geocodes.

---

## 2. Routing Provider Comparison (A-12) — decision record (HERE approved)

Goal (from your instruction): **prefer truck-aware routing if access and implementation are practical for this assessment.**

### 2.1 What we need from a routing API

| Need | Why |
|---|---|
| **Alternatives** in one request (up to 3 routes) | FR-04, D-005 (no synthetic routes) |
| **Per-segment travel time** along the geometry | Accurate checkpoint ETAs (FR-06) |
| Full-resolution geometry | Checkpoint placement, map rendering |
| Truck restrictions (weight, height, width, length, truck-route designations) | A-12 preference: legality for a truck |
| Truck speed model | Trucks are slower; ETAs affect *which forecast hour* is used |
| Free tier sufficient for development + reviewers | Hosted demo |

### 2.2 Comparison

| Criterion | **HERE Routing API v8** | **TomTom Routing API** | **Mapbox Directions v5** |
|---|---|---|---|
| **Truck mode** | ✅ `transportMode=truck` (dedicated truck routing) | ⚠️ `travelMode=truck` on the **legacy Calculate Route** API only. TomTom's newer **Orbis** routing is documented as **car-only** *(verify)* | ❌ No truck profile (`driving`, `driving-traffic`, `walking`, `cycling`) |
| **Load / weight** | ✅ `vehicle[grossWeight]`, `currentWeight`, `weightPerAxle` (kg) | ✅ `vehicleWeight`, `vehicleAxleWeight` (kg) | ⚠️ `max_weight` (metric tons, 0–100, default 2.5) on driving profiles: avoids roads with posted weight limits |
| **Dimensions** | ✅ height, width, length, axle count, trailer count | ✅ `vehicleLength/Width/Height` (m) | ⚠️ `max_height`, `max_width` only (no length) |
| **Other truck restrictions** | ✅ hazardous goods, tunnel categories, truck-route designations | ✅ `vehicleCommercial`, `vehicleLoadType` (hazmat) | ❌ none |
| **Truck speed model** | ✅ | ✅ (with truck mode) | ❌ car speeds |
| **Alternatives** | ✅ `alternatives=N` *(max value: verify)* | ✅ `maxAlternatives` *(range: verify, believed 0–5)* | ✅ `alternatives=true`, up to 2 alternatives *(verify)* |
| **Per-segment time for ETAs** | ✅ Verified (T2.00): speed spans (`spans=length,duration,dynamicSpeedInfo`) give a per-span `duration` summing exactly to the route total; `spans=length,duration` alone gives one span only (D-016) | ⚠️ No per-segment durations; ETAs must be interpolated from guidance instructions (`routeOffsetInMeters` + `travelTimeInSeconds`) | ✅ `annotations=distance,duration` per vertex pair, the simplest of the three |
| **Geometry format** | HERE *flexible polyline* (needs the `flexpolyline` decoder package) | Array of lat/lon points (verbose JSON) | Google polyline / polyline6 (standard) |
| **API access** | Free developer account → API key | Free developer account → API key, **no credit card** for Freemium | Free account → token (already needed for the map) |
| **Free tier** | Routing Truck: **5,000 transactions/month free** on Base plan; a "Limited" plan with 1,000/day is also described *(verify which applies)* | **2,500 non-tile requests/day** shared across all APIs; requests over the quota are blocked, not billed | ~100,000 requests/month *(verify)* |
| **Paid beyond free** | ~€2.20 / 1,000 (5k–200k) | ~$0.75 / 1,000 (third-party source) | Pay-as-you-go |
| **Units** | Metric (kg, cm) → convert from lb/ft | Metric (kg, m) | Metric (tons, m) |
| **Implementation complexity** | **Medium**: new vendor, flexible polyline decoding, span parsing | **Medium–High**: ETA interpolation from instructions; legacy-API risk | **Low**: one vendor for map + routing, easiest ETAs |
| **Frontend map compatibility** (our map = Mapbox GL JS) | ✅ Geometry decoded server-side → standard polyline/GeoJSON → rendered in Mapbox GL like any line. HERE's own JS map SDK not needed. *Verify ToS permits showing HERE routes on a non-HERE basemap* | ✅ Same approach (points → GeoJSON). *Verify ToS for third-party basemap display* | ✅ Native: same vendor as the map; no terms question |
| **Gross weight input (D-011)** | `vehicle[grossWeight]` in kg ← `gross_vehicle_weight_lb × 0.4536` | `vehicleWeight` in kg ← same conversion | `max_weight` in metric tons ← `gross_lb × 0.0004536` (max 100 t) |
| **Main risk** | Free-tier terms; spans setup | Truck mode tied to the legacy API, which may be deprecated | **Truck legality not guaranteed** |

### 2.3 Quota sanity check

With D-005 (no fallback requests), **one plan = one routing request**. No caching in the baseline (D-001); a short-lived route cache keyed by origin/destination/departure/vehicle profile is a Phase 6 option if justified.

- HERE 5,000/month ≈ 160/day: comfortable for development, the demo and reviewers.
- TomTom 2,500/day: comfortable, but shared with any other TomTom calls.
- Mapbox: comfortable.

### 2.4 Decision (approved)

**HERE Routing API v8 in truck mode for routing**, with **Mapbox for map rendering and geocoding**, and Open-Meteo for weather.

Why:
1. It is the only option that is both **fully truck-aware** (weight, dimensions, hazmat, truck speeds) **and** provides **per-segment durations** (spans). Per-segment durations are what make checkpoint ETAs (and therefore forecast-hour selection) accurate.
2. Truck speeds make ETAs more realistic than car-profile ETAs. That directly affects which forecast hour each checkpoint uses, so it improves the graded logic.
3. The free tier covers the assessment's usage.
4. Thanks to the provider adapter (D-002), the domain and service layers are unaffected. Only `providers/here_routing.py` differs.

Why not TomTom: truck mode exists only on the legacy API, and computing ETAs from instructions adds complexity and error surface.
Why not Mapbox: simplest, but not truck-aware.

**No automatic fallback (owner decision).** If HERE fails, the plan fails clearly (`503 ROUTING_PROVIDER_UNAVAILABLE`). If HERE returns no route, or only routes that violate truck restrictions, the user is told no truck-valid route was found (`422 NO_TRUCK_ROUTE` / `NO_TRUCK_VALID_ROUTE`). A car route is never shown in place of a truck route. If HERE access turns out to be impossible during T2.00, that becomes a **new decision for the owner**, not an automatic switch.

### 2.5 Consequences of truck-aware routing

- **D-011 / D-015 (approved):** the router receives **gross vehicle weight = 35,000 lb empty truck + cargo**, converted to kg at the adapter boundary. The risk engine receives **cargo only**. Default dimensions (13 ft 6 in × 8 ft 6 in × ~70 ft) are **configurable assessment assumptions, not verified vehicle specifications**.
- Routes may change with cargo weight, so changing the cargo re-requests routes.
- Two vendors with routing keys (HERE + Mapbox) → two env vars, documented in `.env.example`.
- Geometry from HERE is decoded server-side and re-encoded as standard polyline6 for the frontend, so the frontend is provider-agnostic.

### 2.6 Verification before implementation

See **[T2.00 — HERE Routing API provider verification](tasks/T2.00-here-routing-verification.md)**. Only HERE is verified; TomTom and Mapbox routing are no longer candidates.

---

## 3. Mapbox Geocoding (autocomplete)

Forward geocoding with autocomplete, **restricted to the United States** (`country=us`, decision A-15, approved). The UI states "US addresses only" and shows "Only US locations are supported" when a search returns nothing. Proxied through the backend: `/api/v1/geocode?q=` → normalized `[{label, lat, lon}]`. No server-side cache in the baseline (D-001); the frontend debounces input and TanStack Query de-duplicates identical queries.

## 4. Open-Meteo (weather)

**Why:**
- Free, no API key.
- Hourly forecast up to ~16 days → covers departure (≤7 days ahead), long trips, and departure + 48 h for the slider (A-7).
- Native imperial units: `wind_speed_unit=mph`, `precipitation_unit=inch`.
- Hourly precipitation values are totals for the preceding hour → directly "in/hr".
- Multiple coordinates per request → batching.

**Planned request:**
```
GET https://api.open-meteo.com/v1/forecast
    ?latitude=41.88,41.70,…&longitude=-87.63,-88.10,…
    &hourly=wind_speed_10m,wind_gusts_10m,rain,showers,snowfall
    &wind_speed_unit=mph&precipitation_unit=inch&timezone=UTC
    &start_hour=2026-11-26T14:00&end_hour=2026-11-28T14:00
```

| Our field | Open-Meteo | Note |
|---|---|---|
| `wind_mph` | `wind_speed_10m` | sustained wind (A-8) |
| `gust_mph` | `wind_gusts_10m` | display only |
| `rain_in_hr` | `rain + showers` | hourly intensity, liquid only (A-9); daily totals never used |
| `snow_in_hr` | `snowfall` | inches with `precipitation_unit=inch` *(verify with fixture)* |

| Limitation | Mitigation |
|---|---|
| Rate limits on free tier | Coordinate snapping + dedupe, batching, DRF throttle; short-lived cache only if justified later (D-001) |
| URL length with many coordinates | Chunk ≈50–100 locations per request |
| Free tier is non-commercial | Fine for an assessment |
| Occasional nulls | Normalize to `None` → incomplete / Weather Unavailable handling (A-11) |
| Unit mismatch | Read `hourly_units`, convert; unknown unit → `None` (A-9) |
| Finite horizon | Report last returned hour; later times → Weather Unavailable, no extrapolation (A-13) |

## 5. Other alternatives considered and rejected

| Option | Reason rejected |
|---|---|
| OpenRouteService `driving-hgv` | Public API limits alternative routes to short distances (~100 km): unusable for long hauls |
| Google Routes | No truck profile in the standard Routes API; billing setup |
| OpenWeatherMap | Free hourly forecast limited to 48 h, one location per call |
| Tomorrow.io / Weatherbit | Tight free quotas, keys required |
| MapLibre + free tiles | Viable fallback for map display if Mapbox tokens are a problem |

## 6. Adapter Interfaces (conceptual)

```python
class RoutingProvider(Protocol):
    def get_routes(self, origin: LatLon, destination: LatLon,
                   departure_utc: datetime, vehicle: VehicleProfile,
                   max_alternatives: int = 2) -> list[RawRoute]: ...

class WeatherProvider(Protocol):
    def get_hourly(self, points: list[LatLon], start: datetime, end: datetime
                   ) -> dict[GridKey, list[HourlyWeather]]: ...

class GeocodingProvider(Protocol):
    def search(self, query: str, limit: int = 5) -> list[Place]: ...
```

`RawRoute` (normalized, provider-independent) contains: full geometry as a list of lat/lon, per-segment distance (m) and duration (s) arrays, total distance/duration, a summary label (e.g. "via I-80"), and `provider_index`. Each adapter's only job is to produce this structure. HERE spans, TomTom instructions and Mapbox annotations all get converted into the same per-segment arrays.

> **TS analogy:** `Protocol` is structural typing, exactly like a TypeScript `interface`. In tests we pass a `FakeRoutingProvider` that returns fixture data.

## 7. Testing Providers

- Adapters are tested against **recorded JSON fixtures** (from T2.00) using `respx` to stub HTTP, so tests make no live calls.
- An optional, manually run smoke test hits the live APIs to detect contract drift.

## Sources (checked 2026-11-25)

- HERE truck routing: https://docs.here.com/routing/docs/routing-v8-truck-routing · alternatives: https://docs.here.com/routing/docs/routing-v8-get-alternative-routes · spans: https://docs.here.com/routing/docs/routing-v8-span · pricing: https://developer.here.com/pricing
- TomTom common routing parameters: https://developer.tomtom.com/routing-api/documentation/routing/common-routing-parameters · SDK vehicle guide (Orbis car-only): https://docs.tomtom.com/maps-sdk-js/guides/services/routing/vehicle · pricing: https://developer.tomtom.com/store/maps-api
- Mapbox Directions: https://docs.mapbox.com/api/navigation/directions · changelog (`max_weight`, `max_height`, `max_width`): https://docs.mapbox.com/api/navigation/changelog/
