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

import { describe, expect, it } from 'vitest';
import { amountToCents, billDocumentTitle, billPagePath, billPdfLabel, remainingCents, takesPayment } from '../billPayments.js';

const BILL = {
  id: 1, bill_type: 'utility', reference_number: 'UTIL-1', amount_due: '$1,100.00', balance_due: '$1,060.00', amount_paid: '$40.00',
  payment_status: 'partial', due_date: '2026-12-01', payer_name: 'Pat', dispute_status: '',
};

it.each([['unpaid', false], ['partial', false], ['waived', false], ['paid', true], ['refunded', true]])('calls the PDF of a bill that is %s a receipt: %s', (status, receipt) => {
  expect(billPdfLabel(status, 'UTIL-1')).toBe(`PDF ${receipt ? 'receipt for' : 'of'} bill UTIL-1 (opens in new tab)`);
  expect(billDocumentTitle(status, 'UTIL-1')).toBe(`${receipt ? 'Receipt for bill' : 'Bill'} UTIL-1`);
});

it('links to the page where a bill is paid', () => {
  expect(billPagePath('CIT 1&2')).toBe('/pay?ref=CIT%201%262');
  expect(billPagePath('')).toBe('/pay');
});

describe('bill amounts', () => {
  it('reads stored amounts as whole cents', () => {
    expect(['$1,234.50', '65', '0.1', '', null].map(amountToCents)).toEqual([123450, 6500, 10, 0, 0]);
    expect(remainingCents(BILL)).toBe(106000);
  });

  it.each([
    ['unpaid', '$5.00', '$0.00', true], ['partial', '$5.00', '$1.00', true], ['paid', '$0.00', '$0.00', true],
    ['paid', '$0.00', '$15.00', false], ['paid', '$5.00', '$5.00', false], ['paid', '$5.00', '$0.00', false], ['waived', '$0.00', '$0.00', false],
  ])('a %s bill of %s with %s paid takes a payment: %s', (payment_status, amount_due, amount_paid, takes) => {
    expect(takesPayment({ payment_status, amount_due, amount_paid })).toBe(takes);
  });
});
