import { describe, expect, it } from 'vitest';
import { readEnv } from './env';

describe('readEnv', () => {
  it('requires a valid API base URL and trims trailing slashes', () => {
    const r = readEnv({ VITE_API_BASE_URL: 'http://localhost:8000/api/v1/' });
    expect(r).toEqual({ ok: true, env: { apiBaseUrl: 'http://localhost:8000/api/v1', mapboxToken: undefined } });
  });

  it('reports a missing API URL', () => {
    expect(readEnv({}).ok).toBe(false);
  });
});
