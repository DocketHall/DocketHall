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

import { useWatch } from 'react-hook-form';
import ModalHeader from '../../core/ModalHeader.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { api } from '../../core/api.js';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { formatCents, readCents } from '../../core/money.js';
import { withTold } from '../../core/mailStatus.js';
import { changedFields } from '../../core/formFields.js';
import { useToast } from '../../core/toast.jsx';
import type { Reservation } from './types.js';
import type { ReservationOut } from '../../core/apiTypes/index.js';

/** What staff may change each status to here. The server owns the rule (reservations.py) and refuses the rest. */
const DECISIONS: Record<string, [string, string][]> = {
  unconfirmed: [['approved', 'Approve'], ['declined', 'Decline'], ['cancelled', 'Cancel the reservation']],
  pending: [['approved', 'Approve'], ['declined', 'Decline'], ['cancelled', 'Cancel the reservation']],
  approved: [['cancelled', 'Cancel the reservation']],
  declined: [['restored', 'Restore']],
  cancelled: [['restored', 'Restore']],
};

export default function ReservationEditDialog({ reservation, onClose }: { reservation: Reservation; onClose: () => void }) {
  const showToast = useToast();
  const paid = reservation.payment_status === 'paid';
  const form = useAppForm({
    // An empty status keeps the one it has.
    values: {
      fee_cents: formatCents(reservation.fee_cents), deposit_cents: formatCents(reservation.deposit_cents),
      staff_notes: reservation.staff_notes || '', status: '', message_to_renter: '',
    },
    send: (values, { opened }) => api<ReservationOut>(`/api/calendar/reservations/${reservation.id}`, {
      method: 'PATCH',
      body: JSON.stringify(changedFields(
        { ...values, message_to_renter: values.status ? values.message_to_renter.trim() : '' },
        opened,
      )),
      // The status is not one that the reservation had: the form asks whether to change it.
      opened: { fee_cents: readCents(opened.fee_cents), deposit_cents: readCents(opened.deposit_cents), staff_notes: opened.staff_notes },
    }),
    done: async (saved) => {
      showToast(withTold(`Updated ${reservation.reservation_number}`, saved), 'ok');
      onClose();
      await refresh('/api/calendar');
    },
  });
  const decision = useWatch({ control: form.control, name: 'status' });
  return (
    <ModalDialog
      ariaLabelledBy="edit-res-title"
      onClose={onClose}
      busy={form.busy}
      className="modal-backdrop"
    >
      <div className="modal-card sm">
        <ModalHeader id="edit-res-title">Edit Reservation — {reservation.reservation_number}</ModalHeader>
        <Form of={form} className="stack">
          <div className="field-row">
            {([['fee_cents', 'res-edit-fee', 'Fee Amount'], ['deposit_cents', 'res-edit-deposit', 'Refundable Deposit']] as const).map(([name, id, label]) => (
              <div className="field" key={name}>
                <label htmlFor={id}>{label}</label>
                <input id={id} inputMode="decimal" readOnly={paid} aria-describedby={paid ? 'res-edit-fee-paid' : undefined} placeholder="e.g. $50.00" {...form.register(name)} />
              </div>
            ))}
          </div>
          {paid && <p id="res-edit-fee-paid" className="field-hint">The fee is marked paid. Mark it unpaid before you change the amount.</p>}
          <div className="field">
            <label htmlFor="res-edit-status">Decision</label>
            <select id="res-edit-status" aria-describedby="res-edit-status-hint" {...form.register('status')}>
              <option value="">No change</option>
              {DECISIONS[reservation.status].map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
            <p id="res-edit-status-hint" className="field-hint">The renter is emailed when this changes.</p>
          </div>
          {decision && (
            <div className="field">
              <label htmlFor="res-edit-message">Message to the renter (optional, sent in the email)</label>
              <textarea id="res-edit-message" rows={3} maxLength={2000} {...form.register('message_to_renter')} />
            </div>
          )}
          <div className="field">
            <label htmlFor="res-edit-notes">Staff Notes</label>
            <p id="res-edit-notes-hint" className="field-hint">Only staff see these. To tell the renter something, make a decision above and write the message there.</p>
            <textarea id="res-edit-notes" aria-describedby="res-edit-notes-hint" rows={3} {...form.register('staff_notes')} />
          </div>
          <div className="actions actions-end">
            <CloseDialogButton />
            <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Saving…' : 'Save'}</BusyButton>
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}
