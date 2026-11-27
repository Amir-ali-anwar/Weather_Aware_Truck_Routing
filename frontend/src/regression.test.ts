/** Regression tests for frontend logic (node environment; no DOM library is installed). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import planFixture from '@/test/fixtures/plan-chicago-denver.json';
import { PlanResponseSchema, type PlanResponse } from '@/api/types';
import { isApiError } from '@/api/errors';
import { TripFormSchema } from '@/features/trip-planning/schema';
import { effectiveSelectedRoute } from '@/features/routes/useTripPlan';
import { heatmapBody } from '@/features/heatmap/heatmap';
import { localInputToIsoWithOffset, toLocalInputValue } from '@/lib/format';
import { categoryOf } from '@/lib/riskStyles';
import { useUiStore } from '@/store/uiStore';

const plan = PlanResponseSchema.parse(planFixture);
const chicago = { label: 'Chicago', lat: 41.88, lon: -87.63 };
const denver = { label: 'Denver', lat: 39.74, lon: -104.99 };

function form(over: Record<string, unknown> = {}) {
  return {
    origin: chicago,
    destination: denver,
    departure: toLocalInputValue(new Date(Date.now() + 3_600_000)),
    cargoWeightLb: 42000,
    spacingMi: 25,
    ...over,
  };
}

describe('trip form validation (mirrored shape limits only)', () => {
  it('accepts a valid trip, including cargo 0 and 45,000', () => {
    expect(TripFormSchema.safeParse(form()).success).toBe(true);
    expect(TripFormSchema.safeParse(form({ cargoWeightLb: 0 })).success).toBe(true);
    expect(TripFormSchema.safeParse(form({ cargoWeightLb: 45000 })).success).toBe(true);
  });

  it.each([
    ['missing origin', { origin: null }, 'origin'],
    ['missing destination', { destination: null }, 'destination'],
    ['cargo above max', { cargoWeightLb: 45001 }, 'cargoWeightLb'],
    ['negative cargo', { cargoWeightLb: -1 }, 'cargoWeightLb'],
    ['NaN cargo (empty input)', { cargoWeightLb: Number.NaN }, 'cargoWeightLb'],
    ['spacing 30', { spacingMi: 30 }, 'spacingMi'],
    ['past departure', { departure: toLocalInputValue(new Date(Date.now() - 3_600_000)) }, 'departure'],
    ['departure > 7 days', { departure: toLocalInputValue(new Date(Date.now() + 8 * 86_400_000)) }, 'departure'],
    ['same picked place', { destination: chicago }, 'destination'],
  ])('rejects %s', (_name, over, path) => {
    const r = TripFormSchema.safeParse(form(over));
    expect(r.success).toBe(false);
    expect(r.error!.issues.some((i) => i.path[0] === path)).toBe(true);
  });
});

describe('departure time conversion', () => {
  it('sends local wall time with an explicit offset (never naive)', () => {
    const iso = localInputToIsoWithOffset('2026-11-27T08:00');
    expect(iso).toMatch(/^2026-11-27T08:00:00[+-]\d{2}:\d{2}$/);
    expect(new Date(iso).getTime()).toBe(new Date('2026-11-27T08:00').getTime());
  });
});

describe('route selection', () => {
  it('defaults to the recommended route and honours a valid selection', () => {
    expect(effectiveSelectedRoute(plan, null).id).toBe(plan.recommendation.route_id);
    expect(effectiveSelectedRoute(plan, 'r2').id).toBe('r2');
    expect(effectiveSelectedRoute(plan, 'r9').id).toBe(plan.recommendation.route_id);
  });

  it('store: new submission resets selection and forecast hour; hour is clamped 0..48', () => {
    const s = useUiStore.getState();
    s.selectRoute('r2');
    s.setForecastHour(60);
    expect(useUiStore.getState().forecastHour).toBe(48);
    s.setForecastHour(-3);
    expect(useUiStore.getState().forecastHour).toBe(0);
    s.setForecastHour(12);
    s.submitPlan({
      origin: { lat: 1, lon: 2 },
      destination: { lat: 3, lon: 4 },
      departure_time: '2026-11-27T08:00:00-06:00',
      cargo_weight_lb: 0,
      checkpoint_spacing_mi: 25,
    });
    const after = useUiStore.getState();
    expect(after.selectedRouteId).toBeNull();
    expect(after.forecastHour).toBe(0);
  });

  it('weather-grid toggle flips visibility', () => {
    const before = useUiStore.getState().showHeatmap;
    useUiStore.getState().toggleHeatmap();
    expect(useUiStore.getState().showHeatmap).toBe(!before);
  });
});

describe('risk categories', () => {
  it('null level is Weather Unavailable, never Low', () => {
    expect(categoryOf(null)).toBe('unavailable');
    expect(categoryOf('low')).toBe('low');
  });
});

describe('heatmap request', () => {
  it('sends the plan geometries, departure and cargo only (no extra fields, C-11)', () => {
    const req = {
      origin: { lat: 1, lon: 2 },
      destination: { lat: 3, lon: 4 },
      departure_time: '2026-11-27T08:00:00-06:00',
      cargo_weight_lb: 42000,
      checkpoint_spacing_mi: 25 as const,
    };
    const body = heatmapBody(req, plan);
    expect(Object.keys(body).sort()).toEqual(['cargo_weight_lb', 'departure_time', 'routes']);
    expect(body.routes).toEqual(plan.routes.map((r) => r.geometry));
  });
});

describe('api client error handling', () => {
  beforeEach(() => vi.stubEnv('VITE_API_BASE_URL', 'http://api.test/api/v1'));
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
  });

  async function call(response: Response | Error) {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        if (response instanceof Error) throw response;
        return response;
      }),
    );
    const { request } = await import('@/api/client');
    return request('/trips/plan', { method: 'POST', body: {} }).catch((e: unknown) => e);
  }

  it('maps the error envelope to ApiError with code, details and request id', async () => {
    const body = {
      error: { code: 'SAME_LOCATION', message: 'Origin and destination are the same place.', details: { distance_mi: 0.2 }, request_id: 'rid-1' },
    };
    const e = await call(new Response(JSON.stringify(body), { status: 422 }));
    expect(isApiError(e)).toBe(true);
    if (isApiError(e)) {
      expect(e.code).toBe('SAME_LOCATION');
      expect(e.status).toBe(422);
      expect(e.details).toEqual({ distance_mi: 0.2 });
      expect(e.requestId).toBe('rid-1');
    }
  });

  it('network failure → NETWORK_ERROR; abort is re-thrown unchanged', async () => {
    const net = await call(new TypeError('fetch failed'));
    expect(isApiError(net) && net.code).toBe('NETWORK_ERROR');
    const abort = await call(new DOMException('aborted', 'AbortError'));
    expect(abort).toBeInstanceOf(DOMException);
  });

  it('non-envelope error body → UNKNOWN_ERROR', async () => {
    const e = await call(new Response('<html>bad gateway</html>', { status: 502 }));
    expect(isApiError(e) && e.code).toBe('UNKNOWN_ERROR');
  });
});

describe('incomplete-weather data in a contract-shaped response', () => {
  it('schema accepts incomplete/unavailable checkpoints and provisional status', () => {
    const p = structuredClone(planFixture) as unknown as PlanResponse;
    const cp = p.routes[0]!.checkpoints[3]!;
    cp.risk.weather_status = 'incomplete';
    cp.risk.missing_variables = ['snow'];
    cp.weather.snow_in_per_hr = null;
    const cp2 = p.routes[0]!.checkpoints[4]!;
    Object.assign(cp2.risk, { level: null, weather_status: 'unavailable', wind_level: null, rain_level: null, snow_level: null });
    Object.assign(cp2.weather, { forecast_time_utc: null, sustained_wind_mph: null, gust_mph: null, rain_in_per_hr: null, snow_in_per_hr: null });
    p.recommendation.status = 'provisional';
    const r = PlanResponseSchema.safeParse(p);
    expect(r.success).toBe(true);
    expect(categoryOf(r.data!.routes[0]!.checkpoints[4]!.risk.level)).toBe('unavailable');
  });
});
