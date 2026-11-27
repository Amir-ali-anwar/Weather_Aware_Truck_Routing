import { QueryClient } from '@tanstack/react-query';

/** FIA-4 defaults: no automatic retries, no refetch on focus. */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 0, refetchOnWindowFocus: false, staleTime: 5 * 60_000 },
    mutations: { retry: 0 },
  },
});
