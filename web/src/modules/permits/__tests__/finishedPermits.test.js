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
import { cleanup, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import accountParts from '../account.jsx';
import { filterPermits } from '../permitQueueFilter.js';
import { amountDue } from '../permitFees.js';
import ApplicantStatus from '../workspace/ApplicantStatus.jsx';
import FeeStrip from '../workspace/FeeStrip.jsx';

const account = accountParts.find((part) => part.unpaid);
const FINISHED = ['denied', 'closed', 'revoked', 'withdrawn', 'expired', 'cancelled'];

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

  it('are listed as unpaid in My Account while the server says that they owe something', () => {
    const settled = { ...permit('closed', 99), fee_summary: { balance_due_cents: 0 } };
    expect(account.unpaid({ permits: [permit('closed', 1), settled] }).map((row) => row.item_id)).toEqual([1]);
  });

  it('show in My Account what is left after a part payment', () => {
    const paid = { ...permit('closed'), fee_summary: { fees_assessed_cents: 10000, balance_due_cents: 4000 } };
    expect(account.unpaid({ permits: [paid] }).map((row) => row.amount_cents)).toEqual([4000]);
  });

  const show = (cents) => {
    const props = { permit: { ...permit('closed'), fee_summary: { balance_due_cents: cents } }, paymentsEnabled: true };
    render(React.createElement(ApplicantStatus, { ...props, amountDue: amountDue(props.permit) }));
    render(React.createElement(FeeStrip, props));
    return screen.queryAllByRole('button', { name: /Pay (Fee Online|Now)/ }).length;
  };

  it('offer online payment while something is owed, and not otherwise', () => {
    expect(show(10000)).toBe(2);
    cleanup();
    expect(show(0)).toBe(0);
  });
});
