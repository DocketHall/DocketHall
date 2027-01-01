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

import type { MouseEvent } from 'react';
import { announce } from '../../../core/announce.js';
import { api, formatDateOnly } from '../../../core/api.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { refresh } from '../../../core/loaded.js';
import StatusBadge from '../../../core/StatusBadge.jsx';
import ReinspectionForm from './ReinspectionForm.jsx';
import type { ApplyCase } from './useCaseSelection.js';
import type { UserPayload } from '../../../core/types.js';
import type { Complaint, Reinspection } from '../types.js';
import type { StaffComplaintOut } from '../../../core/apiTypes/index.js';

export default function CaseReinspections({ selected, applyCase, me, canDelete }: {
  selected: Complaint;
  applyCase: ApplyCase;
  me?: UserPayload | null;
  canDelete: boolean;
}) {
  async function remove(e: MouseEvent<HTMLButtonElement>, ri: Reinspection) {
    const restore = holdFocus(e.currentTarget);
    applyCase(await api<StaffComplaintOut>(`/api/complaints/${selected.id}/reinspections/${ri.id}`, { method: 'DELETE' }));
    await refresh('/api/complaints');
    announce('Reinspection removed');
    restore();
  }

  return (
    <details open={(selected.reinspections || []).length > 0} className="divided">
      <summary className="disclosure gap-below-sm">
        Field Inspections &amp; Reinspections ({(selected.reinspections || []).length})
      </summary>
      <div className="stack-md">
      <ReinspectionForm selected={selected} applyCase={applyCase} me={me} />
      {(selected.reinspections || []).length > 0 && (
        <div className="stack-sm">
          {selected.reinspections.map((ri) => (
            <div key={ri.id} className="surface box-pad head-row">
              <span>
                <strong>{ri.outcome === 'extended' ? 'New deadline ' : ''}{formatDateOnly(ri.inspect_date, 'TBD')}</strong> · <StatusBadge kind="reinspection_outcome" status={ri.outcome} /> ({ri.inspector})
                {ri.notes ? ` — ${ri.notes}` : ''}
              </span>
              {canDelete && (
                <button
                  type="button"
                  className="btn sm danger"
                  aria-label={`Remove reinspection on ${formatDateOnly(ri.inspect_date, 'TBD')}`}
                  data-focus-group="reinspection"
                  onClick={(e) => remove(e, ri)}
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
