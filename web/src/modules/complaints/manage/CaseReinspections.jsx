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

export default function CaseReinspections({ selected, reinspForm, setReinspForm, error, actions }) {
  const { savingReinsp, handleLogReinspection, handleRemoveReinspection } = actions;
  return (
    <details open={(selected.reinspections || []).length > 0} className="u-border-top-1px-solid-gray-200 u-pt-10px">
      <summary className="u-cursor-pointer u-fw-700 u-fs-p8125rem u-mb-8px">
        Field Inspections &amp; Reinspections ({(selected.reinspections || []).length})
      </summary>
      <div className="u-display-grid u-gap-8px">
      <ReinspectionForm
        selected={selected}
        reinspForm={reinspForm}
        setReinspForm={setReinspForm}
        onSubmit={handleLogReinspection}
        busy={savingReinsp}
        error={error}
      />
      {(selected.reinspections || []).length > 0 && (
        <div className="u-display-flex u-dir-column u-gap-4px">
          {selected.reinspections.map((ri) => (
            <div key={ri.id} className="u-fs-75 u-p-4px-8px u-bg-slate-50 u-border-1px-solid-slate-200 u-radius-4px u-display-flex u-justify-space-between u-gap-8px">
              <span>
                <strong>{ri.outcome === 'extended' ? 'New deadline ' : ''}{formatDateOnly(ri.inspect_date, 'TBD')}</strong> · <span className="badge draft">{ri.outcome.replace('_', ' ')}</span> ({ri.inspector})
                {ri.notes ? ` — ${ri.notes}` : ''}
              </span>
              <button
                type="button"
                className="btn sm danger"
                aria-label={`Remove reinspection on ${formatDateOnly(ri.inspect_date, 'TBD')}`}
                data-focus-group="reinspection"
                onClick={(e) => handleRemoveReinspection(e, ri)}
              >
                ×
              </button>
            </div>
          ))}
        </div>
      )}
      </div>
    </details>
  );
}
