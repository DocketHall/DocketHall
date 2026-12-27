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
import LiveStatus from '../../core/LiveStatus.jsx';
import { downloadBackupArchive } from '../../core/api.js';
import FormError from '../../core/FormError.jsx';
import RequiredMark from '../../core/RequiredMark.jsx';
import { useToast } from '../../core/toast.jsx';
import type { FormErrors } from './types.js';
import type { ArchiveForms } from './useArchiveForms.js';
import FileInput from '../../core/FileInput.jsx';

interface ManualTabProps {
  isManagedLocked: boolean;
  archive: ArchiveForms;
  formErrors: FormErrors;
  onRefreshBackupBanner?: () => unknown;
  refreshAfterJob: () => Promise<void>;
}

export default function ManualTab({ isManagedLocked, archive, formErrors, onRefreshBackupBanner, refreshAfterJob }: ManualTabProps) {
  const { days, setDays, msg, missing, reenter, fileRef, passwordRef, savingReminder, handleReminderSave, restoring, handleRestore } = archive;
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
            onClick={() => downloadBackupArchive(onRefreshBackupBanner, showToast).then(refreshAfterJob).catch(e => showToast(e.message, 'error'))}
          >
            Download Full Archive (.zip)
          </button>
        </div>
      </>
    )}
    <form id="backup-reminder-form" data-no-unsaved className="row row-end" onSubmit={handleReminderSave}>
      <FormError error={formErrors.reminder} fields={{ reminder_days: 'backup-days' }} />
      <div className="field narrow">
        <label htmlFor="backup-days">Backup Reminder Interval (days, 0 = off)<RequiredMark /></label>
        <input
          id="backup-days"
          type="number"
          min="0"
          max="3650"
          required
          value={days}
          onChange={(e) => setDays(e.target.value)}
        />
      </div>
      <BusyButton type="submit" className="btn sm" busy={savingReminder}>{savingReminder ? 'Saving…' : 'Save Reminder'}</BusyButton>
    </form>
    {!isManagedLocked && (
      <form id="backup-restore-form" className="row" onSubmit={handleRestore}>
        <FormError error={formErrors.restore} fields={{ file: 'backup-import-file', archive_password: 'backup-import-password' }} />
        <div className="field field-lg">
          <label htmlFor="backup-import-file">Restore from Archive (.zip)<RequiredMark /></label>
          <FileInput id="backup-import-file" ref={fileRef} kind="backup_archive" required />
        </div>
        <div className="field narrow">
          <label htmlFor="backup-import-password">Archive Password (if encrypted)</label>
          <input id="backup-import-password" ref={passwordRef} type="password" autoComplete="new-password" maxLength={256} />
        </div>
        <BusyButton type="submit" className="btn danger" busy={restoring}>{restoring ? 'Restoring…' : 'Restore Archive'}</BusyButton>
      </form>
    )}
    <LiveStatus id="backup-msg" className="ok-msg">{msg}</LiveStatus>
    {reenter.length > 0 && (
      <div className="error-msg gap-below" role="alert">
        <strong>Set these up again.</strong> The archive does not hold them and this server had none to keep.
        Services stay off until you do.
        <ul>
          {reenter.map((item) => <li key={item}>{item}</li>)}
        </ul>
      </div>
    )}
    {missing.length > 0 && (
      <div className="error-msg gap-below" role="alert">
        <strong>This archive was made without some stored files.</strong> Records that use them now point to missing files.
        Keep the old system and its backups until you have the files.
        <ul>
          {missing.map((warning) => <li key={warning}>{warning}</li>)}
        </ul>
      </div>
    )}
  </div>
  );
}
