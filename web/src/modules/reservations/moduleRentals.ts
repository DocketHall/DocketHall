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

import { useQueries } from '@tanstack/react-query';
import { loadedData } from '../../core/loaded.js';
import { publicFetch } from '../../core/publicFetch.js';
import type { ModuleRental, ModuleRentalSource, Offered, RentalCard } from './types.js';

/**
 * Loads what each module adds to the page. See ModuleRental in types.ts.
 */
const LOADERS = Object.fromEntries(
  Object.entries(import.meta.glob<{ default: ModuleRental }>('../*/reserve.{jsx,tsx}')).map(([path, load]) => [path.split('/').at(-2)!, load]), // the pattern has a folder
);

export const addsRentals = (id: string) => Object.hasOwn(LOADERS, id);

/** The rentals of the modules that are on, each loading by itself: first what the module adds, then the list at its address. */
export function useModuleRentals(enabledModules?: string[] | null): ModuleRentalSource[] {
  const ids = (enabledModules || []).filter(addsRentals);
  // The number of modules varies, so these are asked for together and not with one usePublicApi each.
  const parts = useQueries({
    queries: ids.map((id) => ({ queryKey: ['rental', id], queryFn: async () => (await LOADERS[id]()).default, staleTime: Infinity })),
  }, loadedData);
  const lists = useQueries({
    queries: parts.map(({ data: rental }, i) => ({
      queryKey: ['one', rental?.url ?? ids[i]], queryFn: () => publicFetch(rental!.url), enabled: rental !== undefined, // not asked for before
    })),
  }, loadedData);

  return ids.map((id, i) => {
    const rental = parts[i].data;
    const { data } = lists[i];
    const list = rental && data !== undefined ? rental.items(data) : null;
    const error = (parts[i].error ?? lists[i].error)?.message ?? '';
    return {
      id, heading: rental?.heading || 'Rentals', Page: rental?.Page, list, error, loading: !list && !error,
      load: () => { void (rental ? lists[i] : parts[i]).refetch(); },
    };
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
