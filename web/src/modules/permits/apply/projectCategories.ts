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

import type { Catalog, PermitUse } from '../detailTypes.js';

export const PROJECT_CATEGORIES = [
  {
    id: 'build',
    title: 'Build or remodel on my property',
    examples: 'Decks, fences, sheds, roofing, additions, pools',
    match: /\b(build|zoning|shed|fence|deck|roof|remodel|addition|garage|porch|window|demolition|pool|solar|retaining|patio|driveway)\b/i,
  },
  {
    id: 'business',
    title: 'Run a business, animal, or special event',
    examples: 'Home occupation, chickens, dog license, boat rack',
    match: /\b(home occupation|chicken|dog|pig|animal|boat|small craft|recreation|business|event|conditional)\b/i,
  },
  {
    id: 'street',
    title: 'Work near the street, lake, or trees',
    examples: 'Excavation, sewer/water, lake stairs, shoreland grading',
    match: /\b(right of way|excavation|sewer|water|stairs|lifts|beach|land disturbance|landscaping|tree|grading|variance)\b/i,
  },
];

function scoreUse(use: PermitUse, typeName: string, q: string, words: string[]) {
  const hay = `${typeName} ${use.name} ${use.description || ''}`.toLowerCase();
  let score = 0;
  for (const w of words) {
    if (hay.includes(w)) score += w.length;
  }
  if (q.includes('fence') && /fence.*under 7|fence/i.test(use.name)) score += 10;
  if (q.includes('shed') && /shed/i.test(use.name)) score += 10;
  return score;
}

/** The use that best matches a typed description (already trimmed and lower-cased), or null. */
export function findBestUse(q: string, catalog: Catalog) {
  const words = q.split(/[^a-z0-9]+/).filter((w) => w.length >= 3);
  let best: PermitUse | null = null;
  let bestScore = 0;
  for (const u of catalog.uses || []) {
    const tName = (catalog.types || []).find((t) => t.id === u.permit_type_id)?.name || '';
    const score = scoreUse(u, tName, q, words);
    if (score > bestScore) {
      bestScore = score;
      best = u;
    }
  }
  return best;
}
