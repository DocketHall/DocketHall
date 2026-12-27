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
import type { AccountUser, AccountBill } from '../componentTypes.js';
import DataTable from '../DataTable.jsx';
import { formatDateOnly } from '../api.js';
import { remainingCents } from '../billPayments.js';
import { formatCents } from '../money.js';
import { statusBadge } from './statusBadge.jsx';
import { inWords } from '../words.js';

export default function AccountBillsCard({ user, bills }: { user: AccountUser; bills: AccountBill[] }) {
  return (
    <div className="card">
      <div className="cluster-between">
        <h2 className="flush-top">My Utility Bills, Citations &amp; Fees ({bills.length})</h2>
        <a className="btn sm" href="/pay">Look Up by Account / Citation # →</a>
      </div>
      {bills.length === 0 ? (
        <p className="muted">
          {user.email
            ? `No utility bills or citations matched to ${user.email}.`
            : 'Add an email address above to link utility bills and citations, or look up by account/citation # on the public portal.'}
        </p>
      ) : (
        <div role="region" aria-label="My Utility Bills, Citations & Fees" tabIndex={0} className="scroll-x">
          <DataTable aria-label="My Utility Bills, Citations & Fees">
            <thead>
              <tr>
                <th scope="col">Reference #</th>
                <th scope="col">Type</th>
                <th scope="col">Account / Address</th>
                <th scope="col">Description</th>
                <th scope="col">Amount</th>
                <th scope="col">Due Date</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {bills.map(b => (
                <tr key={b.id}>
                  <td><strong>{b.reference_number}</strong></td>
                  <td>{inWords('bill_type', b.bill_type)}</td>
                  <td>{b.account_number || b.service_address || '—'}</td>
                  <td>{b.description || '—'}</td>
                  <td>
                    <strong>{b.amount_due}</strong>
                    {b.payment_status === 'partial' && <div>Still due: {formatCents(remainingCents(b))}</div>}
                  </td>
                  <td>{formatDateOnly(b.due_date, '—')}</td>
                  <td>{statusBadge('bill_status', b.payment_status)}</td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </div>
      )}
    </div>
  );
}
