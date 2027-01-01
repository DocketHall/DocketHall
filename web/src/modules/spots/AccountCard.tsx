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
import DataTable from '../../core/DataTable.jsx';
import { formatDateOnly } from '../../core/api.js';
import { formatCents } from '../../core/money.js';
import { statusBadge } from '../../core/myAccount/statusBadge.jsx';
import { safeHttpUrl } from '../../core/safeUrl.js';
import type { MyAccountSpotOrderOut } from '../../core/apiTypes/index.js';

export type AccountSpotOrder = MyAccountSpotOrderOut;

export default function AccountCard({ user, items: orders }: { user: { email?: string; email_verified?: boolean }; items: AccountSpotOrder[] }) {
  return (
    <div className="card">
      <div className="cluster-between">
        <h2>My Spot Rentals ({orders.length})</h2>
        <a className="btn sm" href="/reserve">Browse Spot Rentals →</a>
      </div>
      {orders.length === 0 ? (
        <p className="muted">
          {!user.email
            ? 'Add an email address above to see spot rentals (such as canoe, kayak, or paddle board racks) matched to your email.'
            : !user.email_verified
              ? `Verify ${user.email} above to link spot rentals matched to your email.`
              : `No spot rentals found for ${user.email}. Use Browse Spot Rentals to reserve one.`}
        </p>
      ) : (
        <div role="region" aria-label="My Spot Rentals" tabIndex={0} className="scroll-x">
          <DataTable aria-label="My Spot Rentals">
            <thead>
              <tr>
                <th scope="col">Reference #</th>
                <th scope="col">Rental</th>
                <th scope="col">Spots</th>
                <th scope="col">Season</th>
                <th scope="col">Status</th>
                <th scope="col">Total</th>
                <th scope="col">Action</th>
              </tr>
            </thead>
            <tbody>
              {orders.map((o) => {
                const href = safeHttpUrl(o.href);
                return (
                  <tr key={o.id}>
                    <td><strong>{o.order_number}</strong></td>
                    <td>{o.name}</td>
                    <td>{o.spots}</td>
                    <td>{formatDateOnly(o.starts_at)} – {formatDateOnly(o.ends_at)}</td>
                    <td>
                      {statusBadge('spot_status', o.status)}
                      {o.status === 'held' && <div className="muted">Open the link we emailed you to finish this request.</div>}
                    </td>
                    <td>{formatCents(o.total_cents)}</td>
                    <td>
                      {href ? (
                        <a
                          className={o.status === 'awaiting_payment' ? 'btn sm primary' : 'btn sm'}
                          href={href}
                          aria-label={`${o.status === 'awaiting_payment' ? 'View / Pay' : 'View'} ${o.name}, ${o.order_number}`}
                        >
                          {o.status === 'awaiting_payment' ? 'View / Pay →' : 'View →'}
                        </a>
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </DataTable>
        </div>
      )}
    </div>
  );
}
