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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { api, downloadOffsiteSnapshot } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';

/** Running a backup or a cleanup now, and downloading a snapshot. */
export function useBackupJobs({ onRefreshBackupBanner, refreshAfterJob }: {
  onRefreshBackupBanner?: () => unknown;
  refreshAfterJob: () => Promise<void>;
}) {
  const showToast = useToast();
  const [runningOffsite, setRunningOffsite] = useState(false);
  const [offsiteError, setOffsiteError] = useState('');
  const [downloadingKey, setDownloadingKey] = useState('');
  const [runningRetention, setRunningRetention] = useState(false);

  async function runOffsiteNow() {
    setRunningOffsite(true);
    setOffsiteError('');
    try {
      const res = await api<{ object_key: string }>('/api/backup/run-offsite', { method: 'POST' });
      showToast(`Uploaded offsite snapshot (${res.object_key})`, 'ok');
      await onRefreshBackupBanner?.();
      await refreshAfterJob();
    } catch (err) {
      const msg = (err as Error).message || 'Offsite backup failed';
      setOffsiteError(msg);
      showToast(msg, 'error');
      await refreshAfterJob();
    } finally {
      setRunningOffsite(false);
    }
  }

  async function runRetentionNow() {
    if (!(await confirmAction('Run record retention cleanup now? Closed records older than the configured retention years will be permanently removed.'))) return;
    setRunningRetention(true);
    try {
      const res = await api<{ complaints_pruned: number; foia_pruned: number; audit_pruned: number }>('/api/backup/run-retention', { method: 'POST' });
      showToast(`Retention cleanup complete (Complaints: ${res.complaints_pruned}, FOIA: ${res.foia_pruned}, Audit: ${res.audit_pruned})`, 'ok');
      await refreshAfterJob();
    } catch (err) {
      showToast((err as Error).message, 'error');
    } finally {
      setRunningRetention(false);
    }
  }

  const downloadSnapshot = async (objectKey: string) => {
setDownloadingKey(objectKey);
try {
  await downloadOffsiteSnapshot(objectKey, showToast);
} catch (err) {
  showToast((err as Error).message || 'Download failed', 'error');
} finally {
  setDownloadingKey('');
}
  };

  return { runningOffsite, offsiteError, downloadingKey, runningRetention, runOffsiteNow, runRetentionNow, downloadSnapshot };
}

export type BackupJobs = ReturnType<typeof useBackupJobs>;
