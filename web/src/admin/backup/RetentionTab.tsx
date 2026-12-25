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
import { formatDate } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import RetentionFields from './RetentionFields.jsx';
import { RETENTION_FIELDS } from './policy.js';
import type { FormErrors } from './types.js';
import type { BackupJobs } from './useBackupJobs.js';
import type { BackupSettings } from './useBackupPolicy.js';

interface RetentionTabProps {
  settings: BackupSettings;
  jobs: BackupJobs;
  formErrors: FormErrors;
}

export default function RetentionTab({ settings, jobs, formErrors }: RetentionTabProps) {
  const { policy, setPolicy, savedPolicy, savingPolicy, savePolicy } = settings;
  const { runningRetention, runRetentionNow } = jobs;
  return (
  <div className="card">
    <div className="between wraps-head">
      <div>
        <h2 className="flush">Record Retention &amp; Auto-Archival Policies</h2>
        <p className="muted subtitle">
          Configure statutory retention windows (0 years = keep indefinitely). Applies only to closed/resolved records.
        </p>
      </div>
      <BusyButton type="button" className="btn sm" onClick={runRetentionNow} busy={runningRetention}>
        {runningRetention ? 'Running…' : 'Run Retention Cleanup Now'}
      </BusyButton>
    </div>
    <form data-no-unsaved onSubmit={(e) => savePolicy(e, RETENTION_FIELDS)} className="stack">
      <FormError error={formErrors.retention} fields={{ retention_complaints_years: 'backuprestorepage-closed-311-complaints-years', retention_foia_years: 'backuprestorepage-fulfilled-foia-requests-year', retention_audit_years: 'backuprestorepage-audit-log-entries-years' }} />
      <label className="check-option strong">
        <input
          type="checkbox"
          checked={!!policy.retention_enabled}
          onChange={(e) => { const { checked } = e.target; setPolicy((p) => ({ ...p, retention_enabled: checked })); }}
        />
        Enable Automated Retention Policy Enforcement
      </label>
        <RetentionFields policy={policy} setPolicy={setPolicy} />
      <div className="actions">
        <BusyButton type="submit" className="btn sm primary" busy={savingPolicy || !savedPolicy}>
          {savingPolicy ? 'Saving…' : 'Save Retention Policies'}
        </BusyButton>
        {policy.last_retention_run_at && (
          <span className="muted small-text">
            Last retention run: {formatDate(policy.last_retention_run_at)}
          </span>
        )}
      </div>
    </form>
  </div>
  );
}
