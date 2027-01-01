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
import { api, formatDate } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { NOT_SENT, useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import { withNumbers } from './policy.js';
import { useBackupPolicy } from './useBackupPolicy.js';
import type { RetentionRunOut, SavedBackupPolicyOut } from '../../core/apiTypes/index.js';

export default function RetentionTab() {
  const showToast = useToast();
  const { policy, loaded, putSaved } = useBackupPolicy();
  const form = useAppForm({
    values: {
      retention_enabled: Boolean(policy.retention_enabled),
      retention_complaints_years: String(policy.retention_complaints_years),
      retention_foia_years: String(policy.retention_foia_years),
      retention_audit_years: String(policy.retention_audit_years),
    },
    within: '/app/preferences-backup',
    // Only the changes, so that this form and the offsite one cannot undo each other.
    send: async (_values, { changes }) => {
      if (!Object.keys(changes).length) {
        showToast('No changes to save.', 'ok');
        return NOT_SENT;
      }
      const body = withNumbers(changes, ['retention_complaints_years', 'retention_foia_years', 'retention_audit_years']);
      return api<SavedBackupPolicyOut>('/api/backup/policy', { method: 'PUT', body: JSON.stringify(body) });
    },
    done: (answer) => {
      showToast('Retention policy saved', 'ok');
      putSaved(answer);
    },
  });

  return (
    <div className="card">
      <div className="between wraps-head">
        <div>
          <h2 className="flush">Record Retention &amp; Auto-Archival Policies</h2>
          <p className="muted subtitle">
            Configure statutory retention windows (0 years = keep indefinitely). Applies only to closed/resolved records.
          </p>
        </div>
        <RunRetentionButton />
      </div>
      <Form of={form} className="stack">
        <label className="check-option strong">
          <input type="checkbox" {...form.register('retention_enabled')} />
          Enable Automated Retention Policy Enforcement
        </label>
        <div className="card-grid">
          <div>
            <label htmlFor="backuprestorepage-closed-311-complaints-years" className="muted hint-label">Closed 311 / Complaints (Years)</label>
            <input id="backuprestorepage-closed-311-complaints-years" type="number" min={0} max={100} {...form.register('retention_complaints_years')} />
          </div>
          <div>
            <label htmlFor="backuprestorepage-fulfilled-foia-requests-year" className="muted hint-label">Fulfilled FOIA Requests (Years)</label>
            <input id="backuprestorepage-fulfilled-foia-requests-year" type="number" min={0} max={100} {...form.register('retention_foia_years')} />
          </div>
          <div>
            <label htmlFor="backuprestorepage-audit-log-entries-years" className="muted hint-label">Audit Log Entries (Years)</label>
            <input id="backuprestorepage-audit-log-entries-years" type="number" min={0} max={100} {...form.register('retention_audit_years')} />
          </div>
        </div>
        <div className="actions">
          <BusyButton type="submit" className="btn sm primary" busy={form.busy || !loaded}>
            {form.busy ? 'Saving…' : 'Save Retention Policies'}
          </BusyButton>
          {policy.last_retention_run_at && (
            <span className="muted small-text">
              Last retention run: {formatDate(policy.last_retention_run_at)}
            </span>
          )}
        </div>
      </Form>
    </div>
  );
}

function RunRetentionButton() {
  const showToast = useToast();
  const [running, setRunning] = useState(false);

  async function run() {
    setRunning(true);
    try {
      const res = await api<RetentionRunOut>('/api/backup/run-retention', { method: 'POST' });
      showToast(`Retention cleanup complete (Complaints: ${res.complaints_pruned}, FOIA: ${res.foia_pruned}, Audit: ${res.audit_pruned})`, 'ok');
      await refresh('/api/backup');
    } catch (err) {
      showToast((err as Error).message, 'error');
    } finally {
      setRunning(false);
    }
  }

  return (
    <BusyButton type="button" className="btn sm" onClick={run} busy={running}>
      {running ? 'Running…' : 'Run Retention Cleanup Now'}
    </BusyButton>
  );
}
