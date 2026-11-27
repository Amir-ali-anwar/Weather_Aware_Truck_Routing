import { QueryClientProvider, useQuery } from '@tanstack/react-query';
import { getHealth } from '@/api/endpoints';
import { MapPanel } from '@/features/map/MapPanel';
import { PlanResults } from '@/features/routes/PlanResults';
import { useTripPlan } from '@/features/routes/useTripPlan';
import { TripPlanForm } from '@/features/trip-planning/TripPlanForm';
import { queryClient } from './queryClient';

function BackendStatus() {
  const health = useQuery({ queryKey: ['health'], queryFn: ({ signal }) => getHealth(signal) });
  if (health.isPending) return <span className="text-slate-500">Connecting…</span>;
  if (health.isError) return <span className="text-red-700">Backend unavailable</span>;
  return <span className="text-emerald-700">● Online</span>;
}

function Sidebar() {
  const plan = useTripPlan();
  return (
    <aside className="flex w-full flex-col gap-4 overflow-y-auto border-slate-200 bg-slate-50 p-4 md:w-[400px] md:border-r">
      <TripPlanForm busy={plan.isFetching} />
      <PlanResults />
    </aside>
  );
}

function AppShell() {
  return (
    <div className="flex h-screen flex-col bg-white text-slate-900">
      <header className="flex items-center justify-between border-b border-slate-200 px-4 py-2">
        <h1 className="text-base font-semibold">Weather-Aware Truck Routing</h1>
        <p className="text-xs" role="status">
          <BackendStatus />
        </p>
      </header>
      <main className="flex flex-1 flex-col overflow-hidden md:flex-row">
        <Sidebar />
        <MapPanel />
      </main>
    </div>
  );
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AppShell />
    </QueryClientProvider>
  );
}
