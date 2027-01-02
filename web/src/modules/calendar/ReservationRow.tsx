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

import StatusBadge from '../../core/StatusBadge.jsx';
import { api, formatTime, formatDateOnly } from '../../core/api.js';
import { formatCents } from '../../core/money.js';
import ActionMenu from '../../core/ActionMenu.jsx';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import { holdFocus } from '../../core/holdFocus.js';
import { refresh } from '../../core/loaded.js';
import type { useReservationActions } from './useReservationActions.js';
import type { Reservation } from './types.js';
import WordOptions from '../../core/WordOptions.jsx';

type Patch = ReturnType<typeof useReservationActions>['patchReservation'];

/** Back to the status it had before it was declined or cancelled. */
function restoring(r: Reservation, patchReservation: Patch) {
  const [label, now] = r.approved_before_end ? ['Restore as Approved', 'approved'] : ['Restore as Pending', 'waiting for review'];
  return {
    label,
    ariaLabel: `Restore reservation ${r.reservation_number}`,
    hidden: r.status !== 'cancelled' && r.status !== 'declined',
    onClick: () => patchReservation(r, { status: 'restored' }, `${r.reservation_number} is ${now} again`),
  };
}

/** What became of the deposit, once staff said so. */
function depositNote(r: Reservation) {
  if (r.deposit_returned_cents == null) return '';
  const kept = r.deposit_cents - r.deposit_returned_cents;
  return [
    `Deposit on ${formatDateOnly(r.deposit_settled_on)}:`,
    r.deposit_returned_cents > 0 && `${formatCents(r.deposit_returned_cents)} given back (${r.deposit_reference})${kept ? ',' : ''}`,
    kept > 0 && `${formatCents(kept)} kept. ${r.deposit_kept_reason}`,
  ].filter(Boolean).join(' ');
}

/** The city has a deposit of this renter, and nobody said yet what became of it. */
function depositIsHeld(r: Reservation) {
  return r.payment_status === 'paid' && r.deposit_cents > 0 && r.deposit_returned_cents == null;
}

export default function ReservationRow({ r, busyResId, patchReservation, setEditingRes, setDepositRes, setAgreementRes }: {
  r: Reservation;
  busyResId: number | null;
  patchReservation: Patch;
  setEditingRes: (reservation: Reservation) => void;
  setDepositRes: (reservation: Reservation) => void;
  setAgreementRes: (reservation: Reservation) => void;
}) {
  // The server asks before it declines or cancels, and before an approval that clashes with something.
  const decide = (status: string) => patchReservation(r, { status }, `${r.reservation_number} ${status}`);

  const deposit = depositNote(r);

  return (
    <tr>
      <td><strong>{r.reservation_number}</strong></td>
      <td>
        <div><strong>{r.facility_name}</strong></div>
        {r.event_title && <div className="muted small-text">{r.event_title}</div>}
        {r.notes && <div className="muted small-text">Note: {r.notes}</div>}
        {r.staff_notes && <div className="small-text text-link">Staff: {r.staff_notes}</div>}
        {r.city_conflict && <div className="small-text strong text-error">{r.city_conflict}</div>}
        {r.other_requests && <div className="small-text strong">{r.other_requests}</div>}
        {r.holiday_note && <div className="small-text strong">{r.holiday_note}</div>}
      </td>
      <td>
        <div>{formatDateOnly(r.event_date)}</div>
        <div className="muted small-text">
          {r.rental_mode === 'hourly' && r.start_time && r.end_time
            ? `${formatTime(r.start_time)}–${formatTime(r.end_time)} (Hourly)`
            : 'Full Day (24hrs)'}
        </div>
      </td>
      <td>
        <div>{r.requester_name}</div>
        <div className="muted small-text">
          {[r.requester_email, r.requester_phone].filter(Boolean).join(' · ') || '—'}
        </div>
        {r.contact_verified === false && (
          <div className="small-text strong">
            Contact not verified. {r.status === 'pending' ? 'This request does not hold the date.' : ''}
          </div>
        )}
      </td>
      <td>
        <div>{r.fee_text}</div>
        {r.fee_note && r.fee_note !== r.fee_text && <div className="muted small-text">{r.fee_note}</div>}
        <select
          aria-label={`Payment status for ${r.reservation_number}`}
          title="Saves when changed"
          data-focus-key={`res-pay-${r.id}`}
          value={r.payment_status}
          className="inline-select"
          aria-disabled={busyResId === r.id || undefined}
          onChange={(e) => patchReservation(r, { payment_status: e.target.value }, 'Payment status updated')}
        >
          <WordOptions kind="payment_status" only={['unpaid', 'paid', 'waived']} />
        </select>
        {deposit && <div className="muted small-text">{deposit}</div>}
      </td>
      <td>
        <StatusBadge kind="reservation_status" status={r.status} wrap={r.status === 'unconfirmed'} />
      </td>
      <td>
        <div className="actions">
          {(r.status === 'pending' || r.status === 'unconfirmed') && (
            <BusyButton
              type="button"
              className="btn sm primary"
              aria-label={`Approve reservation ${r.reservation_number}`}
              data-focus-key={`res-approve-${r.id}`}
              data-focus-group="res-approve"
              busy={busyResId === r.id}
              onClick={() => decide('approved')}
            >
              Approve
            </BusyButton>
          )}
          <ActionMenu
            label={`More actions for reservation ${r.reservation_number}`}
            items={[
              {
                label: 'Decline',
                ariaLabel: `Decline reservation ${r.reservation_number}`,
                hidden: r.status !== 'pending',
                disabled: busyResId === r.id,
                onClick: () => decide('declined'),
              },
              { ...restoring(r, patchReservation), disabled: busyResId === r.id },
              {
                label: 'Edit or Write to Renter',
                onClick: () => setEditingRes(r),
              },
              {
                label: 'Rental Agreement',
                ariaLabel: `Rental agreement accepted for ${r.reservation_number}`,
                hidden: !r.agreed_at,
                onClick: () => setAgreementRes(r),
              },
              {
                label: 'Record Deposit',
                ariaLabel: `Record the deposit of reservation ${r.reservation_number}`,
                hidden: !depositIsHeld(r),
                onClick: () => setDepositRes(r),
              },
              {
                label: 'Undo Deposit Record',
                ariaLabel: `Undo the deposit record of reservation ${r.reservation_number}`,
                hidden: !deposit,
                onClick: async () => {
                  const restore = holdFocus();
                  await api(`/api/calendar/reservations/${r.id}/deposit`, { method: 'DELETE' });
                  await refresh('/api/calendar');
                  announce(`Undid the deposit record of ${r.reservation_number}`);
                  restore();
                },
              },
              {
                label: 'Cancel Reservation',
                hidden: r.status === 'cancelled' || r.status === 'declined',
                disabled: busyResId === r.id,
                onClick: () => decide('cancelled'),
              },
              {
                label: 'Delete',
                danger: true,
                onClick: async () => {
                  const restore = holdFocus();
                  await api(`/api/calendar/reservations/${r.id}`, { method: 'DELETE' });
                  await refresh('/api/calendar');
                  announce(`Deleted reservation ${r.reservation_number}`);
                  restore();
                },
              },
            ]}
          />
        </div>
      </td>
    </tr>
  );
}
