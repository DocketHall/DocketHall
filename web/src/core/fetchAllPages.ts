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
import { api } from './api.js';

const PAGE_SIZE = 500;

/**
 * Load every row of a list endpoint that takes `limit` and `offset`, so that long
 * lists are never cut off without notice.
 * @param opts `rowsOf` picks the list out of an
 *   answer that wraps it. Every page is loaded unless `maxPages` says otherwise. `load` replaces `api`
 *   (public pages, which must not be sent to sign in). With `firstPageBare` the first request is the
 *   path itself, for endpoints whose default page is PAGE_SIZE.
 */
export async function fetchAllPages<Row>(path: string, {
  rowsOf = (answer) => answer, maxPages = Infinity, load = (url) => api(url), firstPageBare = false,
}: {
  rowsOf?: (answer: never) => Row[]; maxPages?: number; load?: (url: string) => Promise<unknown>; firstPageBare?: boolean;
} = {}): Promise<Row[]> {
  const joiner = path.includes('?') ? '&' : '?';
  const rows: Row[] = [];
  const seen = new Set();
  for (let page = 0; page < maxPages; page += 1) {
    const url = page === 0 && firstPageBare ? path : `${path}${joiner}limit=${PAGE_SIZE}&offset=${page * PAGE_SIZE}`;
    const batch = rowsOf(await load(url) as never) as (Row & { id?: unknown })[]; // each caller names what its address answers
    if (!Array.isArray(batch)) break;
    const before = rows.length;
    for (const row of batch) {
      // A row added while loading shifts later pages by one; do not list it twice.
      if (row?.id !== undefined && seen.has(row.id)) continue;
      if (row?.id !== undefined) seen.add(row.id);
      rows.push(row);
    }
    // A page with nothing new means the offset was not applied: stop rather than ask for ever.
    if (batch.length < PAGE_SIZE || rows.length === before) break;
  }
  return rows;
}
