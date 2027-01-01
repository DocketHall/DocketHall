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
import CloseDialogButton from '../../core/CloseDialogButton.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { api } from '../../core/api.js';
import { useAppForm } from '../../core/form.js';
import { withTold } from '../../core/mailStatus.js';
import type { useToast } from '../../core/toast.jsx';
import type { EditingFoia } from './types.js';
import type { FoiaRequestOut } from '../../core/apiTypes/index.js';

export default function FoiaEditDialog({ editing, onClose, changeRequests, showToast }: {
  /** As it was when the dialog opened: the list may be loaded again while somebody types. */
  editing: EditingFoia;
  onClose: () => void;
  changeRequests: (next: (rows: FoiaRequestOut[]) => FoiaRequestOut[]) => void;
  showToast: ReturnType<typeof useToast>;
}) {
  const { id, request_number, ...values } = editing;
  const form = useAppForm({
    values,
    record: id,
    send: (_, { changes, opened }) => (
      api<FoiaRequestOut>(`/api/records/requests/${id}`, { method: 'PATCH', body: JSON.stringify(changes), opened })
    ),
    done: (updated) => {
      changeRequests((rows) => rows.map((x) => (x.id === id ? updated : x)));
      onClose();
      showToast(withTold('FOIA details saved', updated), 'ok');
    },
  });
  return (
    <ModalDialog
      ariaLabelledBy="edit-foia-title"
      onClose={onClose}
      busy={form.busy}
      className="modal-backdrop"
    >
      <div className="modal-card md">
        <ModalHeader id="edit-foia-title">Edit FOIA Request — {request_number}</ModalHeader>
        <Form of={form} className="stack">
          <div className="row">
            <div className="field field-sm">
              <label htmlFor="foia-edit-assigned">Assigned To</label>
              <input id="foia-edit-assigned" {...form.register('assigned_to')} />
            </div>
            <div className="field field-sm">
              <label htmlFor="foia-edit-due">Due Date</label>
              <input id="foia-edit-due" type="date" {...form.register('due_date')} />
            </div>
          </div>
          <div className="field">
            <label htmlFor="foia-edit-fee">Fee Estimate</label>
            <input id="foia-edit-fee" placeholder="e.g. $25.00" aria-describedby="foia-edit-fee-hint" {...form.register('fee_estimate')} />
            <p id="foia-edit-fee-hint" className="field-hint">One amount such as $25.00, or Free.</p>
          </div>
          <div className="field">
            <label htmlFor="foia-edit-notes">Response Notes</label>
            <textarea id="foia-edit-notes" aria-describedby="foia-edit-notes-hint" rows={3} {...form.register('response_notes')} />
            <p id="foia-edit-notes-hint" className="field-hint">The requester sees this when they check the request, and in the email about a status change. Save it before you change the status. To mark a request fulfilled without a file, say here why there is none.</p>
          </div>
          <div className="actions actions-end">
            <CloseDialogButton />
            <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Saving…' : 'Save Details'}</BusyButton>
          </div>
        </Form>
      </div>
    </ModalDialog>
  );
}
