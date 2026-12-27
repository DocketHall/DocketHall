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

import { hasEveryWord, searchedWords } from './searchWords.js';

export interface Guide {
  slug?: string;
  title?: string;
  category?: string;
  body?: string;
  routes?: string[];
}

const plain = (text: unknown) => String(text || '')
  .replace(/\]\([^)]*\)/g, ']')
  .replace(/[#*`[\]|]/g, '')
  .replace(/\s+/g, ' ')
  .trim();

/** Guides holding every word, in any order, those with the words in the title first. */
export function searchGuides<G extends Guide>(guides: G[], query: string) {
  const terms = searchedWords(query);
  if (!terms.length) return guides;
  return guides
    .map((guide, order) => {
      const title = String(guide.title || '').toLowerCase();
      if (!hasEveryWord(query, title, guide.category, plain(guide.body))) return null;
      return { guide, order, score: terms.filter((term) => title.includes(term)).length };
    })
    .filter((hit) => hit !== null)
    .sort((a, b) => b.score - a.score || a.order - b.order)
    .map((hit) => hit.guide);
}

/** A little of the text around the first word found, or '' when only the title matched. */
export function snippet(guide: Guide, query: string) {
  const text = plain(guide.body);
  const lower = text.toLowerCase();
  const at = searchedWords(query).map((term) => lower.indexOf(term)).find((i) => i >= 0);
  if (at === undefined) return '';
  const start = Math.max(0, at - 30);
  return `${start ? '…' : ''}${text.slice(start, start + 90).trim()}…`;
}

/** The guides for a screen, such as `agendas/12`: its own, else those of the section above it. */
export function guidesForScreen<G extends Guide>(guides: G[], screen: string | null | undefined) {
  const parts = String(screen || '').split('/').filter(Boolean);
  while (parts.length) {
    const route = parts.join('/');
    const hits = guides.filter((guide) => guide.routes?.includes(route));
    if (hits.length) return hits;
    parts.pop();
  }
  return [];
}
