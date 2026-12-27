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

/** One choice of a filter. A choice without a test takes every row. */
export interface FilterChoice<T = never> {
  id: string;
  label: string;
  test?: (row: T) => boolean;
  /** For a list that the server filters: how many it says there are, by the same condition. */
  count?: number;
}

/** The rows a choice shows. The number beside the choice is counted with it, so the two cannot differ. */
export function rowsFor<T>(rows: T[], choices: FilterChoice<T>[], id: string): T[] {
  const test = choices.find((choice) => choice.id === id)?.test;
  return test ? rows.filter(test) : rows;
}

/** The choice's name, with its number where there is one: "Urgent (3)". */
export function choiceLabel<T>(choice: FilterChoice<T>, rows?: T[]) {
  const count = rows ? rowsFor(rows, [choice], choice.id).length : choice.count;
  return count === undefined ? choice.label : `${choice.label} (${count})`;
}
