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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import ModalHeader from '../../core/ModalHeader.jsx';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import { api, todayIso, formatDateOnly } from '../../core/api.js';
import ModalDialog from '../../core/ModalDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import { changedRecordFields } from '../../core/recordForm.js';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../records/shared/useKeepFocus.js';
import FormError from '../../core/FormError.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import RowActions from '../../core/RowActions.jsx';

const COMPLIANCE_TABS = ['directory', 'add'];

const PROGRAM_TYPES = [
  'Rental Housing',
  'Short-Term Rental (STR)',
  'Commercial Fire Safety',
  'Backflow / FOG',
  'Other',
];

const EMPTY_FORM = {
  program_type: 'Rental Housing',
  property_address: '',
  parcel_id: '',
  unit_count: 1,
  owner_name: '',
  local_agent_name: '',
  local_agent_phone: '',
  local_agent_email: '',
  cycle_months: 12,
  last_inspected_date: '',
  next_inspection_date: '',
  last_result: 'pending',
  inspector: '',
  certificate_number: '',
  status: 'active',
  notes: '',
};

const RESULT_EFFECTS = {
  passed: 'Moves the next due date forward by one cycle and issues a compliance certificate.',
  conditional: 'Sets a follow-up inspection 30 days out. No new certificate is issued.',
  failed: 'Marks the program non-compliant and sets a re-inspection 30 days out.',
};

function RecordInspectionDialog({ program, onClose, onSaved }) {
  const [form, setForm] = useState({ result: '', inspected_date: todayIso(), inspector: program.inspector || '', notes: '' });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const set = (key) => (e) => {
    const { value } = e.target;
    setForm((f) => ({ ...f, [key]: value }));
  };

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api(`/api/permits/compliance-programs/${program.id}/record-inspection`, {
        method: 'POST',
        body: JSON.stringify(form),
      });
    } catch (err) {
      setError(err.message);
      setBusy(false);
      return;
    }
    await onSaved(form.result);
  };

  return (
    <ModalDialog
      onClose={onClose}
      ariaLabelledBy="record-inspection-title"
      className="modal-backdrop"
    >
      <form className="modal-card md" onSubmit={submit}>
        <ModalHeader id="record-inspection-title" onClose={onClose}>Record Inspection</ModalHeader>
        <p className="muted" style={{ marginTop: 0 }}>{program.program_type} — {program.property_address}</p>
        <div className="field" style={{ marginBottom: '.65rem' }}>
          <label htmlFor="record-inspection-result">Result (required)</label>
          <select id="record-inspection-result" required value={form.result} onChange={set('result')}>
            <option value="">Choose a result…</option>
            <option value="passed">Passed</option>
            <option value="conditional">Conditional</option>
            <option value="failed">Failed</option>
          </select>
          {form.result && <small className="muted">{RESULT_EFFECTS[form.result]}</small>}
        </div>
        <div className="row" style={{ marginBottom: '.65rem' }}>
          <div className="field" style={{ flex: 1, minWidth: 150 }}>
            <label htmlFor="record-inspection-date">Inspection Date (required)</label>
            <input id="record-inspection-date" type="date" required max={todayIso()} value={form.inspected_date} onChange={set('inspected_date')} />
          </div>
          <div className="field" style={{ flex: 1, minWidth: 150 }}>
            <label htmlFor="record-inspection-inspector">Inspector</label>
            <input id="record-inspection-inspector" value={form.inspector} onChange={set('inspector')} />
          </div>
        </div>
        <div className="field" style={{ marginBottom: '.85rem' }}>
          <label htmlFor="record-inspection-notes">Notes (replaces the program&rsquo;s notes when filled in)</label>
          <textarea id="record-inspection-notes" rows={3} value={form.notes} onChange={set('notes')} />
        </div>
        {error && <div className="error-msg" role="alert">{error}</div>}
        <div className="actions" style={{ justifyContent: 'flex-end' }}>
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <BusyButton type="submit" className="btn primary" busy={busy}>{busy ? 'Saving…' : 'Save Result'}</BusyButton>
        </div>
      </form>
    </ModalDialog>
  );
}

export default function ComplianceProgramsPage({ initialTab = '' }) {
  const keepRef = useKeepFocus();
  const [items, setItems] = useState([]);
  const [tab, setTab] = useUrlTab('compliance-programs', COMPLIANCE_TABS, 'directory', initialTab);
  const [q, setQ] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [form, setForm] = useState({ ...EMPTY_FORM });
  const [editId, setEditId] = useState(null);
  const editHeadingRef = useViewFocus(editId);
  const [saveError, setSaveError] = useState(null);
  useEffect(() => { setSaveError(null); }, [editId]);
  const [original, setOriginal] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [busy, setBusy] = useState(false);
  const [recording, setRecording] = useState(null);
  const showToast = useToast();

  const loadSeqRef = useRef(0);
  const load = useCallback(async () => {
    const seq = ++loadSeqRef.current;
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (typeFilter) params.set('program_type', typeFilter);
    if (statusFilter) params.set('status', statusFilter);
    const qs = params.toString() ? `?${params.toString()}` : '';
    const rows = await api(`/api/permits/compliance-programs${qs}`);
    if (seq === loadSeqRef.current) setItems(Array.isArray(rows) ? rows : []);
  }, [q, typeFilter, statusFilter]);

  useEffect(() => {
    let active = true;
    load()
      .then(() => { if (active) setLoadError(''); })
      .catch((e) => { if (active) setLoadError(e.message || 'The list could not be loaded.'); });
    return () => { active = false; };
  }, [load]);

  useEffect(() => {
    const onAiAction = () => load().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [load]);

  const openProgram = (p) => {
    setEditId(p.id);
    setOriginal(p);
    setTab('add');
    setForm(Object.fromEntries(Object.keys(EMPTY_FORM).map((k) => [k, p[k] ?? EMPTY_FORM[k]])));
  };
  useEditAddress('program', {
    rows: items, editingId: editId, open: openProgram, replace: true,
    close: () => { setEditId(null); setForm({ ...EMPTY_FORM }); },
  });

  const save = async (e) => {
    e.preventDefault();
    setSaveError(null);
    if (!form.property_address.trim()) return;
    setBusy(true);
    try {
      const payload = {
        ...form,
        property_address: form.property_address.trim(),
        parcel_id: form.parcel_id.trim(),
        unit_count: Math.max(1, Number(form.unit_count) || 1),
        owner_name: form.owner_name.trim(),
        local_agent_name: form.local_agent_name.trim(),
        local_agent_phone: form.local_agent_phone.trim(),
        local_agent_email: form.local_agent_email.trim(),
        cycle_months: Math.max(1, Number(form.cycle_months) || 12),
        inspector: form.inspector.trim(),
        certificate_number: form.certificate_number.trim(),
        notes: form.notes.trim(),
      };
      if (editId) {
        await api(`/api/permits/compliance-programs/${editId}`, { method: 'PATCH', body: JSON.stringify(changedRecordFields(payload, original)) });
        showToast('Compliance program updated', 'ok');
      } else {
        await api('/api/permits/compliance-programs', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Compliance program added', 'ok');
      }
      setForm({ ...EMPTY_FORM });
      setEditId(null);
      setTab('directory');
      await load();
    } catch (err) {
      setSaveError(err);
    } finally {
      setBusy(false);
    }
  };

  const overdueCount = items.filter((i) => i.due_status === 'overdue').length;
  const dueSoonCount = items.filter((i) => i.due_status === 'due_soon').length;

  usePageTitle(editId ? `Editing: ${form.property_address}` : { directory: 'Registered Properties', add: 'Register Property' }[tab]);

  return (
    <section ref={keepRef} id="section-compliance-programs">
      <div className="between" style={{ marginBottom: '1rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h1 style={{ margin: 0 }}>Rental &amp; Fire Compliance</h1>
          <p className="muted" style={{ margin: '.2rem 0 0' }}>
            Track recurring Rental Housing, Short-Term Rental (STR), Commercial Fire, and Backflow/FOG inspection cycles with automatic next-due dates and Compliance Certificates.
          </p>
        </div>
        <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
          <span className="badge active">Total: {items.length}</span>
          {dueSoonCount > 0 && <span className="badge draft">Due &le; 30d: {dueSoonCount}</span>}
          {overdueCount > 0 && <span className="badge disabled">Overdue: {overdueCount}</span>}
          <button
            type="button"
            className="btn sm"
            onClick={async () => {
              try {
                const res = await api('/api/permits/compliance-programs/send-reminders', { method: 'POST' });
                showToast(`Sent ${res.sent_count} reminder(s)${res.skipped_count ? ` (${res.skipped_count} missing email)` : ''}`, 'ok');
              } catch (err) {
                showToast(err.message, 'error');
              }
            }}
          >
            Send 30-Day Reminders
          </button>
        </div>
      </div>

      <div className="tabs" role="tablist" aria-label="Compliance program sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'directory'} tabIndex={tab === 'directory' ? 0 : -1} type="button" className={`btn sm${tab === 'directory' ? ' active' : ''}`} onClick={() => setTab('directory')}>
          Registered Directory ({items.length})
        </button>
        <button role="tab" aria-selected={tab === 'add'} tabIndex={tab === 'add' ? 0 : -1} type="button" className={`btn sm${tab === 'add' ? ' active' : ''}`} onClick={() => setTab('add')}>
          {editId ? 'Edit Program' : '+ Register Property'}
        </button>
      </div>

      {tab === 'add' && (
      <div className="card">
        <h2 ref={editHeadingRef} tabIndex={-1}>{editId ? 'Edit Compliance Program' : 'Register Property for Recurring Inspection'}</h2>
        <form onSubmit={save}>
          <FormError error={saveError} fields={{ program_type: 'cp-type', property_address: 'cp-addr', parcel_id: 'cp-parcel', unit_count: 'cp-units', owner_name: 'cp-owner', local_agent_name: 'cp-agent', local_agent_phone: 'cp-phone', local_agent_email: 'cp-email', cycle_months: 'cp-cycle', last_inspected_date: 'cp-last', next_inspection_date: 'cp-next', status: 'cp-status', inspector: 'cp-insp', certificate_number: 'cp-cert', notes: 'cp-notes' }} />
          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 1, minWidth: 180 }}>
              <label htmlFor="cp-type">Program Type</label>
              <select id="cp-type" value={form.program_type} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, program_type: value })); }}>
                {PROGRAM_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
            </div>
            <div className="field" style={{ flex: 2, minWidth: 210 }}>
              <label htmlFor="cp-addr">Property Address (required)</label>
              <input id="cp-addr" required placeholder="e.g. 312 Cedar Lane" value={form.property_address} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, property_address: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 120 }}>
              <label htmlFor="cp-parcel">Parcel ID</label>
              <input id="cp-parcel" value={form.parcel_id} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, parcel_id: value })); }} />
            </div>
            <div className="field" style={{ width: 85 }}>
              <label htmlFor="cp-units">Units</label>
              <input id="cp-units" type="number" min="1" value={form.unit_count} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, unit_count: value })); }} />
            </div>
          </div>

          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="cp-owner">Property Owner</label>
              <input id="cp-owner" value={form.owner_name} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, owner_name: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 160 }}>
              <label htmlFor="cp-agent">Local Agent / Manager</label>
              <input id="cp-agent" value={form.local_agent_name} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, local_agent_name: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 140 }}>
              <label htmlFor="cp-phone">Agent Phone</label>
              <input id="cp-phone" value={form.local_agent_phone} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, local_agent_phone: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 170 }}>
              <label htmlFor="cp-email">Agent Email</label>
              <input id="cp-email" type="email" autoComplete="email" value={form.local_agent_email} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, local_agent_email: value })); }} />
            </div>
          </div>

          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ width: 120 }}>
              <label htmlFor="cp-cycle">Cycle (Months)</label>
              <select id="cp-cycle" value={form.cycle_months} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, cycle_months: Number(value) })); }}>
                <option value={6}>6 Months</option>
                <option value={12}>12 Months</option>
                <option value={24}>24 Months</option>
                <option value={36}>36 Months</option>
              </select>
            </div>
            <div className="field" style={{ flex: 1, minWidth: 145 }}>
              <label htmlFor="cp-last">Last Inspected</label>
              <input id="cp-last" type="date" value={form.last_inspected_date} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, last_inspected_date: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 145 }}>
              <label htmlFor="cp-next">Next Inspection Due</label>
              <input id="cp-next" type="date" value={form.next_inspection_date} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, next_inspection_date: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 130 }}>
              <label htmlFor="cp-status">Program Status</label>
              <select id="cp-status" value={form.status} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, status: value })); }}>
                <option value="active">Active</option>
                <option value="non_compliant">Non-Compliant</option>
                <option value="suspended">Suspended</option>
                <option value="inactive">Inactive</option>
              </select>
            </div>
          </div>

          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 1, minWidth: 150 }}>
              <label htmlFor="cp-insp">Assigned Inspector</label>
              <input id="cp-insp" value={form.inspector} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, inspector: value })); }} />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 140 }}>
              <label htmlFor="cp-cert">Certificate #</label>
              <input id="cp-cert" placeholder="Auto on Pass" value={form.certificate_number} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, certificate_number: value })); }} />
            </div>
            <div className="field" style={{ flex: 2, minWidth: 200 }}>
              <label htmlFor="cp-notes">Notes</label>
              <input id="cp-notes" value={form.notes} onChange={(e) => { const { value } = e.target; setForm((f) => ({ ...f, notes: value })); }} />
            </div>
          </div>

          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={busy}>
              {busy ? 'Saving…' : (editId ? 'Save Program' : 'Add Program')}
            </BusyButton>
            {editId && (
              <button type="button" className="btn" onClick={() => { setEditId(null); setForm({ ...EMPTY_FORM }); setTab('directory'); }}>
                Cancel
              </button>
            )}
          </div>
        </form>
      </div>
      )}

      {tab === 'directory' && (
      <div className="card">
        <div className="between" style={{ marginBottom: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
          <h2 style={{ margin: 0 }}>Registered Compliance Properties ({items.length})</h2>
          <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
            <input aria-label="Search address, owner, agent, cert #" placeholder="Search address, owner, agent, cert #…" value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 'min(315px, 100%)', maxWidth: '100%' }} />
            <select aria-label="Type Filter" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
              <option value="">All Program Types</option>
              {PROGRAM_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
            <select aria-label="Status Filter" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="">All Statuses</option>
              <option value="active">Active</option>
              <option value="non_compliant">Non-Compliant</option>
              <option value="suspended">Suspended</option>
              <option value="inactive">Inactive</option>
            </select>
          </div>
        </div>

        {loadError ? (
          <div className="error-msg" role="alert">
            {loadError}{' '}
            <button type="button" className="btn sm" onClick={() => load().then(() => setLoadError('')).catch((e) => setLoadError(e.message))}>Try Again</button>
          </div>
        ) : items.length === 0 ? (
          <EmptyState>No compliance programs match your filter.</EmptyState>
        ) : (
          <div role="region" tabIndex={0} aria-label="Registered Compliance Properties" style={{ overflowX: 'auto' }}>
          <DataTable aria-label="Registered Compliance Properties">
            <thead>
              <tr>
                <th scope="col">Property &amp; Program</th>
                <th scope="col">Owner / Local Agent</th>
                <th scope="col">Schedule &amp; Due</th>
                <th scope="col">Last Result / Cert</th>
                <th scope="col" style={{ width: 250 }}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {items.map((p) => (
                <tr key={p.id}>
                  <td>
                    <div><strong>{p.property_address}</strong> ({p.unit_count} unit{p.unit_count === 1 ? '' : 's'})</div>
                    <span className="badge neutral">{p.program_type}</span>
                    {p.parcel_id && <span className="muted" style={{ fontSize: '.8rem', marginLeft: '.4rem' }}>Parcel {p.parcel_id}</span>}
                  </td>
                  <td style={{ fontSize: '.83rem' }}>
                    <div>{p.owner_name || '—'}</div>
                    {p.local_agent_name && <div className="muted">Agent: {p.local_agent_name} {p.local_agent_phone}</div>}
                  </td>
                  <td style={{ fontSize: '.83rem' }}>
                    <div>Next Due: <strong>{formatDateOnly(p.next_inspection_date, '—')}</strong> ({p.cycle_months}m)</div>
                    <div>
                      {p.due_status === 'overdue' && <span className="badge disabled">Overdue ({Math.abs(p.days_until_due)}d)</span>}
                      {p.due_status === 'due_soon' && <span className="badge draft">Due in {p.days_until_due}d</span>}
                      {p.due_status === 'ok' && <span className="badge active">On Schedule</span>}
                      {p.due_status !== 'overdue' && p.due_status !== 'due_soon' && p.due_status !== 'ok' && (
                        <span className="badge disabled">{p.due_status.replace('_', ' ')}</span>
                      )}
                    </div>
                  </td>
                  <td style={{ fontSize: '.83rem' }}>
                    <div>{p.last_result} {p.last_inspected_date ? `(${formatDateOnly(p.last_inspected_date)})` : ''}</div>
                    {p.certificate_number && (
                      <a href={`/api/permits/compliance-programs/${p.id}/certificate`} target="_blank" rel="noreferrer">
                        Cert {p.certificate_number} PDF
                      <span className="sr-only"> (opens in new tab)</span></a>
                    )}
                  </td>
                  <td>
                    <RowActions label={`More actions for compliance program for ${p.property_address}`}>
                      <button
                        type="button"
                        className="btn sm primary"
                        aria-label={`Record inspection for ${p.property_address}`}
                        onClick={() => setRecording(p)}
                      >
                        Record Inspection
                      </button>
                      <button
                        type="button"
                        className="btn sm"
                        aria-label={`Edit compliance program for ${p.property_address}`}
                        onClick={() => openProgram(p)}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="btn sm danger"
                        aria-label={`Delete compliance program for ${p.property_address}`}
                        onClick={async () => {
                          if (!(await confirmAction(`Delete compliance program for "${p.property_address}"?`))) return;
                          await api(`/api/permits/compliance-programs/${p.id}`, { method: 'DELETE' });
                          await load();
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
      )}

      {recording && (
        <RecordInspectionDialog
          program={recording}
          onClose={() => setRecording(null)}
          onSaved={async (result) => {
            setRecording(null);
            showToast(result === 'passed' ? 'Inspection passed & next due date advanced' : `Inspection recorded as ${result}`, 'ok');
            await load();
          }}
        />
      )}
    </section>
  );
}
