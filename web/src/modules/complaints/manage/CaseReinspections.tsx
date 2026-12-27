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

import { formatDateOnly } from '../../../core/api.js';
import ReinspectionForm from './ReinspectionForm.jsx';
import type { ReinspectionDraft } from './caseForms.js';
import type { useCaseEntryActions } from './useCaseEntryActions.js';
import type { Complaint } from '../types.js';
import { inWords } from '../../../core/words.js';

export default function CaseReinspections({ selected, canDelete, reinspForm, setReinspForm, error, actions }: {
  selected: Complaint;
  canDelete: boolean;
  reinspForm: ReinspectionDraft;
  setReinspForm: (draft: ReinspectionDraft) => void;
  error: unknown;
  actions: ReturnType<typeof useCaseEntryActions>;
}) {
  const { savingReinsp, handleLogReinspection, handleRemoveReinspection } = actions;
  return (
    <details open={(selected.reinspections || []).length > 0} className="divided">
      <summary className="disclosure gap-below-sm">
        Field Inspections &amp; Reinspections ({(selected.reinspections || []).length})
      </summary>
      <div className="stack-md">
      <ReinspectionForm
        selected={selected}
        reinspForm={reinspForm}
        setReinspForm={setReinspForm}
        onSubmit={handleLogReinspection}
        busy={savingReinsp}
        error={error}
      />
      {(selected.reinspections || []).length > 0 && (
        <div className="stack-sm">
          {selected.reinspections!.map((ri) => (
            <div key={ri.id} className="surface box-pad head-row">
              <span>
                <strong>{ri.outcome === 'extended' ? 'New deadline ' : ''}{formatDateOnly(ri.inspect_date, 'TBD')}</strong> · <span className="badge draft">{inWords('reinspection_outcome', ri.outcome)}</span> ({ri.inspector})
                {ri.notes ? ` — ${ri.notes}` : ''}
              </span>
              {canDelete && (
                <button
                  type="button"
                  className="btn sm danger"
                  aria-label={`Remove reinspection on ${formatDateOnly(ri.inspect_date, 'TBD')}`}
                  data-focus-group="reinspection"
                  onClick={(e) => handleRemoveReinspection(e, ri)}
                >
                  ×
                </button>
              )}
            </div>
          ))}
        </div>
      )}
      </div>
    </details>
  );
}
