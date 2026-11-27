import type { Checkpoint } from '@/api/types';
import { formatLocalTime, formatRain, formatSnow, formatWind } from '@/lib/format';
import { RISK_STYLE, categoryOf } from '@/lib/riskStyles';

const MISSING_LABEL = { sustained_wind: 'sustained wind', rain: 'rain', snow: 'snow' } as const;

export function CheckpointPopupBody({ cp, routeName }: { cp: Checkpoint; routeName: string }) {
  const cat = categoryOf(cp.risk.level);
  const style = RISK_STYLE[cat];
  const w = cp.weather;
  const incomplete = cp.risk.weather_status === 'incomplete';
  return (
    <div className="w-60 text-xs text-slate-800">
      <p className="font-semibold">
        {routeName} · mile {cp.mile.toFixed(1)}
      </p>
      <p className="text-slate-500">ETA {formatLocalTime(cp.eta_utc)}</p>
      <p className="mt-1">
        <span className="rounded px-1.5 py-0.5 font-semibold" style={{ background: style.color, color: style.text }}>
          {cat === 'unavailable' ? style.label : incomplete ? `Known risk: ${style.label}` : style.label}
        </span>
      </p>
      {incomplete && (
        <p className="mt-1 text-amber-800">
          ⚠ Incomplete: {cp.risk.missing_variables.map((v) => MISSING_LABEL[v]).join(', ')} unavailable
        </p>
      )}
      {cat !== 'unavailable' && (
        <dl className="mt-1 grid grid-cols-2 gap-x-2">
          <dt className="text-slate-500">Sustained wind</dt>
          <dd>{formatWind(w.sustained_wind_mph)}</dd>
          <dt className="text-slate-500">Gusts (info)</dt>
          <dd>{formatWind(w.gust_mph)}</dd>
          <dt className="text-slate-500">Rain</dt>
          <dd>{formatRain(w.rain_in_per_hr)}</dd>
          <dt className="text-slate-500">Snow</dt>
          <dd>{formatSnow(w.snow_in_per_hr)}</dd>
        </dl>
      )}
      {cp.risk.reasons.length > 0 && (
        <ul className="mt-1 list-disc pl-4 text-slate-600">
          {cp.risk.reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
