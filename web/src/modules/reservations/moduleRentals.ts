/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import { useCallback, useEffect, useState } from 'react';
import { publicFetch } from '../../core/publicFetch.js';
import type { ModuleRental, ModuleRentalSource, Offered, RentalCard } from './types.js';

interface RentalState {
  rental?: ModuleRental;
  list: RentalCard[] | null;
  error: string;
}

/**
 * Loads what each module adds to the page. See ModuleRental in types.ts.
 */
const LOADERS = Object.fromEntries(
  Object.entries(import.meta.glob<{ default: ModuleRental }>('../*/reserve.{jsx,tsx}')).map(([path, load]) => [path.split('/').at(-2)!, load]), // the pattern has a folder
);

export const addsRentals = (id: string) => Object.hasOwn(LOADERS, id);

/** The rentals of the modules that are on, each loading by itself. */
export function useModuleRentals(enabledModules?: string[] | null): ModuleRentalSource[] {
  const ids = (enabledModules || []).filter(addsRentals);
  const [state, setState] = useState<Record<string, RentalState>>({});

  const load = useCallback(async (id: string) => {
    const save = (next: RentalState) => setState((all) => ({ ...all, [id]: next }));
    let rental: ModuleRental | undefined;
    save({ list: null, error: '' });
    try {
      rental = (await LOADERS[id]()).default;
      save({ rental, list: rental.items(await publicFetch(rental.url)), error: '' });
    } catch (err) {
      save({ rental, list: null, error: (err as Error).message });
    }
  }, []);

  const key = ids.join(',');
  useEffect(() => { key.split(',').filter(Boolean).forEach(load); }, [key, load]);

  return ids.map((id) => {
    const { rental, list, error } = state[id] || { rental: undefined, list: null, error: '' };
    return { id, heading: rental?.heading || 'Rentals', Page: rental?.Page, list, error, loading: !list && !error, load: () => { void load(id); } };
  });
}

/** Where to look for an address that is neither a facility nor a program. */
export function anyOf(rentals: ModuleRentalSource[]): Offered<RentalCard> {
  return {
    on: rentals.length > 0,
    list: rentals.every((r) => r.list) ? rentals.flatMap((r) => r.list!) : null,
    error: rentals.find((r) => r.error)?.error || '',
    loading: rentals.some((r) => r.loading),
    load: () => rentals.filter((r) => r.error).forEach((r) => r.load()),
  };
}
