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

import React, { useRef, useState } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FileInput from '../../core/FileInput.jsx';
import Form from '../../core/Form.jsx';
import LiveStatus from '../../core/LiveStatus.jsx';
import { api, holdSignInRedirect } from '../../core/api.js';
import { NOT_SENT, useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import type { RestoreResultOut } from '../../core/apiTypes/index.js';

interface RestoreValues {
  file: File | null;
  archive_password: string;
}

const BLANK: RestoreValues = { file: null, archive_password: '' };

/** A restore replaces the accounts and sessions, so a request may be refused until it is over. */
async function signedInMeanwhile<T>(go: () => Promise<T>) {
  const release = holdSignInRedirect();
  try {
    return await go();
  } finally {
    release();
  }
}

/** Restoring from an archive, and what is left to do after it. */
export default function RestoreForm() {
  const showToast = useToast();
  const fileBox = useRef<HTMLInputElement>(null);
  const [msg, setMsg] = useState('');
  const [missing, setMissing] = useState<string[]>([]);
  const [reenter, setReenter] = useState<string[]>([]);
  const form = useAppForm({
    values: BLANK,
    blankAfter: true,
    within: '/app/preferences-backup',
    send: async ({ file, archive_password }) => {
      if (!file) return NOT_SENT;
      setMissing([]);
      setReenter([]);
      setMsg('Restoring archive…');
      const body = new FormData();
      body.append('file', file);
      if (archive_password) body.append('archive_password', archive_password);
      try {
        return await signedInMeanwhile(() => api<RestoreResultOut>('/api/backup/import', { method: 'POST', body }));
      } catch (err) {
        setMsg('');
        throw err;
      }
    },
    done: async (data) => {
      if (fileBox.current) fileBox.current.value = '';
      const totalRows = Object.values(data.row_counts || {}).reduce((a, b) => a + b, 0);
      setMsg(`Restored ${totalRows} database rows and ${data.restored_files || 0} files.`);
      setMissing(data.warnings || []);
      setReenter(data.must_reenter || []);
      if (data.warnings?.length) showToast('Archive restored, but it was incomplete', 'error');
      else showToast('Archive restored', 'ok');
      await signedInMeanwhile(() => refresh('/api/branding', '/api/backup'));
    },
  });

  return (
    <>
      <Form of={form} id="backup-restore-form" className="row" fields={{ file: 'backup-import-file' }}>
        <Field label="Restore from Archive (.zip)" className="field-lg" required>
          <FileInput id="backup-import-file" ref={fileBox} kind="backup_archive" onChange={(e) => form.set('file', e.target.files?.[0] ?? null)} />
        </Field>
        <div className="field narrow">
          <label htmlFor="backup-import-password">Archive Password (if encrypted)</label>
          <input id="backup-import-password" type="password" autoComplete="new-password" maxLength={256} {...form.register('archive_password')} />
        </div>
        <BusyButton type="submit" className="btn danger" busy={form.busy}>{form.busy ? 'Restoring…' : 'Restore Archive'}</BusyButton>
      </Form>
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
    </>
  );
}
