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

import React, { useState } from 'react';
import { api, formatDateOnly } from '../../../core/api.js';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import InspectionScheduling from './InspectionScheduling.jsx';
import InspectionChecklist from './InspectionChecklist.jsx';
import type { Inspection, InspectionChanges, PermitDetail, StaffUser } from '../detailTypes.js';

/** A visit is in someone's Assigned to Me list when its inspector holds their username. */
function namesNobody(inspector: string, staff: StaffUser[]) {
  const name = inspector.toLowerCase();
  return Boolean(name) && staff.length > 0 && !staff.some((s) => name.includes(s.username.toLowerCase()));
}

export default function PermitInspectionsTab({ permit, isManager, staffUsers = [], onUpdated }: {
  permit: PermitDetail; isManager?: boolean; staffUsers?: StaffUser[]; onUpdated: (permit: PermitDetail) => void;
}) {
  const [openChecklistId, setOpenChecklistId] = useState<number | null>(null);
  const [newCheckItem, setNewCheckItem] = useState('');
  const [busy, setBusy] = useState(false);

  const inspections = permit.inspections || [];
  const docs = permit.documents || [];

  async function patchInspection(ins: Inspection, body: InspectionChanges) {
    onUpdated(await api<PermitDetail>(`/api/permits/${permit.id}/inspections/${ins.id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }));
  }

  return (
    <div className="card">
      <h2>Inspections &amp; Field Checklists</h2>
      {isManager && <p id="inspection-autosave-hint" className="muted">Result and checklist status save as soon as you change them, and an inspector when you leave the box.</p>}
      {isManager && (
        <datalist id="permit-inspector-names">
          {staffUsers.filter((s) => s.can_manage_permits).map((s) => <option key={s.id} value={s.username} />)}
        </datalist>
      )}
      <InspectionScheduling permit={permit} isManager={isManager} busy={busy} setBusy={setBusy} onUpdated={onUpdated} />

      {!inspections.length ? (
        <EmptyState>No inspections scheduled yet.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Permit inspections" className="table-scroll">
        <DataTable aria-label="Permit inspections">
          <thead>
            <tr><th scope="col">Inspection</th><th scope="col">Date &amp; Window</th><th scope="col">Inspector</th><th scope="col">Checklist</th><th scope="col">Result</th><th scope="col">Notes</th>{isManager && <th scope="col">Actions</th>}</tr>
          </thead>
          <tbody>
            {inspections.map((ins) => {
              const cl = Array.isArray(ins.checklist) ? ins.checklist : [];
              const passedCount = cl.filter((c) => c.status === 'pass' || c.status === 'na').length;
              const failedCount = cl.filter((c) => c.status === 'fail').length;
              const isOpen = openChecklistId === ins.id;
              return (
                <React.Fragment key={ins.id}>
                  <tr>
                    <td><strong>{ins.inspection_type}</strong></td>
                    <td>
                      <div>{formatDateOnly(ins.scheduled_date, 'TBD')}</div>
                      {ins.requested_window && <div className="muted fine-print">{ins.requested_window}</div>}
                    </td>
                    <td>
                      {isManager ? (
                        <input aria-label={`Inspector of ${ins.inspection_type}`}
                          key={ins.inspector}
                          className="inline-select"
                          list="permit-inspector-names"
                          placeholder="Not assigned"
                          maxLength={1000}
                          defaultValue={ins.inspector || ''}
                          aria-describedby="inspection-autosave-hint"
                          onBlur={(e) => {
                            const inspector = e.target.value.trim();
                            if (inspector !== (ins.inspector || '')) patchInspection(ins, { inspector });
                          }}
                        />
                      ) : (ins.inspector || '—')}
                      {isManager && namesNobody(ins.inspector || '', staffUsers) && (
                        <div className="text-warn fine-print">No staff account has this name, so the visit is in nobody’s Assigned to Me list.</div>
                      )}
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn sm"
                        onClick={() => setOpenChecklistId(isOpen ? null : ins.id)}
                      >
                        {isOpen ? 'Hide' : 'Checklist'} ({passedCount}/{cl.length}{failedCount > 0 ? `, ${failedCount} fail` : ''})
                      </button>
                    </td>
                    <td>
                      {isManager ? (
                        <select aria-label={`Result of ${ins.inspection_type}`}
                          className="btn sm inline-select"
                          value={ins.result}
                          aria-describedby="inspection-autosave-hint"
                          onChange={(e) => patchInspection(ins, { result: e.target.value })}
                        >
                          <option value="scheduled">Scheduled</option>
                          <option value="passed">Passed</option>
                          <option value="failed">Failed</option>
                          <option value="partial">Partial</option>
                          <option value="cancelled">Cancelled</option>
                        </select>
                      ) : (
                        <span className={`badge ${ins.result === 'passed' ? 'active' : (ins.result === 'failed' ? 'disabled' : 'draft')}`}>
                          {ins.result === 'scheduled' && !ins.inspector ? 'Requested — awaiting staff' : ins.result}
                        </span>
                      )}
                    </td>
                    <td className="muted">{ins.notes || '—'}</td>
                    {isManager && (
                      <td>
                        <button
                          type="button"
                          className="btn sm danger"
                          aria-label={`Remove inspection ${ins.inspection_type || ins.id}`}
                          onClick={async () => {
                            if (!(await confirmAction({ message: `Remove the ${ins.inspection_type} inspection and its checklist?`, confirmLabel: 'Remove', danger: true }))) return;
                            onUpdated(await api<PermitDetail>(`/api/permits/${permit.id}/inspections/${ins.id}`, { method: 'DELETE' }));
                          }}
                        >
                          Remove
                        </button>
                      </td>
                    )}
                  </tr>
                  {isOpen && (
                    <InspectionChecklist
                      permit={permit} ins={ins} cl={cl} docs={docs} isManager={isManager} patchInspection={patchInspection}
                      newCheckItem={newCheckItem} setNewCheckItem={setNewCheckItem} busy={busy} setBusy={setBusy} onUpdated={onUpdated}
                    />
                  )}
                </React.Fragment>
              );
            })}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}
