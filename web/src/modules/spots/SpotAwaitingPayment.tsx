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
import BusyButton from '../../core/BusyButton.jsx';
import { api } from '../../core/api.js';
import { formatCents } from '../../core/money.js';
import { formatDateOnly } from '../../core/api.js';
import type { ReceivedPayment, RunAction, StaffSpotOrder, StaffSpotPeriod } from './types.js';
import WordOptions from '../../core/WordOptions.jsx';
import { useUnsavedChanges } from '../../core/unsavedChanges.js';
import type { SpotOrderOut, SpotsReleasedOut } from '../../core/apiTypes/index.js';

const BASE = '/api/calendar/spots';

/** Reservations not yet paid: record a payment, or put the spots back on sale. */
export default function SpotAwaitingPayment({ awaiting, period, received, setReceived, busy, run }: {
  awaiting: StaffSpotOrder[];
  period: StaffSpotPeriod;
  received: ReceivedPayment;
  setReceived: (received: ReceivedPayment) => void;
  busy: boolean;
  run: RunAction;
}) {
  useUnsavedChanges(Boolean(received.payment_ref));
  const releaseAll = () => run(() => api<SpotsReleasedOut>(`${BASE}/periods/${period.id}/release-unpaid`, { method: 'POST' }), 'Released');

  return (
    <div className="card">
      <h2>Awaiting payment ({awaiting.length})</h2>
      <p>
        <BusyButton className="btn sm danger" busy={busy} onClick={releaseAll}>Release all unpaid</BusyButton>
      </p>
      <div className="row">
        <div className="field">
          <label htmlFor="spot-received-method">Paid by</label>
          <select id="spot-received-method" value={received.payment_method} onChange={(e) => setReceived({ ...received, payment_method: e.target.value })}>
            <WordOptions kind="payment_method" only={['check', 'cash']} />
          </select>
        </div>
        <div className="field">
          <label htmlFor="spot-received-ref">{received.payment_method === 'check' ? 'Check number received' : 'Receipt number'}</label>
          <input id="spot-received-ref" maxLength={128} value={received.payment_ref} onChange={(e) => setReceived({ ...received, payment_ref: e.target.value })} />
        </div>
      </div>
      <ul>
        {awaiting.map((o) => (
          <li key={o.id} className="gap-below-sm">
            <strong>{o.buyer_name}</strong>: {o.bookings.map((b) => `${b.map_name} ${b.spot_label}`).join(', ')} · {formatCents(o.total_cents)} due {formatDateOnly(o.pay_by)}{' '}
            <BusyButton className="btn sm primary" busy={busy} aria-label={`Record payment from ${o.buyer_name}`} onClick={async () => {
              if (await run(() => api<SpotOrderOut>(`${BASE}/orders/${o.id}/payment`, { method: 'POST', body: received }), 'Payment recorded')) setReceived({ ...received, payment_ref: '' });
            }}>Record payment</BusyButton>{' '}
            <BusyButton className="btn sm" busy={busy} aria-label={`Release the spots held for ${o.buyer_name}`} onClick={() => run(() => api<SpotsReleasedOut>(`${BASE}/orders/${o.id}/release`, { method: 'POST' }), 'Released')}>Release</BusyButton>
          </li>
        ))}
      </ul>
    </div>
  );
}
