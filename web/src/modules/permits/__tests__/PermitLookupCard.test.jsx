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
import { afterEach, expect, it, vi } from 'vitest';
import { reply, serveFetch } from '../../../test/fetch.js';
import PermitLookupCard from '../public/PermitLookupCard.jsx';

const FIND = 'GET /api/permits/public/lookup?q=Elm';
const box = () => screen.getByLabelText('Permit # or Property Address');
const check = (value) => {
  fireEvent.change(box(), { target: { value } });
  fireEvent.click(screen.getByRole('button', { name: 'Check Status' }));
};

afterEach(() => vi.unstubAllGlobals());

it('asks for two characters, and then shows what it found', async () => {
  const calls = serveFetch({ [FIND]: () => reply([{ permit_number: 'PRM-1', permit_type_name: 'Fence', status: 'under_review' }]) });
  render(<PermitLookupCard />);
  check('E');
  expect(await screen.findByRole('alert')).toHaveTextContent('Enter at least 2 characters');
  expect(box()).toBeInvalid();
  expect(calls).toHaveLength(0);
  check('Elm');
  expect(await screen.findByText('Under Review')).toBeInTheDocument();
  expect(screen.queryByRole('alert')).toBeNull();
});

it('shows the reason that the server gives', async () => {
  serveFetch({ [FIND]: () => reply({ detail: 'Permit lookup is closed today.' }, 503) });
  render(<PermitLookupCard />);
  check('Elm');
  expect(await screen.findByRole('alert')).toHaveTextContent('Permit lookup is closed today.');
});
