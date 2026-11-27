import { z } from 'zod';

/** Reads and validates the two public build-time variables (FA-17). No secrets live here. */
const EnvSchema = z.object({
  VITE_API_BASE_URL: z.string().url(),
  VITE_MAPBOX_ACCESS_TOKEN: z.string().min(1).optional(),
});

export interface AppEnv {
  apiBaseUrl: string;
  /** Restricted public token for map tiles; `undefined` → map shows "Map unavailable". */
  mapboxToken: string | undefined;
}

export type EnvResult = { ok: true; env: AppEnv } | { ok: false; problem: string };

export function readEnv(raw: Record<string, unknown> = import.meta.env): EnvResult {
  const parsed = EnvSchema.safeParse({
    VITE_API_BASE_URL: raw.VITE_API_BASE_URL,
    VITE_MAPBOX_ACCESS_TOKEN: raw.VITE_MAPBOX_ACCESS_TOKEN || undefined,
  });
  if (!parsed.success) {
    return { ok: false, problem: 'VITE_API_BASE_URL is missing or not a valid URL.' };
  }
  return {
    ok: true,
    env: {
      apiBaseUrl: parsed.data.VITE_API_BASE_URL.replace(/\/+$/, ''),
      mapboxToken: parsed.data.VITE_MAPBOX_ACCESS_TOKEN,
    },
  };
}

const result = readEnv();
export const envResult = result;
export const env: AppEnv = result.ok ? result.env : { apiBaseUrl: '', mapboxToken: undefined };
