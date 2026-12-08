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
import { api } from './api.js';
import { useToast } from './toast.jsx';

function formatBytes(bytes) {
  const n = Number(bytes || 0);
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 * 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(2)} MB`;
  return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

function StatusBadge({ status }) {
  if (status === 'referenced') {
    return (
      <span
        style={{
          display: 'inline-block',
          padding: '.15rem .45rem',
          borderRadius: '999px',
          fontSize: '.75rem',
          fontWeight: 600,
          background: '#dcfce7',
          color: '#166534',
        }}
      >
        Referenced
      </span>
    );
  }
  if (status === 'recent') {
    return (
      <span
        style={{
          display: 'inline-block',
          padding: '.15rem .45rem',
          borderRadius: '999px',
          fontSize: '.75rem',
          fontWeight: 600,
          background: '#dbeafe',
          color: '#1e40af',
        }}
      >
        Recent
      </span>
    );
  }
  return (
    <span
      style={{
        display: 'inline-block',
        padding: '.15rem .45rem',
        borderRadius: '999px',
        fontSize: '.75rem',
        fontWeight: 600,
        background: '#fee2e2',
        color: '#991b1b',
      }}
    >
      Orphaned
    </span>
  );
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
    if (!confirm(`Permanently delete unreferenced file "${item.key}" (${formatBytes(item.size_bytes)})?`)) {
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
      const ok = confirm(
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
            <button type="button" className="btn sm" onClick={loadStorage} disabled={loading}>
              {loading ? 'Scanning…' : 'Rescan Storage'}
            </button>
            <button
              type="button"
              className="btn sm danger"
              onClick={handlePurgeOrphans}
              disabled={purging || loading || !summary?.orphaned_count}
            >
              {purging ? 'Purging…' : `Purge Orphaned (${summary?.orphaned_count ?? 0})`}
            </button>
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
            <div style={{ padding: '.65rem .75rem', border: '1px solid var(--border, #e2e8f0)', borderRadius: '8px' }}>
              <div className="muted" style={{ fontSize: '.78rem' }}>Total Stored</div>
              <div style={{ fontWeight: 700, fontSize: '1.05rem' }}>
                {summary.total_count} files · {formatBytes(summary.total_bytes)}
              </div>
            </div>
            <div style={{ padding: '.65rem .75rem', border: '1px solid var(--border, #e2e8f0)', borderRadius: '8px' }}>
              <div className="muted" style={{ fontSize: '.78rem' }}>Referenced</div>
              <div style={{ fontWeight: 700, fontSize: '1.05rem', color: '#166534' }}>
                {summary.referenced_count} files · {formatBytes(summary.referenced_bytes)}
              </div>
            </div>
            <div style={{ padding: '.65rem .75rem', border: '1px solid var(--border, #e2e8f0)', borderRadius: '8px' }}>
              <div className="muted" style={{ fontSize: '.78rem' }}>Orphaned</div>
              <div style={{ fontWeight: 700, fontSize: '1.05rem', color: summary.orphaned_count ? '#991b1b' : 'inherit' }}>
                {summary.orphaned_count} files · {formatBytes(summary.orphaned_bytes)}
              </div>
            </div>
            <div style={{ padding: '.65rem .75rem', border: '1px solid var(--border, #e2e8f0)', borderRadius: '8px' }}>
              <div className="muted" style={{ fontSize: '.78rem' }}>Recent Unreferenced</div>
              <div style={{ fontWeight: 700, fontSize: '1.05rem', color: '#1e40af' }}>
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
            <option value={0}>Grace window: None (0h)</option>
          </select>
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter by key, module, or reference…"
            style={{ flex: '1 1 220px' }}
          />
        </div>

        {error && (
          <div role="alert" style={{ color: '#991b1b', marginBottom: '.75rem', fontSize: '.9rem' }}>
            {error}
          </div>
        )}

        {!loading && items.length === 0 ? (
          <p className="muted" style={{ margin: 0 }}>No storage objects match the current filter.</p>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table className="table" style={{ width: '100%' }}>
              <thead>
                <tr>
                  <th>Object Key</th>
                  <th>Module</th>
                  <th>Size</th>
                  <th>Modified</th>
                  <th>Status &amp; References</th>
                  <th>Action</th>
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
                      {it.last_modified ? new Date(it.last_modified).toLocaleString() : '—'}
                    </td>
                    <td style={{ fontSize: '.84rem', maxWidth: '280px' }}>
                      <div style={{ display: 'flex', flexDirection: 'column', gap: '.25rem', alignItems: 'flex-start' }}>
                        <StatusBadge status={it.status} />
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
                        <button
                          type="button"
                          className="btn sm danger"
                          disabled={deletingKey === it.key}
                          onClick={() => handleDelete(it)}
                        >
                          {deletingKey === it.key ? 'Deleting…' : 'Delete'}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
