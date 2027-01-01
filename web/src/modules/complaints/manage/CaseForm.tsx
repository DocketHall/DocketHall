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
import BusyButton from '../../../core/BusyButton.jsx';
import RequiredMark from '../../../core/RequiredMark.jsx';
import Form from '../../../core/Form.jsx';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { api } from '../../../core/api.js';
import { refresh } from '../../../core/loaded.js';
import { withTold } from '../../../core/mailStatus.js';
import { useToast } from '../../../core/toast.jsx';
import StatusBadge from '../../../core/StatusBadge.jsx';
import CaseFields from './CaseFields.jsx';
import { isClosedStatus } from '../constants.jsx';
import { caseToForm } from './caseForms.js';
import { useCaseActions } from './useCaseActions.js';
import type { ApplyCase } from './useCaseSelection.js';
import type { Complaint } from '../types.js';
import type { StaffComplaintOut } from '../../../core/apiTypes/index.js';

export default function CaseForm({
  selected, applyCase, novOn, workOrdersOn, canDelete, showNov, onToggleNov, onDeleted, onOrderMade,
}: {
  selected: Complaint;
  applyCase: ApplyCase;
  novOn: boolean;
  workOrdersOn: boolean;
  canDelete: boolean;
  showNov: boolean;
  onToggleNov: () => void;
  onDeleted: () => void;
  onOrderMade: () => void;
}) {
  const showToast = useToast();
  const form = useAppForm({
    values: caseToForm(selected),
    record: selected.id,
    send: async (_, { changes, opened }) => {
      if (!Object.keys(changes).length) {
        showToast('No changes to save', 'ok');
        return NOT_SENT;
      }
      return api<StaffComplaintOut>(`/api/complaints/${selected.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened });
    },
    done: async (updated) => {
      applyCase(updated);
      showToast(withTold('Complaint updated', updated), 'ok');
      await refresh('/api/complaints');
    },
  });
  const status = useWatch({ control: form.control, name: 'status' });
  const { creatingWo, createWorkOrder, deleteCase } = useCaseActions(selected, { onError: form.setError, onOrderMade, onDeleted });
  // A notice issued before staff had to describe the violation cannot be printed until they do.
  const needsObserved = novOn && Boolean(selected.nov_issued_at) && !selected.nov_observed_violation;
  // Closing a case takes an explanation. One closed before that was asked can still be edited.
  const closing = isClosedStatus(status) && status !== selected.status;
  return (
    <Form of={form} className="stack">
      <CaseFields form={form} />
      {selected.linked_code_section && (
        <div className="surface box-pad small-text">
          <strong>Cited Code § {selected.linked_code_section.section_number} ({selected.linked_code_section.title}):</strong>{' '}
          <span className="muted">{selected.linked_code_section.summary || 'See Municipal Code.'}</span>
        </div>
      )}

      <label>
        <div className="muted small-text">
          Written Investigation Report (PUBLIC — omit confidential complainant data!)
        </div>
        <textarea
          className="input"
          rows={3}
          {...form.register('investigation_report')}
        />
      </label>

      <label>
        <div className="muted small-text">
          Internal Staff Notes (PRIVATE — staff only)
        </div>
        <textarea
          className="input"
          rows={2}
          {...form.register('internal_notes')}
        />
      </label>

      <label>
        <div className="muted small-text">
          Final Resolution (PUBLIC Log Book){closing && <RequiredMark />}
        </div>
        <textarea
          className="input"
          rows={2}
          required={closing}
          {...form.register('final_resolution')}
        />
      </label>

      {needsObserved && (
        <>
          <label>
            <div className="muted small-text">Observed Violation (printed on the notice)</div>
            <textarea
              className="input"
              rows={3}
              maxLength={5000}
              aria-describedby="case-observed-hint"
              {...form.register('nov_observed_violation')}
            />
          </label>
          <p id="case-observed-hint" className="muted small-text flush">
            This notice does not say what the city saw. Add it in your own words and save the case, and then you can print the notice.
            Do not copy the complaint: its words can reveal who complained.
          </p>
        </>
      )}

      {workOrdersOn && Boolean(selected.work_orders?.length) && (
        <p className="muted small-text">
          Work orders from this complaint:{' '}
          {selected.work_orders!.map((order, n) => (
            <span key={order.id}>
              {n > 0 && ', '}
              <a href={`/app/complaints-manage/work_orders?edit=order-${order.id}`}>{order.work_order_number}</a>
              {' '}<StatusBadge kind="work_order_status" status={order.status} />
            </span>
          ))}
        </p>
      )}
      <div className="cluster-between">
        <div className="cluster">
          <BusyButton type="submit" className="btn primary" busy={form.busy}>
            {form.busy ? 'Saving...' : 'Save Case'}
          </BusyButton>
          {novOn && (
            <>
              <button
                type="button"
                className="btn"
                aria-expanded={showNov}
                onClick={onToggleNov}
              >
                Issue Notice of Violation
              </button>
              {selected.nov_issued_at && selected.nov_observed_violation && (
                <a
                  className="btn"
                  href={`/api/complaints/${selected.id}/nov-pdf`}
                  target="_blank"
                  rel="noreferrer"
                >
                  NOV / Citation PDF
                <span className="sr-only"> (opens in new tab)</span></a>
              )}
            </>
          )}
          {workOrdersOn && (
            <BusyButton
              type="button"
              className="btn"
              busy={creatingWo}
              onClick={createWorkOrder}
            >
              Create Work Order
            </BusyButton>
          )}
        </div>
        {canDelete && (
          <button
            type="button"
            className="btn danger"
            onClick={deleteCase}
          >
            Delete
          </button>
        )}
      </div>
    </Form>
  );
}
