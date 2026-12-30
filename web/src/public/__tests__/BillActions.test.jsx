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
import { describe, expect, it, vi } from 'vitest';
import BillActions from '../payBills/BillActions.jsx';

const BILL = {
  id: 1, bill_type: 'citation', reference_number: 'CIT 1', amount_due: '$100.00', balance_due: '$60.00', amount_paid: '$40.00',
  payment_status: 'partial', due_date: '2026-12-01', dispute_status: '', service_address: '1 Oak St',
};

function show(fields = {}, bill = {}) {
  const pressed = { onPay: vi.fn(), onContest: vi.fn() };
  render(
    <BillActions bill={{ ...BILL, ...bill }} verify="" me={null} canContest paymentsEnabled externalPaymentUrl="" payingId={null} {...pressed} {...fields} />,
  );
  return pressed;
}
const payAt = () => new URL(screen.getByRole('link', { name: /Pay Online/ }).href).searchParams;
const TELLER = 'https://secure.cpteller.com/terminal/portal/?op=X';

describe('what can be done with a bill', () => {
  it('pays or contests the bill that was pressed', () => {
    const { onPay, onContest } = show();
    fireEvent.click(screen.getByRole('button', { name: 'Pay Online for bill CIT 1' }));
    fireEvent.click(screen.getByRole('button', { name: 'Contest citation CIT 1' }));
    expect(onPay.mock.calls[0][0].id).toBe(1);
    expect(onContest.mock.calls[0][0].id).toBe(1);
  });

  it.each([[1, 'Redirecting to pay bill CIT 1'], [2, 'Pay Online for bill CIT 1']])('says it is leaving for the payment page only on the bill being paid (%s)', (payingId, name) => {
    show({ payingId });
    expect(screen.getByRole('button', { name })).toBeInTheDocument();
  });

  it('sends the payer to City Hall when nothing can be paid online', () => {
    show({ paymentsEnabled: false });
    expect(screen.getByText('Pay at City Hall')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Pay Online/ })).toBeNull();
  });

  it.each([
    ['the address on the bill', null, '1 Oak St'],
    ['their own address', { first_name: 'Pat', addresses: [{ line1: '9 Elm St', is_mailing: true }] }, '9 Elm St'],
    ['the address on the bill when they saved none', { first_name: 'Pat', addresses: [] }, '1 Oak St'],
  ])("fills in %s on the city's payment page", (_what, me, address) => {
    show({ paymentsEnabled: false, externalPaymentUrl: TELLER, me });
    expect(payAt().get('Address1')).toBe(address);
    expect(payAt().get('Amount')).toBe('60.00');
  });

  it.each([['paid'], ['waived']])('offers only the PDF of a bill that is %s', (payment_status) => {
    show({}, { payment_status });
    expect(screen.queryAllByRole('button')).toEqual([]);
    expect(screen.queryByText('Pay at City Hall')).toBeNull();
    expect(screen.getByRole('link')).toHaveAttribute('href', '/api/payments/public/bills/CIT%201/receipt.pdf');
  });

  it.each([['another kind of bill', {}, { bill_type: 'utility' }], ['a city that takes no contests here', { canContest: false }, {}]])('cannot contest %s', (_what, fields, bill) => {
    show(fields, bill);
    expect(screen.queryByRole('button', { name: /Contest/ })).toBeNull();
  });

  it('opens the PDF with the detail that opened the bill', () => {
    show({ verify: 'A&B' });
    expect(screen.getByRole('link')).toHaveAttribute('href', '/api/payments/public/bills/CIT%201/receipt.pdf?verify=A%26B');
  });
});
