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

import { useEffect, useRef, useState } from 'react';
import type React from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { api, holdSignInRedirect } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { useUnsavedChanges } from '../../core/unsavedChanges.js';
import type { SetFormError, RestoreResult } from './types.js';

/** The reminder interval and restoring from an archive. */
export function useArchiveForms({ reminderDays, onRefreshBackupBanner, onRestored, setFormError }: {
  reminderDays?: number;
  onRefreshBackupBanner?: () => unknown;
  onRestored?: () => unknown;
  setFormError: SetFormError;
}) {
  const showToast = useToast();
  const [days, setDays] = useState(String(reminderDays ?? 0));
  useUnsavedChanges(Number(days || 0) !== Number(reminderDays ?? 0), { within: '/app/preferences-backup' });
  const [msg, setMsg] = useState('');
  const [missing, setMissing] = useState<string[]>([]);
  const [reenter, setReenter] = useState<string[]>([]);
  const fileRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setDays(String(reminderDays ?? 0));
  }, [reminderDays]);

  const handleReminderSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const num = Number(days || 0);
    setFormError('reminder', null);
    try {
      await api('/api/backup/settings', {
        method: 'PUT',
        body: JSON.stringify({ reminder_days: num }),
      });
      await onRefreshBackupBanner?.();
      showToast(num > 0 ? `Backup reminder set to every ${num} day(s)` : 'Backup reminder disabled', 'ok');
    } catch (err) {
      setFormError('reminder', err);
    }
  };

  const handleRestore = async (e: React.FormEvent) => {
    e.preventDefault();
    const file = fileRef.current?.files?.[0];
    if (!file) return;
    if (!(await confirmAction({
      title: 'Replace everything with this archive?',
      message: 'All current data in every module is replaced: agendas, permits, complaints, records, billing, pages, settings, user accounts, and uploaded files. Anything added since the archive was made is lost, and everyone is signed out. Archives hold no passwords, keys or two-factor settings: this server keeps the ones it has where they still match, and the rest must be entered again. Download a backup first if you may need the current data.',
      confirmLabel: 'Replace everything',
      danger: true,
    }))) return;
    setFormError('restore', null);
    setMissing([]);
    setReenter([]);
    setMsg('Restoring archive…');
    const release = holdSignInRedirect();
    try {
      const fd = new FormData();
      fd.append('file', file);
      if (passwordRef.current?.value) fd.append('archive_password', passwordRef.current.value);
      const data = await api<RestoreResult>('/api/backup/import', {
        method: 'POST',
        body: fd,
      });
      if (fileRef.current) fileRef.current.value = '';
      if (passwordRef.current) passwordRef.current.value = '';
      const totalRows = Object.values(data.row_counts || {}).reduce((a, b) => a + b, 0);
      setMsg(`Restored ${totalRows} database rows and ${data.restored_files || 0} files.`);
      setMissing(data.warnings || []);
      setReenter(data.must_reenter || []);
      if (data.warnings?.length) showToast('Archive restored, but it was incomplete', 'error');
      else showToast('Archive restored', 'ok');
      await onRestored?.();
    } catch (err) {
      setMsg('');
      setFormError('restore', err);
    } finally {
      release();
    }
  };

  return { days, setDays, msg, missing, reenter, fileRef, passwordRef, handleReminderSave, handleRestore };
}

export type ArchiveForms = ReturnType<typeof useArchiveForms>;
