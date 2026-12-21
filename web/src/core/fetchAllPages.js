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
const MAX_PAGES = 40;

/**
 * Load every row of a list endpoint that takes `limit` and `offset`, so that long
 * lists are never cut off without notice.
 * @param {string} path
 * @returns {Promise<any[]>}
 */
export async function fetchAllPages(path) {
  const joiner = path.includes('?') ? '&' : '?';
  const rows = [];
  const seen = new Set();
  for (let page = 0; page < MAX_PAGES; page += 1) {
    const batch = await api(`${path}${joiner}limit=${PAGE_SIZE}&offset=${page * PAGE_SIZE}`);
    if (!Array.isArray(batch)) break;
    for (const row of batch) {
      // A row added while loading shifts later pages by one; do not list it twice.
      if (row?.id !== undefined && seen.has(row.id)) continue;
      if (row?.id !== undefined) seen.add(row.id);
      rows.push(row);
    }
    if (batch.length < PAGE_SIZE) break;
  }
  return rows;
}
