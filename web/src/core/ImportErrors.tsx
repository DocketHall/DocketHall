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

import React from 'react';
import type { ImportError } from './componentTypes.js';
import { counted } from './words.js';

/** The rows of a CSV upload that were not imported, and why. */
export default function ImportErrors({ errors }: { errors?: ImportError[] | null }) {
  if (!errors?.length) return null;
  return (
    <div role="alert">
      <strong>{counted(errors.length, 'row was', 'rows were')} not imported.</strong> Correct them and upload only those rows.
      <ul className="note-list scroll-y">
        {errors.map((e) => (
          <li key={`${e.row}-${e.error}`}>
            Row {e.row}{(e.reference_number || e.account_number) ? ` (${e.reference_number || e.account_number})` : ''}: {e.error}
          </li>
        ))}
      </ul>
    </div>
  );
}
