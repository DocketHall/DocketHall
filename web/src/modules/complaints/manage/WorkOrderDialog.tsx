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

import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import { useAppForm } from '../../../core/form.js';
import ModalDialog from '../../../core/ModalDialog.jsx';
import CloseDialogButton from '../../../core/CloseDialogButton.jsx';
import ModalHeader from '../../../core/ModalHeader.jsx';
import { api } from '../../../core/api.js';
import { withTold } from '../../../core/mailStatus.js';
import { amountError } from '../../../core/amountFields.js';
import { useToast } from '../../../core/toast.jsx';
import { workOrderToForm } from './caseForms.js';
import { WorkOrderPlace, WorkOrderReporter } from './WorkOrderSource.jsx';
import type { WorkOrder } from '../types.js';
import WordOptions from '../../../core/WordOptions.jsx';
import type { StaffWorkOrderOut } from '../../../core/apiTypes/index.js';

/** Put the answer to a save in the list at once, so that a chosen status does not jump back while the list loads. */
export type ChangeOrders = (next: (now: WorkOrder[]) => WorkOrder[]) => void;

export default function WorkOrderDialog({ order, setWoList, onClose }: { order: WorkOrder; setWoList: ChangeOrders; onClose: () => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: workOrderToForm(order),
    record: order.id,
    send: async ({ estimated_cost }, { changes, opened }) => {
      const wrong = amountError({ estimated_cost });
      if (wrong) throw wrong;
      return api<StaffWorkOrderOut>(`/api/complaints/work-orders/${order.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened });
    },
    done: (updated) => {
      setWoList((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
      onClose();
      showToast(withTold('Work order details saved', updated), 'ok');
    },
  });

  return (
    <ModalDialog
      ariaLabelledBy="edit-wo-title"
      onClose={onClose}
      busy={form.busy}
      className="modal-backdrop"
    >
      <div className="modal-card md">
        <ModalHeader id="edit-wo-title">Edit Work Order — {order.work_order_number}</ModalHeader>
        <Form of={form} className="stack">
          <div className="surface box-pad small-text">
            <WorkOrderPlace wo={order} />
            <div>{order.description}</div>
            <WorkOrderReporter wo={order} />
          </div>
          <div className="row">
            <div className="field field-sm">
              <label htmlFor="wo-edit-crew">Assigned Crew</label>
              <input id="wo-edit-crew" {...form.register('assigned_crew')} />
            </div>
            <div className="field min-sm">
              <label htmlFor="wo-edit-prio">Priority</label>
              <select id="wo-edit-prio" {...form.register('priority')}>
                <WordOptions kind="work_order_priority" only={['low', 'normal', 'high', 'emergency']} />
              </select>
            </div>
          </div>
          <div className="row">
            <div className="field field-sm">
              <label htmlFor="wo-edit-asset">Asset ID (optional)</label>
              <input id="wo-edit-asset" {...form.register('asset_id')} />
            </div>
            <div className="field field-sm">
              <label htmlFor="wo-edit-cost">Estimated Cost (optional)</label>
              <input id="wo-edit-cost" inputMode="decimal" placeholder="e.g. $1,500" {...form.register('estimated_cost')} />
            </div>
          </div>
          <div className="field">
            <label htmlFor="wo-edit-notes">Completion / Staff Notes</label>
            <textarea id="wo-edit-notes" aria-describedby="wo-edit-notes-hint" rows={3} {...form.register('completion_notes')} />
            <p id="wo-edit-notes-hint" className="field-hint">Whoever reported this sees these notes when they check the request number.</p>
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
