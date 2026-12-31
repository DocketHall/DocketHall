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
import type { useCodeSections } from './useCodeSections.js';
import RequiredMark from '../../../core/RequiredMark.jsx';
import FormError from '../../../core/FormError.jsx';
import StatusBadge from '../../../core/StatusBadge.jsx';
import CaseFields from './CaseFields.jsx';
import { isClosedStatus } from '../constants.jsx';
import type { Dispatch, SetStateAction } from 'react';
import type { CaseEditForm } from './caseForms.js';
import type { useCaseActions } from './useCaseActions.js';
import type { CodeSection, Complaint } from '../types.js';

export default function CaseForm({
  selected, editForm, setEditForm, codeSections, codeLoad, error, novOn, workOrdersOn, canDelete, showNov, setShowNov, actions,
}: {
  selected: Complaint;
  editForm: CaseEditForm;
  setEditForm: (form: CaseEditForm) => void;
  codeSections: CodeSection[];
  codeLoad: ReturnType<typeof useCodeSections>['codeLoad'];
  error: unknown;
  novOn: boolean;
  workOrdersOn: boolean;
  canDelete: boolean;
  showNov: boolean;
  setShowNov: Dispatch<SetStateAction<boolean>>;
  actions: ReturnType<typeof useCaseActions>;
}) {
  const { saving, creatingWo, handleSaveCase, handleCreateWorkOrder, handleDeleteCase } = actions;
  // A notice issued before staff had to describe the violation cannot be printed until they do.
  const needsObserved = novOn && Boolean(selected.nov_issued_at) && !selected.nov_observed_violation;
  // Closing a case takes an explanation. One closed before that was asked can still be edited.
  const closing = isClosedStatus(editForm.status) && editForm.status !== selected.status;
  return (
    <form onSubmit={handleSaveCase} className="stack">
      <CaseFields editForm={editForm} setEditForm={setEditForm} codeSections={codeSections} codeLoad={codeLoad} />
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
          data-field="investigation_report"
          value={editForm.investigation_report}
          onChange={(e) => setEditForm({ ...editForm, investigation_report: e.target.value })}
        />
      </label>

      <label>
        <div className="muted small-text">
          Internal Staff Notes (PRIVATE — staff only)
        </div>
        <textarea
          className="input"
          rows={2}
          data-field="internal_notes"
          value={editForm.internal_notes}
          onChange={(e) => setEditForm({ ...editForm, internal_notes: e.target.value })}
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
          data-field="final_resolution"
          value={editForm.final_resolution}
          onChange={(e) => setEditForm({ ...editForm, final_resolution: e.target.value })}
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
              data-field="nov_observed_violation"
              value={editForm.nov_observed_violation}
              onChange={(e) => setEditForm({ ...editForm, nov_observed_violation: e.target.value })}
            />
          </label>
          <p id="case-observed-hint" className="muted small-text flush">
            This notice does not say what the city saw. Add it in your own words and save the case, and then you can print the notice.
            Do not copy the complaint: its words can reveal who complained.
          </p>
        </>
      )}

      <FormError error={error} />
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
          <BusyButton type="submit" className="btn primary" busy={saving}>
            {saving ? 'Saving...' : 'Save Case'}
          </BusyButton>
          {novOn && (
            <>
              <button
                type="button"
                className="btn"
                aria-expanded={showNov}
                onClick={() => setShowNov((v) => !v)}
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
              onClick={handleCreateWorkOrder}
            >
              Create Work Order
            </BusyButton>
          )}
        </div>
        {canDelete && (
          <button
            type="button"
            className="btn danger"
            onClick={() => handleDeleteCase(selected)}
          >
            Delete
          </button>
        )}
      </div>
    </form>
  );
}
