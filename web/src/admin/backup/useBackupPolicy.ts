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

import { useCallback, useEffect, useState } from 'react';
import type React from 'react';
import { api } from '../../core/api.js';
import { validationError } from '../../core/http.js';
import { useToast } from '../../core/toast.jsx';
import { useUnsavedChanges } from '../../core/unsavedChanges.js';
import { DEFAULT_POLICY, NUMBER_FIELDS, OFFSITE_FIELDS, RETENTION_FIELDS } from './policy.js';
import type { BackupPolicy, SetFormError, Snapshot } from './types.js';

/** The saved fields, or the ones being sent. */
type SavedPolicy = Partial<Record<keyof BackupPolicy, unknown>>;

interface PolicyAnswer {
  policy?: Partial<BackupPolicy>;
  snapshots?: Snapshot[];
}

/**
 * The offsite and retention settings, which share one record on the server.
 */
export function useBackupPolicy({ isManagedLocked, setFormError }: { isManagedLocked: boolean; setFormError: SetFormError }) {
  const showToast = useToast();
  const [policy, setPolicy] = useState(DEFAULT_POLICY);
  // What the server has. Only fields that differ from it are sent, so the two forms cannot undo each other.
  const [savedPolicy, setSavedPolicy] = useState<SavedPolicy | null>(null);
  const [policyError, setPolicyError] = useState('');
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [savingPolicy, setSavingPolicy] = useState(false);
  useUnsavedChanges(Boolean(savedPolicy) && [...OFFSITE_FIELDS, ...RETENTION_FIELDS].some((key) => (
    // Boolean(savedPolicy) is checked first.
    key in (savedPolicy as SavedPolicy) && String(policy[key] ?? '') !== String((savedPolicy as SavedPolicy)[key] ?? '')
  )), { within: '/app/preferences-backup' });

  const loadPolicy = useCallback(async () => {
    if (isManagedLocked) return;
    try {
      const d = await api<PolicyAnswer | null>('/api/backup/policy');
      const loaded = { ...(d?.policy || {}), s3_secret_key: '', archive_password: '', archive_password_confirm: '' };
      setPolicy((prev) => ({ ...prev, ...loaded }));
      setSavedPolicy(loaded);
      setSnapshots(d?.snapshots || []);
      setPolicyError('');
    } catch (err) {
      setPolicyError((err as Error).message || 'Request failed.');
    }
  }, [isManagedLocked]);

  useEffect(() => { loadPolicy(); }, [loadPolicy]);

  async function savePolicy(e: React.FormEvent, fields: (keyof BackupPolicy)[]) {
    e.preventDefault();
    const form = fields === RETENTION_FIELDS ? 'retention' : 'offsite';
    if (form === 'offsite' && policy.archive_password !== policy.archive_password_confirm) {
      setFormError(form, validationError([
        { loc: ['body', 'archive_password_confirm'], msg: 'The two archive passwords do not match. Type the same password in both boxes.' },
      ]));
      return;
    }
    const payload: SavedPolicy = {};
    for (const key of fields) {
      const value = NUMBER_FIELDS.has(key) ? Number(policy[key]) : policy[key];
      // The Save buttons do nothing until the saved settings are loaded.
      if (value !== (savedPolicy as SavedPolicy)[key]) payload[key] = value;
    }
    if (!Object.keys(payload).length) {
      showToast('No changes to save.', 'ok');
      return;
    }
    setSavingPolicy(true);
    setFormError(form, null);
    try {
      await api('/api/backup/policy', { method: 'PUT', body: JSON.stringify(payload) });
      showToast(fields === RETENTION_FIELDS ? 'Retention policy saved' : 'Offsite backup policy saved', 'ok');
      setSavedPolicy((prev) => ({ ...prev, ...payload, s3_secret_key: '', archive_password: '' }));
      setPolicy((prev) => ({
        ...prev,
        archive_password: '',
        archive_password_confirm: '',
        has_archive_password: !!prev.encrypt_archives && (prev.has_archive_password || !!payload.archive_password),
        ...(payload.s3_secret_key ? { has_s3_secret: true, s3_secret_key: '' } : {}),
      }));
    } catch (err) {
      setFormError(form, err);
    } finally {
      setSavingPolicy(false);
    }
  }

  // Refresh status and snapshots after a job without discarding unsaved edits in either form.
  async function refreshAfterJob() {
    try {
      const d = await api<PolicyAnswer | null>('/api/backup/policy');
      const status = Object.fromEntries(Object.entries(d?.policy || {}).filter(([k]) => k.startsWith('last_')));
      setPolicy((prev) => ({ ...prev, ...status }));
      setSnapshots(d?.snapshots || []);
    } catch { /* the job itself already reported its result */ }
  }

  return { policy, setPolicy, savedPolicy, policyError, loadPolicy, snapshots, savingPolicy, savePolicy, refreshAfterJob };
}

export type BackupSettings = ReturnType<typeof useBackupPolicy>;
