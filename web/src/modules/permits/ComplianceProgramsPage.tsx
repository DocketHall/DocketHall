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

import { withTold } from '../../core/mailStatus.js';
import TabList from '../../core/TabList.jsx';
import Tag from '../../core/Tag.jsx';
import { useState } from 'react';
import { api } from '../../core/api.js';
import { validationError } from '../../core/http.js';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { refresh } from '../../core/loaded.js';
import { useRegister } from './useRegister.js';
import RecordInspectionDialog from './RecordInspectionDialog.jsx';
import ComplianceProgramForm from './ComplianceProgramForm.jsx';
import ComplianceProgramList from './ComplianceProgramList.jsx';
import type { UserPayload } from '../../core/types.js';
import type { ComplianceForm, ComplianceProgram } from './types.js';
import MailOffNote from '../../core/MailOffNote.jsx';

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

/** "required" lets spaces through, so say what is wrong here. */
const check = (form: ComplianceForm) => (
  form.property_address.trim() ? null : validationError([{ loc: ['body', 'property_address'], msg: 'Enter the property address' }])
);

const toSend = (form: ComplianceForm) => ({
  unit_count: Math.max(1, Number(form.unit_count) || 1),
  cycle_months: Math.max(1, Number(form.cycle_months) || 12),
});

interface ComplianceProgramsPageProps {
  initialTab?: string;
  me?: UserPayload | null;
}

export default function ComplianceProgramsPage({ initialTab = '', me = null }: ComplianceProgramsPageProps) {
  const keepRef = useKeepFocus();
  const {
    items, loading, loadError, reload, tab, setTab, showToast, filter, setFilter, form, setForm, editId, editHeadingRef, open, backToList, save,
    saveError, busy, sendReminders,
  } = useRegister<ComplianceProgram, ComplianceForm>({
    url: '/api/permits/compliance-programs', page: 'compliance-programs', entry: 'program', emptyForm: EMPTY_FORM, initialTab, check, toSend,
    added: 'Compliance program added', updated: 'Compliance program updated',
  });
  const [recording, setRecording] = useState<ComplianceProgram | null>(null);

  const issueAnyway = async (p: ComplianceProgram) => {
    try {
      await api(`/api/permits/compliance-programs/${p.id}/certificate`, { method: 'POST' });
      showToast('Certificate issued. Open it from the list.', 'ok');
      await refresh('/api/permits/compliance-programs');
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
          <Tag tone="ok">Total: {items.length}</Tag>
          {dueSoonCount > 0 && <Tag tone="warn">Due &le; 30d: {dueSoonCount}</Tag>}
          {overdueCount > 0 && <Tag tone="danger">Overdue: {overdueCount}</Tag>}
          <button
            type="button"
            className="btn sm"
            onClick={sendReminders}
          >
            Send 30-Day Reminders
          </button>
        </div>
      </div>

      <MailOffNote>no reminders can be sent.</MailOffNote>

      <TabList
        label="Compliance program sections"
        tab={tab}
        onTab={setTab}
        tabs={[
          ['directory', `Registered Directory (${items.length})`],
          ['add', editId ? 'Edit Program' : '+ Register Property'],
        ]}
      />

      {tab === 'add' && (
        <ComplianceProgramForm
          form={form} setForm={setForm} editId={editId} headingRef={editHeadingRef} saveError={saveError} busy={busy} onSubmit={save}
          onCancel={backToList}
        />
      )}

      {tab === 'directory' && (
        <ComplianceProgramList
          items={items} me={me} filter={filter} setFilter={setFilter} loading={loading} loadError={loadError} load={reload}
          onRecord={setRecording} onEdit={open} onIssueAnyway={issueAnyway}
        />
      )}

      {recording && (
        <RecordInspectionDialog
          program={recording}
          onClose={() => setRecording(null)}
          onSaved={async (result, answer) => {
            setRecording(null);
            showToast(result === 'passed' ? 'Inspection passed & next due date advanced' : withTold(`Inspection recorded as ${result}`, answer), 'ok');
            await refresh('/api/permits/compliance-programs');
          }}
        />
      )}
    </section>
  );
}
