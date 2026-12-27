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
import { needsReason } from '../tabs/visitReason.js';
import cases from '../../../../../tests/fixtures/visit_reasons.json';

it.each(cases)('asks why a visit did not pass exactly when the server does: %j', ({ result, checklist, notes, asked }) => {
  expect(needsReason(result, checklist.map((status) => ({ status })), notes)).toBe(asked);
});
