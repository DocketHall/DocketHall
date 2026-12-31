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
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import ModalDialog from '../../../core/ModalDialog.jsx';
import CloseDialogButton from '../../../core/CloseDialogButton.jsx';
import ModalHeader from '../../../core/ModalHeader.jsx';
import { api } from '../../../core/api.js';
import { withTold } from '../../../core/mailStatus.js';
import { amountError } from '../../../core/amountFields.js';
import { editedFields } from '../../../core/recordForm.js';
import { workOrderToForm } from './caseForms.js';
import { WorkOrderPlace, WorkOrderReporter } from './WorkOrderSource.jsx';
import type { Dispatch, FormEvent, SetStateAction } from 'react';
import type { useToast } from '../../../core/toast.jsx';
import type { WorkOrderForm } from './caseForms.js';
import type { WorkOrder } from '../types.js';
import WordOptions from '../../../core/WordOptions.jsx';
import type { StaffWorkOrderOut } from '../../../core/apiTypes/index.js';

/** The work order open in the dialog: what staff can edit, and which one it is. */
export type EditingWorkOrder = WorkOrderForm & Pick<WorkOrder, 'id' | 'work_order_number'>;

/** Put the answer to a save in the list at once, so that a chosen status does not jump back while the list loads. */
export type ChangeOrders = (next: (now: WorkOrder[]) => WorkOrder[]) => void;

export default function WorkOrderDialog({
  editingWo, setEditingWo, savingWo, setSavingWo, woList, setWoList, error, setError, showToast,
}: {
  editingWo: EditingWorkOrder;
  setEditingWo: Dispatch<SetStateAction<EditingWorkOrder | null>>;
  savingWo: boolean;
  setSavingWo: (saving: boolean) => void;
  woList: WorkOrder[];
  setWoList: ChangeOrders;
  error: unknown;
  setError: (key: string, value: unknown) => void;
  showToast: ReturnType<typeof useToast>;
}) {
  const close = () => { setEditingWo(null); setError('wo', null); };
  const saved = woList.find((x) => x.id === editingWo.id);
  // As it was when the dialog opened: the list may be loaded again while somebody types.
  const [opened] = useState(() => workOrderToForm(saved || {}));

  async function handleSave(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const wrong = amountError({ estimated_cost: editingWo.estimated_cost });
    if (wrong) {
      setError('wo', wrong);
      return;
    }
    setSavingWo(true);
    setError('wo', null);
    try {
      const updated = await api<StaffWorkOrderOut>(`/api/complaints/work-orders/${editingWo.id}`, {
        method: 'PATCH',
        body: JSON.stringify(editedFields(opened, editingWo)),
        opened,
      });
      setWoList((prev) => prev.map((x) => (x.id === editingWo.id ? updated : x)));
      setEditingWo(null);
      showToast(withTold('Work order details saved', updated), 'ok');
    } catch (err) {
      setError('wo', err);
    } finally {
      setSavingWo(false);
    }
  }

  return (
    <ModalDialog
      ariaLabelledBy="edit-wo-title"
      onClose={close}
      busy={savingWo}
      className="modal-backdrop"
    >
      <div className="modal-card md">
        <ModalHeader id="edit-wo-title">Edit Work Order — {editingWo.work_order_number}</ModalHeader>
        <form
          onSubmit={handleSave}
          className="stack"
        >
          {saved && (
            <div className="surface box-pad small-text">
              <WorkOrderPlace wo={saved} />
              <div>{saved.description}</div>
              <WorkOrderReporter wo={saved} />
            </div>
          )}
          <div className="row">
            <div className="field field-sm">
              <label htmlFor="wo-edit-crew">Assigned Crew</label>
              <input id="wo-edit-crew" value={editingWo.assigned_crew} onChange={(e) => { const { value } = e.target; setEditingWo((f) => ({ ...f!, assigned_crew: value })); }} />
            </div>
            <div className="field min-sm">
              <label htmlFor="wo-edit-prio">Priority</label>
              <select id="wo-edit-prio" value={editingWo.priority} onChange={(e) => { const { value } = e.target; setEditingWo((f) => ({ ...f!, priority: value })); }}>
                <WordOptions kind="work_order_priority" only={['low', 'normal', 'high', 'emergency']} />
              </select>
            </div>
          </div>
          <div className="row">
            <div className="field field-sm">
              <label htmlFor="wo-edit-asset">Asset ID (optional)</label>
              <input id="wo-edit-asset" value={editingWo.asset_id} onChange={(e) => { const { value } = e.target; setEditingWo((f) => ({ ...f!, asset_id: value })); }} />
            </div>
            <div className="field field-sm">
              <label htmlFor="wo-edit-cost">Estimated Cost (optional)</label>
              <input id="wo-edit-cost" inputMode="decimal" placeholder="e.g. $1,500" value={editingWo.estimated_cost} onChange={(e) => { const { value } = e.target; setEditingWo((f) => ({ ...f!, estimated_cost: value })); }} />
            </div>
          </div>
          <div className="field">
            <label htmlFor="wo-edit-notes">Completion / Staff Notes</label>
            <textarea id="wo-edit-notes" aria-describedby="wo-edit-notes-hint" rows={3} value={editingWo.completion_notes} onChange={(e) => { const { value } = e.target; setEditingWo((f) => ({ ...f!, completion_notes: value })); }} />
            <p id="wo-edit-notes-hint" className="field-hint">Whoever reported this sees these notes when they check the request number.</p>
          </div>
          <FormError error={error} fields={{ assigned_crew: 'wo-edit-crew', priority: 'wo-edit-prio', asset_id: 'wo-edit-asset', estimated_cost: 'wo-edit-cost', completion_notes: 'wo-edit-notes' }} />
          <div className="actions actions-end">
            <CloseDialogButton />
            <BusyButton type="submit" className="btn primary" busy={savingWo}>{savingWo ? 'Saving…' : 'Save Details'}</BusyButton>
          </div>
        </form>
      </div>
    </ModalDialog>
  );
}
