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
import type React from 'react';
import { api } from '../../core/api.js';
import { validationError } from '../../core/http.js';
import { listOf } from '../../core/loaded.js';
import { useRecordEdits } from '../../core/recordForm.js';
import { useToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import { DEFAULT_POLICY, NUMBER_FIELDS, RETENTION_FIELDS } from './policy.js';
import type { BackupPolicy, SetFormError } from './types.js';
import type { BackupPolicyPageOut, SavedBackupPolicyOut } from '../../core/apiTypes/index.js';

/**
 * The offsite and retention settings, which share one record on the server.
 */
export function useBackupPolicy({ isManagedLocked, setFormError }: { isManagedLocked: boolean; setFormError: SetFormError }) {
  const showToast = useToast();
  const page = useApi<BackupPolicyPageOut>(isManagedLocked ? null : '/api/backup/policy', { fallback: 'Request failed.' });
  // What the server has. The passwords are never answered, only whether there is one.
  const saved: BackupPolicy = { ...DEFAULT_POLICY, ...page.data?.policy };
  const asText = Object.fromEntries([...NUMBER_FIELDS].map((key) => [key, String(saved[key])]));
  const edits = useRecordEdits('policy', { ...saved, ...asText }, { within: '/app/preferences-backup' });
  const policy = edits.values;
  const [savingPolicy, setSavingPolicy] = useState(false);

  async function savePolicy(e: React.FormEvent, fields: (keyof BackupPolicy)[]) {
    e.preventDefault();
    const form = fields === RETENTION_FIELDS ? 'retention' : 'offsite';
    if (form === 'offsite' && policy.archive_password !== policy.archive_password_confirm) {
      setFormError(form, validationError([
        { loc: ['body', 'archive_password_confirm'], msg: 'The two archive passwords do not match. Type the same password in both boxes.' },
      ]));
      return;
    }
    // Only fields that differ from what the server has are sent, so the two forms cannot undo each other.
    const payload: Partial<Record<keyof BackupPolicy, unknown>> = {};
    for (const key of fields) {
      const value = NUMBER_FIELDS.has(key) ? Number(policy[key]) : policy[key];
      if (value !== saved[key]) payload[key] = value;
    }
    if (!Object.keys(payload).length) {
      showToast('No changes to save.', 'ok');
      return;
    }
    setSavingPolicy(true);
    setFormError(form, null);
    try {
      const answer = await api<SavedBackupPolicyOut>('/api/backup/policy', { method: 'PUT', body: JSON.stringify(payload) });
      showToast(fields === RETENTION_FIELDS ? 'Retention policy saved' : 'Offsite backup policy saved', 'ok');
      page.change((now) => ({ ...now, policy: answer.policy }));
      const sent: (keyof BackupPolicy)[] = form === 'offsite' ? [...fields, 'archive_password_confirm'] : fields;
      edits.markSaved(Object.fromEntries(sent.map((key) => [key, policy[key]])));
    } catch (err) {
      setFormError(form, err);
    } finally {
      setSavingPolicy(false);
    }
  }

  return {
    policy, setPolicy: edits.setValues, loaded: Boolean(page.data), savingPolicy, savePolicy,
    policyError: page.data ? '' : page.error, loadPolicy: page.reload, snapshots: listOf(page.data?.snapshots),
  };
}

export type BackupSettings = ReturnType<typeof useBackupPolicy>;
