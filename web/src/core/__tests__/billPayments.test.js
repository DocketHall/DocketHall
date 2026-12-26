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
import { amountToCents, billStatusLabel, isOwed, remainingCents } from '../billPayments.js';

const BILL = {
  id: 1, bill_type: 'utility', reference_number: 'UTIL-1', amount_due: '$1,100.00', amount_paid: '$40.00',
  payment_status: 'partial', due_date: '2026-12-01', payer_name: 'Pat', dispute_status: '',
};

describe('bill amounts', () => {
  it('reads stored amounts as whole cents', () => {
    expect(['$1,234.50', '65', '0.1', '', null].map(amountToCents)).toEqual([123450, 6500, 10, 0, 0]);
    expect(remainingCents(BILL)).toBe(106000);
  });
});

describe('a statement totaling nothing', () => {
  const zero = { ...BILL, amount_due: '$0.00', amount_paid: '', payment_status: 'unpaid' };

  it('owes nothing and says so', () => {
    expect([isOwed(zero), billStatusLabel(zero)]).toEqual([false, 'Nothing due']);
    expect([isOwed(BILL), billStatusLabel(BILL)]).toEqual([true, 'Partially paid']);
    expect([isOwed({ ...BILL, payment_status: 'paid' }), billStatusLabel({ ...zero, payment_status: 'waived' })]).toEqual([false, 'Waived']);
  });
});
