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
    examples: 'Home businesses, pets and animals, events, boat storage',
    match: /\b(home occupation|chicken|dog|pig|animal|boat|small craft|recreation|business|event|conditional)\b/i,
  },
  {
    id: 'street',
    title: 'Work near the street, lake, or trees',
    examples: 'Excavation, sewer/water, lake stairs, shoreland grading',
    match: /\b(right of way|excavation|sewer|water|stairs|lifts|beach|land disturbance|landscaping|tree|grading|variance)\b/i,
  },
];

// Words that say nothing about which permit it is. "new", "home" and "house" count only as part of a whole name.
const IGNORED = new Set(('a an and are around at back be behind build building by can do for from front get have home house i in into is it its ' +
  'like make me my need new next of on onto or our out permit property put replace side some that the their them this to up want we ' +
  'with would yard add adding install installing replacing').split(' '));

// Other words for what a permit is usually called.
const SAME: Record<string, string> = {
  roofing: 'roof', reroof: 'roof', reroofing: 'roof', shingle: 'roof', fencing: 'fence', decking: 'deck', house: 'home',
  renovate: 'remodel', renovation: 'remodel', bathroom: 'remodel', kitchen: 'remodel', basement: 'remodel',
  demolish: 'demolition', teardown: 'demolition', excavate: 'excavation', excavating: 'excavation', digging: 'excavation',
  canoe: 'kayak', chickens: 'chicken',
};

/** The words of a text, lower-cased, without plurals, each under one spelling. */
function wordsOf(text: string) {
  return (text.toLowerCase().match(/[a-z0-9]+/g) || []).map((word) => {
    const one = word.length > 3 && word.endsWith('s') && !word.endsWith('ss') ? word.slice(0, -1) : word;
    return SAME[one] || one;
  });
}

const NAME_POINTS = 10;
const TYPE_POINTS = 3;
const DESCRIPTION_POINTS = 1;
// A name or type has to match, or several words of the description.
const ENOUGH = 3;
// The whole name was typed, such as "new home".
const WHOLE_NAME_POINTS = 20;

function scoreUse(use: PermitUse, typeName: string, typed: string[]) {
  // What is in brackets explains the name; it is not what the permit is called.
  const name = wordsOf(use.name.replace(/\([^)]*\)/g, ' '));
  const type = new Set(wordsOf(typeName));
  const about = new Set(wordsOf(`${use.name} ${use.description || ''}`));
  let score = ` ${typed.join(' ')} `.includes(` ${name.join(' ')} `) ? WHOLE_NAME_POINTS : 0;
  for (const word of new Set(typed.filter((w) => !IGNORED.has(w)))) {
    if (name.includes(word)) score += NAME_POINTS;
    else if (type.has(word)) score += TYPE_POINTS;
    else if (about.has(word)) score += DESCRIPTION_POINTS;
  }
  // A name with a condition in brackets is for a narrower case.
  return { score, narrow: use.name.includes('('), length: name.length };
}

/** The uses that fit a typed description, the best first; of two that fit as well, the more general one. */
export function findUses(q: string, catalog: Catalog) {
  const typed = wordsOf(q);
  return (catalog.uses || [])
    .map((use) => {
      const typeName = (catalog.types || []).find((t) => t.id === use.permit_type_id)?.name || '';
      return { use, ...scoreUse(use, typeName, typed) };
    })
    .filter((found) => found.score >= ENOUGH)
    .sort((a, b) => b.score - a.score || Number(a.narrow) - Number(b.narrow) || a.length - b.length)
    .map((found) => found.use);
}
