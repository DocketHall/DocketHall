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
    <div style={{ display: 'grid', gap: '1rem' }}>
      <div className="card">
        <div className="between" style={{ gap: '.75rem', flexWrap: 'wrap', marginBottom: '.75rem' }}>
          <div>
            <h2 style={{ margin: 0 }}>Storage &amp; Orphaned Files</h2>
            <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.88rem' }}>
              Inspect all files in object storage, see where each file is referenced, and remove unreferenced orphans.
            </p>
          </div>
          <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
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
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))',
              gap: '.65rem',
              marginBottom: '.85rem',
            }}
          >
            <div style={{ padding: '.65rem .75rem', border: '1px solid var(--cd-slate-200)', borderRadius: '8px' }}>
              <div className="muted" style={{ fontSize: '.78rem' }}>Total Stored</div>
              <div style={{ fontWeight: 700, fontSize: '1.05rem' }}>
                {summary.total_count} files · {formatBytes(summary.total_bytes)}
              </div>
            </div>
            <div style={{ padding: '.65rem .75rem', border: '1px solid var(--cd-slate-200)', borderRadius: '8px' }}>
              <div className="muted" style={{ fontSize: '.78rem' }}>Referenced</div>
              <div style={{ fontWeight: 700, fontSize: '1.05rem', color: 'var(--cd-green-800)' }}>
                {summary.referenced_count} files · {formatBytes(summary.referenced_bytes)}
              </div>
            </div>
            <div style={{ padding: '.65rem .75rem', border: '1px solid var(--cd-slate-200)', borderRadius: '8px' }}>
              <div className="muted" style={{ fontSize: '.78rem' }}>Orphaned</div>
              <div style={{ fontWeight: 700, fontSize: '1.05rem', color: summary.orphaned_count ? 'var(--cd-red-800)' : 'inherit' }}>
                {summary.orphaned_count} files · {formatBytes(summary.orphaned_bytes)}
              </div>
            </div>
            <div style={{ padding: '.65rem .75rem', border: '1px solid var(--cd-slate-200)', borderRadius: '8px' }}>
              <div className="muted" style={{ fontSize: '.78rem' }}>Recent Unreferenced</div>
              <div style={{ fontWeight: 700, fontSize: '1.05rem', color: 'var(--cd-blue-800)' }}>
                {summary.recent_count} files · {formatBytes(summary.recent_bytes)}
              </div>
            </div>
          </div>
        )}

        <div style={{ display: 'flex', gap: '.6rem', flexWrap: 'wrap', alignItems: 'center', marginBottom: '.85rem' }}>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by reference status"
            style={{ width: 'auto' }}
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
            style={{ width: 'auto' }}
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
            style={{ flex: '1 1 220px' }}
          />
        </div>

        {error && (
          <div role="alert" style={{ color: 'var(--cd-red-800)', marginBottom: '.75rem', fontSize: '.9rem' }}>
            {error}
          </div>
        )}

        {!loading && items.length === 0 ? (
          <div className="empty-state">No storage objects match the current filter.</div>
        ) : (
          <div role="region" aria-label="Storage files" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Storage files" className="table" style={{ width: '100%' }}>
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
                    <td style={{ fontFamily: 'monospace', fontSize: '.8rem', wordBreak: 'break-all', maxWidth: '280px' }}>
                      {it.key}
                    </td>
                    <td style={{ whiteSpace: 'nowrap', fontSize: '.85rem' }}>{it.module}</td>
                    <td style={{ whiteSpace: 'nowrap', fontSize: '.85rem' }}>{formatBytes(it.size_bytes)}</td>
                    <td style={{ whiteSpace: 'nowrap', fontSize: '.82rem' }}>
                      {it.last_modified ? formatDate(it.last_modified) : '—'}
                    </td>
                    <td style={{ fontSize: '.84rem', maxWidth: '280px' }}>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '.25rem', alignItems: 'flex-start' }}>
                        <FileStatus status={it.status} />
                        {it.references?.length > 0 ? (
                          <span className="muted" style={{ fontSize: '.78rem' }}>
                            {it.references.join('; ')}
                          </span>
                        ) : (
                          <span className="muted" style={{ fontSize: '.78rem' }}>
                            {it.status === 'recent'
                              ? 'Unreferenced (within grace window)'
                              : 'No database or markdown references'}
                          </span>
                        )}
                      </div>
                    </td>
                    <td style={{ whiteSpace: 'nowrap' }}>
                      {it.status === 'referenced' ? (
                        <span className="muted" style={{ fontSize: '.78rem' }} title="Delete from the source record instead">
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
