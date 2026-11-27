import { describe, expect, it } from 'vitest';
import fixture from '@/test/fixtures/plan-chicago-denver.json';
import { PlanResponseSchema } from '@/api/types';
import { routeSummaryLines } from './format';
import { boundsOf, checkpointsToFeatures, decodePolyline6 } from './geojson';

const plan = PlanResponseSchema.parse(fixture);

describe('geojson helpers', () => {
  it('decodes backend precision-6 polylines in lon/lat order', () => {
    const coords = decodePolyline6(plan.routes[0]!.geometry);
    const [lon, lat] = coords[0]!;
    expect(lat).toBeCloseTo(41.878, 2);
    expect(lon).toBeCloseTo(-87.63, 2);
    const [lonEnd, latEnd] = coords[coords.length - 1]!;
    expect(latEnd).toBeCloseTo(39.738, 2);
    expect(lonEnd).toBeCloseTo(-104.99, 2);
  });

  it('bounds contain origin and destination', () => {
    const [[minLon, minLat], [maxLon, maxLat]] = boundsOf(plan);
    expect(minLon).toBeLessThan(-104.9);
    expect(maxLon).toBeGreaterThan(-87.7);
    expect(minLat).toBeLessThan(39.8);
    expect(maxLat).toBeGreaterThan(41.8);
  });

  it('checkpoint features include ALL routes, selected ones flagged and drawn last', () => {
    const fc = checkpointsToFeatures(plan, 'r2');
    const total = plan.routes.reduce((n, r) => n + r.checkpoints.length, 0);
    expect(fc.features).toHaveLength(total);
    const ids = new Set(fc.features.map((f) => f.properties?.routeId));
    expect(ids).toEqual(new Set(plan.routes.map((r) => r.id)));
    const r2 = plan.routes.find((r) => r.id === 'r2')!.checkpoints.length;
    const tail = fc.features.slice(-r2);
    expect(tail.every((f) => f.properties?.routeId === 'r2' && f.properties?.selected === 1)).toBe(true);
    expect(fc.features.filter((f) => f.properties?.selected === 1)).toHaveLength(r2);
    expect(fc.features.every((f) => typeof f.properties?.cat === 'string')).toBe(true);
  });

  it('route summary tooltip shows rank/name, distance, duration, Severe/High miles', () => {
    const r = plan.routes[0]!;
    const t = routeSummaryLines(r);
    expect(t.title).toBe(`#${r.rank} ${r.name}`);
    expect(t.lines[0]).toContain('mi ·');
    expect(t.lines[0]).toMatch(/\d+ h \d{2} min|\d+ min/);
    expect(t.lines[1]).toBe(`Severe ${r.summary.severe_miles.toFixed(1)} mi · High ${r.summary.high_miles.toFixed(1)} mi`);
  });
});
