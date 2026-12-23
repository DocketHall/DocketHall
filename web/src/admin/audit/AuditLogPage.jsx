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
import { api, formatDate } from '../../core/api.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { formatStatusLabel } from '../../core/StatusBadge.jsx';
import { useToast } from '../../core/toast.jsx';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import BusyButton from '../../core/BusyButton.jsx';

// Categories whose stored name would not mean much to staff.
const CATEGORY_LABELS = {
  municipal_bills: 'Bills & Payments',
  municipal_bill: 'Bills & Payments',
  ai_config: 'AI Settings',
  faq: 'Public FAQs',
  foia: 'FOIA Requests',
};

function categoryLabel(type) {
  return CATEGORY_LABELS[type] || formatStatusLabel(type);
}

export default function AuditLogPage() {
  const showToast = useToast();
  const [items, setItems] = useState([]);
  const [targetTypes, setTargetTypes] = useState([]);
  const [q, setQ] = useState('');
  const [targetType, setTargetType] = useState('');
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [hasMore, setHasMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const pg = usePagination(items, 25);

  const reqSeqRef = useRef(0);

  const fetchEvents = useCallback((beforeId = 0) => {
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (targetType) params.set('target_type', targetType);
    if (beforeId) params.set('before_id', String(beforeId));
    const qs = params.toString();
    return api(`/api/audit${qs ? `?${qs}` : ''}`);
  }, [q, targetType]);

  const load = useCallback(async () => {
    const seq = ++reqSeqRef.current;
    setLoading(true);
    try {
      const data = await fetchEvents();
      if (seq !== reqSeqRef.current) return;
      setItems(Array.isArray(data.items) ? data.items : []);
      setTargetTypes(Array.isArray(data.target_types) ? data.target_types : []);
      setHasMore(Boolean(data.has_more));
      setLoadError('');
    } catch (err) {
      if (seq === reqSeqRef.current) setLoadError(err.message || 'Could not load the audit log.');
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
      showToast(err.message || 'Could not load older events.', 'error');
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
      <div className="between" style={{ marginBottom: '.75rem' }}>
        <div>
          <h1 style={{ margin: 0 }}>Audit Log</h1>
          <p className="muted" style={{ margin: '4px 0 0' }}>
            Read-only compliance trail of user, module, agenda, permit, and enforcement actions.
          </p>
        </div>
        <button type="button" className="btn sm" onClick={load}>
          Refresh
        </button>
      </div>

      <div className="card">
        <div className="row" style={{ marginBottom: '.85rem', alignItems: 'flex-end' }}>
          <div className="field" style={{ flex: 2, minWidth: 220 }}>
            <label htmlFor="audit-search">Search Actor, Action, or Summary</label>
            <input
              id="audit-search"
              type="search"
              placeholder="Search username, action, ID, or summary…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
          <div className="field" style={{ minWidth: 160 }}>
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
          <div className="error-msg" role="alert">
            {loadError} <button type="button" className="btn sm" onClick={load}>Try again</button>
          </div>
        ) : !items.length ? (
          <p className="muted">{q.trim() || targetType ? 'No audit events match this search.' : 'No audit events recorded yet.'}</p>
        ) : (
          <>
          <div role="region" tabIndex={0} aria-label="Audit log" style={{ overflowX: 'auto' }}>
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
                  <td data-label="Time" className="muted" style={{ whiteSpace: 'nowrap' }}>{formatDate(ev.created_at)}</td>
                  <td data-label="Actor"><strong>{ev.actor_username || 'system'}</strong></td>
                  <td data-label="Category"><span className="badge neutral">{categoryLabel(ev.target_type)}</span></td>
                  <td data-label="Action" style={{ whiteSpace: 'nowrap' }}>{formatStatusLabel(ev.action.replace(/\./g, ' '))}</td>
                  <td data-label="Summary">{ev.summary || ev.target_id || '—'}</td>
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
          />
          {hasMore && (
            <div className="actions" style={{ marginTop: '.6rem' }}>
              <BusyButton type="button" className="btn sm" busy={loadingMore} onClick={loadOlder}>
                {loadingMore ? 'Loading…' : 'Load older events'}
              </BusyButton>
              <span className="muted" style={{ fontSize: '.85rem' }}>Showing the newest {items.length}. Older events are not listed yet.</span>
            </div>
          )}
          </>
        )}
      </div>
    </section>
  );
}
