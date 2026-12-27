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

import ModalHeader from '../../core/ModalHeader.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { api } from '../../core/api.js';
import { changedFields } from '../../core/formFields.js';
import type { Dispatch, SetStateAction } from 'react';
import type { Reservation, ShowToast } from './types.js';

/** The reservation in the dialog, with the fee and notes as typed. */
export interface EditingReservation {
  original: Reservation;
  id: number;
  reservation_number: string;
  fee_amount: string;
  staff_notes: string;
}

export default function ReservationEditDialog({
  editingRes, setEditingRes, savingRes, setSavingRes, resErr, setResErr, loadAll, showToast,
}: {
  editingRes: EditingReservation;
  setEditingRes: Dispatch<SetStateAction<EditingReservation | null>>;
  savingRes: boolean;
  setSavingRes: (saving: boolean) => void;
  resErr: unknown;
  setResErr: (error: unknown) => void;
  loadAll: () => Promise<void>;
  showToast: ShowToast;
}) {
  const paid = editingRes.original.payment_status === 'paid';
  return (
    <ModalDialog
      ariaLabelledBy="edit-res-title"
      onClose={() => { if (!savingRes) { setEditingRes(null); setResErr(null); } }}
      className="modal-backdrop"
    >
      <div className="modal-card sm">
        <ModalHeader id="edit-res-title" onClose={() => { if (!savingRes) { setEditingRes(null); setResErr(null); } }}>Edit Notes &amp; Fee — {editingRes.reservation_number}</ModalHeader>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setSavingRes(true);
            setResErr(null);
            try {
              await api(`/api/calendar/reservations/${editingRes.id}`, {
                method: 'PATCH',
                body: JSON.stringify(changedFields(
                  { fee_amount: editingRes.fee_amount, staff_notes: editingRes.staff_notes },
                  { fee_amount: editingRes.original.fee_amount || '', staff_notes: editingRes.original.staff_notes || '' },
                )),
              });
              showToast(`Updated ${editingRes.reservation_number}`, 'ok');
              setEditingRes(null);
              await loadAll();
            } catch (err) {
              setResErr(err);
            } finally {
              setSavingRes(false);
            }
          }}
          className="stack"
        >
          <div className="field">
            <label htmlFor="res-edit-fee">Fee Amount</label>
            <input id="res-edit-fee" value={editingRes.fee_amount} readOnly={paid} aria-describedby={paid ? 'res-edit-fee-paid' : undefined} onChange={(e) => { const { value } = e.target; setEditingRes((f) => ({ ...f!, fee_amount: value })); }} placeholder="e.g. $50.00" />
            {paid && <p id="res-edit-fee-paid" className="field-hint">The fee is marked paid. Mark it unpaid before you change the amount.</p>}
          </div>
          <div className="field">
            <label htmlFor="res-edit-notes">Staff Notes</label>
            <p id="res-edit-notes-hint" className="field-hint">Only staff see these. To tell the renter something, use the message box when you approve, decline or cancel.</p>
            <textarea id="res-edit-notes" aria-describedby="res-edit-notes-hint" rows={3} value={editingRes.staff_notes} onChange={(e) => { const { value } = e.target; setEditingRes((f) => ({ ...f!, staff_notes: value })); }} />
          </div>
          <FormError error={resErr} fields={{ fee_amount: 'res-edit-fee', staff_notes: 'res-edit-notes' }} />
          <div className="actions actions-end">
            <BusyButton type="button" className="btn" busy={savingRes} onClick={() => { setEditingRes(null); setResErr(null); }}>Cancel</BusyButton>
            <BusyButton type="submit" className="btn primary" busy={savingRes}>{savingRes ? 'Saving…' : 'Save'}</BusyButton>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}
