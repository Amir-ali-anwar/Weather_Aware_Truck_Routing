import { z } from 'zod';
import type { PlanRequest, PlanResponse } from '@/api/types';
import { NoticeSchema } from '@/api/types';
import { RISK_STYLE, SCORE_TO_CATEGORY } from '@/lib/riskStyles';

export const HOURS = 49;

export const HeatmapResponseSchema = z.object({
  hours: z.array(z.string()).length(HOURS),
  forecast_horizon_utc: z.string().nullable(),
  cell_size_deg: z.number(),
  grid: z.object({
    type: z.literal('FeatureCollection'),
    features: z.array(
      z.object({
        type: z.literal('Feature'),
        geometry: z.object({ type: z.literal('Polygon'), coordinates: z.array(z.array(z.array(z.number()))) }),
        properties: z.record(z.string(), z.union([z.number(), z.boolean()])),
      }),
    ),
  }),
  stats: z.object({ cells: z.number(), unavailable_cell_hours: z.number(), incomplete_cell_hours: z.number() }),
  notices: z.array(NoticeSchema),
});
export type HeatmapResponse = z.infer<typeof HeatmapResponseSchema>;

/**
 * FIA-13 / FA-9 guard: local recolouring is allowed only when the backend sent a category for
 * every cell and every hour 0–48 (r0..r48 and c0..c48). Otherwise the slider is disabled —
 * there is no client-side substitute.
 */
export function timelineAvailable(h: HeatmapResponse): boolean {
  if (h.hours.length !== HOURS) return false;
  return h.grid.features.every((f) => {
    for (let i = 0; i < HOURS; i++) {
      const r = f.properties[`r${i}`];
      const c = f.properties[`c${i}`];
      if (typeof r !== 'number' || !Number.isInteger(r) || r < -1 || r > 4 || typeof c !== 'boolean') return false;
    }
    return true;
  });
}

/** Mapbox fill-color expression for hour h, using only the backend's r{h} values. */
export function fillColorForHour(hour: number): unknown[] {
  const stops = SCORE_TO_CATEGORY.flatMap((cat, score) => [score, RISK_STYLE[cat].color]);
  return ['match', ['get', `r${hour}`], ...stops, RISK_STYLE.unavailable.color];
}

export function heatmapBody(req: PlanRequest, plan: PlanResponse) {
  return {
    routes: plan.routes.map((r) => r.geometry),
    departure_time: req.departure_time,
    cargo_weight_lb: req.cargo_weight_lb,
  };
}
