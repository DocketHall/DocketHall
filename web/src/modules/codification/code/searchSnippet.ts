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


import { searchedWords } from '../../../core/searchWords.js';

/** A little of the text around the first of the words that is in it. */
export function getSearchSnippet(section: { body?: string; summary?: string; ordinance_ref?: string }, query: string) {
  const q = String(query || '').trim();
  if (!q) return '';
  const hay = section.body || section.summary || section.ordinance_ref || '';
  if (!hay) return '';
  const low = hay.toLowerCase();
  const idx = searchedWords(q).map((word) => low.indexOf(word)).find((at) => at >= 0);
  if (idx === undefined) return '';
  const start = Math.max(0, idx - 55);
  const end = Math.min(hay.length, idx + q.length + 85);
  const prefix = start > 0 ? '…' : '';
  const suffix = end < hay.length ? '…' : '';
  return `${prefix}${hay.slice(start, end).replace(/\s+/g, ' ').trim()}${suffix}`;
}
