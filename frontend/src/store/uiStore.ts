import { create } from 'zustand';
import type { PlanRequest } from '@/api/types';

/** UI state only (FA-6). Server data lives in TanStack Query, never here. */
interface UiState {
  submittedRequest: PlanRequest | null;
  selectedRouteId: string | null;
  activeCheckpoint: { routeId: string; index: number } | null;
  forecastHour: number;
  showHeatmap: boolean;
  submitPlan: (req: PlanRequest) => void;
  selectRoute: (id: string) => void;
  setActiveCheckpoint: (cp: { routeId: string; index: number } | null) => void;
  setForecastHour: (h: number) => void;
  toggleHeatmap: () => void;
}

export const useUiStore = create<UiState>((set) => ({
  submittedRequest: null,
  selectedRouteId: null,
  activeCheckpoint: null,
  forecastHour: 0,
  showHeatmap: true,
  submitPlan: (req) => set({ submittedRequest: req, selectedRouteId: null, activeCheckpoint: null, forecastHour: 0 }),
  selectRoute: (id) => set({ selectedRouteId: id, activeCheckpoint: null }),
  setActiveCheckpoint: (cp) => set({ activeCheckpoint: cp }),
  setForecastHour: (h) => set({ forecastHour: Math.max(0, Math.min(48, Math.round(h))) }),
  toggleHeatmap: () => set((s) => ({ showHeatmap: !s.showHeatmap })),
}));
