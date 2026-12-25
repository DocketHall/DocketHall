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
import { publicJson } from '../../public/publicJson.js';

/**
 * What a module adds to the Reservations & Rentals page, the default export of src/modules/<module id>/reserve.jsx.
 * @typedef {{
 *   heading: string,
 *   url: string,
 *   items: (answer: any) => Array<{ slug: string, name: string, description?: string, price?: string }>,
 *   Page: import('react').ComponentType<{ me: any, slug: string, stripeEnabled: boolean, paymentChecks: number }>,
 * }} ModuleRental
 */

/** @type {Record<string, () => Promise<{ default: ModuleRental }>>} */
const LOADERS = Object.fromEntries(
  Object.entries(import.meta.glob('../*/reserve.{jsx,tsx}')).map(([path, load]) => [path.split('/').at(-2), /** @type {any} */ (load)]),
);

export const addsRentals = (id) => Object.hasOwn(LOADERS, id);

/** The rentals of the modules that are on, each loading by itself. */
export function useModuleRentals(enabledModules) {
  const ids = (enabledModules || []).filter(addsRentals);
  const [state, setState] = useState(/** @type {Record<string, { rental?: ModuleRental, list: any[] | null, error: string }>} */ ({}));

  const load = useCallback(async (id) => {
    const save = (next) => setState((all) => ({ ...all, [id]: next }));
    let rental;
    save({ list: null, error: '' });
    try {
      rental = (await LOADERS[id]()).default;
      save({ rental, list: rental.items(await publicJson(rental.url)), error: '' });
    } catch (err) {
      save({ rental, list: null, error: err.message });
    }
  }, []);

  const key = ids.join(',');
  useEffect(() => { key.split(',').filter(Boolean).forEach(load); }, [key, load]);

  return ids.map((id) => {
    const { rental, list, error } = state[id] || { rental: undefined, list: null, error: '' };
    return { id, heading: rental?.heading || 'Rentals', Page: rental?.Page, list, error, loading: !list && !error, load: () => { load(id); } };
  });
}

/** Where to look for an address that is neither a facility nor a program. */
export function anyOf(rentals) {
  return {
    on: rentals.length > 0,
    list: rentals.every((r) => r.list) ? rentals.flatMap((r) => r.list) : null,
    error: rentals.find((r) => r.error)?.error || '',
    loading: rentals.some((r) => r.loading),
    load: () => rentals.filter((r) => r.error).forEach((r) => r.load()),
  };
}
