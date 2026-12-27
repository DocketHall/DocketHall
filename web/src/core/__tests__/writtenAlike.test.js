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
import samples from '../../../../tests/fixtures/written_alike.json';
import { formatDateOnly, formatTime, readableDates } from '../format.js';
import { mark } from '../openedText.js';
import { slugify } from '../reservePaths.js';

const WRITERS = {
  clock_times: formatTime, days: formatDateOnly, dates_in_text: readableDates, slugs: slugify, opened_marks: mark,
};

it.each(Object.keys(WRITERS).flatMap((kind) => samples[kind].map((pair) => [kind, ...pair])))('writes %s %j as the server does', (kind, typed, written) => {
  expect(WRITERS[kind](typed)).toBe(written);
});
