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
import { fireEvent, render, screen, within } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import BillRow from '../billing/BillRow.jsx';

const BILL = {
  id: 1, bill_type: 'license', reference_number: 'LIC-1', amount_due: '$75.00', balance_due: '$75.00', amount_paid: '',
  payment_status: 'unpaid', due_date: '2026-12-01', dispute_status: '',
};
const PAID = { payment_status: 'paid', amount_paid: '$75.00' };

function show(bill = {}, actions = {}) {
  const pressed = { onRecordPayment: vi.fn(), onSetStatus: vi.fn(), onReopen: vi.fn(), onDelete: vi.fn(), ...actions };
  const shown = { ...BILL, ...bill };
  render(<table><tbody><BillRow bill={shown} {...pressed} /></tbody></table>);
  return { bill: shown, ...pressed };
}
const openMenu = () => fireEvent.click(screen.getByRole('button', { name: 'More actions for bill LIC-1' }));
const offered = () => screen.getAllByRole('menuitem').map((item) => item.textContent.replace(/ \(opens.*/, ''));
const cell = (place) => screen.getAllByRole('cell')[place];

it.each([
  ['unpaid', {}, ['PDF', 'Mark Paid', 'Waive', 'Delete'], true],
  ['unpaid, with an amount paid', { amount_paid: '$5.00' }, ['PDF', 'Mark Paid', 'Waive'], true],
  ['partly paid', { payment_status: 'partial', amount_paid: '$5.00' }, ['PDF', 'Mark Paid', 'Refund'], true],
  ['paid', PAID, ['Refund', 'Reopen'], false],
  ['waived', { payment_status: 'waived' }, ['Reopen'], false],
  ['refunded', { payment_status: 'refunded' }, ['Reopen'], false],
])('a bill that is %s offers only what can be done with it', (_, bill, items, takesPayment) => {
  show(bill);
  // The PDF is a button of its own once nothing more is to be paid, and in the menu before that.
  expect(Boolean(screen.queryByRole('link', { name: /^PDF/ }))).toBe(!takesPayment);
  expect(Boolean(screen.queryByRole('button', { name: 'Record Payment for bill LIC-1' }))).toBe(takesPayment);
  openMenu();
  expect(offered()).toEqual(items);
});

it.each([
  ['Mark Paid', {}, 'onSetStatus', 'paid'], ['Waive', {}, 'onSetStatus', 'waived'], ['Delete', {}, 'onDelete'],
  ['Refund', PAID, 'onRecordPayment', 'refund'], ['Reopen', PAID, 'onReopen'],
])('%s is done to the bill of its row', (item, fields, action, ...more) => {
  const { bill, [action]: done } = show(fields);
  openMenu();
  fireEvent.click(screen.getByRole('menuitem', { name: item }));
  expect(done.mock.calls).toEqual([[bill, ...more]]);
});

it('opens the PDF of its own bill, which is a receipt once it is paid', () => {
  show(PAID);
  expect(screen.getByRole('link', { name: 'PDF receipt for bill LIC-1 (opens in new tab)' })).toHaveAttribute('href', '/api/payments/bills/1/receipt.pdf');
});

it('opens the PDF of an unpaid bill from the menu', () => {
  show();
  openMenu();
  expect(screen.getByRole('menuitem', { name: 'PDF of bill LIC-1 (opens in new tab)' })).toHaveAttribute('href', '/api/payments/bills/1/receipt.pdf');
});

it('shows the late fee, the contest, the accounts, the payer and what was paid', () => {
  show({
    late_fee_applied: true, dispute_status: 'contested', account_number: 'DOG-7', gl_account_code: '100-4200', payer_name: 'Pat',
    service_address: '12 Elm St', payer_email: 'pat@example.com', description: 'Dog license', amount_paid: '$5.00',
  });
  expect(cell(0)).toHaveTextContent('LIC-1Late FeeContested');
  expect(cell(1)).toHaveTextContent(/Acct: DOG-7GL: 100-4200$/);
  expect(cell(2)).toHaveTextContent(/^Pat12 Elm St$/);
  expect(cell(3)).toHaveTextContent(/^Dog license$/);
  expect(cell(4)).toHaveTextContent(/^\$75\.00Paid: \$5\.00$/);
});

it('says nothing of what a bill does not have', () => {
  show({ dispute_status: 'dismissed', payer_email: 'pat@example.com' });
  expect(cell(0)).toHaveTextContent(/^LIC-1$/);
  expect(within(cell(1)).queryByText(/Acct|GL/)).toBeNull();
  expect(cell(2)).toHaveTextContent(/^—pat@example\.com$/);
  expect(cell(3)).toHaveTextContent(/^—$/);
  expect(cell(4)).toHaveTextContent(/^\$75\.00$/);
});
