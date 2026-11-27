import { Layer, Source, useMap } from 'react-map-gl/mapbox';
import { useUiStore } from '@/store/uiStore';
import { fillColorForHour, timelineAvailable } from './heatmap';
import { useHeatmap } from './useHeatmap';

/** Grid cells with exact category colours (D-007 v2); hour change = paint swap only (FA-9). */
export function RiskGridLayer() {
  const heatmap = useHeatmap();
  const hour = useUiStore((s) => s.forecastHour);
  const show = useUiStore((s) => s.showHeatmap);
  const { current: map } = useMap();
  if (!heatmap.data || !show || !timelineAvailable(heatmap.data)) return null;
  return (
    <Source id="risk-grid" type="geojson" data={heatmap.data.grid as GeoJSON.FeatureCollection}>
      <Layer
        id="risk-grid-fill"
        type="fill"
        // Keep the grid under the route lines when they exist (heatmap loads after the plan).
        beforeId={map?.getLayer('routes-unselected') ? 'routes-unselected' : undefined}
        paint={{ 'fill-color': fillColorForHour(hour) as never, 'fill-opacity': 0.38 }}
      />
    </Source>
  );
}
