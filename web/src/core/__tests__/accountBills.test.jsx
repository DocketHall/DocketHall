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
import { expect, it, vi } from 'vitest';
import AccountBillsCard from '../myAccount/AccountBillsCard.jsx';
import PayItemControl from '../myAccount/PayItemControl.jsx';
import { unpaidItemsOf } from '../myAccount/unpaidItems.js';

const PERSON = { id: 10, email: 'pat@example.com', email_verified: true };
const BILL = {
  id: 9, bill_type: 'utility', reference_number: 'UTIL-9', account_number: 'A-1', service_address: '10 Oak St', description: 'March water',
  amount_due: '$59.90', amount_paid: '$40.10', balance_due: '$19.80', payment_status: 'partial', due_date: '2026-12-01',
};
const ITEM = { key: 'bill-9', item_type: 'bill', item_id: 9, label: 'Utility Bill UTIL-9', reference_number: 'UTIL-9', amount_cents: 1980 };
const cells = () => screen.getAllByRole('cell').map((cell) => cell.textContent);

it('lists each bill with its account, and what is still due on one that is partly paid', () => {
  render(<AccountBillsCard user={PERSON} bills={[BILL]} />);
  expect(screen.getByRole('heading', { name: 'My Utility Bills, Citations & Fees (1)' })).toBeInTheDocument();
  expect(cells().slice(0, 5)).toEqual(['UTIL-9', 'Utility Bill', 'A-1', 'March water', '$59.90Still due: $19.80']);
  expect(screen.queryByText(/No utility bills/)).toBeNull();
});

it.each([
  [{ payment_status: 'paid', account_number: '' }, ['10 Oak St', 'March water', '$59.90']],
  [{ payment_status: 'unpaid', account_number: '', service_address: '', description: '' }, ['—', '—', '$59.90']],
])('says nothing is still due on any other, and shows what it has: %j', (fields, shown) => {
  render(<AccountBillsCard user={PERSON} bills={[{ ...BILL, ...fields }]} />);
  expect(cells().slice(2, 5)).toEqual(shown);
});

it.each([
  [{ email: '' }, /^Add an email address above/],
  [{ email_verified: false }, /^Verify pat@example\.com above/],
  [{}, /^No utility bills or citations matched to pat@example\.com/],
])('says why there are no bills: %j', (fields, said) => {
  render(<AccountBillsCard user={{ ...PERSON, ...fields }} bills={[]} parts={[{ billLink: { href: '/utilities', label: 'Utilities' } }, {}]} />);
  expect(screen.getByText(said)).toBeInTheDocument();
  expect(screen.queryByRole('table')).toBeNull();
  expect(screen.getAllByRole('link').map((link) => link.getAttribute('href'))).toEqual(['/utilities', '/pay']);
});

it('asks for what is still owed, and not for a bill with nothing left to pay', () => {
  const part = { unpaid: () => [ITEM] };
  expect(unpaidItemsOf(null, [part])).toEqual([]);
  expect(unpaidItemsOf({}, [part, {}])).toEqual([ITEM]);
  const [item, ...more] = unpaidItemsOf({ bills: [BILL, { ...BILL, id: 10, balance_due: '$0.00' }] }, []);
  expect(more).toEqual([]);
  expect(item).toMatchObject({ key: 'bill-9', item_id: 9, item_type: 'bill', amount_cents: 1980, detail: 'March water', view: { href: '/pay?ref=UTIL-9' } });
});

it.each([
  [{ description: '' }, '10 Oak St'], [{ description: '', service_address: '' }, 'Account A-1'],
  [{ description: '', service_address: '', account_number: '' }, ''],
])('tells unpaid bills apart by what they have: %j', (fields, detail) => {
  expect(unpaidItemsOf({ bills: [{ ...BILL, ...fields }] }, [])[0].detail).toBe(detail);
});

it('pays here when the city takes payments here', () => {
  const pay = vi.fn();
  const shown = (payingKey) => <PayItemControl item={ITEM} user={PERSON} data={{ stripe_enabled: true, external_payment_url: 'https://pay.example' }} payingKey={payingKey} handlePayOnline={pay} />;
  const { rerender } = render(shown('bill-8'));
  fireEvent.click(screen.getByRole('button', { name: 'Pay Online for Utility Bill UTIL-9' }));
  expect(pay).toHaveBeenCalledWith(ITEM);
  rerender(shown('bill-9'));
  expect(screen.getByRole('button', { name: 'Redirecting to pay Utility Bill UTIL-9' })).toHaveTextContent('Redirecting…');
});

it.each([[undefined], [{ stripe_enabled: false, external_payment_url: '' }]])('sends the payer to City Hall when nothing can be paid online: %j', (data) => {
  render(<PayItemControl item={ITEM} user={PERSON} data={data} handlePayOnline={vi.fn()} />);
  expect(screen.getByText('Pay at City Hall')).toBeInTheDocument();
  expect(screen.queryByRole('link')).toBeNull();
});
