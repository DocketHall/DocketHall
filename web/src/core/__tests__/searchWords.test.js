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

import { expect, it } from 'vitest';
import { hasEveryWord, searchedWords } from '../searchWords.js';

it.each([
  ['noise loud', true], // in any order
  ['LOUD', true],
  ['  loud   city ', true], // across the texts
  ['noises', true], // a plural finds the singular
  ['gas', false], // too short to be taken for a plural
  ['loud quiet', false], // one word is missing
  ['', true],
])('finds "%s": %s', (typed, found) => {
  expect(hasEveryWord(typed, 'Loud noise', null, 'City Code ga')).toBe(found);
});

it('splits what was typed into words', () => {
  expect(searchedWords(' Two\t WORDS ')).toEqual(['two', 'words']);
});
