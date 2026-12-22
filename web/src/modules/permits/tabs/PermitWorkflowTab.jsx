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

import React, { useMemo, useState } from 'react';
import { api, formatDate } from '../../../core/api.js';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { InlineEditable } from '../../../core/InlineEditable.jsx';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import RequestChangesForm from '../RequestChangesForm.jsx';

export function outstandingReviewTags(permit) {
  const steps = permit?.workflow_steps || [];
  return steps
    .filter((w) => w.status === 'in_progress' && (w.department || w.assigned_to))
    .map((w) => {
      const who = w.department && w.assigned_to
        ? `${w.department} (${w.assigned_to})`
        : (w.department || w.assigned_to);
      return {
        id: w.id,
        label: `Outstanding: ${who}`,
        stepName: w.step_name,
        assignedTo: w.assigned_to,
        department: w.department,
        notes: w.notes,
      };
    });
}

export default function PermitWorkflowTab({ permit, isManager, staffUsers = [], onUpdated }) {
  const [messageError, setMessageError] = useState(null);
  const [stepError, setStepError] = useState(null);
  const [wfName, setWfName] = useState('');
  const [wfAssign, setWfAssign] = useState('');
  const [msgText, setMsgText] = useState('');
  const [msgInternal, setMsgInternal] = useState(false);
  const [feedMode, setFeedMode] = useState('messages'); // 'messages' | 'all'
  const [busy, setBusy] = useState(false);
  const [changesStepId, setChangesStepId] = useState(null);
  const showToast = useToast();

  const workflow = permit.workflow_steps || [];
  const messages = useMemo(() => permit.messages || [], [permit.messages]);
  const logs = useMemo(() => permit.activity_log || [], [permit.activity_log]);
  const changesStep = workflow.find((w) => w.id === changesStepId);
  const activeReviews = workflow.filter((w) => w.status === 'in_progress');

  const combinedFeed = useMemo(() => {
    if (feedMode === 'messages' || !isManager) {
      return messages.map((m) => ({ kind: 'message', key: `m-${m.id}`, created_at: m.created_at, item: m }));
    }
    const items = [
      ...messages.map((m) => ({ kind: 'message', key: `m-${m.id}`, created_at: m.created_at, item: m })),
      ...logs.map((l) => ({ kind: 'log', key: `l-${l.id}`, created_at: l.created_at, item: l })),
    ];
    items.sort((a, b) => String(a.created_at || '').localeCompare(String(b.created_at || '')));
    return items;
  }, [feedMode, isManager, messages, logs]);

  async function patchStepStatus(stepId, nextStatus) {
    // The applicant has to be told what to change.
    if (nextStatus === 'revisions_required') {
      setChangesStepId(stepId);
      return;
    }
    setBusy(true);
    try {
      const updated = await api(`/api/permits/${permit.id}/workflow/${stepId}`, {
        method: 'PATCH',
        body: JSON.stringify({ status: nextStatus }),
      });
      onUpdated(updated);
      showToast(`Workflow step updated to ${nextStatus.replace('_', ' ')}`, 'ok');
    } catch (err) {
      showToast(err.message || 'Failed to update workflow step', 'error');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
      <div className="card">
        <h2>{isManager ? 'Department Review Workflow' : 'Review Progress'}</h2>

        {isManager && activeReviews.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '.5rem', marginBottom: '1rem' }}>
            {activeReviews.map((w) => {
              const who = w.department && w.assigned_to
                ? `${w.department} (${w.assigned_to})`
                : (w.department || w.assigned_to || 'Unassigned');
              return (
                <div
                  key={`active-${w.id}`}
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    flexWrap: 'wrap',
                    gap: '.6rem',
                    padding: '.65rem .85rem',
                    borderRadius: '8px',
                    background: '#eff6ff',
                    border: '1px solid #bfdbfe',
                  }}
                >
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '.45rem', flexWrap: 'wrap' }}>
                      <span className="badge" style={{ background: '#dbeafe', color: '#1e40af', fontWeight: 600 }}>
                        Outstanding: {who}
                      </span>
                      <strong>{w.step_name}</strong>
                    </div>
                    {w.notes && (
                      <div className="muted" style={{ fontSize: '.84rem', marginTop: '.25rem' }}>
                        {w.notes}
                      </div>
                    )}
                  </div>
                  <div className="actions">
                    <BusyButton
                      type="button"
                      className="btn sm primary"
                      busy={busy}
                      onClick={() => patchStepStatus(w.id, 'approved')}
                    >
                      Approve Step
                    </BusyButton>
                    <BusyButton
                      type="button"
                      className="btn sm"
                      busy={busy}
                      onClick={() => patchStepStatus(w.id, 'revisions_required')}
                    >
                      Revisions Required
                    </BusyButton>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {isManager && changesStep && (
          <div style={{ marginBottom: '1rem' }}>
            <strong>Request changes: {changesStep.step_name}</strong>
            <RequestChangesForm key={changesStep.id} permit={permit} step={changesStep} onUpdated={onUpdated} onClose={() => setChangesStepId(null)} />
          </div>
        )}

        {isManager && (
          <form
            className="row"
            style={{ marginBottom: '1rem', alignItems: 'flex-end' }}
            onSubmit={async (e) => {
              e.preventDefault();
              setStepError(null);
              if (!wfName.trim()) return;
              setBusy(true);
              try {
                const match = staffUsers.find((u) => u.username === wfAssign.trim());
                const updated = await api(`/api/permits/${permit.id}/workflow`, {
                  method: 'POST',
                  body: JSON.stringify({
                    step_name: wfName.trim(),
                    department: match?.title || '',
                    assigned_to: wfAssign.trim(),
                  }),
                });
                setWfName('');
                setWfAssign('');
                onUpdated(updated);
              } catch (err) {
                setStepError(err);
              } finally {
                setBusy(false);
              }
            }}
          >
            <FormError error={stepError} />
            <div className="field" style={{ flex: 2, minWidth: '180px' }}>
              <label htmlFor="permitworkflowtab-review-step">Review Step (required)</label>
              <input id="permitworkflowtab-review-step" placeholder="e.g. Zoning Review, Plan Check, Engineering" required name="step_name" value={wfName} onChange={(e) => setWfName(e.target.value)} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: '170px' }}>
              <label htmlFor="permitworkflowtab-assignee">Assignee</label>
              {staffUsers.length > 0 ? (
                <select id="permitworkflowtab-assignee"
                  name="assigned_to" value={wfAssign}
                  onChange={(e) => setWfAssign(e.target.value)}
                >
                  <option value="">Unassigned</option>
                  {staffUsers.map((u) => (
                    <option key={u.id} value={u.username}>
                      {u.title ? `${u.title} (${u.username})` : u.username}
                    </option>
                  ))}
                </select>
              ) : (
                <input id="permitworkflowtab-assignee" placeholder="e.g. City Engineer" name="assigned_to" value={wfAssign} onChange={(e) => setWfAssign(e.target.value)} />
              )}
            </div>
            <BusyButton type="submit" className="btn sm primary" busy={busy}>Add Step</BusyButton>
          </form>
        )}

        {isManager && workflow.length > 0 && <p id="workflow-autosave-hint" className="muted">Assignee and status save as soon as you change them.</p>}
        {!workflow.length ? (
          <EmptyState>No workflow steps recorded yet.</EmptyState>
        ) : (
          <div role="region" tabIndex={0} aria-label="Permit workflow" style={{ overflowX: 'auto' }}>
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
                        className="btn sm"
                        style={{ width: 'auto' }}
                        value={w.assigned_to || ''}
                        aria-disabled={busy || undefined}
                        aria-describedby="workflow-autosave-hint"
                        onChange={async (e) => {
                          if (busy) return;
                          setBusy(true);
                          try {
                            const updated = await api(`/api/permits/${permit.id}/workflow/${w.id}`, {
                              method: 'PATCH',
                              body: JSON.stringify({ assigned_to: e.target.value }),
                            });
                            onUpdated(updated);
                          } catch (err) {
                            showToast(err.message || 'Failed to update assignee', 'error');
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
                        className="btn sm"
                        style={{ width: 'auto' }}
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
                        onSave={async (next) => {
                          const updated = await api(`/api/permits/${permit.id}/workflow/${w.id}`, {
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
                          onUpdated(await api(`/api/permits/${permit.id}/workflow/${w.id}`, { method: 'DELETE' }));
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
      </div>

      <div className="card">
        <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
          <h2 style={{ margin: 0 }}>Messages{isManager ? ' & Activity Log' : ''}</h2>
          {isManager && (
            <div className="actions">
              <button aria-pressed={feedMode === 'messages'}
                type="button"
                className={`btn sm${feedMode === 'messages' ? ' active' : ''}`}
                onClick={() => setFeedMode('messages')}
              >
                Messages ({messages.length})
              </button>
              <button aria-pressed={feedMode === 'all'}
                type="button"
                className={`btn sm${feedMode === 'all' ? ' active' : ''}`}
                onClick={() => setFeedMode('all')}
              >
                All Activity ({messages.length + logs.length})
              </button>
            </div>
          )}
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '.5rem', marginBottom: '1rem' }}>
          {!combinedFeed.length ? (
            <EmptyState>No messages yet.</EmptyState>
          ) : combinedFeed.map((entry) => {
            if (entry.kind === 'log') {
              const l = entry.item;
              return (
                <div
                  key={entry.key}
                  style={{
                    padding: '.4rem .75rem',
                    borderRadius: '6px',
                    border: '1px dashed #cbd5e1',
                    background: '#ffffff',
                    fontSize: '.82rem',
                    display: 'flex',
                    justifyContent: 'space-between',
                    gap: '.5rem',
                    flexWrap: 'wrap',
                  }}
                >
                  <span>
                    <span className="badge neutral" style={{ marginRight: '.4rem' }}>{l.action}</span>
                    <strong>{l.actor || 'system'}</strong>
                    {l.note && <span className="muted"> — {l.note}</span>}
                  </span>
                  <span className="muted">{formatDate(l.created_at)}</span>
                </div>
              );
            }
            const m = entry.item;
            return (
              <div
                key={entry.key}
                style={{
                  padding: '.6rem .8rem',
                  borderRadius: '6px',
                  border: '1px solid #e2e8f0',
                  background: m.is_internal ? '#fef3c7' : '#f8fafc',
                }}
              >
                <div className="between" style={{ marginBottom: '.25rem', fontSize: '.82rem' }}>
                  <span>
                    <strong>{m.sender_username}</strong> ({m.sender_role})
                    {m.is_internal && <span className="badge draft" style={{ marginLeft: '.4rem' }}>Internal Staff Note</span>}
                  </span>
                  <span className="muted">{formatDate(m.created_at)}</span>
                </div>
                <div style={{ fontSize: '.9rem', whiteSpace: 'pre-wrap' }}>{m.body}</div>
              </div>
            );
          })}
        </div>

        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setMessageError(null);
            if (!msgText.trim()) return;
            setBusy(true);
            try {
              const updated = await api(`/api/permits/${permit.id}/messages`, {
                method: 'POST',
                body: JSON.stringify({ body: msgText.trim(), is_internal: isManager && msgInternal }),
              });
              setMsgText('');
              setMsgInternal(false);
              onUpdated(updated);
            } catch (err) {
              setMessageError(err);
            } finally {
              setBusy(false);
            }
          }}
        >
          <FormError error={messageError} />
          <div className="field" style={{ marginBottom: '.55rem' }}>
            <textarea aria-label="Write a message (required)" rows={2} required placeholder="Write a message (required)..." name="body" value={msgText} onChange={(e) => setMsgText(e.target.value)} />
          </div>
          <div className="between">
            {isManager ? (
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', fontSize: '.86rem', cursor: 'pointer' }}>
                <input type="checkbox" style={{ width: 'auto' }} checked={msgInternal} onChange={(e) => setMsgInternal(e.target.checked)} />
                <span>Internal staff-only note (hidden from applicant)</span>
              </label>
            ) : <span />}
            <BusyButton type="submit" className="btn sm primary" busy={busy}>Send Message</BusyButton>
          </div>
        </form>
      </div>
    </div>
  );
}
