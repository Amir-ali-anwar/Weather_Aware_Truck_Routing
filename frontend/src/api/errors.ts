/** Error codes from the contract (T2.01 §8.2). No new backend codes are invented here. */
export type BackendErrorCode =
  | 'VALIDATION_ERROR'
  | 'SAME_LOCATION'
  | 'NO_TRUCK_ROUTE'
  | 'NO_TRUCK_VALID_ROUTE'
  | 'HEATMAP_AREA_TOO_LARGE'
  | 'RATE_LIMITED'
  | 'ROUTE_TIMING_UNAVAILABLE'
  | 'ROUTING_PROVIDER_UNAVAILABLE'
  | 'GEOCODING_PROVIDER_UNAVAILABLE'
  | 'WEATHER_PROVIDER_UNAVAILABLE'
  | 'INTERNAL_ERROR';

/** Client-only codes (FIA-10). */
export type ClientErrorCode = 'NETWORK_ERROR' | 'UNKNOWN_ERROR' | 'INVALID_RESPONSE';

export class ApiError extends Error {
  readonly status: number | null;
  readonly code: BackendErrorCode | ClientErrorCode | (string & {});
  readonly details: Record<string, unknown>;
  readonly requestId: string | undefined;

  constructor(args: {
    status: number | null;
    code: ApiError['code'];
    message: string;
    details?: Record<string, unknown>;
    requestId?: string;
  }) {
    super(args.message);
    this.name = 'ApiError';
    this.status = args.status;
    this.code = args.code;
    this.details = args.details ?? {};
    this.requestId = args.requestId;
  }
}

export function isApiError(e: unknown): e is ApiError {
  return e instanceof ApiError;
}
