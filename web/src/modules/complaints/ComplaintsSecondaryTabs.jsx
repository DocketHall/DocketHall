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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { formatStatusLabel } from '../../core/StatusBadge.jsx';
import { api, formatDateOnly } from '../../core/api.js';
import LoadError from '../../core/LoadError.jsx';
import { useOrdinancePresets } from './useOrdinancePresets.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { holdFocus } from '../../core/holdFocus.js';
import RowActions from '../../core/RowActions.jsx';

export function WorkOrdersTab({ list, woList, setWoList, setEditingWo, showToast }) {
  return (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Public Works &amp; 311 Work Orders ({woList.length})</h2>
          <p className="muted" style={{ marginTop: 0, fontSize: '.84rem' }}>Changing a work order&rsquo;s status saves at once.</p>
          {list.error && <LoadError message={list.error} onRetry={list.reload} />}
          {list.loading && !woList.length ? (
            <LoadingSkeleton variant="table" label="Loading work orders…" />
          ) : !woList.length ? !list.error && (
            <EmptyState>No Public Works work orders yet.</EmptyState>
          ) : (
            <div role="region" tabIndex={0} aria-label="Public Works & 311 Work Orders" style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Public Works & 311 Work Orders" style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ textAlign: 'left', borderBottom: '1px solid var(--cd-gray-200)' }}>
                  <th scope="col" style={{ padding: 6 }}>WO #</th>
                  <th scope="col" style={{ padding: 6 }}>Category &amp; Asset</th>
                  <th scope="col" style={{ padding: 6 }}>Location &amp; Description</th>
                  <th scope="col" style={{ padding: 6 }}>Crew</th>
                  <th scope="col" style={{ padding: 6 }}>Status</th>
                </tr>
              </thead>
              <tbody>
                {woList.map((wo) => (
                  <tr key={wo.id} style={{ borderBottom: '1px solid var(--cd-gray-100)' }}>
                    <td style={{ padding: 6 }}><strong>{wo.work_order_number}</strong><div className="muted" style={{ fontSize: '.6875rem' }}>{wo.priority}</div></td>
                    <td style={{ padding: 6 }}>{wo.category}{wo.asset_id && <div className="muted" style={{ fontSize: '.6875rem' }}>Asset: {wo.asset_id}</div>}</td>
                    <td style={{ padding: 6 }}><strong>{wo.location || '—'}</strong><div className="muted" style={{ fontSize: '.6875rem' }}>{wo.description}</div></td>
                    <td style={{ padding: 6 }}>{wo.assigned_crew || 'Unassigned'}</td>
                    <td style={{ padding: 6 }}>
                      <select
                        className="input"
                        aria-label={`Status for work order ${wo.work_order_number}`}
                        title="Saves when changed"
                        style={{ width: 'auto' }}
                        value={wo.status}
                        onChange={async (e) => {
                          const status = e.target.value;
                          if (status === 'cancelled' && !(wo.completion_notes || '').trim() && !(await confirmAction({
                            title: `Cancel ${wo.work_order_number} without a reason?`,
                            message: 'Whoever reported this sees your Completion / Staff Notes when they check the request, and there are none yet. To give a reason, go back, select Edit and write it first.',
                            confirmLabel: 'Cancel Without a Reason',
                            cancelLabel: 'Go Back',
                          }))) return;
                          const updated = await api(`/api/complaints/work-orders/${wo.id}`, {
                            method: 'PATCH',
                            body: JSON.stringify({ status }),
                          });
                          setWoList((prev) => prev.map((x) => (x.id === wo.id ? updated : x)));
                          showToast('Work order updated', 'ok');
                        }}
                      >
                        <option value="open">Open</option>
                        <option value="assigned">Assigned</option>
                        <option value="in_progress">In Progress</option>
                        <option value="completed">Completed</option>
                        <option value="cancelled">Cancelled</option>
                      </select>
                      <RowActions label={`More actions for work order ${wo.work_order_number}`} focusGroup="work-order">
                        <button
                          type="button"
                          className="btn sm"
                          aria-label={`Edit work order ${wo.work_order_number}`}
                          onClick={() => setEditingWo({
                            id: wo.id,
                            work_order_number: wo.work_order_number,
                            assigned_crew: wo.assigned_crew || '',
                            priority: wo.priority || 'normal',
                            asset_id: wo.asset_id || '',
                            estimated_cost: wo.estimated_cost || '',
                            completion_notes: wo.completion_notes || '',
                          })}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="btn sm danger"
                          aria-label={`Delete work order ${wo.work_order_number}`}
                          data-focus-group="work-order"
                          onClick={async (e) => {
                            const restore = holdFocus(e.currentTarget);
                            if (!(await confirmAction(`Delete work order ${wo.work_order_number}?`))) return;
                            await api(`/api/complaints/work-orders/${wo.id}`, { method: 'DELETE' });
                            setWoList((prev) => prev.filter((x) => x.id !== wo.id));
                            showToast('Work order deleted', 'ok');
                            restore();
                          }}
                        >
                          Delete
                        </button>
                      </RowActions>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            </div>
          )}
        </div>
  );
}

export function ReinspectionQueueTab({ list, onOpen }) {
  const reinspQueue = list.items;
  return (
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Reinspection &amp; NOV Compliance Queue</h2>
          {list.error && <LoadError message={list.error} onRetry={list.reload} />}
          {list.loading && !reinspQueue.length ? (
            <LoadingSkeleton variant="table" label="Loading the reinspection queue…" />
          ) : reinspQueue.length === 0 ? !list.error && (
            <EmptyState>No open cases with scheduled reinspections or NOV deadlines.</EmptyState>
          ) : (
            <div role="region" tabIndex={0} aria-label="Reinspection & NOV Compliance Queue" style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Reinspection & NOV Compliance Queue" style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ textAlign: 'left', borderBottom: '1px solid var(--cd-gray-200)' }}>
                  <th scope="col" style={{ padding: '6px' }}>Case #</th>
                  <th scope="col" style={{ padding: '6px' }}>Property</th>
                  <th scope="col" style={{ padding: '6px' }}>Stage</th>
                  <th scope="col" style={{ padding: '6px' }}>Reinspection</th>
                  <th scope="col" style={{ padding: '6px' }}>NOV Deadline</th>
                  <th scope="col" style={{ padding: '6px' }}>Open</th>
                </tr>
              </thead>
              <tbody>
                {reinspQueue.map((rq) => (
                  <tr key={rq.id} style={{ borderBottom: '1px solid var(--cd-gray-100)', background: rq.is_overdue ? 'var(--cd-red-50)' : 'transparent' }}>
                    <td style={{ padding: '6px' }}>
                      <strong>{rq.complaint_number}</strong>
                      {rq.is_overdue && <span className="badge disabled" style={{ marginLeft: 6 }}>Overdue</span>}
                    </td>
                    <td style={{ padding: '6px' }}>{rq.subject_property_address || '—'}</td>
                    <td style={{ padding: '6px' }}><span className="badge neutral">{formatStatusLabel(rq.enforcement_stage)}</span></td>
                    <td style={{ padding: '6px' }}>{formatDateOnly(rq.reinspection_date, '—')}</td>
                    <td style={{ padding: '6px' }}>{formatDateOnly(rq.nov_compliance_deadline, '—')}</td>
                    <td style={{ padding: '6px' }}>
                      <button
                        type="button"
                        className="btn sm"
                        aria-label={`Open reinspection ${rq.complaint_number || rq.id}`}
                        onClick={() => onOpen(rq.id)}
                      >
                        Open
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            </div>
          )}
        </div>
  );
}

export function OralIntakeTab({ oralForm, setOralForm, handleLogOral, saving, error }) {
  const presets = useOrdinancePresets();
  return (
        <form className="card" onSubmit={handleLogOral} style={{ display: 'grid', gap: 10 }}>
          <h2 style={{ margin: 0 }}>Log Oral, Anonymous, or Written Complaint</h2>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(200px, 100%), 1fr))', gap: 10 }}>
            <label>
              <div className="muted" style={{ fontSize: '.75rem' }}>Intake Channel</div>
              <select
                className="input"
                data-field="intake_channel"
                value={oralForm.intake_channel}
                onChange={(e) => setOralForm({ ...oralForm, intake_channel: e.target.value })}
              >
                <option value="oral">Oral (Phone / In-Person)</option>
                <option value="written">Written</option>
                <option value="anonymous">Anonymous</option>
              </select>
            </label>
            <label>
              <div className="muted" style={{ fontSize: '.75rem' }}>Complainant Name (Confidential)</div>
              <input
                className="input"
                data-field="complainant_name"
                value={oralForm.complainant_name}
                onChange={(e) => setOralForm({ ...oralForm, complainant_name: e.target.value })}
              />
            </label>
            <label>
              <div className="muted" style={{ fontSize: '.75rem' }}>Complainant Phone (Confidential)</div>
              <input
                className="input"
                data-field="complainant_phone"
                value={oralForm.complainant_phone}
                onChange={(e) => setOralForm({ ...oralForm, complainant_phone: e.target.value })}
              />
            </label>
            <label>
              <div className="muted" style={{ fontSize: '.75rem' }}>Property / Location</div>
              <input
                className="input"
                data-field="subject_property_address"
                value={oralForm.subject_property_address}
                onChange={(e) => setOralForm({ ...oralForm, subject_property_address: e.target.value })}
              />
            </label>
            <label>
              <div className="muted" style={{ fontSize: '.75rem' }}>Ordinance Section</div>
              <input
                className="input"
                list="staff-ordinance-presets"
                data-field="ordinance_section"
                value={oralForm.ordinance_section}
                onChange={(e) => setOralForm({ ...oralForm, ordinance_section: e.target.value })}
              />
              <datalist id="staff-ordinance-presets">
                {presets.map((o) => <option key={o} value={o} />)}
              </datalist>
            </label>
          </div>
          <label>
            <div className="muted" style={{ fontSize: '.75rem' }}>Conduct Description (required)</div>
            <textarea
              className="input"
              rows={3}
              required
              data-field="conduct_description"
                value={oralForm.conduct_description}
              onChange={(e) => setOralForm({ ...oralForm, conduct_description: e.target.value })}
            />
          </label>
          <FormError error={error} />
          <div style={{ display: 'flex', gap: 8 }}>
            <BusyButton type="submit" className="btn primary" busy={saving}>{saving ? 'Saving…' : 'Save Complaint'}</BusyButton>
          </div>
        </form>
  );
}
