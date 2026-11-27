import { zodResolver } from '@hookform/resolvers/zod';
import { Controller, useForm } from 'react-hook-form';
import type { PlanRequest } from '@/api/types';
import { LocationCombobox } from '@/features/geocoding/LocationCombobox';
import { localInputToIsoWithOffset, toLocalInputValue } from '@/lib/format';
import { useUiStore } from '@/store/uiStore';
import { LIMITS, TripFormSchema, type TripFormValues } from './schema';

function defaultDeparture(): string {
  const d = new Date(Date.now() + 60 * 60_000);
  d.setMinutes(0, 0, 0);
  return toLocalInputValue(d);
}

export function TripPlanForm({ busy }: { busy: boolean }) {
  const submitPlan = useUiStore((s) => s.submitPlan);
  const { control, register, handleSubmit, formState } = useForm<TripFormValues>({
    resolver: zodResolver(TripFormSchema),
    defaultValues: {
      origin: null,
      destination: null,
      departure: defaultDeparture(),
      cargoWeightLb: 42_000,
      spacingMi: 25,
    },
  });
  const e = formState.errors;

  const onSubmit = handleSubmit((v) => {
    const req: PlanRequest = {
      origin: { lat: v.origin!.lat, lon: v.origin!.lon, label: v.origin!.label },
      destination: { lat: v.destination!.lat, lon: v.destination!.lon, label: v.destination!.label },
      departure_time: localInputToIsoWithOffset(v.departure),
      cargo_weight_lb: v.cargoWeightLb,
      checkpoint_spacing_mi: v.spacingMi as 10 | 25 | 50,
    };
    submitPlan(req);
  });

  return (
    <form onSubmit={onSubmit} className="space-y-3" noValidate aria-label="Plan a truck trip">
      <Controller
        name="origin"
        control={control}
        render={({ field }) => (
          <LocationCombobox label="Origin" value={field.value} onChange={field.onChange} error={e.origin?.message} />
        )}
      />
      <Controller
        name="destination"
        control={control}
        render={({ field }) => (
          <LocationCombobox
            label="Destination"
            value={field.value}
            onChange={field.onChange}
            error={e.destination?.message}
          />
        )}
      />
      <div>
        <label htmlFor="departure" className="block text-sm font-medium text-slate-700">
          Departure (your local time)
        </label>
        <input
          id="departure"
          type="datetime-local"
          className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
          {...register('departure')}
        />
        {e.departure && <p className="mt-1 text-xs text-red-700">{e.departure.message}</p>}
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor="cargo" className="block text-sm font-medium text-slate-700">
            Cargo weight (lb)
          </label>
          <input
            id="cargo"
            type="number"
            inputMode="numeric"
            min={0}
            max={LIMITS.maxCargoLb}
            step={500}
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            {...register('cargoWeightLb', { valueAsNumber: true })}
          />
          {e.cargoWeightLb && <p className="mt-1 text-xs text-red-700">{e.cargoWeightLb.message}</p>}
        </div>
        <div>
          <label htmlFor="spacing" className="block text-sm font-medium text-slate-700">
            Checkpoint every
          </label>
          <select
            id="spacing"
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
            {...register('spacingMi', { valueAsNumber: true })}
          >
            <option value={10}>10 miles</option>
            <option value={25}>25 miles</option>
            <option value={50}>50 miles</option>
          </select>
        </div>
      </div>
      <p className="text-xs text-slate-500">
        Cargo only, 0–45,000 lb. Empty truck (35,000 lb) and dimensions are assessment assumptions.
      </p>
      <button
        type="submit"
        disabled={busy}
        className="w-full rounded-md bg-sky-700 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-800 disabled:opacity-60"
      >
        {busy ? 'Planning…' : 'Plan routes'}
      </button>
    </form>
  );
}
