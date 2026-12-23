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
    <details open={(selected.reinspections || []).length > 0} style={{ borderTop: '1px solid var(--cd-gray-200)', paddingTop: 10 }}>
      <summary style={{ cursor: 'pointer', fontWeight: 700, fontSize: '.8125rem', marginBottom: 8 }}>
        Field Inspections &amp; Reinspections ({(selected.reinspections || []).length})
      </summary>
      <div style={{ display: 'grid', gap: 8 }}>
      <ReinspectionForm
        selected={selected}
        reinspForm={reinspForm}
        setReinspForm={setReinspForm}
        onSubmit={handleLogReinspection}
        busy={savingReinsp}
        error={error}
      />
      {(selected.reinspections || []).length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          {selected.reinspections.map((ri) => (
            <div key={ri.id} style={{ fontSize: '.75rem', padding: '4px 8px', background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-200)', borderRadius: 4, display: 'flex', justifyContent: 'space-between', gap: 8 }}>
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
