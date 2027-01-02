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
import DataTable from '../../core/DataTable.jsx';
import RowActions from '../../core/RowActions.jsx';
import RowTextBox from '../../core/RowTextBox.jsx';
import { api } from '../../core/api.js';
import type { RunAction, StaffSpotBooking, StaffSpotOrder, StaffSpotPeriod } from './types.js';
import { formatCents } from '../../core/money.js';
import { inWords } from '../../core/words.js';
import type { SavedTagOut } from '../../core/apiTypes/index.js';

const BASE = '/api/calendar/spots';

/** One spot of an order can be refunded and the others not. */
const paymentOf = (o: StaffSpotOrder, b: StaffSpotBooking) => (
  b.refunded_cents ? `${formatCents(b.refunded_cents)} refunded` : inWords('payment_status', o.payment_status === 'partial_refund' ? 'paid' : o.payment_status)
);

/** Every booking of the season or show, with its payment and sticker or ticket number. */
export default function SpotReservationsTable({ rows, loaded, period, busy, run, cancel }: {
  rows: { o: StaffSpotOrder; b: StaffSpotBooking }[];
  loaded: StaffSpotOrder[] | null;
  period: StaffSpotPeriod;
  busy: boolean;
  run: RunAction;
  cancel: (order: StaffSpotOrder, booking: StaffSpotBooking, refund: boolean) => void;
}) {
  return (
    <div className="card">
      <h2>Reservations</h2>
      {!rows.length ? <p className="muted">{loaded ? 'No reservations yet.' : 'Reservations are not loaded.'}</p> : (
        <div role="region" aria-label="Spot reservations" tabIndex={0} className="scroll-x">
          <DataTable aria-label="Spot reservations">
            <thead><tr><th scope="col">Spot</th><th scope="col">Holder</th><th scope="col">Details</th><th scope="col">Payment</th><th scope="col">Sticker / ticket #</th><th scope="col">Actions</th></tr></thead>
            <tbody>
              {rows.map(({ o, b }) => (
                <tr key={b.id}>
                  <td><strong>{b.map_name} {b.spot_label}</strong><div className="muted">{inWords('spot_status', o.status === 'awaiting_payment' ? o.status : b.status)}</div></td>
                  <td>{o.buyer_name}<div className="muted">{o.buyer_email} {o.buyer_phone}</div><div className="muted">{o.buyer_address}</div></td>
                  <td>
                    {Object.entries(b.answers).filter(([, v]) => v).map(([k, v]) => <div key={k} className="muted">{period.fields.find((f) => f.key === k)?.label || k}: {v}</div>)}
                    {o.has_attachment && <a href={`${BASE}/orders/${o.id}/attachment`}>Download {o.attachment_name}</a>}
                  </td>
                  <td>{paymentOf(o, b)}<div className="muted">{o.payment_method && inWords('payment_method', o.payment_method)} {o.payment_method === 'stripe' ? '' : o.payment_ref}</div>{o.price_reason && <div className="muted">{formatCents(b.price_cents)}, reduced: {o.price_reason}</div>}</td>
                  <td>
                    <RowTextBox
                      aria-label={`Sticker or ticket number for ${b.map_name} ${b.spot_label}`}
                      saved={b.tag_number}
                      maxLength={128}
                      className="input-xs"
                      onSave={(tag_number) => run(() => api<SavedTagOut>(`${BASE}/bookings/${b.id}`, { method: 'PATCH', body: { tag_number } }), 'Number saved')}
                    />
                  </td>
                  <td>
                    {b.status === 'confirmed' && (
                      <RowActions label={`More actions for ${b.map_name} ${b.spot_label}`}>
                        <BusyButton className="btn sm danger" busy={busy} aria-label={`Cancel & refund ${b.map_name} ${b.spot_label}`} onClick={() => cancel(o, b, true)}>Cancel &amp; refund</BusyButton>
                        <BusyButton className="btn sm" busy={busy} aria-label={`Cancel only ${b.map_name} ${b.spot_label}, without a refund`} onClick={() => cancel(o, b, false)}>Cancel only</BusyButton>
                      </RowActions>
                    )}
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
