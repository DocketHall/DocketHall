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

import type { Inspection } from '../detailTypes.js';


/** Whether the latest inspection of every kind passed. Cancelled ones do not count. */
export function allInspectionsPassed(inspections: Pick<Inspection, 'inspection_type' | 'result'>[]) {
  const latest: Record<string, string> = {};
  for (const i of inspections) {
    if (i.result !== 'cancelled') latest[(i.inspection_type || '').trim().toLowerCase()] = i.result;
  }
  const results = Object.values(latest);
  return results.length > 0 && results.every((x) => x === 'passed');
}
