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

import { useState } from 'react';
import { api } from '../../core/api.js';
import { NOT_SENT, useAppForm } from '../../core/form.js';
import type { AppForm } from '../../core/form.js';
import { validationError } from '../../core/http.js';
import { useToast } from '../../core/toast.jsx';
import { withNumbers } from './policy.js';
import type { BackupPolicy } from './types.js';
import type { SavedBackupPolicyOut } from '../../core/apiTypes/index.js';

const formOf = (policy: BackupPolicy) => ({
  enabled: Boolean(policy.enabled),
  schedule_frequency: policy.schedule_frequency,
  target_type: policy.target_type,
  s3_prefix: policy.s3_prefix,
  retain_backups_count: String(policy.retain_backups_count),
  s3_endpoint: policy.s3_endpoint,
  s3_bucket: policy.s3_bucket,
  s3_access_key: policy.s3_access_key,
  s3_secret_key: '',
  encrypt_archives: Boolean(policy.encrypt_archives),
  archive_password: '',
  // Typed twice, because nobody can open a backup made with a mistyped password. Never sent.
  archive_password_confirm: '',
});

export type OffsiteForm = AppForm<ReturnType<typeof formOf>>;

export function useOffsiteForm(policy: BackupPolicy, putSaved: (answer: SavedBackupPolicyOut) => void) {
  const showToast = useToast();
  const [saves, setSaves] = useState(0);
  return useAppForm({
    values: formOf(policy),
    record: saves, // starts afresh after a save, so that the passwords are not left on the page
    within: '/app/preferences-backup',
    // Only the changes, so that this form and the retention one cannot undo each other.
    send: async (values, { changes: { archive_password_confirm: _never, ...changes } }) => {
      if (values.archive_password !== values.archive_password_confirm) {
        throw validationError([
          { loc: ['body', 'archive_password_confirm'], msg: 'The two archive passwords do not match. Type the same password in both boxes.' },
        ]);
      }
      if (!Object.keys(changes).length) {
        showToast('No changes to save.', 'ok');
        return NOT_SENT;
      }
      return api<SavedBackupPolicyOut>('/api/backup/policy', { method: 'PUT', body: JSON.stringify(withNumbers(changes, ['retain_backups_count'])) });
    },
    done: (answer) => {
      showToast('Offsite backup policy saved', 'ok');
      putSaved(answer);
      setSaves(saves + 1);
    },
  });
}
