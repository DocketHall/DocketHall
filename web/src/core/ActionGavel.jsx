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
import { api } from './api.js';

const CATEGORY_LABELS = {
  permits: 'Permits',
  agendas: 'Agendas',
  complaints: '311 & Complaints',
  calendar: 'Calendar',
  records: 'Records / FOIA',
  forms: 'Forms',
  blog: 'Blog',
  notices: 'Notices',
  citations: 'Citations',
};

function formatRelativeTime(iso) {
  if (!iso) return '';
  const ts = Date.parse(iso);
  if (Number.isNaN(ts)) return '';
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return 'just now';
  const mins = Math.floor(diffSec / 60);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  return `${days}d ago`;
}

function GavelIcon({ active }) {
  return (
    <svg
      width="15"
      height="15"
      viewBox="0 0 24 24"
      fill="none"
      stroke={active ? '#dc2626' : 'currentColor'}
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="m14 13-7.5 7.5c-.83.83-2.17.83-3 0 0 0 0 0 0 0a2.12 2.12 0 0 1 0-3L11 10" />
      <path d="m16 16 6-6" />
      <path d="m8 8 6-6" />
      <path d="m9 7 8 8" />
      <path d="m21 11-8-8" />
    </svg>
  );
}

export default function ActionGavel({ me, onNavigate }) {
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);
  const [filter, setFilter] = useState('all');
  const [busyKey, setBusyKey] = useState('');
  const wrapRef = useRef(null);

  const loadPending = useCallback(async () => {
    if (!me) {
      setItems([]);
      return;
    }
    setLoading(true);
    try {
      const data = await api('/api/notifications/pending');
      setItems(Array.isArray(data?.items) ? data.items : []);
    } catch {
      // Non-blocking header widget: keep existing state on transient errors
    } finally {
      setLoading(false);
    }
  }, [me]);

  useEffect(() => {
    loadPending();
    if (!me) return undefined;
    const timer = setInterval(loadPending, 45000);
    const onFocus = () => loadPending();
    window.addEventListener('focus', onFocus);
    window.addEventListener('dockethall:ai-action', onFocus);
    return () => {
      clearInterval(timer);
      window.removeEventListener('focus', onFocus);
      window.removeEventListener('dockethall:ai-action', onFocus);
    };
  }, [me, loadPending]);

  useEffect(() => {
    if (!open) return undefined;
    const onPointerDown = (e) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    const onKeyDown = (e) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', onPointerDown);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [open]);

  const categories = useMemo(() => {
    const set = new Set(items.map((it) => it.category));
    return Array.from(set);
  }, [items]);

  const visibleItems = useMemo(() => {
    if (filter === 'all') return items;
    return items.filter((it) => it.category === filter);
  }, [items, filter]);

  if (!me) return null;

  const count = items.length;
  const hasUrgent = items.some((it) => it.severity === 'urgent');

  const handleOpenRoute = (route) => {
    setOpen(false);
    if (onNavigate) {
      onNavigate(route);
    } else {
      window.location.href = `/app${route.startsWith('#') ? route : `#${route}`}`;
    }
  };

  const handleResolveOne = async (key) => {
    setBusyKey(key);
    try {
      await api('/api/notifications/resolve', {
        method: 'POST',
        body: JSON.stringify({ item_key: key }),
      });
      setItems((prev) => prev.filter((it) => it.key !== key));
    } finally {
      setBusyKey('');
    }
  };

  const handleResolveAll = async () => {
    const keys = items.map((it) => it.key);
    if (!keys.length) return;
    setBusyKey('__all__');
    try {
      await api('/api/notifications/resolve-all', {
        method: 'POST',
        body: JSON.stringify({ item_keys: keys }),
      });
      setItems([]);
      setFilter('all');
    } finally {
      setBusyKey('');
    }
  };

  return (
    <div ref={wrapRef} className="gavel-wrap">
      <button
        type="button"
        className={`btn sm gavel-btn${count > 0 ? ' has-pending' : ''}${hasUrgent ? ' is-urgent' : ''}`}
        aria-expanded={open}
        title={count > 0 ? `${count} pending action item(s)` : 'Action items (all caught up)'}
        onClick={() => {
          const next = !open;
          setOpen(next);
          if (next) loadPending();
        }}
      >
        <GavelIcon active={count > 0} />
        {count > 0 ? (
          <>
            <span className="sr-only">Action items, </span>
            <span className="gavel-badge">{count > 99 ? '99+' : count}</span>
            <span className="sr-only"> pending</span>
          </>
        ) : (
          <span className="sr-only">Action items, 0 pending</span>
        )}
      </button>

      {open && (
        <div className="gavel-popover" role="dialog" aria-label="Pending action items">
          <div className="between" style={{ padding: '.6rem .75rem', borderBottom: '1px solid #e2e8f0', gap: '.5rem' }}>
            <strong style={{ fontSize: '.92rem', color: '#0f172a' }}>
              Action Items ({count})
            </strong>
            <div className="actions" style={{ gap: '.3rem' }}>
              <button
                type="button"
                className="btn sm"
                disabled={loading}
                onClick={loadPending}
                title="Refresh action items"
              >
                {loading ? '…' : 'Refresh'}
              </button>
              {items.length > 0 && (
                <button
                  type="button"
                  className="btn sm"
                  disabled={busyKey === '__all__'}
                  onClick={handleResolveAll}
                >
                  {busyKey === '__all__' ? 'Clearing…' : '✓ Resolve All'}
                </button>
              )}
            </div>
          </div>

          {categories.length > 1 && (
            <div
              className="actions"
              style={{ padding: '.45rem .75rem', borderBottom: '1px solid #f1f5f9', gap: '.3rem', flexWrap: 'wrap' }}
            >
              <button type="button" className={`btn sm${filter === 'all' ? ' primary' : ''}`} onClick={() => setFilter('all')}>
                All ({items.length})
              </button>
              {categories.map((cat) => (
                <button
                  key={cat}
                  type="button"
                  className={`btn sm${filter === cat ? ' primary' : ''}`}
                  onClick={() => setFilter(cat)}
                >
                  {CATEGORY_LABELS[cat] || cat}
                </button>
              ))}
            </div>
          )}

          <div className="gavel-list">
            {visibleItems.length === 0 ? (
              <div className="muted" style={{ padding: '1rem .85rem', textAlign: 'center', fontSize: '.88rem' }}>
                All caught up! No pending action items.
              </div>
            ) : (
              visibleItems.map((it) => (
                <div
                  key={it.key}
                  className="gavel-item is-clickable"
                  tabIndex={0}
                  onClick={() => handleOpenRoute(it.route)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      handleOpenRoute(it.route);
                    }
                  }}
                >
                  <div className="between" style={{ gap: '.4rem', marginBottom: '.2rem' }}>
                    <span
                      className="badge"
                      style={
                        it.severity === 'urgent'
                          ? { background: '#fee2e2', color: '#991b1b' }
                          : { background: '#eff6ff', color: '#1d4ed8' }
                      }
                    >
                      {it.badge}
                    </span>
                    {it.created_at && (
                      <span className="muted" style={{ fontSize: '.74rem' }}>
                        {formatRelativeTime(it.created_at)}
                      </span>
                    )}
                  </div>
                  <div style={{ fontWeight: 600, fontSize: '.86rem', color: '#0f172a' }}>{it.title}</div>
                  <div className="muted" style={{ fontSize: '.8rem', margin: '.15rem 0 .45rem' }}>{it.detail}</div>
                  <div className="actions" style={{ gap: '.35rem' }}>
                    <button
                      type="button"
                      className="btn sm primary"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleOpenRoute(it.route);
                      }}
                    >
                      Open &rarr;
                    </button>
                    <button
                      type="button"
                      className="btn sm"
                      disabled={busyKey === it.key}
                      onClick={(e) => {
                        e.stopPropagation();
                        handleResolveOne(it.key);
                      }}
                    >
                      {busyKey === it.key ? 'Resolving…' : '✓ Resolve'}
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
