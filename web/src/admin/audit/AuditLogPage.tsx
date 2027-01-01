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
import Tag from '../../core/Tag.jsx';
import { api, formatDate, readableDates } from '../../core/api.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { useToast } from '../../core/toast.jsx';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import LoadError from '../../core/LoadError.jsx';
import { listOf, useSettled } from '../../core/loaded.js';
import { SEARCH_LENGTH } from '../../core/searchWords.js';
import { useApi } from '../../core/useApi.js';
import type { AuditLogPageOut } from '../../core/apiTypes/index.js';

/** The name of an action or a table, such as "Permits Fee Added". */
const titled = (name: string) => name.replace(/[._]+/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());

export default function AuditLogPage() {
  const showToast = useToast();
  const [q, setQ] = useState('');
  const [targetType, setTargetType] = useState('');
  const [loadingMore, setLoadingMore] = useState(false);

  const words = useSettled(q.trim(), 150);
  const params = new URLSearchParams();
  if (words) params.set('q', words);
  if (targetType) params.set('target_type', targetType);
  const log = useApi<AuditLogPageOut>(params.size ? `/api/audit?${params}` : '/api/audit', { fallback: 'Could not load the audit log.' });
  // The categories to choose from stay while a search is loading or has failed.
  const everything = useApi<AuditLogPageOut>('/api/audit');
  const { target_types: targetTypes, category_names: categoryNames } = log.data ?? everything.data ?? {};
  const items = listOf(log.data?.items);
  const pg = usePagination(items, 25);

  const categoryLabel = (type: string) => categoryNames?.[type] || titled(type);

  const loadOlder = async () => {
    const oldest = items[items.length - 1].id;
    const before = new URLSearchParams(params);
    before.set('before_id', String(oldest));
    setLoadingMore(true);
    try {
      const older = await api<AuditLogPageOut>(`/api/audit?${before}`);
      // The list may have been loaded again meanwhile, and then these no longer follow on it.
      log.change((now) => (now.items.at(-1)?.id === oldest ? { ...now, items: [...now.items, ...older.items], has_more: older.has_more } : now));
    } catch (err) {
      showToast((err as Error).message || 'Could not load older events.', 'error');
    } finally {
      setLoadingMore(false);
    }
  };

  return (
    <section id="section-audit">
      <div className="between gap-below">
        <div>
          <h1 className="flush">Audit Log</h1>
          <p className="muted subtitle">
            Read-only compliance trail of user, module, agenda, permit, and enforcement actions.
          </p>
        </div>
        <button type="button" className="btn sm" onClick={log.reload}>
          Refresh
        </button>
      </div>

      <div className="card">
        <div className="row row-end">
          <div className="field field-main">
            <label htmlFor="audit-search">Search Actor, Action, or Summary</label>
            <input
              id="audit-search"
              maxLength={SEARCH_LENGTH}
              type="search"
              placeholder="Search username, action, ID, or summary…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
          <div className="field field-sm">
            <label htmlFor="audit-type">Category</label>
            <select id="audit-type" value={targetType} onChange={(e) => setTargetType(e.target.value)}>
              <option value="">All Categories</option>
              {listOf(targetTypes).map((t) => (
                <option key={t} value={t}>{categoryLabel(t)}</option>
              ))}
            </select>
          </div>
        </div>

        {log.loading ? (
          <LoadingSkeleton variant="table" label="Loading audit log…" />
        ) : log.error ? (
          <LoadError message={log.error} busy={log.asking} onRetry={log.reload} />
        ) : !items.length ? (
          <p className="muted">{q.trim() || targetType ? 'No audit events match this search.' : 'No audit events recorded yet.'}</p>
        ) : (
          <>
          <div role="region" tabIndex={0} aria-label="Audit log" className="scroll-x">
          <table className="responsive-cards" aria-label="Audit log">
            <thead>
              <tr>
                <th scope="col">Time</th>
                <th scope="col">Actor</th>
                <th scope="col">Category</th>
                <th scope="col">Action</th>
                <th scope="col">Summary</th>
              </tr>
            </thead>
            <tbody>
              {pg.pageItems.map((ev) => (
                <tr key={ev.id}>
                  <td data-label="Time" className="muted nowrap">{formatDate(ev.created_at)}</td>
                  <td data-label="Actor"><strong>{ev.actor_username || 'system'}</strong></td>
                  <td data-label="Category"><Tag>{categoryLabel(ev.target_type)}</Tag></td>
                  <td data-label="Action" className="nowrap">{titled(ev.action)}</td>
                  <td data-label="Summary">{readableDates(ev.summary) || ev.target_id || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
          <Pagination
            page={pg.page}
            totalPages={pg.totalPages}
            totalItems={pg.totalItems}
            pageSize={pg.pageSize}
            onPageChange={pg.setPage}
            onPageSizeChange={pg.setPageSize}
            more={{ hasMore: Boolean(log.data?.has_more), loading: loadingMore, loadMore: loadOlder }}
          />
          </>
        )}
      </div>
    </section>
  );
}
