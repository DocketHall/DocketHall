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

import { handleTabListKeyDown } from '../../core/a11y.js';
import { api } from '../../core/api.js';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useContractors } from './contractors/useContractors.js';
import ContractorForm from './contractors/ContractorForm.jsx';
import ContractorDirectory from './contractors/ContractorDirectory.jsx';
import { reminderSummary, type ReminderResult } from '../../core/sentCount.js';
import MailOffNote from '../../core/MailOffNote.jsx';
import { confirmReminders } from './confirmReminders.js';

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
            Track contractor licenses, liability insurance, and surety bonds. A permit naming a non-compliant license is flagged when submitted and cannot be issued unless staff override the check.
          </p>
        </div>
        <div className="cluster-center">
          <span className="badge active">Compliant: {compliantCount}</span>
          {expiringCount > 0 && <span className="badge draft">Expiring &le; 30d: {expiringCount}</span>}
          {nonCompliantCount > 0 && <span className="badge disabled">Blocked / Non-Compliant: {nonCompliantCount}</span>}
          <button
            type="button"
            className="btn sm"
            onClick={async () => {
              try {
                if (!(await confirmReminders('/api/permits/contractors/reminders-due', showToast))) return;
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

      <div className="tabs" role="tablist" aria-label="Contractor management sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'directory'} tabIndex={tab === 'directory' ? 0 : -1} type="button" className={`btn sm${tab === 'directory' ? ' active' : ''}`} onClick={() => setTab('directory')}>
          Registered Directory ({items.length})
        </button>
        <button role="tab" aria-selected={tab === 'add'} tabIndex={tab === 'add' ? 0 : -1} type="button" className={`btn sm${tab === 'add' ? ' active' : ''}`} onClick={() => setTab('add')}>
          {editId ? 'Edit Contractor / Business' : '+ Register Contractor'}
        </button>
      </div>
      {tab === 'add' && <ContractorForm vm={vm} />}

      {tab === 'directory' && <ContractorDirectory vm={vm} />}
    </section>
  );
}
