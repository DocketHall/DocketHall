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
import DataTable from '../../core/DataTable.jsx';
import { api, formatDate } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';

function formatBytes(bytes) {
  const n = Number(bytes || 0);
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 * 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(2)} MB`;
  return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

function FileStatus({ status }) {
  if (status === 'referenced') return <span className="badge ok">Referenced</span>;
  if (status === 'recent') return <span className="badge info">Recent</span>;
  return <span className="badge danger">Orphaned</span>;
}

export default function StorageFilesPanel() {
  const showToast = useToast();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [graceHours, setGraceHours] = useState(24);
  const [summary, setSummary] = useState(null);
  const [items, setItems] = useState([]);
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
      const res = await api(`/api/backup/storage?${params.toString()}`);
      setSummary(res.summary || null);
      setItems(res.items || []);
    } catch (err) {
      setError(err.message || 'Failed to inspect object storage');
    } finally {
      setLoading(false);
    }
  }, [statusFilter, graceHours, search]);

  useEffect(() => {
    loadStorage();
  }, [loadStorage]);

  async function handleDelete(item) {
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
      showToast(err.message || 'Delete failed', 'error');
    } finally {
      setDeletingKey('');
    }
  }

  async function handlePurgeOrphans() {
    setPurging(true);
    try {
      const preview = await api('/api/backup/storage/purge-orphans', {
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
      const res = await api('/api/backup/storage/purge-orphans', {
        method: 'POST',
        body: JSON.stringify({ grace_hours: Number(graceHours), dry_run: false }),
      });
      showToast(
        `Purged ${res.deleted_count} orphaned file(s) (${formatBytes(res.freed_bytes)} freed).`,
        'ok'
      );
      await loadStorage();
    } catch (err) {
      showToast(err.message || 'Purge failed', 'error');
    } finally {
      setPurging(false);
    }
  }

  return (
    <div className="u-display-grid u-gap-100">
      <div className="card">
        <div className="between u-gap-75 u-wrap-wrap u-mb-75">
          <div>
            <h2 className="u-m-0">Storage &amp; Orphaned Files</h2>
            <p className="muted u-m-p25rem-0-0 u-fs-90">
              Inspect all files in object storage, see where each file is referenced, and remove unreferenced orphans.
            </p>
          </div>
          <div className="u-display-flex u-gap-50 u-wrap-wrap">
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
          <div
            className="u-display-grid u-cols-repeat-auto-fit-minmax-170px-1fr u-gap-75 u-mb-75"
          >
            <div className="u-p-p75rem-p75rem u-border-1px-solid-slate-200 u-radius-8px">
              <div className="muted u-fs-80">Total Stored</div>
              <div className="u-fw-700 u-fs-110">
                {summary.total_count} files · {formatBytes(summary.total_bytes)}
              </div>
            </div>
            <div className="u-p-p75rem-p75rem u-border-1px-solid-slate-200 u-radius-8px">
              <div className="muted u-fs-80">Referenced</div>
              <div className="u-fw-700 u-fs-110 u-text-green-800">
                {summary.referenced_count} files · {formatBytes(summary.referenced_bytes)}
              </div>
            </div>
            <div className="u-p-p75rem-p75rem u-border-1px-solid-slate-200 u-radius-8px">
              <div className="muted u-fs-80">Orphaned</div>
              <div style={{ fontWeight: 700, fontSize: '1.05rem', color: summary.orphaned_count ? 'var(--cd-red-800)' : 'inherit' }}>
                {summary.orphaned_count} files · {formatBytes(summary.orphaned_bytes)}
              </div>
            </div>
            <div className="u-p-p75rem-p75rem u-border-1px-solid-slate-200 u-radius-8px">
              <div className="muted u-fs-80">Recent Unreferenced</div>
              <div className="u-fw-700 u-fs-110 u-text-blue-800">
                {summary.recent_count} files · {formatBytes(summary.recent_bytes)}
              </div>
            </div>
          </div>
        )}

        <div className="u-display-flex u-gap-50 u-wrap-wrap u-items-center u-mb-75">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by reference status"
            className="u-w-auto"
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
            className="u-w-auto"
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
            className="u-flex-1-1-220px"
          />
        </div>

        {error && (
          <div role="alert" className="u-text-red-800 u-mb-75 u-fs-90">
            {error}
          </div>
        )}

        {!loading && items.length === 0 ? (
          <div className="empty-state">No storage objects match the current filter.</div>
        ) : (
          <div role="region" aria-label="Storage files" tabIndex={0} className="u-scroll-x">
            <DataTable aria-label="Storage files" className="table u-w-full">
              <thead>
                <tr>
                  <th scope="col">Object Key</th>
                  <th scope="col">Module</th>
                  <th scope="col">Size</th>
                  <th scope="col">Modified</th>
                  <th scope="col">Status &amp; References</th>
                  <th scope="col">Action</th>
                </tr>
              </thead>
              <tbody>
                {items.map((it) => (
                  <tr key={it.key}>
                    <td className="u-font-family-monospace u-fs-80 u-word-break-break-all u-maxw-280px">
                      {it.key}
                    </td>
                    <td className="u-white-space-nowrap u-fs-85">{it.module}</td>
                    <td className="u-white-space-nowrap u-fs-85">{formatBytes(it.size_bytes)}</td>
                    <td className="u-white-space-nowrap u-fs-80">
                      {it.last_modified ? formatDate(it.last_modified) : '—'}
                    </td>
                    <td className="u-fs-85 u-maxw-280px">
                      <div className="u-display-flex u-dir-column u-gap-25 u-items-flex-start">
                        <FileStatus status={it.status} />
                        {it.references?.length > 0 ? (
                          <span className="muted u-fs-80">
                            {it.references.join('; ')}
                          </span>
                        ) : (
                          <span className="muted u-fs-80">
                            {it.status === 'recent'
                              ? 'Unreferenced (within grace window)'
                              : 'No database or markdown references'}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="u-white-space-nowrap">
                      {it.status === 'referenced' ? (
                        <span className="muted u-fs-80" title="Delete from the source record instead">
                          In use
                        </span>
                      ) : (
                        <BusyButton
                          type="button"
                          className="btn sm danger"
                          aria-label={`Delete storage object ${it.key}`}
                          busy={deletingKey === it.key}
                          onClick={() => handleDelete(it)}
                        >
                          {deletingKey === it.key ? 'Deleting…' : 'Delete'}
                        </BusyButton>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
        )}
      </div>
    </div>
  );
}
