import { z } from 'zod';

/**
 * Shape limits mirrored from the backend for UX only (S-3, FA-14; IDP-5 unresolved).
 * Sources: A-1 spacing, A-10/D-015 cargo 0–45,000 lb, A-13 departure window.
 * Geography and same-location rules stay on the backend.
 */
export const LIMITS = { maxCargoLb: 45_000, departureGraceMin: 15, departureMaxDays: 7 } as const;

const place = z.object({ label: z.string(), lat: z.number(), lon: z.number() }, { error: 'Choose a location.' });

export const TripFormSchema = z
  .object({
    origin: place.nullable().refine((v) => v !== null, 'Choose an origin.'),
    destination: place.nullable().refine((v) => v !== null, 'Choose a destination.'),
    departure: z.string().min(1, 'Choose a departure time.'),
    cargoWeightLb: z
      .number({ error: 'Enter a cargo weight.' })
      .min(0, 'Cargo weight cannot be negative.')
      .max(LIMITS.maxCargoLb, `Cargo weight must be at most ${LIMITS.maxCargoLb.toLocaleString()} lb.`),
    spacingMi: z.union([z.literal(10), z.literal(25), z.literal(50)]),
  })
  .superRefine((v, ctx) => {
    const t = new Date(v.departure).getTime();
    const now = Date.now();
    if (Number.isNaN(t)) {
      ctx.addIssue({ code: 'custom', path: ['departure'], message: 'Invalid date.' });
    } else if (t < now - LIMITS.departureGraceMin * 60_000) {
      ctx.addIssue({ code: 'custom', path: ['departure'], message: 'Departure is in the past.' });
    } else if (t > now + LIMITS.departureMaxDays * 86_400_000) {
      ctx.addIssue({ code: 'custom', path: ['departure'], message: 'Departure must be within 7 days.' });
    }
    if (
      v.origin &&
      v.destination &&
      v.origin.lat === v.destination.lat &&
      v.origin.lon === v.destination.lon
    ) {
      ctx.addIssue({ code: 'custom', path: ['destination'], message: 'Destination is the same place as the origin.' });
    }
  });

export type TripFormValues = z.input<typeof TripFormSchema>;
