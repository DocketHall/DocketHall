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
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import { useRegisterEntry, useRegisterList, useSendReminders } from './useRegister.js';
import RecordInspectionDialog from './RecordInspectionDialog.jsx';
import ComplianceProgramForm, { PROGRAMS } from './ComplianceProgramForm.jsx';
import ComplianceProgramList from './ComplianceProgramList.jsx';
import type { UserPayload } from '../../core/types.js';
import type { ComplianceProgram } from './types.js';
import MailOffNote from '../../core/MailOffNote.jsx';

const TAB_TITLES: Record<string, string> = { directory: 'Registered Properties', add: 'Register Property' };

interface ComplianceProgramsPageProps {
  me?: UserPayload | null;
}

export default function ComplianceProgramsPage({ me = null }: ComplianceProgramsPageProps) {
  const keepRef = useKeepFocus();
  const list = useRegisterList<ComplianceProgram>(PROGRAMS);
  const { items } = list;
  const { tab, setTab, editing, headingRef, open, backToList } = useRegisterEntry('compliance-programs', 'program', items);
  const sendReminders = useSendReminders(PROGRAMS);
  const showToast = useToast();
  const [recording, setRecording] = useState<ComplianceProgram | null>(null);

  const issueAnyway = async (p: ComplianceProgram) => {
    try {
      await api(`${PROGRAMS}/${p.id}/certificate`, { method: 'POST' });
      showToast('Certificate issued. Open it from the list.', 'ok');
      await refresh(PROGRAMS);
    } catch (err) {
      showToast((err as Error).message, 'error'); // api() rejects with an Error
    }
  };

  const overdueCount = items.filter((i) => i.due_status === 'overdue').length;
  const dueSoonCount = items.filter((i) => i.due_status === 'due_soon').length;

  usePageTitle(editing ? `Editing: ${editing.property_address}` : TAB_TITLES[tab]);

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
          ['add', editing ? 'Edit Program' : '+ Register Property'],
        ]}
      />

      {tab === 'add' && (
        <ComplianceProgramForm
          key={editing?.id ?? 'new'} editing={editing} headingRef={headingRef} onSaved={() => backToList({ saved: true })} onCancel={() => backToList()}
        />
      )}

      {tab === 'directory' && <ComplianceProgramList {...list} me={me} onRecord={setRecording} onEdit={open} onIssueAnyway={issueAnyway} />}

      {recording && (
        <RecordInspectionDialog
          program={recording}
          onClose={() => setRecording(null)}
          onSaved={async (result, answer) => {
            setRecording(null);
            showToast(result === 'passed' ? 'Inspection passed & next due date advanced' : withTold(`Inspection recorded as ${result}`, answer), 'ok');
            await refresh(PROGRAMS);
          }}
        />
      )}
    </section>
  );
}
