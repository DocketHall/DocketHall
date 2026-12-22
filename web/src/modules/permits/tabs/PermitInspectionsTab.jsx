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
import { api, formatSize, formatDateOnly } from '../../../core/api.js';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import { confirmAction } from '../../../core/ConfirmDialog.jsx';
import { useToast } from '../../../core/toast.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';

export default function PermitInspectionsTab({ permit, isManager, onUpdated }) {
  const [scheduleError, setScheduleError] = useState(null);
  const [inspType, setInspType] = useState('Final Inspection');
  const [inspDate, setInspDate] = useState('');
  const [inspWindow, setInspWindow] = useState('');
  const [inspInspector, setInspInspector] = useState('');
  const [inspNotes, setInspNotes] = useState('');
  const [openChecklistId, setOpenChecklistId] = useState(null);
  const [newCheckItem, setNewCheckItem] = useState('');
  const [busy, setBusy] = useState(false);
  const showToast = useToast();

  const inspections = permit.inspections || [];
  const docs = permit.documents || [];

  async function patchInspection(ins, body) {
    onUpdated(await api(`/api/permits/${permit.id}/inspections/${ins.id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }));
  }

  return (
    <div className="card">
      <h2>Inspections &amp; Field Checklists</h2>
      {isManager && <p id="inspection-autosave-hint" className="muted">Result and checklist status save as soon as you change them.</p>}
      {!isManager && permit.status !== 'approved' && permit.status !== 'issued' ? (
        <p className="muted" style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 6, padding: '.6rem .8rem', marginBottom: '1rem' }}>
          Self-service inspection scheduling opens once your permit is <strong>Approved</strong> or <strong>Issued</strong>.
        </p>
      ) : (
        <form
          className="row"
          style={{ marginBottom: '1rem', alignItems: 'flex-end' }}
          onSubmit={async (e) => {
            e.preventDefault();
            setScheduleError(null);
            if (busy) return;
            setBusy(true);
            try {
              const updated = await api(`/api/permits/${permit.id}/inspections`, {
                method: 'POST',
                body: JSON.stringify({
                  inspection_type: inspType.trim(),
                  scheduled_date: inspDate,
                  requested_window: inspWindow,
                  inspector: inspInspector.trim(),
                  notes: inspNotes.trim(),
                }),
              });
              setInspDate('');
              setInspWindow('');
              setInspNotes('');
              showToast('Inspection scheduled with field checklist', 'ok');
              onUpdated(updated);
            } catch (err) {
              setScheduleError(err);
            } finally {
              setBusy(false);
            }
          }}
        >
          <FormError error={scheduleError} />
          <div className="field" style={{ flex: 2, minWidth: '180px' }}>
            <label htmlFor="permitinspectionstab-inspection-type">Inspection Type (required)</label>
            <input id="permitinspectionstab-inspection-type"
              list="dockethall-insp-types"
              required
              placeholder="e.g. Footing, Framing, Electrical, Final Inspection"
              name="inspection_type" value={inspType}
              onChange={(e) => setInspType(e.target.value)}
            />
            <datalist id="dockethall-insp-types">
              <option value="Footing Inspection" />
              <option value="Framing Inspection" />
              <option value="Electrical Rough / Final" />
              <option value="Plumbing Rough / Final" />
              <option value="Erosion Control Inspection" />
              <option value="Final Inspection" />
            </datalist>
          </div>
          <div className="field">
            <label htmlFor="permitinspectionstab-requested-scheduled-date">Requested / Scheduled Date</label>
            <input id="permitinspectionstab-requested-scheduled-date" type="date" name="scheduled_date" value={inspDate} onChange={(e) => setInspDate(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="permitinspectionstab-preferred-window">Preferred Window</label>
            <select id="permitinspectionstab-preferred-window" name="requested_window" value={inspWindow} onChange={(e) => setInspWindow(e.target.value)}>
              <option value="">Anytime</option>
              <option value="AM (8am–12pm)">AM (8am–12pm)</option>
              <option value="PM (12pm–4pm)">PM (12pm–4pm)</option>
            </select>
          </div>
          {isManager && (
            <div className="field" style={{ flex: 1, minWidth: '140px' }}>
              <label htmlFor="permitinspectionstab-inspector">Inspector</label>
              <input id="permitinspectionstab-inspector" placeholder="Inspector name" name="inspector" value={inspInspector} onChange={(e) => setInspInspector(e.target.value)} />
            </div>
          )}
          <div className="field" style={{ flex: 2, minWidth: '180px' }}>
            <label htmlFor="permitinspectionstab-notes">Notes</label>
            <input id="permitinspectionstab-notes" placeholder="Access instructions or notes" name="notes" value={inspNotes} onChange={(e) => setInspNotes(e.target.value)} />
          </div>
          <BusyButton type="submit" className="btn sm primary" busy={busy}>{isManager ? 'Schedule Inspection' : 'Request Inspection'}</BusyButton>
        </form>
      )}

      {!inspections.length ? (
        <EmptyState>No inspections scheduled yet.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Permit inspections" style={{ overflowX: 'auto' }}>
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
                      {ins.requested_window && <div className="muted" style={{ fontSize: '.78rem' }}>{ins.requested_window}</div>}
                    </td>
                    <td>{ins.inspector || '—'}</td>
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
                          className="btn sm"
                          style={{ width: 'auto' }}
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
                          {ins.result}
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
                            onUpdated(await api(`/api/permits/${permit.id}/inspections/${ins.id}`, { method: 'DELETE' }));
                          }}
                        >
                          Remove
                        </button>
                      </td>
                    )}
                  </tr>
                  {isOpen && (
                    <tr>
                      <td colSpan={isManager ? 7 : 6} style={{ background: '#f8fafc', padding: '.75rem 1rem' }}>
                        <strong style={{ display: 'block', marginBottom: '.4rem', fontSize: '.88rem' }}>
                          Field Checklist — {ins.inspection_type}
                        </strong>
                        {cl.length === 0 ? (
                          <p className="muted" style={{ margin: '0 0 .5rem' }}>No checklist items yet.</p>
                        ) : (
                          <div style={{ display: 'flex', flexDirection: 'column', gap: '.4rem', marginBottom: '.65rem' }}>
                            {cl.map((ci, idx) => (
                              <div key={idx} style={{ display: 'flex', alignItems: 'center', gap: '.5rem', flexWrap: 'wrap', fontSize: '.86rem' }}>
                                <span style={{ flex: 2, minWidth: 220 }}>{ci.item}</span>
                                {isManager ? (
                                  <>
                                    <select aria-label={`Status of ${ci.item}`}
                                      aria-describedby="inspection-autosave-hint"
                                      className="btn sm"
                                      style={{ width: 'auto' }}
                                      value={ci.status || 'pending'}
                                      onChange={(e) => patchInspection(ins, {
                                        checklist: cl.map((x, j) => (j === idx ? { ...x, status: e.target.value } : x)),
                                      })}
                                    >
                                      <option value="pending">Pending</option>
                                      <option value="pass">Pass</option>
                                      <option value="fail">Fail</option>
                                      <option value="na">N/A</option>
                                    </select>
                                    <input aria-label={`Field note for ${ci.item} (optional)`}
                                      style={{ flex: 1, minWidth: 140 }}
                                      placeholder="Field note (optional)"
                                      defaultValue={ci.note || ''}
                                      onBlur={async (e) => {
                                        if ((e.target.value || '') === (ci.note || '')) return;
                                        await patchInspection(ins, {
                                          checklist: cl.map((x, j) => (j === idx ? { ...x, note: e.target.value } : x)),
                                        });
                                      }}
                                    />
                                  </>
                                ) : (
                                  <span className={`badge ${ci.status === 'pass' ? 'active' : (ci.status === 'fail' ? 'disabled' : 'draft')}`}>
                                    {ci.status || 'pending'}
                                  </span>
                                )}
                              </div>
                            ))}
                          </div>
                        )}
                        {isManager && (
                          <form
                            style={{ display: 'flex', gap: '.4rem', alignItems: 'center' }}
                            onSubmit={async (e) => {
                              e.preventDefault();
                              if (!newCheckItem.trim()) return;
                              await patchInspection(ins, {
                                checklist: [...cl, { item: newCheckItem.trim(), status: 'pending', note: '' }],
                              });
                              setNewCheckItem('');
                            }}
                          >
                            <input aria-label="Add custom checklist item"
                              placeholder="Add custom checklist item…"
                              value={newCheckItem}
                              onChange={(e) => setNewCheckItem(e.target.value)}
                              style={{ flex: 1 }}
                            />
                            <button type="submit" className="btn sm" aria-label={`Add Item to ${ins.inspection_type || 'inspection'} checklist`}>+ Add Item</button>
                          </form>
                        )}
                        <div style={{ marginTop: '.65rem', paddingTop: '.55rem', borderTop: '1px dashed #cbd5e1' }}>
                          <div className="between" style={{ flexWrap: 'wrap', gap: '.4rem', marginBottom: '.35rem' }}>
                            <strong style={{ fontSize: '.83rem' }}>Field Photos &amp; Inspection Attachments</strong>
                            <label className="btn sm" style={{ cursor: 'pointer' }}>
                              + Upload Field Photo / File
                              <input
                                type="file"
                                className="sr-only"
                                aria-disabled={busy || undefined}
                                onChange={async (e) => {
                                  if (busy) return;
                                  const input = e.target;
                                  const f = input.files?.[0];
                                  if (!f) return;
                                  const fd = new FormData();
                                  fd.append('file', f);
                                  fd.append('doc_category', 'Inspection Photo');
                                  fd.append('title', `${ins.inspection_type}: ${f.name}`);
                                  fd.append('inspection_id', String(ins.id));
                                  setBusy(true);
                                  try {
                                    const updated = await api(`/api/permits/${permit.id}/documents`, { method: 'POST', body: fd });
                                    onUpdated(updated);
                                    showToast('Field photo attached to inspection', 'ok');
                                  } catch (err) {
                                    showToast(err.message, 'error');
                                  } finally {
                                    setBusy(false);
                                    input.value = '';
                                  }
                                }}
                              />
                            </label>
                          </div>
                          {docs.filter((d) => d.inspection_id === ins.id).length === 0 ? (
                            <span className="muted" style={{ fontSize: '.8rem' }}>No photos/files attached to this inspection yet.</span>
                          ) : (
                            <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
                              {docs.filter((d) => d.inspection_id === ins.id).map((d) => (
                                <a key={d.id} className="btn sm" href={`/api/permits/${permit.id}/documents/${d.id}/download`} target="_blank" rel="noreferrer">
                                  {d.filename} ({formatSize(d.size_bytes)})
                                <span className="sr-only"> (opens in new tab)</span></a>
                              ))}
                            </div>
                          )}
                        </div>
                      </td>
                    </tr>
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
