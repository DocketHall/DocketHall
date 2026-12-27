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
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import account from '../account.jsx';
import { filterPermits } from '../permitQueueFilter.js';
import ApplicantStatus from '../workspace/ApplicantStatus.jsx';
import FeeStrip from '../workspace/FeeStrip.jsx';

const FINISHED = ['denied', 'closed', 'revoked', 'withdrawn', 'expired', 'cancelled'];
const PAYABLE = ['closed', 'expired'];
const UNPAYABLE = ['denied', 'withdrawn', 'revoked', 'cancelled'];

const permit = (status, id = 1) => ({
  id,
  status,
  permit_number: `PRM-${id}`,
  assigned_to: 'clerk',
  payment_status: 'unpaid',
  fee_amount: '$100.00',
  fee_summary: { balance_due_cents: 10000 },
  workflow_steps: [{ id, status: 'in_progress', department: '', assigned_to: 'clerk', step_name: 'Review' }],
});

describe('finished permits', () => {
  const permits = ['submitted', ...FINISHED].map((status, i) => permit(status, i + 1));

  it.each(['waiting_on_me', 'outstanding_review'])('are left out of the %s queue', (queue) => {
    expect(filterPermits(permits, queue, '', { username: 'clerk' }).map((p) => p.status)).toEqual(['submitted']);
  });

  it('are listed as unpaid in My Account unless checkout refuses them', () => {
    const rows = account.unpaid({ permits: [...permits, { ...permit('draft', 99), fee_summary: { balance_due_cents: 0 } }] });
    expect(rows.map((row) => permits[row.item_id - 1].status)).toEqual(['submitted', ...PAYABLE]);
  });

  it('show in My Account what is left after a part payment', () => {
    const paid = { ...permit('closed'), fee_summary: { fees_assessed_cents: 10000, balance_due_cents: 4000 } };
    expect(account.unpaid({ permits: [paid] }).map((row) => row.amount_cents)).toEqual([4000]);
  });

  const pay = (status) => ({ permit: permit(status), paymentsEnabled: true, amountDue: '$100.00' });
  const strip = (status) => ({ ...pay(status), permit: { ...permit(status), fee_summary: { balance_due_cents: 10000 } } });

  it.each(PAYABLE)('still offer online payment when %s', (status) => {
    render(React.createElement(ApplicantStatus, pay(status)));
    render(React.createElement(FeeStrip, strip(status)));
    expect(screen.getByRole('button', { name: /Pay Fee Online/ })).toBeTruthy();
    expect(screen.getByRole('button', { name: /Pay Now/ })).toBeTruthy();
  });

  it.each(UNPAYABLE)('offer no online payment when %s', (status) => {
    render(React.createElement(ApplicantStatus, pay(status)));
    render(React.createElement(FeeStrip, strip(status)));
    expect(screen.queryByRole('button', { name: /Pay (Fee Online|Now)/ })).toBeNull();
  });
});
