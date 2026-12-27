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

import { confirmAction } from '../../core/ConfirmDialog.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import { api, formatTime, formatDateOnly } from '../../core/api.js';
import ActionMenu from '../../core/ActionMenu.jsx';
import { announce } from '../../core/announce.js';
import BusyButton from '../../core/BusyButton.jsx';
import { holdFocus } from '../../core/holdFocus.js';
import type { EditingReservation } from './ReservationEditDialog.jsx';
import type { useReservationActions } from './useReservationActions.js';
import type { Reservation } from './types.js';
import { mailIsSetUp } from '../../core/mailStatus.js';
import { shownFee } from '../../core/money.js';

const CONSEQUENCE: Record<string, string> = {
  approved: 'The date is taken for this reservation.',
  cancelled: 'The date opens to others at once.',
  declined: 'The request will not hold the date.',
};

export default function ReservationRow({ r, busyResId, patchReservation, setEditingRes, loadAll }: {
  r: Reservation;
  busyResId: number | null;
  patchReservation: ReturnType<typeof useReservationActions>['patchReservation'];
  setEditingRes: (editing: EditingReservation) => void;
  loadAll: () => Promise<void>;
}) {
  // Every decision is emailed to the person who asked, so say so and take what staff want to tell them.
  async function decide(status: string, verb: string, warning = '') {
    const mail = r.requester_email ? await mailIsSetUp() : false;
    let told = 'No email address was given, so tell them yourself.';
    if (mail) told = `${r.requester_email} is emailed about it.`;
    else if (r.requester_email && mail === false) told = 'Outgoing email is not set up, so tell them yourself.';
    else if (r.requester_email) told = 'Whether email is set up could not be checked, so tell them yourself.';
    const paid = status !== 'approved' && r.payment_status === 'paid' ? ' The fee is marked paid, and this does not refund it.' : '';
    const question = {
      title: `${verb} reservation ${r.reservation_number}?`,
      message: `${warning && `${warning} `}${r.facility_name} on ${formatDateOnly(r.event_date)}, for ${r.requester_name}. ${CONSEQUENCE[status]} ${told}${paid}`,
      confirmLabel: `${verb} Reservation`,
      cancelLabel: 'Go Back',
    };
    const answer = mail
      ? await confirmAction({ ...question, promptLabel: 'Message to the renter (optional, sent in the email)', promptMaxLength: 2000 })
      : await confirmAction(question);
    if (answer === null || answer === false) return;
    const message = typeof answer === 'string' ? answer.trim() : '';
    await patchReservation(r, { status, ...(message && { message_to_renter: message }) }, `${r.reservation_number} ${status}`);
  }

  // A clash that staff can still approve is shown once more, at the moment of approving.
  const approve = () => decide('approved', 'Approve', [r.city_conflict, r.other_requests, r.holiday_note].filter(Boolean).join(' '));

  return (
    <tr>
      <td><strong>{r.reservation_number}</strong></td>
      <td>
        <div><strong>{r.facility_name}</strong></div>
        {r.event_title && <div className="muted small-text">{r.event_title}</div>}
        {r.notes && <div className="muted small-text">Note: {r.notes}</div>}
        {r.staff_notes && <div className="small-text text-link">Staff: {r.staff_notes}</div>}
        {r.city_conflict && <div className="small-text strong text-error">{r.city_conflict}</div>}
        {r.other_requests && r.status !== 'cancelled' && <div className="small-text strong">{r.other_requests}</div>}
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
        <div>{shownFee(r.fee_amount)}</div>
        <select
          aria-label={`Payment status for ${r.reservation_number}`}
          title="Saves when changed"
          data-focus-key={`res-pay-${r.id}`}
          value={r.payment_status}
          className="inline-select"
          aria-disabled={busyResId === r.id || undefined}
          onChange={(e) => patchReservation(r, { payment_status: e.target.value }, 'Payment status updated')}
        >
          <option value="unpaid">Unpaid</option>
          <option value="paid">Paid</option>
          <option value="waived">Waived</option>
        </select>
      </td>
      <td>
        <StatusBadge status={r.status} label={r.status === 'unconfirmed' ? 'Waiting for email confirmation' : undefined}
          style={r.status === 'unconfirmed' ? { whiteSpace: 'normal' } : undefined} />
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
              onClick={approve}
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
                onClick: () => decide('declined', 'Decline'),
              },
              {
                label: 'Reopen Request',
                ariaLabel: `Reopen reservation request ${r.reservation_number}`,
                hidden: r.status !== 'declined',
                disabled: busyResId === r.id,
                onClick: () => patchReservation(r, { status: 'pending' }, `${r.reservation_number} is waiting for review again`),
              },
              {
                label: 'Restore Reservation',
                ariaLabel: `Restore reservation ${r.reservation_number}`,
                hidden: r.status !== 'cancelled',
                disabled: busyResId === r.id,
                onClick: approve,
              },
              {
                label: 'Edit Notes & Fee',
                onClick: () => setEditingRes({
                  original: r,
                  id: r.id,
                  reservation_number: r.reservation_number,
                  fee_amount: r.fee_amount || '',
                  staff_notes: r.staff_notes || '',
                }),
              },
              {
                label: 'Cancel Reservation',
                hidden: r.status === 'cancelled' || r.status === 'declined',
                disabled: busyResId === r.id,
                onClick: () => decide('cancelled', 'Cancel'),
              },
              {
                label: 'Delete',
                danger: true,
                onClick: async () => {
                  const restore = holdFocus();
                  if (!(await confirmAction(`Delete reservation ${r.reservation_number}?`))) return;
                  await api(`/api/calendar/reservations/${r.id}`, { method: 'DELETE' });
                  await loadAll();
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
