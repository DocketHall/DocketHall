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
import { fireEvent, render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import SearchForm from '../SearchForm.jsx';

it('takes the focus off the search box without losing it', () => {
  render(<SearchForm label="Records"><input type="search" aria-label="Search records" /></SearchForm>);
  screen.getByRole('searchbox').focus();
  fireEvent.submit(screen.getByRole('search'));
  expect(screen.getByRole('button', { name: 'Search' })).toHaveFocus();
});
