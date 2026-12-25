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

import React, { useCallback, useEffect, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { formatBytes } from './storageFiles.jsx';
import StorageSummaryCards from './StorageSummaryCards.jsx';
import StorageFilesTable from './StorageFilesTable.jsx';
import WaitingRemovals from './WaitingRemovals.jsx';
import type { StorageItem, StorageSummary, StorageListing, PurgePreview, PurgeResult, WaitingRemoval } from './types.js';

export default function StorageFilesPanel() {
  const showToast = useToast();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [graceHours, setGraceHours] = useState(24);
  const [summary, setSummary] = useState<StorageSummary | null>(null);
  const [items, setItems] = useState<StorageItem[]>([]);
  const [waiting, setWaiting] = useState<WaitingRemoval[]>([]);
  const [deletingKey, setDeletingKey] = useState('');
  const [purging, setPurging] = useState(false);

  const loadStorage = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams({
        status: statusFilter,
        grace_hours: String(graceHours),
      });
      if (search.trim()) params.set('q', search.trim());
      const res = await api<StorageListing>(`/api/backup/storage?${params.toString()}`);
      setSummary(res.summary || null);
      setItems(res.items || []);
      setWaiting(res.waiting_removals || []);
    } catch (err) {
      setError((err as Error).message || 'Failed to inspect object storage');
    } finally {
      setLoading(false);
    }
  }, [statusFilter, graceHours, search]);

  useEffect(() => {
    loadStorage();
  }, [loadStorage]);

  async function handleDelete(item: StorageItem) {
    if (!(await confirmAction(`Permanently delete unreferenced file "${item.key}" (${formatBytes(item.size_bytes)})?`))) {
      return;
    }
    setDeletingKey(item.key);
    try {
      await api(`/api/backup/storage/object?key=${encodeURIComponent(item.key)}`, {
        method: 'DELETE',
      });
      showToast(`Deleted ${item.key}`, 'ok');
      await loadStorage();
    } catch (err) {
      showToast((err as Error).message || 'Delete failed', 'error');
    } finally {
      setDeletingKey('');
    }
  }

  async function handlePurgeOrphans() {
    setPurging(true);
    try {
      const preview = await api<PurgePreview>('/api/backup/storage/purge-orphans', {
        method: 'POST',
        body: JSON.stringify({ grace_hours: Number(graceHours), dry_run: true }),
      });
      if (!preview.count) {
        showToast('No orphaned files found to purge.', 'ok');
        return;
      }
      const ok = await confirmAction(
        `Permanently delete ${preview.count} orphaned file(s) totaling ${formatBytes(preview.total_bytes)}?`
      );
      if (!ok) return;
      const res = await api<PurgeResult>('/api/backup/storage/purge-orphans', {
        method: 'POST',
        body: JSON.stringify({ grace_hours: Number(graceHours), dry_run: false }),
      });
      const purged = `Purged ${res.deleted_count} orphaned file(s) (${formatBytes(res.freed_bytes)} freed).`;
      if (res.failed_count) {
        showToast(
          `${purged} ${res.failed_count} file(s) could not be deleted and are still in storage. Select Purge Orphaned to try again. If it fails again, have your server administrator check the server log.`,
          'error'
        );
      } else {
        showToast(purged, 'ok');
      }
      await loadStorage();
    } catch (err) {
      showToast((err as Error).message || 'Purge failed', 'error');
    } finally {
      setPurging(false);
    }
  }

  return (
    <div className="stack-lg">
      <WaitingRemovals waiting={waiting} />
      <div className="card">
        <div className="between gap-below">
          <div>
            <h2 className="flush">Storage &amp; Orphaned Files</h2>
            <p className="muted subtitle">
              Inspect all files in object storage, see where each file is referenced, and remove unreferenced orphans.
            </p>
          </div>
          <div className="cluster">
            <BusyButton type="button" className="btn sm" onClick={loadStorage} busy={loading}>
              {loading ? 'Scanning…' : 'Rescan Storage'}
            </BusyButton>
            <BusyButton
              type="button"
              className="btn sm danger"
              onClick={handlePurgeOrphans}
              busy={purging || loading || !summary?.orphaned_count}
            >
              {purging ? 'Purging…' : `Purge Orphaned (${summary?.orphaned_count ?? 0})`}
            </BusyButton>
          </div>
        </div>

        {summary && (
          <StorageSummaryCards summary={summary} />
        )}

        <div className="cluster-center gap-below">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by reference status"
            className="fit-width"
          >
            <option value="all">All files</option>
            <option value="orphaned">Orphaned only</option>
            <option value="recent">Recent unreferenced</option>
            <option value="referenced">Referenced only</option>
          </select>
          <select
            value={graceHours}
            onChange={(e) => setGraceHours(Number(e.target.value))}
            aria-label="Orphan grace window"
            className="fit-width"
          >
            <option value={24}>Grace window: 24 hours</option>
            <option value={1}>Grace window: 1 hour</option>
            <option value={168}>Grace window: 7 days</option>
          </select>
          <input aria-label="Filter by key, module, or reference"
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter by key, module, or reference…"
            className="field-md"
          />
        </div>

        {error && (
          <div role="alert" className="text-error gap-below">
            {error}
          </div>
        )}

        {!loading && items.length === 0 ? (
          <div className="empty-state">No storage objects match the current filter.</div>
        ) : (
          <StorageFilesTable items={items} deletingKey={deletingKey} handleDelete={handleDelete} />
        )}
      </div>
    </div>
  );
}
