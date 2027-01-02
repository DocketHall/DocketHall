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
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import { ToastProvider } from '../../../core/toast.jsx';
import DepositDialog from '../DepositDialog.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const reservation = { id: 7, reservation_number: 'RES-7', requester_name: 'Pat Reed', deposit_cents: 20000, payment_status: 'paid' };
const onClose = vi.fn();
const change = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const sent = () => mockApi.mock.calls.filter(([, o]) => o?.method === 'POST').map(([path, o]) => [path, o.body]);

beforeEach(() => {
  mockApi.mockReset();
  mockApi.mockResolvedValue({});
  onClose.mockReset();
  render(<ToastProvider><DepositDialog reservation={reservation} onClose={onClose} /></ToastProvider>);
});

it('gives all of it back unless staff say otherwise', async () => {
  expect(screen.getByLabelText(/^Amount given back/)).toHaveValue('$200.00');
  expect(screen.queryByLabelText(/^Why the city keeps money/)).toBeNull();
  change(/^Check or receipt number/, '5510');
  fireEvent.click(screen.getByRole('button', { name: 'Record deposit' }));
  await waitFor(() => expect(onClose).toHaveBeenCalled());
  expect(sent()).toEqual([['/api/calendar/reservations/7/deposit', expect.objectContaining({ returned_cents: '$200.00', reference: '5510', kept_reason: '' })]]);
});

it('asks why the city keeps money, and for no number when nothing is given back', () => {
  change(/^Amount given back/, '150');
  expect(screen.getByLabelText(/^Why the city keeps money/)).toBeRequired();
  change(/^Amount given back/, '0');
  expect(screen.queryByLabelText(/^Check or receipt number/)).toBeNull();
});

it('sends no amount that it cannot read', async () => {
  change(/^Amount given back/, 'all');
  change(/^Check or receipt number/, '5510');
  fireEvent.click(screen.getByRole('button', { name: 'Record deposit' }));
  expect(await screen.findByText(/Enter one amount/)).toBeInTheDocument();
  expect(sent()).toEqual([]);
});
