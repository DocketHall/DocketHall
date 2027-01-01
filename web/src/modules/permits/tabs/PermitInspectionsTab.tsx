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

import { withTold } from '../../../core/mailStatus.js';
import RowTextBox from '../../../core/RowTextBox.jsx';
import React, { useState } from 'react';
import { api, formatDateOnly } from '../../../core/api.js';
import { NOT_SENT, useAppForm } from '../../../core/form.js';
import { useToast } from '../../../core/toast.jsx';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import InspectionScheduling from './InspectionScheduling.jsx';
import InspectionChecklist from './InspectionChecklist.jsx';
import type { NewItem } from './InspectionChecklist.jsx';
import VisitDay from './VisitDay.jsx';
import VisitResult from './VisitResult.jsx';
import type { Inspection, InspectionChanges, PermitDetail, StaffUser } from '../detailTypes.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

/** A visit is in someone's Assigned to Me list when its inspector holds their username. */
function namesNobody(inspector: string, staff: StaffUser[]) {
  const name = inspector.toLowerCase();
  return Boolean(name) && staff.length > 0 && !staff.some((s) => name.includes(s.username.toLowerCase()));
}

export default function PermitInspectionsTab({ permit, isManager, staffUsers = [], onUpdated }: {
  permit: PermitDetail; isManager?: boolean; staffUsers?: StaffUser[]; onUpdated: (permit: PermitDetail) => void;
}) {
  const [openChecklistId, setOpenChecklistId] = useState<number | null>(null);
  const showToast = useToast();

  const inspections = permit.inspections || [];
  const docs = permit.documents || [];
  const hasActions = isManager || inspections.some((ins) => ins.can_cancel);

  /** `opened` is what a changed text held when the person began. The result is a menu, which shows what it replaces. */
  async function saveInspection(ins: Inspection, body: InspectionChanges, opened?: Partial<Inspection>) {
    const updated = await api<PermitDetailOut>(`/api/permits/${permit.id}/inspections/${ins.id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
      opened,
    });
    onUpdated(updated);
    if (updated.told) showToast(withTold(`${ins.inspection_type} saved`, updated), 'ok');
  }

  async function patchInspection(ins: Inspection, body: InspectionChanges, opened?: Partial<Inspection>) {
    try {
      await saveInspection(ins, body, opened);
    } catch (err) {
      showToast((err as Error).message, 'error');
    }
  }

  // Kept here, so that hiding the checklist keeps what was typed.
  const newItem = useAppForm<NewItem, void>({
    values: { item: '' },
    blankAfter: true,
    send: async ({ item }) => {
      const ins = inspections.find((one) => one.id === openChecklistId);
      if (!ins) return NOT_SENT;
      const checklist = Array.isArray(ins.checklist) ? ins.checklist : [];
      return saveInspection(ins, { checklist: [...checklist, { item: item.trim(), status: 'pending', note: '' }] }, { checklist });
    },
  });

  async function cancelVisit(ins: Inspection) {
    try {
      const updated = await api<PermitDetailOut>(`/api/permits/${permit.id}/inspections/${ins.id}/cancel`, { method: 'POST' });
      onUpdated(updated);
      showToast(withTold(`${ins.inspection_type} cancelled`, updated), 'ok');
    } catch (err) {
      showToast((err as Error).message, 'error');
    }
  }

  return (
    <div className="card">
      <h2>Inspections &amp; Field Checklists</h2>
      {isManager && <p id="inspection-autosave-hint" className="muted">Result and checklist status save as soon as you change them, and a date, window or inspector when you leave the box. A visit can be given a result from its date on. The applicant is emailed when a result or the day changes.</p>}
      {isManager && (
        <datalist id="permit-inspector-names">
          {staffUsers.map((s) => <option key={s.id} value={s.username} />)}
        </datalist>
      )}
      <InspectionScheduling permit={permit} isManager={isManager} onUpdated={onUpdated} />

      {!inspections.length ? (
        <EmptyState>No inspections scheduled yet.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Permit inspections" className="table-scroll prm-fit-table">
        <DataTable aria-label="Permit inspections">
          <thead>
            <tr><th scope="col">Inspection</th><th scope="col">Date &amp; Window</th><th scope="col">Inspector</th><th scope="col">Checklist</th><th scope="col">Result</th><th scope="col">Notes</th>{hasActions && <th scope="col">Actions</th>}</tr>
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
                      {isManager && ins.result === 'scheduled' ? <VisitDay ins={ins} patchInspection={patchInspection} /> : (
                        <>
                          <div>{formatDateOnly(ins.scheduled_date, 'TBD')}</div>
                          {ins.requested_window && <div className="muted fine-print">{ins.requested_window}</div>}
                        </>
                      )}
                    </td>
                    <td>
                      {isManager ? (
                        <RowTextBox aria-label={`Inspector of ${ins.inspection_type}`}
                          className="inline-select"
                          list="permit-inspector-names"
                          placeholder="Not assigned"
                          maxLength={1000}
                          saved={ins.inspector}
                          aria-describedby="inspection-autosave-hint"
                          onSave={(inspector) => patchInspection(ins, { inspector })}
                        />
                      ) : (ins.inspector || '—')}
                      {isManager && namesNobody(ins.inspector || '', staffUsers) && (
                        <div className="text-warn fine-print">Nobody who can manage permits has this name, so the visit is in nobody’s Assigned to Me list.</div>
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
                    <td><VisitResult ins={ins} checklist={cl} isManager={isManager} patchInspection={patchInspection} /></td>
                    <td className="muted">{ins.notes || '—'}</td>
                    {hasActions && !isManager && (
                      <td>
                        {ins.can_cancel && (
                          <button type="button" className="btn sm danger" aria-label={`Cancel inspection ${ins.inspection_type}`} onClick={() => cancelVisit(ins)}>
                            Cancel
                          </button>
                        )}
                      </td>
                    )}
                    {isManager && (
                      <td>
                        <button
                          type="button"
                          className="btn sm danger"
                          aria-label={`Remove inspection ${ins.inspection_type || ins.id}`}
                          onClick={async () => {
                            const updated = await api<PermitDetailOut>(`/api/permits/${permit.id}/inspections/${ins.id}`, { method: 'DELETE' });
                            onUpdated(updated);
                            showToast(withTold(`${ins.inspection_type} removed`, updated), 'ok');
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
                      newItem={newItem} onUpdated={onUpdated}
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
