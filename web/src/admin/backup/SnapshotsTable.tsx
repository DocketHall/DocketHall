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
import { downloadOffsiteSnapshot } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import DataTable from '../../core/DataTable.jsx';
import { useToast } from '../../core/toast.jsx';
import type { Snapshot } from './types.js';

interface SnapshotsTableProps {
  snapshots: Snapshot[];
}

export default function SnapshotsTable({ snapshots }: SnapshotsTableProps) {
  const showToast = useToast();
  const [downloadingKey, setDownloadingKey] = useState('');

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

  if (snapshots.length === 0) return null;
  return (
  <div className="gap-above">
    <h3 className="subheading flush-top">Recent Offsite Snapshots ({snapshots.length})</h3>
    <div role="region" tabIndex={0} aria-label="Recent Offsite Snapshots" className="scroll-x">
    <DataTable aria-label="Recent Offsite Snapshots">
      <thead>
        <tr><th scope="col">Object Key</th><th scope="col">Size</th><th scope="col">Timestamp</th><th scope="col">Action</th></tr>
      </thead>
      <tbody>
        {snapshots.map((s) => (
          <tr key={s.object_key}>
            <td><code>{s.object_key}</code></td>
            <td>{((s.size_bytes || 0) / 1024).toFixed(1)} KB</td>
            <td>{s.last_modified || '—'}</td>
            <td>
              <BusyButton
                type="button"
                className="btn sm"
                aria-label={downloadingKey === s.object_key ? `Downloading snapshot ${s.object_key}` : `Download snapshot ${s.object_key}`}
                busy={downloadingKey === s.object_key}
                onClick={() => downloadSnapshot(s.object_key)}
              >
                {downloadingKey === s.object_key ? 'Downloading…' : 'Download'}
              </BusyButton>
            </td>
          </tr>
        ))}
      </tbody>
    </DataTable>
    </div>
  </div>
  );
}
