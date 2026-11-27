import type { Notice, PlanResponse, Route } from '@/api/types';
import { isApiError } from '@/api/errors';
import { formatDuration, formatLocalTime, formatMiles, formatPct } from '@/lib/format';
import { RISK_ORDER, RISK_STYLE } from '@/lib/riskStyles';
import { useUiStore } from '@/store/uiStore';
import { effectiveSelectedRoute, orderedRoutes, useTripPlan } from './useTripPlan';

const ERROR_TEXT: Record<string, string> = {
  SAME_LOCATION: 'Origin and destination are the same place. Pick two different locations.',
  NO_TRUCK_ROUTE: 'No truck route exists between these locations.',
  NO_TRUCK_VALID_ROUTE: "Every route found breaks a truck restriction for this vehicle's weight or size.",
  ROUTE_TIMING_UNAVAILABLE: 'Route timing could not be verified, so no route can be shown. Try again.',
  ROUTING_PROVIDER_UNAVAILABLE: 'The truck routing service is unavailable right now. Try again later.',
  RATE_LIMITED: 'Too many requests. Please wait a moment and try again.',
  NETWORK_ERROR: 'Cannot reach the server. Check your connection.',
};

export function NoticeList({ notices }: { notices: Notice[] }) {
  if (!notices.length) return null;
  return (
    <ul className="space-y-1" aria-label="Notices">
      {notices.map((n, i) => (
        <li
          key={`${n.code}-${i}`}
          className={`rounded-md px-3 py-2 text-xs ${
            n.severity === 'warning' ? 'bg-amber-50 text-amber-900' : 'bg-sky-50 text-sky-900'
          }`}
        >
          {n.message}
        </li>
      ))}
    </ul>
  );
}

function RecommendationBanner({ plan }: { plan: PlanResponse }) {
  const rec = plan.recommendation;
  const best = plan.routes.find((r) => r.id === rec.route_id)!;
  if (rec.status === 'no_safe_route') {
    return (
      <div role="alert" className="rounded-md bg-purple-100 p-3 text-sm text-purple-950">
        <p className="font-semibold">No route is safe at this departure time.</p>
        <p>
          {best.name} has the lowest known risk but still has No-Travel miles. Consider a different departure.
        </p>
      </div>
    );
  }
  if (rec.status === 'provisional') {
    return (
      <div role="status" className="rounded-md bg-amber-100 p-3 text-sm text-amber-950">
        <p className="font-semibold">Provisional: {best.name} has the lowest known risk.</p>
        <p>Weather data is incomplete, so risk metrics are preliminary. {rec.reason}</p>
      </div>
    );
  }
  return (
    <div role="status" className="rounded-md bg-emerald-50 p-3 text-sm text-emerald-950">
      <p className="font-semibold">Recommended: {best.name}</p>
      <p>{rec.reason}</p>
    </div>
  );
}

function RiskBar({ route }: { route: Route }) {
  const s = route.summary;
  const parts = [
    ...(['low', 'moderate', 'high', 'severe', 'no_travel'] as const).map((k) => ({ k, mi: s.miles_by_level[k] })),
    { k: 'unavailable' as const, mi: s.unavailable_miles },
  ].filter((p) => p.mi > 0);
  const total = parts.reduce((a, p) => a + p.mi, 0) || 1;
  return (
    <div className="flex h-2.5 w-full overflow-hidden rounded-full bg-slate-200" aria-hidden="true">
      {parts.map((p) => (
        <div key={p.k} style={{ width: `${(100 * p.mi) / total}%`, background: RISK_STYLE[p.k].color }} />
      ))}
    </div>
  );
}

function RouteCard({ route, selected, recommended, onSelect }: {
  route: Route;
  selected: boolean;
  recommended: boolean;
  onSelect: () => void;
}) {
  const s = route.summary;
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={selected}
      className={`w-full rounded-lg border p-3 text-left text-sm transition ${
        selected ? 'border-sky-600 ring-2 ring-sky-200' : 'border-slate-200 hover:border-slate-400'
      } bg-white`}
    >
      <div className="flex items-baseline justify-between gap-2">
        <p className="font-semibold">
          #{route.rank} {route.name}
          {recommended && <span className="ml-2 rounded bg-emerald-100 px-1.5 py-0.5 text-xs text-emerald-800">Best</span>}
        </p>
        <p className="text-slate-600">{formatDuration(route.duration_s)}</p>
      </div>
      <p className="text-xs text-slate-500">
        {route.label ?? 'Truck route'} · {formatMiles(route.distance_mi)} · arrives {formatLocalTime(route.arrival_time_utc)}
      </p>
      <div className="mt-2">
        <RiskBar route={route} />
      </div>
      <dl className="mt-2 grid grid-cols-4 gap-1 text-xs">
        <div>
          <dt className="text-slate-500">No Travel</dt>
          <dd className="font-medium">{s.no_travel_miles.toFixed(1)} mi</dd>
        </div>
        <div>
          <dt className="text-slate-500">Severe</dt>
          <dd className="font-medium">{s.severe_miles.toFixed(1)} mi</dd>
        </div>
        <div>
          <dt className="text-slate-500">High</dt>
          <dd className="font-medium">{s.high_miles.toFixed(1)} mi</dd>
        </div>
        <div>
          <dt className="text-slate-500">Avg risk</dt>
          <dd className="font-medium">{s.average_risk === null ? '—' : s.average_risk.toFixed(2)}</dd>
        </div>
      </dl>
      <p className={`mt-1 text-xs ${s.coverage_pct < 100 ? 'text-amber-800' : 'text-slate-500'}`}>
        Weather coverage {formatPct(s.coverage_pct)}
        {s.metrics_preliminary && ' · ⚠ metrics preliminary'}
        {s.incomplete_miles > 0 && ` · ${s.incomplete_miles.toFixed(1)} mi incomplete`}
        {s.unavailable_miles > 0 && ` · ${s.unavailable_miles.toFixed(1)} mi unavailable`}
      </p>
    </button>
  );
}

export function RiskLegend() {
  return (
    <ul className="flex flex-wrap gap-x-3 gap-y-1 text-xs" aria-label="Risk legend">
      {RISK_ORDER.map((k) => (
        <li key={k} className="flex items-center gap-1">
          <span className="inline-block h-3 w-3 rounded-sm" style={{ background: RISK_STYLE[k].color }} />
          {RISK_STYLE[k].label}
        </li>
      ))}
    </ul>
  );
}

export function PlanResults() {
  const plan = useTripPlan();
  const selectedId = useUiStore((s) => s.selectedRouteId);
  const selectRoute = useUiStore((s) => s.selectRoute);

  if (plan.fetchStatus === 'idle' && !plan.data && !plan.error) {
    return <p className="text-sm text-slate-500">Enter a trip to compare up to three truck routes.</p>;
  }
  if (plan.isPending) {
    return (
      <p role="status" className="text-sm text-slate-600">
        Planning truck routes and checking the weather along each one…
      </p>
    );
  }
  if (plan.isError) {
    const err = plan.error;
    let text = 'Something went wrong. Please try again.';
    let fields: string[] = [];
    if (isApiError(err)) {
      text = ERROR_TEXT[err.code] ?? err.message;
      const f = (err.details as { fields?: Record<string, string[]> }).fields;
      if (f) fields = Object.entries(f).map(([k, v]) => `${k === '_' ? '' : `${k}: `}${v.join(' ')}`);
    }
    return (
      <div role="alert" className="rounded-md bg-red-50 p-3 text-sm text-red-900">
        <p>{text}</p>
        {fields.length > 0 && (
          <ul className="mt-1 list-disc pl-5 text-xs">
            {fields.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
        )}
      </div>
    );
  }
  const data = plan.data!;
  const selected = effectiveSelectedRoute(data, selectedId);
  return (
    <section className="space-y-3" aria-label="Route comparison">
      <RecommendationBanner plan={data} />
      <NoticeList notices={data.notices} />
      <div className="space-y-2">
        {orderedRoutes(data).map((r) => (
          <RouteCard
            key={r.id}
            route={r}
            selected={r.id === selected.id}
            recommended={r.id === data.recommendation.route_id}
            onSelect={() => selectRoute(r.id)}
          />
        ))}
      </div>
      <p className="text-xs text-slate-500">{data.vehicle.assumptions_note}</p>
    </section>
  );
}
