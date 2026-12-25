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

import React from 'react';
import { api } from '../../../core/api.js';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { InlineEditable } from '../../../core/InlineEditable.jsx';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import type { PermitDetail, StaffUser, WorkflowStep } from '../detailTypes.js';

/** Every review step; staff change its assignee, status and notes in place. */
export default function WorkflowStepsTable({ permit, workflow, isManager, staffUsers, busy, setBusy, patchStepStatus, onUpdated }: {
  permit: PermitDetail; workflow: WorkflowStep[]; isManager?: boolean; staffUsers: StaffUser[]; busy: boolean; setBusy: (busy: boolean) => void;
  patchStepStatus: (stepId: number, status: string) => void; onUpdated: (permit: PermitDetail) => void;
}) {
  const showToast = useToast();

  return (
    <>
      {isManager && workflow.length > 0 && <p id="workflow-autosave-hint" className="muted">Assignee and status save as soon as you change them.</p>}
      {!workflow.length ? (
        <EmptyState>No workflow steps recorded yet.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Permit workflow" className="table-scroll">
        <DataTable aria-label="Permit workflow">
          <thead>
            <tr><th scope="col">Step</th><th scope="col">Department / Title</th><th scope="col">Assignee</th><th scope="col">Status</th><th scope="col">Notes</th>{isManager && <th scope="col">Actions</th>}</tr>
          </thead>
          <tbody>
            {workflow.map((w) => (
              <tr key={w.id}>
                <td><strong>{w.step_name}</strong></td>
                <td>{w.department || '—'}</td>
                <td>
                  {isManager && staffUsers.length > 0 ? (
                    <select aria-label={`Assignee for ${w.step_name}`}
                      className="btn sm inline-select"
                      value={w.assigned_to || ''}
                      aria-disabled={busy || undefined}
                      aria-describedby="workflow-autosave-hint"
                      onChange={async (e) => {
                        if (busy) return;
                        setBusy(true);
                        try {
                          const updated = await api<PermitDetail>(`/api/permits/${permit.id}/workflow/${w.id}`, {
                            method: 'PATCH',
                            body: JSON.stringify({ assigned_to: e.target.value }),
                          });
                          onUpdated(updated);
                        } catch (err) {
                          showToast((err as Error).message || 'Failed to update assignee', 'error');
                        } finally {
                          setBusy(false);
                        }
                      }}
                    >
                      <option value="">Unassigned</option>
                      {w.assigned_to && !staffUsers.some((u) => u.username === w.assigned_to) && (
                        <option value={w.assigned_to}>{w.assigned_to}</option>
                      )}
                      {staffUsers.map((u) => (
                        <option key={u.id} value={u.username}>
                          {u.title ? `${u.title} (${u.username})` : u.username}
                        </option>
                      ))}
                    </select>
                  ) : (w.assigned_to || '—')}
                </td>
                <td>
                  {isManager ? (
                    <select aria-label={`Status of ${w.step_name}`}
                      className="btn sm inline-select"
                      value={w.status}
                      aria-disabled={busy || undefined}
                      aria-describedby="workflow-autosave-hint"
                      onChange={(e) => { if (!busy) patchStepStatus(w.id, e.target.value); }}
                    >
                      <option value="pending">Pending</option>
                      <option value="in_progress">In Progress</option>
                      <option value="approved">Approved</option>
                      <option value="revisions_required">Revisions Required</option>
                      <option value="na">N/A</option>
                    </select>
                  ) : (
                    <span className={`badge ${w.status === 'approved' ? 'active' : (w.status === 'revisions_required' ? 'disabled' : 'draft')}`}>
                      {w.status.replace('_', ' ')}
                    </span>
                  )}
                </td>
                <td className="muted">
                  {isManager ? (
                    <InlineEditable
                      value={w.notes || ''}
                      placeholder="Add note…"
                      title={`Click to edit step notes: ${w.step_name}`}
                      onSave={async (next: string) => {
                        const updated = await api<PermitDetail>(`/api/permits/${permit.id}/workflow/${w.id}`, {
                          method: 'PATCH',
                          body: JSON.stringify({ notes: next }),
                        });
                        onUpdated(updated);
                      }}
                    />
                  ) : (w.notes || '—')}
                </td>
                {isManager && (
                  <td>
                    <BusyButton
                      type="button"
                      className="btn sm danger"
                      aria-label={`Remove workflow step ${w.step_name || w.id}`}
                      busy={busy}
                      onClick={async () => {
                        if (!(await confirmAction({ message: `Remove the review step "${w.step_name}"?`, confirmLabel: 'Remove', danger: true }))) return;
                        onUpdated(await api<PermitDetail>(`/api/permits/${permit.id}/workflow/${w.id}`, { method: 'DELETE' }));
                      }}
                    >
                      Remove
                    </BusyButton>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </>
  );
}
