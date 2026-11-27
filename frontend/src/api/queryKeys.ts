import type { PlanRequest } from './types';

export const queryKeys = {
  geocode: (q: string) => ['geocode', q.trim().toLowerCase()] as const,
  plan: (req: PlanRequest) => ['plan', req] as const,
  heatmap: (req: PlanRequest, routeIds: string[]) => ['heatmap', req, routeIds] as const,
};
