import { isApiError } from '@/api/errors';
import { formatLocalTime } from '@/lib/format';
import { useUiStore } from '@/store/uiStore';
import { HOURS, timelineAvailable } from './heatmap';
import { useHeatmap } from './useHeatmap';

/** Forecast slider: hour 0 = departure (A-7). Changing it never calls the backend. */
export function ForecastTimeline() {
  const heatmap = useHeatmap();
  const hour = useUiStore((s) => s.forecastHour);
  const setHour = useUiStore((s) => s.setForecastHour);
  const show = useUiStore((s) => s.showHeatmap);
  const toggle = useUiStore((s) => s.toggleHeatmap);

  if (heatmap.fetchStatus === 'idle' && !heatmap.data && !heatmap.error) return null;
  if (heatmap.isPending) return <p className="text-xs text-slate-600">Loading weather heatmap…</p>;
  if (heatmap.isError) {
    const msg = isApiError(heatmap.error) ? heatmap.error.message : 'Heatmap unavailable.';
    return <p className="text-xs text-red-700">Heatmap: {msg}</p>;
  }
  const data = heatmap.data!;
  const enabled = timelineAvailable(data);
  const label = data.hours[hour];
  const beyond = data.forecast_horizon_utc !== null && label !== undefined && label > data.forecast_horizon_utc;

  return (
    <div className="flex flex-wrap items-center gap-3 text-xs">
      <label className="flex items-center gap-1">
        <input type="checkbox" checked={show} onChange={toggle} /> Weather grid
      </label>
      <label htmlFor="forecast-hour" className="font-medium">
        Forecast +{hour} h
      </label>
      <input
        id="forecast-hour"
        type="range"
        min={0}
        max={HOURS - 1}
        step={1}
        value={hour}
        disabled={!enabled || !show}
        onChange={(e) => setHour(Number(e.target.value))}
        aria-valuetext={label ? `${hour} hours after departure, ${formatLocalTime(label)}` : `${hour} hours`}
        className="w-48 accent-sky-700"
      />
      <span className="text-slate-600">{label ? formatLocalTime(label) : ''}</span>
      {beyond && <span className="text-amber-800">Beyond forecast: Weather Unavailable</span>}
      {!enabled && <span className="text-amber-800">Timeline unavailable for this response.</span>}
      <span className="text-slate-500">Grid {data.cell_size_deg}°</span>
    </div>
  );
}
