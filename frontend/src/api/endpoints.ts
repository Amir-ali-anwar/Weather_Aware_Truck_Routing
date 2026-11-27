import { z } from 'zod';
import { request } from './client';
import { ApiError } from './errors';
import { GeocodeResponseSchema, PlanResponseSchema, type Place, type PlanRequest, type PlanResponse } from './types';

const HealthSchema = z.object({ status: z.literal('ok') });
export type Health = z.infer<typeof HealthSchema>;

/** Validate a 2xx body; contract drift becomes INVALID_RESPONSE (FIA-2). */
export function parseOrThrow<T>(schema: z.ZodType<T>, data: unknown): T {
  const r = schema.safeParse(data);
  if (!r.success) {
    throw new ApiError({ status: 200, code: 'INVALID_RESPONSE', message: 'The server sent an unexpected response.' });
  }
  return r.data;
}

export async function getHealth(signal?: AbortSignal): Promise<Health> {
  return parseOrThrow(HealthSchema, await request<unknown>('/health', { signal }));
}

export async function geocode(q: string, limit: number, signal?: AbortSignal): Promise<Place[]> {
  const data = await request<unknown>('/geocode', { query: { q, limit }, signal });
  return parseOrThrow(GeocodeResponseSchema, data).results;
}

export async function planTrip(req: PlanRequest, signal?: AbortSignal): Promise<PlanResponse> {
  const data = await request<unknown>('/trips/plan', { method: 'POST', body: req, signal });
  return parseOrThrow(PlanResponseSchema, data);
}
