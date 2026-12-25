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
import ArchivePasswordFields from './ArchivePasswordFields.jsx';
import { formatDate } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import S3Fields from './S3Fields.jsx';
import ScheduleFields from './ScheduleFields.jsx';
import SnapshotsTable from './SnapshotsTable.jsx';
import { OFFSITE_FIELDS } from './policy.js';
import type { FormErrors } from './types.js';
import type { BackupJobs } from './useBackupJobs.js';
import type { BackupSettings } from './useBackupPolicy.js';

interface OffsiteTabProps {
  settings: BackupSettings;
  jobs: BackupJobs;
  formErrors: FormErrors;
}

export default function OffsiteTab({ settings, jobs, formErrors }: OffsiteTabProps) {
  const { policy, setPolicy, savedPolicy, snapshots, savingPolicy, savePolicy } = settings;
  const { runningOffsite, runOffsiteNow, downloadingKey, downloadSnapshot } = jobs;
  return (
  <div className="card">
    <div className="between wraps-head">
      <div>
        <h2 className="flush">Automated Scheduled Backups (S3 / Offsite Storage)</h2>
        <p className="muted subtitle">
          Schedule automatic snapshots to Local SeaweedFS or an external S3-compatible bucket.
        </p>
      </div>
      <BusyButton type="button" className="btn sm primary" onClick={runOffsiteNow} busy={runningOffsite}>
        {runningOffsite ? 'Uploading…' : 'Run Offsite Backup Now'}
      </BusyButton>
    </div>
    <form data-no-unsaved onSubmit={(e) => savePolicy(e, OFFSITE_FIELDS)} className="stack">
      <FormError error={formErrors.offsite} fields={{ schedule_frequency: 'bk-sched-freq', target_type: 'bk-target-type', s3_prefix: 'bk-s3-prefix', retain_backups_count: 'bk-retain-cnt', s3_endpoint: 'bk-s3-endpoint', s3_bucket: 'bk-s3-bucket', s3_access_key: 'bk-s3-ak', s3_secret_key: 'bk-s3-sk', archive_password: 'bk-archive-pw', archive_password_confirm: 'bk-archive-pw-confirm' }} />
      <label className="check-option strong">
        <input
          type="checkbox"
          checked={!!policy.enabled}
          onChange={(e) => { const { checked } = e.target; setPolicy((p) => ({ ...p, enabled: checked })); }}
        />
        Enable Scheduled Offsite Backups
      </label>
        <ScheduleFields policy={policy} setPolicy={setPolicy} />

        {policy.target_type === 's3_compatible' && <S3Fields policy={policy} setPolicy={setPolicy} />}

        <ArchivePasswordFields policy={policy} setPolicy={setPolicy} />

      <div className="actions">
        <BusyButton type="submit" className="btn sm primary" busy={savingPolicy || !savedPolicy}>
          {savingPolicy ? 'Saving…' : 'Save Offsite Policy'}
        </BusyButton>
        {policy.last_offsite_backup_at && (
          <span className="muted small-text">
            Last snapshot: {formatDate(policy.last_offsite_backup_at)}
          </span>
        )}
      </div>
    </form>

      <SnapshotsTable snapshots={snapshots} downloadingKey={downloadingKey} downloadSnapshot={downloadSnapshot} />
  </div>
  );
}
