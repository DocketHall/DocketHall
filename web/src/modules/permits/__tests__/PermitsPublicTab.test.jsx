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
import { beforeEach, expect, it, vi } from 'vitest';
import { reply } from '../../../test/fetch.js';
import PermitsPublicTab from '../PermitsPublicTab.jsx';

const use = (id, permit_type_id, name) => ({ id, permit_type_id, name, description: '', fee_amount: '', fee_note: '' });

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async (url) => (String(url).includes('/catalog') ? reply({
    settings: {},
    types: [{ id: 1, name: 'Building' }, { id: 2, name: 'Zoning' }],
    uses: [use(11, 1, 'Fence'), use(12, 1, 'Deck'), use(21, 2, 'Fence')],
  }) : reply({}))));
});

const found = () => screen.findByText(/^Showing \d+ matching/);

it('opens at the permit in the address, and lets the person search on', async () => {
  const { rerender } = render(<PermitsPublicTab onRequireAuth={() => {}} slug="21" />);
  expect(await screen.findByDisplayValue('Fence')).toBe(screen.getByLabelText('Search Permit Type or Use'));
  expect(screen.getByLabelText('Permit Category')).toHaveValue('2');
  expect(await found()).toHaveTextContent('Showing 1 matching');
  expect(screen.queryByText(/was not found/)).toBeNull();

  fireEvent.change(screen.getByLabelText('Search Permit Type or Use'), { target: { value: '' } });
  fireEvent.change(screen.getByLabelText('Permit Category'), { target: { value: '' } });
  expect(await found()).toHaveTextContent('Showing 3 matching');

  rerender(<PermitsPublicTab onRequireAuth={() => {}} slug="12" />);
  expect(await screen.findByDisplayValue('Deck')).toBeInTheDocument();
});

it('shows every permit when the address names none', async () => {
  render(<PermitsPublicTab onRequireAuth={() => {}} />);
  expect(await found()).toHaveTextContent('Showing 3 matching');
  expect(screen.queryByText(/was not found/)).toBeNull();
});
