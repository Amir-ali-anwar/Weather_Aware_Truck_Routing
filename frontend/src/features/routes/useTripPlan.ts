import { useQuery } from '@tanstack/react-query';
import { planTrip } from '@/api/endpoints';
import { queryKeys } from '@/api/queryKeys';
import type { PlanResponse, Route } from '@/api/types';
import { useUiStore } from '@/store/uiStore';

export function useTripPlan() {
  const req = useUiStore((s) => s.submittedRequest);
  return useQuery({
    queryKey: req ? queryKeys.plan(req) : ['plan', null],
    queryFn: ({ signal }) => planTrip(req!, signal),
    enabled: req !== null,
    retry: 0,
    staleTime: 5 * 60_000,
    gcTime: 30 * 60_000,
  });
}

/** Routes in recommendation order (never array order, T2.01 §6.2). */
export function orderedRoutes(plan: PlanResponse): Route[] {
  const byId = new Map(plan.routes.map((r) => [r.id, r]));
  return plan.recommendation.ranking.map((id) => byId.get(id)!).filter(Boolean);
}

export function effectiveSelectedRoute(plan: PlanResponse, selectedId: string | null): Route {
  return plan.routes.find((r) => r.id === selectedId) ?? plan.routes.find((r) => r.id === plan.recommendation.route_id)!;
}
