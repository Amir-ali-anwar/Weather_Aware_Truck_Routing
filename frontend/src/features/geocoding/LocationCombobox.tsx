import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { useId, useMemo, useState } from 'react';
import { geocode } from '@/api/endpoints';
import { isApiError } from '@/api/errors';
import { queryKeys } from '@/api/queryKeys';
import { parseCoordinates } from '@/lib/format';
import { useDebouncedValue } from '@/shared/hooks/useDebouncedValue';

export interface PickedPlace {
  label: string;
  lat: number;
  lon: number;
}

interface Props {
  label: string;
  value: PickedPlace | null;
  onChange: (p: PickedPlace | null) => void;
  error?: string;
}

/** Accessible combobox (S-4): US address search via our backend, or typed "lat, lon". */
export function LocationCombobox({ label, value, onChange, error }: Props) {
  const id = useId();
  const listId = `${id}-list`;
  const [text, setText] = useState(value?.label ?? '');
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const q = useDebouncedValue(text, 300);
  const coords = parseCoordinates(text);

  const search = useQuery({
    queryKey: queryKeys.geocode(q),
    queryFn: ({ signal }) => geocode(q.trim(), 5, signal),
    enabled: open && !coords && q.trim().length >= 3,
    staleTime: 5 * 60_000,
    placeholderData: keepPreviousData,
  });

  const options: PickedPlace[] = useMemo(() => {
    if (coords) return [{ label: `${coords.lat}, ${coords.lon}`, ...coords }];
    return search.data ?? [];
  }, [coords, search.data]);

  const pick = (p: PickedPlace) => {
    onChange(p);
    setText(p.label);
    setOpen(false);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setOpen(true);
      setActive((a) => Math.min(a + 1, Math.max(options.length - 1, 0)));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((a) => Math.max(a - 1, 0));
    } else if (e.key === 'Enter' && open && options[active]) {
      e.preventDefault();
      pick(options[active]);
    } else if (e.key === 'Escape') {
      setOpen(false);
    }
  };

  let status: string | null = null;
  if (open && !coords && text.trim().length >= 3) {
    if (search.isFetching && !search.data) status = 'Searching…';
    else if (search.isError)
      status = isApiError(search.error) ? search.error.message : 'Address search is unavailable.';
    else if (search.data && search.data.length === 0) status = 'No US matches. You can also type "lat, lon".';
  }

  return (
    <div className="relative">
      <label htmlFor={id} className="block text-sm font-medium text-slate-700">
        {label}
      </label>
      <input
        id={id}
        role="combobox"
        aria-expanded={open && options.length > 0}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={open && options[active] ? `${listId}-${active}` : undefined}
        aria-invalid={!!error}
        autoComplete="off"
        className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-sky-600 focus:outline-none focus:ring-1 focus:ring-sky-600"
        placeholder="US address, city, or lat, lon"
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
          setActive(0);
          if (value) onChange(null);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={onKeyDown}
      />
      {open && options.length > 0 && (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-20 mt-1 max-h-60 w-full overflow-auto rounded-md border border-slate-200 bg-white py-1 text-sm shadow-lg"
        >
          {options.map((o, i) => (
            <li
              key={`${o.lat},${o.lon},${i}`}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              className={`cursor-pointer px-3 py-2 ${i === active ? 'bg-sky-100' : ''}`}
              onMouseDown={(e) => {
                e.preventDefault();
                pick(o);
              }}
              onMouseEnter={() => setActive(i)}
            >
              {o.label}
            </li>
          ))}
        </ul>
      )}
      {status && <p className="mt-1 text-xs text-slate-500">{status}</p>}
      {error && <p className="mt-1 text-xs text-red-700">{error}</p>}
    </div>
  );
}
