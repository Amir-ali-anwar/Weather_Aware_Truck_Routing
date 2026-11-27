import 'mapbox-gl/dist/mapbox-gl.css';
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import Map, { Layer, Marker, Popup, Source, type MapMouseEvent, type MapRef } from 'react-map-gl/mapbox';
import type { PlanResponse } from '@/api/types';
import { env } from '@/config/env';
import { routeSummaryLines } from '@/lib/format';
import { boundsOf, checkpointsToFeatures, routesToFeatures } from '@/lib/geojson';
import { RISK_ORDER, RISK_STYLE } from '@/lib/riskStyles';
import { useUiStore } from '@/store/uiStore';
import { CheckpointPopupBody } from './CheckpointPopup';

const CAT_COLOR: unknown[] = ['match', ['get', 'cat'], ...RISK_ORDER.flatMap((k) => [k, RISK_STYLE[k].color]), '#9ca3af'];
const CHECKPOINT_LAYERS = ['checkpoints-other', 'checkpoints-selected'];
const ROUTE_HIT_LAYER = 'routes-hit';

interface RouteTip {
  routeId: string;
  lon: number;
  lat: number;
  pinned: boolean;
}

export default function MapView({
  plan,
  selectedId,
  children,
}: {
  plan: PlanResponse | undefined;
  selectedId: string | null;
  children?: ReactNode;
}) {
  const mapRef = useRef<MapRef>(null);
  const active = useUiStore((s) => s.activeCheckpoint);
  const setActive = useUiStore((s) => s.setActiveCheckpoint);
  const selectRoute = useUiStore((s) => s.selectRoute);
  const [tip, setTip] = useState<RouteTip | null>(null);

  const routes = useMemo(() => (plan && selectedId ? routesToFeatures(plan, selectedId) : null), [plan, selectedId]);
  const checkpoints = useMemo(
    () => (plan && selectedId ? checkpointsToFeatures(plan, selectedId) : null),
    [plan, selectedId],
  );

  useEffect(() => {
    setTip(null);
    if (plan && mapRef.current) mapRef.current.fitBounds(boundsOf(plan), { padding: 48, duration: 600 });
  }, [plan]);

  const onClick = (e: MapMouseEvent) => {
    const cp = e.features?.find((f) => CHECKPOINT_LAYERS.includes(f.layer?.id ?? ''));
    if (cp?.properties && typeof cp.properties.index === 'number') {
      setTip(null);
      setActive({ routeId: String(cp.properties.routeId), index: cp.properties.index });
      return;
    }
    const line = e.features?.find((f) => f.layer?.id === ROUTE_HIT_LAYER);
    if (line?.properties?.id) {
      const routeId = String(line.properties.id);
      setActive(null);
      selectRoute(routeId);
      setTip({ routeId, lon: e.lngLat.lng, lat: e.lngLat.lat, pinned: true });
      return;
    }
    setActive(null);
    setTip(null);
  };

  const onMouseMove = (e: MapMouseEvent) => {
    if (tip?.pinned) return;
    const overCheckpoint = e.features?.some((f) => CHECKPOINT_LAYERS.includes(f.layer?.id ?? ''));
    const line = e.features?.find((f) => f.layer?.id === ROUTE_HIT_LAYER);
    if (!overCheckpoint && line?.properties?.id) {
      setTip({ routeId: String(line.properties.id), lon: e.lngLat.lng, lat: e.lngLat.lat, pinned: false });
    } else if (tip) {
      setTip(null);
    }
  };

  const activeRoute = plan?.routes.find((r) => r.id === active?.routeId);
  const activeCp = activeRoute?.checkpoints.find((c) => c.index === active?.index);
  const tipRoute = plan?.routes.find((r) => r.id === tip?.routeId);
  const tipText = tipRoute ? routeSummaryLines(tipRoute) : null;

  return (
    <Map
      ref={mapRef}
      mapboxAccessToken={env.mapboxToken}
      initialViewState={{ longitude: -98.5, latitude: 39.5, zoom: 3.4 }}
      mapStyle="mapbox://styles/mapbox/light-v11"
      style={{ width: '100%', height: '100%' }}
      interactiveLayerIds={[ROUTE_HIT_LAYER, ...CHECKPOINT_LAYERS]}
      onClick={onClick}
      onMouseMove={onMouseMove}
      onMouseLeave={() => !tip?.pinned && setTip(null)}
      cursor={tip && !tip.pinned ? 'pointer' : 'auto'}
    >
      {children}
      {routes && (
        <Source id="routes" type="geojson" data={routes}>
          <Layer
            id="routes-unselected"
            type="line"
            filter={['==', ['get', 'selected'], 0]}
            paint={{ 'line-color': '#64748b', 'line-width': 3, 'line-opacity': 0.6 }}
            layout={{ 'line-join': 'round', 'line-cap': 'round' }}
          />
          <Layer
            id="routes-selected"
            type="line"
            filter={['==', ['get', 'selected'], 1]}
            paint={{ 'line-color': '#0369a1', 'line-width': 5 }}
            layout={{ 'line-join': 'round', 'line-cap': 'round' }}
          />
          {/* Invisible, wider line so routes are easy to hover/click */}
          <Layer id={ROUTE_HIT_LAYER} type="line" paint={{ 'line-color': '#000000', 'line-width': 14, 'line-opacity': 0 }} />
        </Source>
      )}
      {checkpoints && (
        <Source id="checkpoints" type="geojson" data={checkpoints}>
          <Layer
            id="checkpoints-other"
            type="circle"
            filter={['==', ['get', 'selected'], 0]}
            paint={{
              'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 2.5, 8, 5],
              'circle-color': CAT_COLOR as never,
              'circle-opacity': 0.45,
              'circle-stroke-color': '#ffffff',
              'circle-stroke-width': 0.8,
              'circle-stroke-opacity': 0.45,
            }}
          />
          <Layer
            id="checkpoints-selected"
            type="circle"
            filter={['==', ['get', 'selected'], 1]}
            paint={{
              'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 3.5, 8, 7],
              'circle-color': CAT_COLOR as never,
              'circle-stroke-color': ['case', ['==', ['get', 'incomplete'], 1], '#b45309', '#ffffff'],
              'circle-stroke-width': ['case', ['==', ['get', 'incomplete'], 1], 2.5, 1.2],
            }}
          />
        </Source>
      )}
      {plan && (
        <>
          <Marker longitude={plan.request.origin.lon} latitude={plan.request.origin.lat} color="#0f172a" />
          <Marker longitude={plan.request.destination.lon} latitude={plan.request.destination.lat} color="#be123c" />
        </>
      )}
      {tip && tipText && !activeCp && (
        <Popup
          longitude={tip.lon}
          latitude={tip.lat}
          closeButton={tip.pinned}
          closeOnClick={false}
          onClose={() => setTip(null)}
          offset={10}
          maxWidth="240px"
        >
          <div className="text-xs text-slate-800">
            <p className="font-semibold">{tipText.title}</p>
            {tipText.lines.map((l) => (
              <p key={l}>{l}</p>
            ))}
          </div>
        </Popup>
      )}
      {activeCp && activeRoute && (
        <Popup
          longitude={activeCp.lon}
          latitude={activeCp.lat}
          onClose={() => setActive(null)}
          closeOnClick={false}
          maxWidth="280px"
        >
          <CheckpointPopupBody cp={activeCp} routeName={activeRoute.name} />
        </Popup>
      )}
    </Map>
  );
}
