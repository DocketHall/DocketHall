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
import { api } from './api.js';
import { fetchAllPages } from './fetchAllPages.js';
import { fullPages, loadedData, useLoaded, useLoadedPages, type LoadOptions, type PagesOptions } from './loaded.js';

/** What an address answers to somebody signed in. Name the type: `useApi<MeOut>('/api/me')`. */
export function useApi<T = unknown>(address: string | null, options?: LoadOptions) {
  return useLoaded<T>('one', address, (at) => api<T>(at), options);
}

/** What each of several addresses answers, in their order: undefined until it is here, or when it does not come. */
export function useEachApi(addresses: string[]): unknown[] {
  return useQueries({
    queries: addresses.map((address) => ({ queryKey: ['one', address], queryFn: () => api(address) })),
    combine: dataOfEach,
  }, loadedData);
}

const dataOfEach = (answers: { data: unknown }[]) => answers.map((answer) => answer.data);

/** Every row of a list, however many pages the server sends it in. */
export function useRows<Row>(address: string | null, options?: LoadOptions) {
  return useLoaded<Row[]>('rows', address, (at) => fetchAllPages<Row>(at), options);
}

/** A long list, a page at a time. */
export function usePages<Row extends { id?: unknown }>(address: string | null, pageSize: number, options?: PagesOptions) {
  return useLoadedPages<Row>(address, fullPages(pageSize), (at) => api<Row[]>(at), options);
}
