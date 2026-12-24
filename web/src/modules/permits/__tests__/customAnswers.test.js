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
import { describe, expect, it } from 'vitest';
import { answerText } from '../customAnswers.js';

describe('answers to a permit type\'s own questions, in words', () => {
  it.each([
    [{ type: 'text' }, 'Oak', 'Oak'],
    [{ type: 'number' }, 0, '0'],
    [{ type: 'text' }, undefined, ''],
    [{ type: 'yes_no_explain' }, { answer: 'no', explanation: 'Flat lot' }, 'No. Flat lot'],
    [{ type: 'yes_no_explain' }, undefined, ''],
    [{ type: 'impervious_table' }, { Garage: { proposed: '200' }, Deck: {} }, 'Garage: existing —, proposed 200, change — sq ft'],
  ])('%o with %o', (field, answer, words) => {
    expect(answerText(field, answer)).toBe(words);
  });
});
