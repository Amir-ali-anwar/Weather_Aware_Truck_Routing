/** Display formatting only (the backend is authoritative for all numbers). */

/** Truncate (never round up) so a displayed value can't look like it's in a higher band (OD-3). */
function truncate(value: number, decimals: number): string {
  const f = 10 ** decimals;
  const t = Math.trunc(value * f + 1e-9) / f;
  return t.toFixed(decimals);
}

export function formatWind(mph: number | null): string {
  return mph === null ? '—' : `${truncate(mph, 1)} mph`;
}

export function formatRain(inPerHr: number | null): string {
  if (inPerHr === null) return '—';
  if (inPerHr > 1.0) return '> 1.00 in/hr'; // No-Travel open interval
  return `${truncate(inPerHr, 2)} in/hr`;
}

export function formatSnow(inPerHr: number | null): string {
  if (inPerHr === null) return '—';
  if (inPerHr > 3.0) return '> 3.0 in/hr';
  return `${truncate(inPerHr, 2)} in/hr`;
}

export function formatMiles(mi: number): string {
  return `${mi.toLocaleString('en-US', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} mi`;
}

export function formatDuration(seconds: number): string {
  const totalMin = Math.round(seconds / 60);
  const h = Math.floor(totalMin / 60);
  const m = totalMin % 60;
  return h > 0 ? `${h} h ${m.toString().padStart(2, '0')} min` : `${m} min`;
}

export function formatPct(pct: number): string {
  return `${pct.toFixed(1)}%`;
}

/** UTC ISO → local display with time-zone label. */
export function formatLocalTime(isoUtc: string): string {
  return new Date(isoUtc).toLocaleString(undefined, {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZoneName: 'short',
  });
}

/** `<input type="datetime-local">` value (local wall time) → ISO-8601 with the local offset. */
export function localInputToIsoWithOffset(value: string): string {
  const d = new Date(value);
  const offsetMin = -d.getTimezoneOffset();
  const sign = offsetMin >= 0 ? '+' : '-';
  const abs = Math.abs(offsetMin);
  const pad = (n: number) => n.toString().padStart(2, '0');
  const base =
    `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}` +
    `T${pad(d.getHours())}:${pad(d.getMinutes())}:00`;
  return `${base}${sign}${pad(Math.floor(abs / 60))}:${pad(abs % 60)}`;
}

/** Date → `datetime-local` input value. */
export function toLocalInputValue(d: Date): string {
  const pad = (n: number) => n.toString().padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** "41.88, -87.63" → coordinates (manual entry fallback). */
export function parseCoordinates(text: string): { lat: number; lon: number } | null {
  const m = text.trim().match(/^(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)$/);
  if (!m) return null;
  const lat = Number(m[1]);
  const lon = Number(m[2]);
  if (lat < -90 || lat > 90 || lon < -180 || lon > 180) return null;
  return { lat, lon };
}

/** Compact route summary for the map tooltip (the route cards stay the full summaries). */
export function routeSummaryLines(route: {
  rank: number;
  name: string;
  distance_mi: number;
  duration_s: number;
  summary: { severe_miles: number; high_miles: number };
}): { title: string; lines: string[] } {
  return {
    title: `#${route.rank} ${route.name}`,
    lines: [
      `${formatMiles(route.distance_mi)} · ${formatDuration(route.duration_s)}`,
      `Severe ${route.summary.severe_miles.toFixed(1)} mi · High ${route.summary.high_miles.toFixed(1)} mi`,
    ],
  };
}
