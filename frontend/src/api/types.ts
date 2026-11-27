/** Wire types + Zod response schemas for API contract v1 (T2.01 rev. 3 §5–§8). */
import { z } from 'zod';

export const RiskLevelSchema = z.enum(['low', 'moderate', 'high', 'severe', 'no_travel']);
export type RiskLevel = z.infer<typeof RiskLevelSchema>;
export const WeatherStatusSchema = z.enum(['complete', 'incomplete', 'unavailable']);
export type WeatherStatus = z.infer<typeof WeatherStatusSchema>;

export const NoticeSchema = z.object({
  code: z.string(),
  severity: z.enum(['info', 'warning']),
  message: z.string(),
  details: z.record(z.string(), z.unknown()),
});
export type Notice = z.infer<typeof NoticeSchema>;

const num = z.number();
const nnum = z.number().nullable();

export const CheckpointSchema = z.object({
  index: z.number().int(),
  mile: num,
  lat: num,
  lon: num,
  eta_utc: z.string(),
  owned_miles: z.object({ start: num, end: num }),
  weather: z.object({
    forecast_time_utc: z.string().nullable(),
    sustained_wind_mph: nnum,
    gust_mph: nnum,
    rain_in_per_hr: nnum,
    snow_in_per_hr: nnum,
  }),
  risk: z.object({
    level: RiskLevelSchema.nullable(),
    weather_status: WeatherStatusSchema,
    wind_level: RiskLevelSchema.nullable(),
    wind_level_base: RiskLevelSchema.nullable(),
    rain_level: RiskLevelSchema.nullable(),
    snow_level: RiskLevelSchema.nullable(),
    load_rule_applied: z.enum(['L1', 'L2', 'L3']).nullable(),
    missing_variables: z.array(z.enum(['sustained_wind', 'rain', 'snow'])),
    dominant_factors: z.array(z.string()),
    reasons: z.array(z.string()),
  }),
});
export type Checkpoint = z.infer<typeof CheckpointSchema>;

export const RouteSchema = z.object({
  id: z.string(),
  name: z.string(),
  label: z.string().nullable(),
  rank: z.number().int(),
  distance_mi: num,
  duration_s: z.number().int(),
  arrival_time_utc: z.string(),
  geometry: z.string(),
  checkpoints: z.array(CheckpointSchema),
  summary: z.object({
    miles_by_level: z.object({ low: num, moderate: num, high: num, severe: num, no_travel: num }),
    no_travel_miles: num,
    severe_miles: num,
    high_miles: num,
    incomplete_miles: num,
    unavailable_miles: num,
    coverage_pct: num,
    average_risk: nnum,
    max_level: RiskLevelSchema.nullable(),
    metrics_preliminary: z.boolean(),
  }),
});
export type Route = z.infer<typeof RouteSchema>;

const PointEcho = z.object({ lat: num, lon: num, label: z.string().nullable() });

export const PlanResponseSchema = z
  .object({
    request: z.object({
      origin: PointEcho,
      destination: PointEcho,
      departure_time_utc: z.string(),
      checkpoint_spacing_mi: z.number(),
    }),
    vehicle: z.object({
      cargo_weight_lb: num,
      empty_truck_weight_lb: num,
      gross_vehicle_weight_lb: num,
      dimensions: z.object({ height_in: num, width_in: num, length_in: num }),
      assumptions_note: z.string(),
    }),
    routes: z.array(RouteSchema).min(1).max(3),
    recommendation: z.object({
      status: z.enum(['recommended', 'provisional', 'no_safe_route']),
      route_id: z.string(),
      ranking: z.array(z.string()),
      deciding_criterion: z.string(),
      reason: z.string(),
    }),
    notices: z.array(NoticeSchema),
  })
  .refine(
    (p) =>
      p.recommendation.ranking.length === p.routes.length &&
      p.routes.every((r) => p.recommendation.ranking.indexOf(r.id) + 1 === r.rank) &&
      p.recommendation.route_id === p.recommendation.ranking[0],
    { message: 'ranking/rank invariants violated (T2.01 §6.2)' },
  );
export type PlanResponse = z.infer<typeof PlanResponseSchema>;

export const GeocodeResponseSchema = z.object({
  results: z.array(z.object({ label: z.string(), lat: num, lon: num })),
});
export type Place = z.infer<typeof GeocodeResponseSchema>['results'][number];

export interface PlanRequest {
  origin: { lat: number; lon: number; label?: string };
  destination: { lat: number; lon: number; label?: string };
  departure_time: string;
  cargo_weight_lb: number;
  checkpoint_spacing_mi: 10 | 25 | 50;
}
