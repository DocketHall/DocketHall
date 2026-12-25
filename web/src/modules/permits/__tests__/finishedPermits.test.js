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

const FINISHED = ['denied', 'closed', 'revoked', 'withdrawn', 'expired', 'cancelled'];

const permit = (status, id = 1) => ({
  id,
  status,
  permit_number: `PRM-${id}`,
  assigned_to: 'clerk',
  payment_status: 'unpaid',
  fee_amount: '$100.00',
  workflow_steps: [{ id, status: 'in_progress', department: '', assigned_to: 'clerk', step_name: 'Review' }],
});

describe('finished permits', () => {
  const permits = ['submitted', ...FINISHED].map((status, i) => permit(status, i + 1));

  it.each(['waiting_on_me', 'outstanding_review'])('are left out of the %s queue', (queue) => {
    expect(filterPermits(permits, queue, '', { username: 'clerk' }).map((p) => p.status)).toEqual(['submitted']);
  });

  it('are not listed as unpaid in My Account', () => {
    expect(account.unpaid({ permits }).map((row) => row.item_id)).toEqual([1]);
  });

  it.each(FINISHED)('offer no online payment when %s', (status) => {
    render(React.createElement(ApplicantStatus, { permit: permit(status), paymentsEnabled: true, amountDue: '$100.00' }));
    expect(screen.queryByRole('button', { name: /Pay Fee Online/ })).toBeNull();
  });
});
