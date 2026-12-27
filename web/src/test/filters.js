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

import { fireEvent, waitFor, within } from '@testing-library/react';
import { expect } from 'vitest';

const numberIn = (text) => {
  const found = text.match(/\((\d+)\)$/);
  return found ? Number(found[1]) : null;
};

/**
 * Press each choice of a filter, a group of FilterChips or a FilterSelect, and compare the number beside it with the
 * rows then shown. Use rows that hold every value the server can send.
 * @param filter The group or the drop-down.
 * @param shown Returns how many rows are on the screen.
 */
export async function expectNumbersToMatchRows(filter, shown) {
  const isSelect = filter.tagName === 'SELECT';
  const names = isSelect ? [...filter.options].map((o) => o.value) : within(filter).getAllByRole('button').map((b) => b.textContent);
  let compared = 0;
  for (const [i, name] of names.entries()) {
    if (isSelect) fireEvent.change(filter, { target: { value: name } });
    else fireEvent.click(within(filter).getAllByRole('button')[i]);
    const text = isSelect ? filter.options[i].textContent : within(filter).getAllByRole('button')[i].textContent;
    const number = numberIn(text);
    if (number === null) continue;
    compared += 1;
    await waitFor(() => expect({ [text]: shown() }).toEqual({ [text]: number }));
  }
  expect(compared).toBeGreaterThan(1);
}
