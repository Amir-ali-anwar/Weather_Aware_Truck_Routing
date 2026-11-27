import { env } from '@/config/env';
import { ApiError } from './errors';

export interface RequestOptions {
  method?: 'GET' | 'POST';
  query?: Record<string, string | number>;
  body?: unknown;
  signal?: AbortSignal;
}

interface ErrorEnvelope {
  error: { code: string; message: string; details?: Record<string, unknown>; request_id?: string };
}

function isEnvelope(x: unknown): x is ErrorEnvelope {
  if (typeof x !== 'object' || x === null || !('error' in x)) return false;
  const e = (x as { error: unknown }).error;
  return typeof e === 'object' && e !== null && typeof (e as { code?: unknown }).code === 'string';
}

/** The only place that calls fetch (FA-3). Abort errors are re-thrown unchanged. */
export async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const url = new URL(env.apiBaseUrl + path);
  for (const [k, v] of Object.entries(opts.query ?? {})) url.searchParams.set(k, String(v));

  let res: Response;
  try {
    res = await fetch(url, {
      method: opts.method ?? 'GET',
      headers: { Accept: 'application/json', ...(opts.body !== undefined ? { 'Content-Type': 'application/json' } : {}) },
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      signal: opts.signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e;
    throw new ApiError({ status: null, code: 'NETWORK_ERROR', message: 'Cannot reach the server. Check your connection.' });
  }

  const requestId = res.headers.get('X-Request-ID') ?? undefined;
  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }

  if (!res.ok) {
    if (isEnvelope(data)) {
      throw new ApiError({
        status: res.status,
        code: data.error.code,
        message: data.error.message,
        details: data.error.details ?? {},
        requestId: data.error.request_id ?? requestId,
      });
    }
    throw new ApiError({ status: res.status, code: 'UNKNOWN_ERROR', message: 'Unexpected server response.', requestId });
  }
  return data as T;
}
