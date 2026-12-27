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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import Tag from '../../core/Tag.jsx';
import { api, formatDate, readableDates } from '../../core/api.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { useToast } from '../../core/toast.jsx';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import LoadError from '../../core/LoadError.jsx';
import { SEARCH_LENGTH } from '../../core/searchWords.js';

/** One entry of `/api/audit` (api/app/audit_routes.py). */
interface AuditEvent {
  id: number;
  actor_username: string;
  action: string;
  target_type: string;
  target_id: string;
  summary: string;
  created_at: string;
}

interface AuditPage {
  items: AuditEvent[];
  target_types: string[];
  /** Names of the categories whose code would not mean much to staff. The search finds these words too. */
  category_names: Partial<Record<string, string>>;
  has_more: boolean;
}

/** The name of an action or a table, such as "Permits Fee Added". */
const titled = (name: string) => name.replace(/[._]+/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());

export default function AuditLogPage() {
  const showToast = useToast();
  const [items, setItems] = useState<AuditEvent[]>([]);
  const [targetTypes, setTargetTypes] = useState<string[]>([]);
  const [categoryNames, setCategoryNames] = useState<AuditPage['category_names']>({});
  const [q, setQ] = useState('');
  const [targetType, setTargetType] = useState('');
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [hasMore, setHasMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const pg = usePagination(items, 25);

  const categoryLabel = (type: string) => categoryNames[type] || titled(type);

  const reqSeqRef = useRef(0);

  const fetchEvents = useCallback((beforeId = 0) => {
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (targetType) params.set('target_type', targetType);
    if (beforeId) params.set('before_id', String(beforeId));
    const qs = params.toString();
    return api<AuditPage>(`/api/audit${qs ? `?${qs}` : ''}`);
  }, [q, targetType]);

  const load = useCallback(async () => {
    const seq = ++reqSeqRef.current;
    setLoading(true);
    try {
      const data = await fetchEvents();
      if (seq !== reqSeqRef.current) return;
      setItems(Array.isArray(data.items) ? data.items : []);
      setTargetTypes(Array.isArray(data.target_types) ? data.target_types : []);
      setCategoryNames(data.category_names ?? {});
      setHasMore(Boolean(data.has_more));
      setLoadError('');
    } catch (err) {
      if (seq === reqSeqRef.current) setLoadError((err as Error).message || 'Could not load the audit log.');
    } finally {
      if (seq === reqSeqRef.current) setLoading(false);
    }
  }, [fetchEvents]);

  const loadOlder = async () => {
    const seq = reqSeqRef.current;
    setLoadingMore(true);
    try {
      const data = await fetchEvents(items[items.length - 1].id);
      if (seq !== reqSeqRef.current) return;
      setItems((prev) => [...prev, ...(data.items || [])]);
      setHasMore(Boolean(data.has_more));
    } catch (err) {
      showToast((err as Error).message || 'Could not load older events.', 'error');
    } finally {
      setLoadingMore(false);
    }
  };

  useEffect(() => {
    const t = setTimeout(load, 150);
    return () => clearTimeout(t);
  }, [load]);

  return (
    <section id="section-audit">
      <div className="between gap-below">
        <div>
          <h1 className="flush">Audit Log</h1>
          <p className="muted subtitle">
            Read-only compliance trail of user, module, agenda, permit, and enforcement actions.
          </p>
        </div>
        <button type="button" className="btn sm" onClick={load}>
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
              {targetTypes.map((t) => (
                <option key={t} value={t}>{categoryLabel(t)}</option>
              ))}
            </select>
          </div>
        </div>

        {loading ? (
          <LoadingSkeleton variant="table" label="Loading audit log…" />
        ) : loadError ? (
          <LoadError message={loadError} onRetry={load} />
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
            more={{ hasMore, loading: loadingMore, loadMore: loadOlder }}
          />
          </>
        )}
      </div>
    </section>
  );
}
