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
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import CalendarPublicTab from '../../modules/calendar/CalendarPublicTab.jsx';
import { ConfirmDialogHost } from '../../core/ConfirmDialog.jsx';
import PayBillsPublicTab from '../PayBillsPublicTab.jsx';

const BILL = { id: 1, bill_type: 'utility', reference_number: 'UTIL-1', account_number: 'A-1', amount_due: '$100.00', balance_due: '$100.00', amount_paid: '$0.00', payment_status: 'unpaid', due_date: '2099-12-01', dispute_status: '' };
let answers;

beforeEach(() => {
  window.history.replaceState(null, '', '/');
  answers = {
    '/api/payments/config': { enabled: true },
    '/api/payments/checkout': {},
    '/api/calendar/public': { facilities: [], items: [], booked_slots: [] },
    '/api/calendar/programs/public': [{ id: 4, title: 'Camp', category: 'Camp', start_date: '2099-01-01', capacity: 5, status: 'open', fee_amount: '$20.00' }],
  };
  vi.stubGlobal('fetch', vi.fn(async (url) => new Response(JSON.stringify(answers[String(url).split('?')[0]] ?? {}), { headers: { 'Content-Type': 'application/json' } })));
});

afterEach(() => vi.unstubAllGlobals());

async function sent() {
  fireEvent.click(await screen.findByRole('button', { name: 'Continue to payment' }));
  const call = () => fetch.mock.calls.find(([url]) => url === '/api/payments/checkout');
  await waitFor(() => expect(call()).toBeTruthy());
  return JSON.parse(call()[1].body);
}

it('a bill is paid with its reference number', async () => {
  answers['/api/payments/bills/public-lookup'] = [BILL];
  render(<><ConfirmDialogHost /><PayBillsPublicTab /></>);
  fireEvent.change(screen.getByLabelText(/Account # or Reference/), { target: { value: 'UTIL-1' } });
  fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Pay Online for bill UTIL-1' }));
  expect(await sent()).toMatchObject({ item_id: 1, reference_number: 'UTIL-1' });
});

it('a bill found by its number is paid with the second detail that was entered', async () => {
  answers['/api/payments/bills/public-lookup'] = [BILL];
  render(<><ConfirmDialogHost /><PayBillsPublicTab /></>);
  fireEvent.change(screen.getByLabelText(/Account # or Reference/), { target: { value: 'UTIL-1' } });
  fireEvent.change(screen.getByLabelText('Second detail from your bill'), { target: { value: '100.00' } });
  fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Pay Online for bill UTIL-1' }));
  expect(await sent()).toMatchObject({ reference_number: 'UTIL-1', verify: '100.00' });
});

it('a bill found by its account is paid with that account', async () => {
  answers['/api/payments/bills/public-lookup'] = [BILL];
  render(<><ConfirmDialogHost /><PayBillsPublicTab /></>);
  fireEvent.change(screen.getByLabelText(/Account # or Reference/), { target: { value: 'A-1' } });
  fireEvent.change(screen.getByLabelText('Second detail from your bill'), { target: { value: 'UTIL-1' } });
  fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Pay Online for bill UTIL-1' }));
  expect(await sent()).toMatchObject({ reference_number: 'UTIL-1', verify: 'A-1' });
});

it('nothing is paid until the amount is confirmed', async () => {
  answers['/api/payments/bills/public-lookup'] = [BILL];
  render(<><ConfirmDialogHost /><PayBillsPublicTab /></>);
  fireEvent.change(screen.getByLabelText(/Account # or Reference/), { target: { value: 'UTIL-1' } });
  fireEvent.click(screen.getByRole('button', { name: 'Look Up Balance' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Pay Online for bill UTIL-1' }));
  expect(await screen.findByRole('dialog')).toHaveTextContent('pay $100.00 for bill UTIL-1');
  fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  expect(fetch.mock.calls.some(([url]) => url === '/api/payments/checkout')).toBe(false);
});

it('a program is paid with its registration number', async () => {
  answers['/api/calendar/programs/registrations/public-lookup'] = { id: 6, registration_number: 'REG-6', program_title: 'Camp', status: 'confirmed', payment_status: 'unpaid', fee_amount: '$20.00' };
  render(<><ConfirmDialogHost /><CalendarPublicTab /></>);
  const input = await screen.findByLabelText('Registration number (required)');
  fireEvent.change(input, { target: { value: 'REG-6' } });
  fireEvent.submit(input.closest('form'));
  fireEvent.click(await screen.findByRole('button', { name: 'Pay Registration Fee Online ($20.00)' }));
  expect(await sent()).toEqual({ item_type: 'program_registration', item_id: 6, reference_number: 'REG-6' });
});
