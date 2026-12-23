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

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api, readableDates } from './api.js';
import PageHeader from './PageHeader.jsx';
import EmptyState from './EmptyState.jsx';
import LoadingSkeleton from './LoadingSkeleton.jsx';
import { CATEGORY_LABELS, formatRelativeTime, notifyActionItemsChanged, resolveActionItems } from './actionItemsUtils.js';
import { confirmAction } from './ConfirmDialog.jsx';
import { useToast } from './toast.jsx';
import BusyButton from './BusyButton.jsx';
import { announce } from './announce.js';
import { focusNextAfterRemoval } from './focusNext.js';
import { focusElement } from './useViewFocus.js';

export default function ActionItemsPage({ me, onNavigate }) {
  const showToast = useToast();
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [severityFilter, setSeverityFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [busyKey, setBusyKey] = useState('');
  const headingRef = useRef(null);

  const loadPending = useCallback(async () => {
    if (!me) {
      setItems([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const data = await api('/api/notifications/pending');
      setItems(Array.isArray(data?.items) ? data.items : []);
    } catch (err) {
      showToast(err?.message || 'Failed to load action items', 'error');
    } finally {
      setLoading(false);
    }
  }, [me, showToast]);

  useEffect(() => {
    loadPending();
  }, [loadPending]);

  useEffect(() => {
    const onChanged = () => loadPending();
    window.addEventListener('dockethall:ai-action', onChanged);
    return () => window.removeEventListener('dockethall:ai-action', onChanged);
  }, [loadPending]);

  const categoryCounts = useMemo(() => {
    const counts = {};
    for (const it of items) {
      const cat = it.category || 'other';
      counts[cat] = (counts[cat] || 0) + 1;
    }
    return counts;
  }, [items]);

  const categories = useMemo(() => Object.keys(categoryCounts), [categoryCounts]);
  const urgentCount = useMemo(() => items.filter((it) => it.severity === 'urgent').length, [items]);

  const visibleItems = useMemo(() => {
    const q = search.trim().toLowerCase();
    return items.filter((it) => {
      if (categoryFilter !== 'all' && it.category !== categoryFilter) return false;
      if (severityFilter !== 'all' && (it.severity || 'normal') !== severityFilter) return false;
      if (!q) return true;
      return (
        String(it.title || '').toLowerCase().includes(q)
        || String(it.detail || '').toLowerCase().includes(q)
        || String(it.badge || '').toLowerCase().includes(q)
        || String(CATEGORY_LABELS[it.category] || it.category || '').toLowerCase().includes(q)
      );
    });
  }, [items, categoryFilter, severityFilter, search]);

  const handleOpenRoute = (route) => {
    if (onNavigate) {
      onNavigate(route);
    } else {
      window.location.assign(`/app${route.startsWith('#') ? route : `#${route}`}`);
    }
  };

  const handleResolveOne = async (key, title, button) => {
    const restoreFocus = focusNextAfterRemoval(button, '[data-resolve]', () => headingRef.current);
    setBusyKey(key);
    try {
      await api('/api/notifications/resolve', {
        method: 'POST',
        body: JSON.stringify({ item_key: key }),
      });
      setItems((prev) => prev.filter((it) => it.key !== key));
      notifyActionItemsChanged();
      announce(`Resolved: ${title}`);
      restoreFocus();
    } catch (err) {
      showToast(err?.message || 'Failed to resolve action item', 'error');
    } finally {
      setBusyKey('');
    }
  };

  const handleResolveAll = async () => {
    const keys = visibleItems.map((it) => it.key);
    if (!keys.length) return;
    if (!(await confirmAction({ message: `Mark ${keys.length} action item(s) shown here as resolved?`, confirmLabel: 'Resolve' }))) return;
    setBusyKey('__all__');
    try {
      await resolveActionItems(keys);
      setItems((prev) => prev.filter((it) => !keys.includes(it.key)));
      setCategoryFilter('all');
      setSeverityFilter('all');
      notifyActionItemsChanged();
      showToast(`${keys.length} action item(s) resolved.`, 'success');
      focusElement(headingRef.current);
    } catch (err) {
      showToast(err?.message || 'Failed to resolve these action items', 'error');
      loadPending();
    } finally {
      setBusyKey('');
    }
  };

  return (
    <div>
      <PageHeader
        title="Action Items"
        headingRef={headingRef}
        subtitle={items.length === 0
              ? 'All caught up — no pending items require your attention.'
              : `${items.length} pending item${items.length === 1 ? '' : 's'}${urgentCount > 0 ? ` (${urgentCount} urgent)` : ''}.`}
        actions={(
          <>
            <BusyButton
              type="button"
              className="btn"
              busy={loading}
              onClick={loadPending}
            >
              {loading ? 'Refreshing…' : 'Refresh'}
            </BusyButton>
            {items.length > 0 && (
              <BusyButton
                type="button"
                className="btn primary"
                busy={busyKey === '__all__'}
                onClick={handleResolveAll}
              >
                {busyKey === '__all__' ? 'Clearing…' : '✓ Resolve All'}
              </BusyButton>
            )}
          </>
        )}
      />
      <div className="card">
      {items.length > 0 && (
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: '.65rem',
            padding: '.75rem',
            background: 'var(--cd-slate-50)',
            border: '1px solid var(--cd-slate-200)',
            borderRadius: '8px',
            marginBottom: '1rem',
          }}
        >
          <div className="between" style={{ gap: '.65rem', flexWrap: 'wrap' }}>
            <input
              type="search"
              aria-label="Filter action items"
              placeholder="Search action items…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ flex: '1 1 240px', maxWidth: 380 }}
            />
            <div className="actions" style={{ gap: '.35rem' }}>
              {[
                { id: 'all', label: 'All Severities' },
                { id: 'urgent', label: `Urgent (${urgentCount})` },
                { id: 'normal', label: `Standard (${items.length - urgentCount})` },
              ].map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  className={`category-chip${severityFilter === opt.id ? ' active' : ''}`} aria-pressed={severityFilter === opt.id}
                  onClick={() => setSeverityFilter(opt.id)}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          {categories.length > 1 && (
            <div className="actions" style={{ gap: '.35rem', flexWrap: 'wrap' }}>
              <button
                type="button"
                className={`category-chip${categoryFilter === 'all' ? ' active' : ''}`} aria-pressed={categoryFilter === 'all'}
                onClick={() => setCategoryFilter('all')}
              >
                All Categories ({items.length})
              </button>
              {categories.map((cat) => (
                <button
                  key={cat}
                  type="button"
                  className={`category-chip${categoryFilter === cat ? ' active' : ''}`} aria-pressed={categoryFilter === cat}
                  onClick={() => setCategoryFilter(cat)}
                >
                  {CATEGORY_LABELS[cat] || cat} ({categoryCounts[cat]})
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      {loading && items.length === 0 ? (
        <LoadingSkeleton variant="table" label="Loading action items…" />
      ) : visibleItems.length === 0 ? (
        <EmptyState
          title={items.length === 0 ? 'All caught up!' : 'No matching action items'}
          description={items.length === 0
            ? 'There are no pending action items at this time.'
            : 'Try adjusting your search or filter selections.'}
          action={items.length > 0 && (
            <button
              type="button"
              className="btn sm"
              onClick={() => {
                setCategoryFilter('all');
                setSeverityFilter('all');
                setSearch('');
              }}
            >
              Clear Filters
            </button>
          )}
        />
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '.65rem' }}>
          {visibleItems.map((it) => (
            <div
              key={it.key}
              style={{
                border: '1px solid var(--cd-slate-200)',
                borderLeft: it.severity === 'urgent' ? '4px solid var(--cd-red-600)' : '4px solid var(--cd-blue-600)',
                borderRadius: '8px',
                padding: '.85rem 1rem',
                background: 'var(--cd-white)',
              }}
            >
              <div className="between" style={{ gap: '.5rem', flexWrap: 'wrap', marginBottom: '.35rem' }}>
                <div className="actions" style={{ gap: '.4rem', flexWrap: 'wrap' }}>
                  <span
                    className="badge"
                    style={
                      it.severity === 'urgent'
                        ? { background: 'var(--cd-red-100)', color: 'var(--cd-red-800)' }
                        : { background: 'var(--cd-blue-50)', color: 'var(--cd-blue-700)' }
                    }
                  >
                    {it.badge}
                  </span>
                  {it.category && (
                    <span className="badge" style={{ background: 'var(--cd-slate-100)', color: 'var(--cd-slate-600)' }}>
                      {CATEGORY_LABELS[it.category] || it.category}
                    </span>
                  )}
                </div>
                {it.created_at && (
                  <span className="muted" style={{ fontSize: '.8rem' }} title={it.created_at}>
                    {formatRelativeTime(it.created_at)}
                  </span>
                )}
              </div>

              <div style={{ fontWeight: 600, fontSize: '1rem', color: 'var(--cd-slate-900)' }}>{readableDates(it.title)}</div>
              {it.detail && (
                <div className="muted" style={{ fontSize: '.9rem', margin: '.25rem 0 .65rem' }}>
                  {readableDates(it.detail)}
                </div>
              )}

              <div className="actions" style={{ gap: '.5rem', marginTop: '.5rem' }}>
                <button
                  type="button"
                  className="btn sm primary"
                  aria-label={`Open ${it.title}`}
                  onClick={() => handleOpenRoute(it.route)}
                >
                  Open &rarr;
                </button>
                <BusyButton
                  type="button"
                  className="btn sm"
                  busy={busyKey === it.key}
                  aria-label={`Resolve ${it.title}`}
                  data-resolve=""
                  onClick={(e) => handleResolveOne(it.key, it.title, e.currentTarget)}
                >
                  {busyKey === it.key ? 'Resolving…' : '✓ Resolve'}
                </BusyButton>
              </div>
            </div>
          ))}
        </div>
      )}
      </div>
    </div>
  );
}
