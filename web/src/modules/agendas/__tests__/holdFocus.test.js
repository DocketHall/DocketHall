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

import { waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { holdFocus } from '../holdFocus.js';


afterEach(() => { document.body.replaceChildren(); });

describe('holdFocus', () => {
  it('moves to the next row, then the heading, when the control is removed', async () => {
    const make = (tag, text) => Object.assign(document.createElement(tag), { textContent: text });
    const list = document.createElement('ul');
    for (const text of ['one', 'two']) {
      const button = make('button', text);
      button.setAttribute('data-focus-group', 'g');
      const row = document.createElement('li');
      row.append(button);
      list.append(row);
    }
    const box = document.createElement('div');
    box.append(make('h2', 'List'), list);
    document.body.append(box);
    const [one, two] = document.querySelectorAll('button');
    one.focus();
    let restore = holdFocus(one);
    one.parentElement.remove();
    restore();
    await waitFor(() => expect(document.activeElement).toBe(two));
    restore = holdFocus(two);
    two.parentElement.remove();
    restore();
    await waitFor(() => expect(document.activeElement).toBe(document.querySelector('h2')));
  });
});
