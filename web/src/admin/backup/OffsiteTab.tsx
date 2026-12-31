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

import React, { useState } from 'react';
import { useWatch } from 'react-hook-form';
import ArchivePasswordFields from './ArchivePasswordFields.jsx';
import { api, formatDate } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import S3Fields from './S3Fields.jsx';
import ScheduleFields from './ScheduleFields.jsx';
import SnapshotsTable from './SnapshotsTable.jsx';
import { useBackupPolicy } from './useBackupPolicy.js';
import { useOffsiteForm } from './useOffsiteForm.js';
import type { OffsiteRunOut } from '../../core/apiTypes/index.js';

/** `onRunError` is told why a backup failed, and '' when one starts. */
export default function OffsiteTab({ onRunError }: { onRunError: (message: string) => void }) {
  const { policy, snapshots, loaded, putSaved } = useBackupPolicy();
  const form = useOffsiteForm(policy, putSaved);
  const target = useWatch({ control: form.control, name: 'target_type' });
  return (
    <div className="card">
      <div className="between wraps-head">
        <div>
          <h2 className="flush">Automated Scheduled Backups (S3 / Offsite Storage)</h2>
          <p className="muted subtitle">
            Schedule automatic snapshots to Local SeaweedFS or an external S3-compatible bucket.
          </p>
        </div>
        <RunBackupButton onRunError={onRunError} />
      </div>
      <Form of={form} className="stack">
        <label className="check-option strong">
          <input type="checkbox" {...form.register('enabled')} />
          Enable Scheduled Offsite Backups
        </label>
        <ScheduleFields form={form} />

        {target === 's3_compatible' && <S3Fields form={form} hasSecret={policy.has_s3_secret} />}

        <ArchivePasswordFields form={form} saved={Boolean(policy.has_archive_password)} />

        <div className="actions">
          <BusyButton type="submit" className="btn sm primary" busy={form.busy || !loaded}>
            {form.busy ? 'Saving…' : 'Save Offsite Policy'}
          </BusyButton>
          {policy.last_offsite_backup_at && (
            <span className="muted small-text">
              Last snapshot: {formatDate(policy.last_offsite_backup_at)}
            </span>
          )}
        </div>
      </Form>

      <SnapshotsTable snapshots={snapshots} />
    </div>
  );
}

function RunBackupButton({ onRunError }: { onRunError: (message: string) => void }) {
  const showToast = useToast();
  const [running, setRunning] = useState(false);

  async function run() {
    setRunning(true);
    onRunError('');
    try {
      const res = await api<OffsiteRunOut>('/api/backup/run-offsite', { method: 'POST' });
      showToast(`Uploaded offsite snapshot (${res.object_key})`, 'ok');
      await refresh('/api/backup');
    } catch (err) {
      const msg = (err as Error).message || 'Offsite backup failed';
      onRunError(msg);
      showToast(msg, 'error');
      await refresh('/api/backup');
    } finally {
      setRunning(false);
    }
  }

  return (
    <BusyButton type="button" className="btn sm primary" onClick={run} busy={running}>
      {running ? 'Uploading…' : 'Run Offsite Backup Now'}
    </BusyButton>
  );
}
