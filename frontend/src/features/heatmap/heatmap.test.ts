import { describe, expect, it } from 'vitest';
import fixture from '@/test/fixtures/heatmap-chicago-denver.json';
import { RISK_STYLE } from '@/lib/riskStyles';
import { HeatmapResponseSchema, fillColorForHour, timelineAvailable } from './heatmap';

describe('heatmap', () => {
  const data = HeatmapResponseSchema.parse(fixture);

  it('accepts a real backend heatmap with all 49 frames', () => {
    expect(data.hours).toHaveLength(49);
    expect(timelineAvailable(data)).toBe(true);
  });

  it('disables the timeline if any r/c key is missing (no client substitute)', () => {
    const bad = structuredClone(data);
    delete bad.grid.features[0]!.properties.c17;
    expect(timelineAvailable(bad)).toBe(false);
  });

  it('colours from backend r{h} only; unknown/-1 is Weather Unavailable grey', () => {
    const expr = fillColorForHour(12);
    expect(expr.slice(0, 2)).toEqual(['match', ['get', 'r12']]);
    expect(expr[expr.length - 1]).toBe(RISK_STYLE.unavailable.color);
    expect(expr).toContain(RISK_STYLE.no_travel.color);
  });
});
