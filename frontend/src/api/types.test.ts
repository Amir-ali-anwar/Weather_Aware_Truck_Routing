import { describe, expect, it } from 'vitest';
import fixture from '@/test/fixtures/plan-chicago-denver.json';
import { orderedRoutes } from '@/features/routes/useTripPlan';
import { PlanResponseSchema } from './types';

describe('PlanResponseSchema', () => {
  it('accepts a real backend response (contract v1)', () => {
    const r = PlanResponseSchema.safeParse(fixture);
    expect(r.success).toBe(true);
  });

  it('rejects a response whose ranks contradict the ranking', () => {
    const bad = structuredClone(fixture);
    bad.routes[0]!.rank = 3;
    expect(PlanResponseSchema.safeParse(bad).success).toBe(false);
  });

  it('orders routes by recommendation ranking, not array order', () => {
    const plan = PlanResponseSchema.parse(fixture);
    expect(orderedRoutes(plan).map((r) => r.id)).toEqual(plan.recommendation.ranking);
  });
});
