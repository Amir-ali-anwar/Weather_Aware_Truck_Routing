import type { RiskLevel } from '@/api/types';

/** Six display categories (A-14). Weather Unavailable is never shown as Low. */
export type RiskCategory = RiskLevel | 'unavailable';

export const RISK_STYLE: Record<RiskCategory, { label: string; color: string; text: string }> = {
  low: { label: 'Low', color: '#16a34a', text: '#ffffff' },
  moderate: { label: 'Moderate', color: '#eab308', text: '#1f2937' },
  high: { label: 'High', color: '#f97316', text: '#1f2937' },
  severe: { label: 'Severe', color: '#dc2626', text: '#ffffff' },
  no_travel: { label: 'No Travel', color: '#581c87', text: '#ffffff' },
  unavailable: { label: 'Weather Unavailable', color: '#9ca3af', text: '#1f2937' },
};

export const RISK_ORDER: RiskCategory[] = ['low', 'moderate', 'high', 'severe', 'no_travel', 'unavailable'];

/** Heatmap integer encoding (T2.01 §7.3): -1 unavailable, 0..4 low..no_travel. */
export const SCORE_TO_CATEGORY: RiskCategory[] = ['low', 'moderate', 'high', 'severe', 'no_travel'];

export function categoryOf(level: RiskLevel | null): RiskCategory {
  return level ?? 'unavailable';
}
