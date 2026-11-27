import polyline from '@mapbox/polyline';
import type { FeatureCollection, LineString, Point } from 'geojson';
import type { PlanResponse } from '@/api/types';
import { categoryOf } from './riskStyles';

/** Decode the contract's precision-6 polyline (lat/lon order) into GeoJSON [lon, lat]. */
export function decodePolyline6(encoded: string): [number, number][] {
  return polyline.decode(encoded, 6).map(([lat, lon]) => [lon, lat]);
}

export function routesToFeatures(plan: PlanResponse, selectedId: string): FeatureCollection<LineString> {
  return {
    type: 'FeatureCollection',
    features: plan.routes.map((r) => ({
      type: 'Feature',
      properties: { id: r.id, selected: r.id === selectedId ? 1 : 0, rank: r.rank },
      geometry: { type: 'LineString', coordinates: decodePolyline6(r.geometry) },
    })),
  };
}

/**
 * Checkpoints of ALL routes. `selected` = 1 for the selected route (prominent), 0 for the
 * alternatives (subdued). Selected features come last so they draw on top.
 */
export function checkpointsToFeatures(plan: PlanResponse, selectedId: string): FeatureCollection<Point> {
  const ordered = [...plan.routes].sort((a, b) => Number(a.id === selectedId) - Number(b.id === selectedId));
  return {
    type: 'FeatureCollection',
    features: ordered.flatMap((route) =>
      route.checkpoints.map((c) => ({
        type: 'Feature' as const,
        properties: {
          routeId: route.id,
          index: c.index,
          selected: route.id === selectedId ? 1 : 0,
          cat: categoryOf(c.risk.level),
          incomplete: c.risk.weather_status === 'incomplete' ? 1 : 0,
        },
        geometry: { type: 'Point' as const, coordinates: [c.lon, c.lat] },
      })),
    ),
  };
}

export function boundsOf(plan: PlanResponse): [[number, number], [number, number]] {
  let minLon = Infinity, minLat = Infinity, maxLon = -Infinity, maxLat = -Infinity;
  for (const r of plan.routes) {
    for (const [lon, lat] of decodePolyline6(r.geometry)) {
      minLon = Math.min(minLon, lon);
      maxLon = Math.max(maxLon, lon);
      minLat = Math.min(minLat, lat);
      maxLat = Math.max(maxLat, lat);
    }
  }
  return [
    [minLon, minLat],
    [maxLon, maxLat],
  ];
}
