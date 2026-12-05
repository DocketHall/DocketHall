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
import { api } from '../../../core/api.js';

export default function PermitWorkflowTab({ permit, isManager, onUpdated }) {
  const [wfName, setWfName] = useState('');
  const [wfDept, setWfDept] = useState('');
  const [wfAssign, setWfAssign] = useState('');
  const workflow = permit.workflow_steps || [];

  return (
    <div className="card">
      <h2>Department Review Workflow</h2>
      {isManager && (
        <form
          className="row"
          style={{ marginBottom: '1rem', alignItems: 'flex-end' }}
          onSubmit={async (e) => {
            e.preventDefault();
            if (!wfName.trim()) return;
            const updated = await api(`/api/permits/${permit.id}/workflow`, {
              method: 'POST',
              body: JSON.stringify({ step_name: wfName.trim(), department: wfDept.trim(), assigned_to: wfAssign.trim() }),
            });
            setWfName('');
            setWfDept('');
            setWfAssign('');
            onUpdated(updated);
          }}
        >
          <div className="field" style={{ flex: 2, minWidth: '180px' }}>
            <label>Review Step</label>
            <input placeholder="e.g. Zoning Review, Plan Check, Engineering" required value={wfName} onChange={(e) => setWfName(e.target.value)} />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '140px' }}>
            <label>Department</label>
            <input placeholder="e.g. Planning" value={wfDept} onChange={(e) => setWfDept(e.target.value)} />
          </div>
          <div className="field" style={{ flex: 1, minWidth: '140px' }}>
            <label>Assignee</label>
            <input placeholder="e.g. City Engineer" value={wfAssign} onChange={(e) => setWfAssign(e.target.value)} />
          </div>
          <button type="submit" className="btn sm primary">Add Step</button>
        </form>
      )}
      {!workflow.length ? (
        <p className="muted">No workflow steps recorded yet.</p>
      ) : (
        <table>
          <thead>
            <tr><th>Step</th><th>Department</th><th>Assignee</th><th>Status</th><th>Notes</th>{isManager && <th>Actions</th>}</tr>
          </thead>
          <tbody>
            {workflow.map((w) => (
              <tr key={w.id}>
                <td><strong>{w.step_name}</strong></td>
                <td>{w.department || '—'}</td>
                <td>{w.assigned_to || '—'}</td>
                <td>
                  {isManager ? (
                    <select
                      className="btn sm"
                      style={{ width: 'auto' }}
                      value={w.status}
                      onChange={async (e) => {
                        onUpdated(await api(`/api/permits/${permit.id}/workflow/${w.id}`, {
                          method: 'PATCH',
                          body: JSON.stringify({ status: e.target.value }),
                        }));
                      }}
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
                <td className="muted">{w.notes || '—'}</td>
                {isManager && (
                  <td>
                    <button
                      type="button"
                      className="btn sm danger"
                      onClick={async () => onUpdated(await api(`/api/permits/${permit.id}/workflow/${w.id}`, { method: 'DELETE' }))}
                    >
                      Remove
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
