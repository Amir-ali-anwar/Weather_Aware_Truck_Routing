import { Suspense, lazy } from 'react';
import { env } from '@/config/env';
import { ForecastTimeline } from '@/features/heatmap/ForecastTimeline';
import { RiskGridLayer } from '@/features/heatmap/RiskGridLayer';
import { RiskLegend } from '@/features/routes/PlanResults';
import { effectiveSelectedRoute, useTripPlan } from '@/features/routes/useTripPlan';
import { useUiStore } from '@/store/uiStore';

const MapView = lazy(() => import('./MapView')); // FA-7: map code in its own chunk

export function MapPanel() {
  const plan = useTripPlan();
  const selectedId = useUiStore((s) => s.selectedRouteId);
  const selected = plan.data ? effectiveSelectedRoute(plan.data, selectedId).id : null;

  return (
    <section className="relative flex min-h-[55vh] flex-1 flex-col bg-slate-200" aria-label="Map">
      <div className="relative flex-1">
        {env.mapboxToken ? (
          <Suspense fallback={<p className="p-4 text-sm text-slate-600">Loading map…</p>}>
            <MapView plan={plan.data} selectedId={selected}>
              <RiskGridLayer />
            </MapView>
          </Suspense>
        ) : (
          <div className="flex h-full items-center justify-center p-6 text-center text-sm text-slate-600">
            Map unavailable: no public Mapbox token is configured (VITE_MAPBOX_ACCESS_TOKEN). Route results stay
            usable in the panel.
          </div>
        )}
      </div>
      <div className="space-y-2 border-t border-slate-300 bg-white px-4 py-2">
        <ForecastTimeline />
        <RiskLegend />
      </div>
    </section>
  );
}
