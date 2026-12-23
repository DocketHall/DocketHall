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
import FormError from '../../../core/FormError.jsx';
import CaseFields from './CaseFields.jsx';

export default function CaseForm({
  selected, editForm, setEditForm, codeSections, error, novOn, workOrdersOn, showNov, setShowNov, actions,
}) {
  const { saving, creatingWo, handleSaveCase, handleCreateWorkOrder, handleDeleteCase } = actions;
  return (
    <form onSubmit={handleSaveCase} className="u-display-grid u-gap-10px">
      <CaseFields editForm={editForm} setEditForm={setEditForm} codeSections={codeSections} />
      {selected.linked_code_section && (
        <div className="u-background-slate-50 u-border-1px-solid-slate-200 u-border-radius-6px u-padding-8px u-font-size-12px">
          <strong>Cited Code § {selected.linked_code_section.section_number} ({selected.linked_code_section.title}):</strong>{' '}
          <span className="muted">{selected.linked_code_section.summary || 'See Municipal Code.'}</span>
        </div>
      )}

      <label>
        <div className="muted u-font-size-12px">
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
        <div className="muted u-font-size-12px">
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
        <div className="muted u-font-size-12px">
          Final Resolution (PUBLIC Log Book)
        </div>
        <textarea
          className="input"
          rows={2}
          data-field="final_resolution"
          value={editForm.final_resolution}
          onChange={(e) => setEditForm({ ...editForm, final_resolution: e.target.value })}
        />
      </label>

      <FormError error={error} />
      <div className="u-display-flex u-gap-8px u-flex-wrap-wrap u-justify-content-space-between">
        <div className="u-display-flex u-gap-8px u-flex-wrap-wrap">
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
              <a
                className="btn"
                href={`/api/complaints/${selected.id}/nov-pdf`}
                target="_blank"
                rel="noreferrer"
              >
                NOV / Citation PDF
              <span className="sr-only"> (opens in new tab)</span></a>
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
        <button
          type="button"
          className="btn danger"
          onClick={() => handleDeleteCase(selected)}
        >
          Delete
        </button>
      </div>
    </form>
  );
}
