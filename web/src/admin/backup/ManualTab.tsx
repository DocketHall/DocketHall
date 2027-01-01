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
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import { api, downloadBackupArchive } from '../../core/api.js';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import { counted } from '../../core/words.js';
import RestoreForm from './RestoreForm.jsx';
import type { BackupStatusOut } from '../../core/apiTypes/index.js';

export default function ManualTab({ isManagedLocked }: { isManagedLocked: boolean }) {
  const showToast = useToast();
  return (
    <div className="card">
      {isManagedLocked ? (
        <p className="muted gap-below flush-top">
          Your hosting provider downloads and restores archives. You can set how often administrators are reminded.
        </p>
      ) : (
        <>
          <p className="muted gap-below flush-top">
            Download a full archive (.zip) containing human-readable agendas, CSVs, database JSON, users, preferences, templates, and uploaded attachments, or restore onto an instance.
          </p>
          <div className="actions gap-below">
            <button
              type="button"
              id="backup-export-btn"
              className="btn primary"
              onClick={() => downloadBackupArchive(showToast).catch(e => showToast(e.message, 'error'))}
            >
              Download Full Archive (.zip)
            </button>
          </div>
        </>
      )}
      <ReminderForm />
      {!isManagedLocked && <RestoreForm />}
    </div>
  );
}

function ReminderForm() {
  const showToast = useToast();
  const { data: status } = useApi<BackupStatusOut>('/api/backup/status');
  const form = useAppForm({
    values: { reminder_days: String(status?.reminder_days ?? 0) },
    within: '/app/preferences-backup',
    send: async ({ reminder_days }) => {
      const days = Number(reminder_days || 0);
      await api('/api/backup/settings', { method: 'PUT', body: JSON.stringify({ reminder_days: days }) });
      return days;
    },
    done: async (days) => {
      await refresh('/api/backup');
      showToast(days > 0 ? `Backup reminder set to every ${counted(days, 'day')}` : 'Backup reminder disabled', 'ok');
    },
  });
  return (
    <Form of={form} id="backup-reminder-form" className="row row-end">
      <Field label="Backup Reminder Interval (days, 0 = off)" className="narrow" required>
        <input id="backup-days" type="number" min="0" max="3650" {...form.register('reminder_days')} />
      </Field>
      <BusyButton type="submit" className="btn sm" busy={form.busy}>{form.busy ? 'Saving…' : 'Save Reminder'}</BusyButton>
    </Form>
  );
}
