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

import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react';
import { useConfirmDialog } from '../../core/ConfirmDialog.jsx';
import { handleTabListKeyDown } from '../../core/a11y.js';
import { api } from '../../core/api.js';
import { validationError } from '../../core/http.js';
import { useToast } from '../../core/toast.jsx';
import { useUrlTab } from '../../core/useUrlTab.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import { changedRecordFields } from '../../core/recordForm.js';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import RecordInspectionDialog from './RecordInspectionDialog.jsx';
import ComplianceProgramForm from './ComplianceProgramForm.jsx';
import ComplianceProgramList from './ComplianceProgramList.jsx';
import type { UserPayload } from '../../core/types.js';
import type { ComplianceForm, ComplianceProgram } from './types.js';
import { reminderSummary, type ReminderResult } from '../../core/sentCount.js';
import MailOffNote from '../../core/MailOffNote.jsx';
import { confirmReminders } from './confirmReminders.js';

const COMPLIANCE_TABS = ['directory', 'add'];

const EMPTY_FORM: ComplianceForm = {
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

interface ComplianceProgramsPageProps {
  initialTab?: string;
  me?: UserPayload | null;
}

export default function ComplianceProgramsPage({ initialTab = '', me = null }: ComplianceProgramsPageProps) {
  const keepRef = useKeepFocus();
  const [items, setItems] = useState<ComplianceProgram[]>([]);
  const [tab, setTab] = useUrlTab('compliance-programs', COMPLIANCE_TABS, 'directory', initialTab);
  const [q, setQ] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [form, setForm] = useState({ ...EMPTY_FORM });
  const [editId, setEditId] = useState<number | null>(null);
  const editHeadingRef = useViewFocus(editId);
  const [saveError, setSaveError] = useState<unknown>(null);
  useEffect(() => { setSaveError(null); }, [editId]);
  const [original, setOriginal] = useState<ComplianceProgram | null>(null);
  const [loadError, setLoadError] = useState('');
  const [busy, setBusy] = useState(false);
  const [recording, setRecording] = useState<ComplianceProgram | null>(null);
  const showToast = useToast();
  const { askConfirm, confirmDialog } = useConfirmDialog();

  const loadSeqRef = useRef(0);
  const load = useCallback(async () => {
    const seq = ++loadSeqRef.current;
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (typeFilter) params.set('program_type', typeFilter);
    if (statusFilter) params.set('status', statusFilter);
    const qs = params.toString() ? `?${params.toString()}` : '';
    const rows = await api<ComplianceProgram[]>(`/api/permits/compliance-programs${qs}`);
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

  const openProgram = (p: ComplianceProgram) => {
    setEditId(p.id);
    setOriginal(p);
    setTab('add');
    // The keys are the form's own, which is what makes the result a ComplianceForm.
    const keys = Object.keys(EMPTY_FORM) as (keyof ComplianceForm)[];
    setForm(Object.fromEntries(keys.map((k) => [k, p[k] ?? EMPTY_FORM[k]])) as unknown as ComplianceForm);
  };
  useEditAddress('program', {
    rows: items, editingId: editId, open: openProgram, replace: true,
    close: () => { setEditId(null); setForm({ ...EMPTY_FORM }); },
  });

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setSaveError(null);
    // "required" lets spaces through, so say what is wrong here.
    if (!form.property_address.trim()) {
      setSaveError(validationError([{ loc: ['body', 'property_address'], msg: 'Enter the property address' }]));
      return;
    }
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

  const issueAnyway = async (p: ComplianceProgram) => {
    const reason = await askConfirm({
      title: 'Issue the certificate anyway?',
      message: `${p.property_address} has not passed its latest inspection. The certificate will say so, and your name and reason are kept in the audit log.`,
      promptLabel: 'Reason for issuing it',
      confirmLabel: 'Issue Certificate',
      danger: true,
    });
    if (typeof reason !== 'string') return;
    if (!reason.trim()) {
      showToast('Enter a reason to issue the certificate.', 'error');
      return;
    }
    try {
      await api(`/api/permits/compliance-programs/${p.id}/certificate`, { method: 'POST', body: JSON.stringify({ reason: reason.trim() }) });
      showToast('Certificate issued. Open it from the list.', 'ok');
      await load();
    } catch (err) {
      showToast((err as Error).message, 'error'); // api() rejects with an Error
    }
  };

  const overdueCount = items.filter((i) => i.due_status === 'overdue').length;
  const dueSoonCount = items.filter((i) => i.due_status === 'due_soon').length;

  const tabTitles: Record<string, string> = { directory: 'Registered Properties', add: 'Register Property' };
  usePageTitle(editId ? `Editing: ${form.property_address}` : tabTitles[tab]);

  return (
    <section ref={keepRef} id="section-compliance-programs">
      <div className="between gap-below">
        <div>
          <h1 className="flush">Rental &amp; Fire Compliance</h1>
          <p className="muted subtitle">
            Track recurring Rental Housing, Short-Term Rental (STR), Commercial Fire, and Backflow/FOG inspection cycles with automatic next-due dates and Compliance Certificates.
          </p>
        </div>
        <div className="cluster-center">
          <span className="badge active">Total: {items.length}</span>
          {dueSoonCount > 0 && <span className="badge draft">Due &le; 30d: {dueSoonCount}</span>}
          {overdueCount > 0 && <span className="badge disabled">Overdue: {overdueCount}</span>}
          <button
            type="button"
            className="btn sm"
            onClick={async () => {
              try {
                if (!(await confirmReminders('/api/permits/compliance-programs/reminders-due', showToast))) return;
                const res = await api<ReminderResult>('/api/permits/compliance-programs/send-reminders', { method: 'POST' });
                const done = reminderSummary(res);
                showToast(done.message, done.type);
              } catch (err) {
                showToast((err as Error).message, 'error'); // api() rejects with an Error
              }
            }}
          >
            Send 30-Day Reminders
          </button>
        </div>
      </div>

      <MailOffNote>no reminders can be sent.</MailOffNote>

      <div className="tabs" role="tablist" aria-label="Compliance program sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'directory'} tabIndex={tab === 'directory' ? 0 : -1} type="button" className={`btn sm${tab === 'directory' ? ' active' : ''}`} onClick={() => setTab('directory')}>
          Registered Directory ({items.length})
        </button>
        <button role="tab" aria-selected={tab === 'add'} tabIndex={tab === 'add' ? 0 : -1} type="button" className={`btn sm${tab === 'add' ? ' active' : ''}`} onClick={() => setTab('add')}>
          {editId ? 'Edit Program' : '+ Register Property'}
        </button>
      </div>

      {tab === 'add' && (
        <ComplianceProgramForm
          form={form} setForm={setForm} editId={editId} headingRef={editHeadingRef} saveError={saveError} busy={busy} onSubmit={save}
          onCancel={() => { setEditId(null); setForm({ ...EMPTY_FORM }); setTab('directory'); }}
        />
      )}

      {tab === 'directory' && (
        <ComplianceProgramList
          items={items} me={me} q={q} setQ={setQ} typeFilter={typeFilter} setTypeFilter={setTypeFilter}
          statusFilter={statusFilter} setStatusFilter={setStatusFilter} loadError={loadError} setLoadError={setLoadError} load={load}
          onRecord={setRecording} onEdit={openProgram} onIssueAnyway={issueAnyway}
        />
      )}

      {confirmDialog}
      {recording && (
        <RecordInspectionDialog
          program={recording}
          onClose={() => setRecording(null)}
          onSaved={async (result, agentEmailed) => {
            setRecording(null);
            const told = result === 'failed' ? (agentEmailed ? '. The local agent was emailed the corrections' : '. Nobody was emailed: tell the owner yourself') : '';
            showToast(result === 'passed' ? 'Inspection passed & next due date advanced' : `Inspection recorded as ${result}${told}`, 'ok');
            await load();
          }}
        />
      )}
    </section>
  );
}
