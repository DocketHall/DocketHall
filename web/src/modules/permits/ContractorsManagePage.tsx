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

import Tag from '../../core/Tag.jsx';
import TabList from '../../core/TabList.jsx';
import { api } from '../../core/api.js';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useContractors } from './contractors/useContractors.js';
import ContractorForm from './contractors/ContractorForm.jsx';
import ContractorDirectory from './contractors/ContractorDirectory.jsx';
import { reminderSummary, type ReminderResult } from '../../core/sentCount.js';
import MailOffNote from '../../core/MailOffNote.jsx';

export default function ContractorsManagePage({ initialTab = '' }: { initialTab?: string }) {
  const keepRef = useKeepFocus();
  const vm = useContractors(initialTab);
  const { items, tab, setTab, editId, form, showToast, compliantCount, nonCompliantCount, expiringCount } = vm;

  const tabTitles: Record<string, string> = { directory: 'Registered Contractors', add: 'Register Contractor' };
  usePageTitle(editId ? `Editing: ${form.business_name}` : tabTitles[tab]);

  return (
    <section ref={keepRef} id="section-contractors">
      <div className="between gap-below">
        <div>
          <h1 className="flush">Contractors &amp; Licenses</h1>
          <p className="muted subtitle">
            Track contractor licenses, liability insurance, and surety bonds. A permit naming a non-compliant license is flagged when submitted and is issued only when staff give a reason.
          </p>
        </div>
        <div className="cluster-center">
          <Tag tone="ok">Compliant: {compliantCount}</Tag>
          {expiringCount > 0 && <Tag tone="warn">Expiring &le; 30d: {expiringCount}</Tag>}
          {nonCompliantCount > 0 && <Tag tone="danger">Blocked / Non-Compliant: {nonCompliantCount}</Tag>}
          <button
            type="button"
            className="btn sm"
            onClick={async () => {
              try {
                const res = await api<ReminderResult>('/api/permits/contractors/send-reminders', { method: 'POST' });
                const done = reminderSummary(res);
                showToast(done.message, done.type);
              } catch (err) {
                showToast((err as Error).message, 'error'); // api() rejects with an Error
              }
            }}
          >
            Send 30-Day Renewal Reminders
          </button>
        </div>
      </div>

      <MailOffNote>no renewal reminders can be sent.</MailOffNote>

      <TabList
        label="Contractor management sections"
        tab={tab}
        onTab={setTab}
        tabs={[
          ['directory', `Registered Directory (${items.length})`],
          ['add', editId ? 'Edit Contractor / Business' : '+ Register Contractor'],
        ]}
      />
      {tab === 'add' && <ContractorForm vm={vm} />}

      {tab === 'directory' && <ContractorDirectory vm={vm} />}
    </section>
  );
}
