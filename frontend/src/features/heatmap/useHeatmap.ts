import { useQuery } from '@tanstack/react-query';
import { request } from '@/api/client';
import { parseOrThrow } from '@/api/endpoints';
import { queryKeys } from '@/api/queryKeys';
import { useTripPlan } from '@/features/routes/useTripPlan';
import { useUiStore } from '@/store/uiStore';
import { HeatmapResponseSchema, heatmapBody } from './heatmap';

/** Dependent query (FA-5): runs once per plan; the slider never refetches. */
export function useHeatmap() {
  const req = useUiStore((s) => s.submittedRequest);
  const plan = useTripPlan().data;
  const routeIds = plan?.routes.map((r) => r.id) ?? [];
  return useQuery({
    queryKey: req ? queryKeys.heatmap(req, routeIds) : ['heatmap', null],
    queryFn: async ({ signal }) =>
      parseOrThrow(
        HeatmapResponseSchema,
        await request<unknown>('/trips/heatmap', { method: 'POST', body: heatmapBody(req!, plan!), signal }),
      ),
    enabled: !!req && !!plan && plan.routes.length > 0,
    retry: 0,
    staleTime: 5 * 60_000,
  });
}
