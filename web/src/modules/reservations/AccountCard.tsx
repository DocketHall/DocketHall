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
import { formatDateOnly, formatTime } from '../../core/api.js';
import { hasPayableFee, shownFee } from '../../core/money.js';
import { statusBadge } from '../../core/myAccount/statusBadge.jsx';
import type { AccountReservation } from './types.js';

/** Nothing is owed for these. */
const ENDED = ['declined', 'cancelled'];

export default function AccountCard({ user, items: reservations }: { user: { email?: string }; items: AccountReservation[] }) {
  return (
    <div className="card">
      <div className="cluster-between">
        <h2>My Facility Reservations ({reservations.length})</h2>
        <a className="btn sm" href="/reserve">Browse Reservations &amp; Rentals →</a>
      </div>
      {reservations.length === 0 ? (
        <p className="muted">
          {user.email
            ? `No facility reservations found for ${user.email}.`
            : 'Add an email address above to see facility reservations matched to your email.'}
        </p>
      ) : (
        <div role="region" aria-label="My Facility Reservations" tabIndex={0} className="scroll-x">
          <DataTable aria-label="My Facility Reservations">
            <thead>
              <tr>
                <th scope="col">Confirmation #</th>
                <th scope="col">Facility</th>
                <th scope="col">Event</th>
                <th scope="col">Date &amp; Time</th>
                <th scope="col">Status</th>
                <th scope="col">Fee</th>
              </tr>
            </thead>
            <tbody>
              {reservations.map(r => (
                <tr key={r.id}>
                  <td><strong>{r.reservation_number}</strong></td>
                  <td>{r.facility_name}</td>
                  <td>{r.event_title || '—'}</td>
                  <td>
                    {formatDateOnly(r.event_date)}
                    {r.rental_mode === 'hourly' && r.start_time ? ` (${formatTime(r.start_time)}–${formatTime(r.end_time)})` : ' (Full Day)'}
                  </td>
                  <td>
                    {statusBadge('reservation_status', r.status)}
                    {r.status === 'unconfirmed' && <div className="muted">Open the link we emailed you to finish this request.</div>}
                  </td>
                  <td>
                    {shownFee(r.fee_amount) || 'Free'}{' '}
                    {hasPayableFee(r.fee_amount) && !(r.payment_status === 'unpaid' && ENDED.includes(r.status)) && statusBadge('payment_status', r.payment_status)}
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </div>
      )}
    </div>
  );
}
