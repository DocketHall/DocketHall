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

import { fetchAllPages } from './fetchAllPages.js';
import { fullPages, useLoaded, useLoadedPages, type LoadOptions, type PagesOptions, type PageShape } from './loaded.js';
import { publicFetch } from './publicFetch.js';

interface PublicLoadOptions<T> extends LoadOptions {
  /** The answer for content that a city may turn off: it stands in for a refusal, not for a failure. */
  ifRefused?: T;
}

/** What an address answers to anyone. A refusal never sends the visitor to sign in. */
export function usePublicApi<T = unknown>(address: string | null, { ifRefused, ...options }: PublicLoadOptions<T> = {}) {
  return useLoaded<T>('one', address, (at) => publicFetch<T>(at, { ifRefused, fallback: options.fallback }), options);
}

/** Every row of a list that anyone may read. */
export function usePublicRows<Row>(address: string | null, { ifRefused, ...options }: PublicLoadOptions<Row[]> = {}) {
  return useLoaded<Row[]>(
    'rows', address, (at) => fetchAllPages<Row>(at, { load: (url) => publicFetch(url, { ifRefused, fallback: options.fallback }) }), options,
  );
}

/** A long public list, a page at a time. */
export function usePublicPages<Row extends { id?: unknown }>(address: string | null, pageSize: number, options: PagesOptions = {}) {
  return useLoadedPages<Row>(address, fullPages(pageSize), (at) => publicFetch<Row[]>(at, { fallback: options.fallback }), options);
}

/** The same for an answer that wraps its rows. `shape` must be a constant of the file. */
export function usePublicFeed<Answer, Row extends { id?: unknown }>(address: string | null, shape: PageShape<Row, Answer>, options: PagesOptions = {}) {
  return useLoadedPages<Row, Answer>(address, shape, (at) => publicFetch<Answer>(at, { fallback: options.fallback }), options);
}
