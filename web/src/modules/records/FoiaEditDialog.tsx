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

import { useState } from 'react';
import ModalHeader from '../../core/ModalHeader.jsx';
import ModalDialog from '../../core/ModalDialog.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { api } from '../../core/api.js';
import { withTold } from '../../core/mailStatus.js';
import { editedFields } from '../../core/recordForm.js';
import { guardNavigation, useUnsavedChanges } from '../../core/unsavedChanges.js';
import type { Dispatch, SetStateAction } from 'react';
import type { useToast } from '../../core/toast.jsx';
import type { EditingFoia, FoiaRequest } from './types.js';

type ShowToast = ReturnType<typeof useToast>;

export default function FoiaEditDialog({ editingFoia, setEditingFoia, savingFoia, setSavingFoia, foiaItems, setFoiaItems, showToast }: {
  editingFoia: EditingFoia;
  setEditingFoia: Dispatch<SetStateAction<EditingFoia | null>>;
  savingFoia: boolean;
  setSavingFoia: (saving: boolean) => void;
  foiaItems: FoiaRequest[];
  setFoiaItems: Dispatch<SetStateAction<FoiaRequest[]>>;
  showToast: ShowToast;
}) {
  const { id: requestId, request_number: _shown, ...typed } = editingFoia;
  const saved: Partial<FoiaRequest> = foiaItems.find((x) => x.id === requestId) || {};
  // The casts name the keys of `typed` itself.
  useUnsavedChanges(Object.keys(typed).some((k) => typed[k as keyof typeof typed] !== (saved[k as keyof typeof typed] || '')));
  const close = () => { if (!savingFoia) guardNavigation(() => setEditingFoia(null)); };
  const [error, setError] = useState<unknown>(null);
  // As it was when the dialog opened: the list may be loaded again while somebody types.
  const [opened] = useState(() => Object.fromEntries(Object.keys(typed).map((k) => [k, saved[k as keyof typeof typed] || ''])));
  return (
    <ModalDialog
      ariaLabelledBy="edit-foia-title"
      onClose={close}
      className="modal-backdrop"
    >
      <div className="modal-card md">
        <ModalHeader id="edit-foia-title" onClose={close}>Edit FOIA Request — {editingFoia.request_number}</ModalHeader>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setSavingFoia(true);
            setError(null);
            try {
              const { id, request_number: _number, ...form } = editingFoia;
              const updated = await api<FoiaRequest>(`/api/records/requests/${id}`, {
                method: 'PATCH',
                body: JSON.stringify(editedFields(opened, form)),
                opened,
              });
              setFoiaItems((prev) => prev.map((x) => (x.id === editingFoia.id ? updated : x)));
              setEditingFoia(null);
              showToast(withTold('FOIA details saved', updated), 'ok');
            } catch (err) {
              setError(err);
            } finally {
              setSavingFoia(false);
            }
          }}
          className="stack"
        >
          <div className="row">
            <div className="field field-sm">
              <label htmlFor="foia-edit-assigned">Assigned To</label>
              <input id="foia-edit-assigned" value={editingFoia.assigned_to} onChange={(e) => { const { value } = e.target; setEditingFoia((f) => ({ ...f!, assigned_to: value })); }} />
            </div>
            <div className="field field-sm">
              <label htmlFor="foia-edit-due">Due Date</label>
              <input id="foia-edit-due" type="date" value={editingFoia.due_date} onChange={(e) => { const { value } = e.target; setEditingFoia((f) => ({ ...f!, due_date: value })); }} />
            </div>
          </div>
          <div className="field">
            <label htmlFor="foia-edit-fee">Fee Estimate</label>
            <input id="foia-edit-fee" value={editingFoia.fee_estimate} onChange={(e) => { const { value } = e.target; setEditingFoia((f) => ({ ...f!, fee_estimate: value })); }} placeholder="e.g. $25.00" aria-describedby="foia-edit-fee-hint" />
            <p id="foia-edit-fee-hint" className="field-hint">One amount such as $25.00, or Free.</p>
          </div>
          <div className="field">
            <label htmlFor="foia-edit-notes">Response Notes</label>
            <textarea id="foia-edit-notes" aria-describedby="foia-edit-notes-hint" rows={3} value={editingFoia.response_notes} onChange={(e) => { const { value } = e.target; setEditingFoia((f) => ({ ...f!, response_notes: value })); }} />
            <p id="foia-edit-notes-hint" className="field-hint">The requester sees this when they check the request, and in the email about a status change. Save it before you change the status. To mark a request fulfilled without a file, say here why there is none.</p>
          </div>
          <FormError error={error} fields={{ assigned_to: 'foia-edit-assigned', due_date: 'foia-edit-due', fee_estimate: 'foia-edit-fee', response_notes: 'foia-edit-notes' }} />
          <div className="actions actions-end">
            <BusyButton type="button" className="btn" busy={savingFoia} onClick={close}>Cancel</BusyButton>
            <BusyButton type="submit" className="btn primary" busy={savingFoia}>{savingFoia ? 'Saving…' : 'Save Details'}</BusyButton>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}
