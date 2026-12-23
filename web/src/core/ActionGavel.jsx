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

import React, { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import { api, readableDates } from './api.js';
import { useToast } from './toast.jsx';
import { CATEGORY_LABELS, formatRelativeTime, resolveActionItems } from './actionItemsUtils.js';
import BusyButton from './BusyButton.jsx';
import { announce } from './announce.js';
import { focusNextAfterRemoval } from './focusNext.js';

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
  const triggerRef = useRef(null);
  const popoverRef = useRef(null);
  const popoverId = useId();
  const showToast = useToast();

  const loadPending = useCallback(async () => {
    if (!me) {
      setItems([]);
      return;
    }
    setLoading(true);
    try {
      // Background polling must never navigate away from a half-finished form.
      const data = await api('/api/notifications/pending', { skipAuthRedirect: true });
      setItems(Array.isArray(data?.items) ? data.items : []);
    } catch (err) {
      // Non-blocking header widget: keep existing state on transient errors
      if (err?.status === 401) window.dispatchEvent(new CustomEvent('dockethall:session-expired'));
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
    window.addEventListener('dockethall:action-items-changed', onFocus);
    return () => {
      clearInterval(timer);
      window.removeEventListener('focus', onFocus);
      window.removeEventListener('dockethall:ai-action', onFocus);
      window.removeEventListener('dockethall:action-items-changed', onFocus);
    };
  }, [me, loadPending]);

  useEffect(() => {
    if (!open) return undefined;
    popoverRef.current?.focus?.();
    const onPointerDown = (e) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        setOpen(false);
        triggerRef.current?.focus?.();
      }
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

  const handleResolveOne = async (key, title, button) => {
    const restoreFocus = focusNextAfterRemoval(button, '[data-resolve]', () => popoverRef.current);
    setBusyKey(key);
    try {
      await api('/api/notifications/resolve', {
        method: 'POST',
        body: JSON.stringify({ item_key: key }),
      });
      setItems((prev) => prev.filter((it) => it.key !== key));
      announce(`Resolved: ${title}`);
      restoreFocus();
    } catch (err) {
      showToast(err.message || 'Could not resolve this item', 'error');
    } finally {
      setBusyKey('');
    }
  };

  const handleResolveAll = async () => {
    const keys = visibleItems.map((it) => it.key);
    if (!keys.length) return;
    setBusyKey('__all__');
    try {
      await resolveActionItems(keys);
      setItems((prev) => prev.filter((it) => !keys.includes(it.key)));
      setFilter('all');
      announce(`${keys.length} action item(s) resolved.`);
      // The Resolve All button is removed once nothing is left.
      popoverRef.current?.focus?.();
    } catch (err) {
      showToast(err.message || 'Could not resolve these items', 'error');
      loadPending();
    } finally {
      setBusyKey('');
    }
  };

  return (
    <div
      ref={wrapRef}
      className="gavel-wrap"
      onBlur={(e) => {
        // Close when focus moves elsewhere. A null target (a click on plain text) keeps it open.
        if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) setOpen(false);
      }}
    >
      <button
        ref={triggerRef}
        type="button"
        className={`btn sm gavel-btn${count > 0 ? ' has-pending' : ''}${hasUrgent ? ' is-urgent' : ''}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? popoverId : undefined}
        aria-label={`Action items, ${count > 99 ? '99+' : count} pending`}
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
        <div
          ref={popoverRef}
          id={popoverId}
          tabIndex={-1}
          className="gavel-popover"
          role="dialog"
          aria-label="Pending action items"
        >
          <div className="between u-padding-0p6rem-0p75rem u-border-bottom-1px-solid-slate-200 u-gap-0p5rem">
            <strong className="u-font-size-0p92rem u-color-slate-900">
              Action Items ({count})
            </strong>
            <div className="actions u-gap-0p3rem">
              <button
                type="button"
                className="btn sm"
                onClick={() => handleOpenRoute('#action-items')}
                title="Open full Action Items page"
              >
                View All ↗
              </button>
              <BusyButton
                type="button"
                className="btn sm"
                busy={loading}
                onClick={loadPending}
                title="Refresh action items"
              >
                {loading ? '…' : 'Refresh'}
              </BusyButton>
              {items.length > 0 && (
                <BusyButton
                  type="button"
                  className="btn sm"
                  busy={busyKey === '__all__'}
                  onClick={handleResolveAll}
                >
                  {busyKey === '__all__' ? 'Clearing…' : '✓ Resolve All'}
                </BusyButton>
              )}
            </div>
          </div>

          {categories.length > 1 && (
            <div
              className="actions u-padding-0p45rem-0p75rem u-border-bottom-1px-solid-slate-100 u-gap-0p3rem u-flex-wrap-wrap"
            >
              <button type="button" className={`category-chip${filter === 'all' ? ' active' : ''}`} aria-pressed={filter === 'all'} onClick={() => setFilter('all')}>
                All ({items.length})
              </button>
              {categories.map((cat) => (
                <button
                  key={cat}
                  type="button"
                  className={`category-chip${filter === cat ? ' active' : ''}`} aria-pressed={filter === cat}
                  onClick={() => setFilter(cat)}
                >
                  {CATEGORY_LABELS[cat] || cat}
                </button>
              ))}
            </div>
          )}

          <div className="gavel-list">
            {visibleItems.length === 0 ? (
              <div className="muted u-padding-1rem-0p85rem u-text-align-center u-font-size-0p88rem">
                All caught up! No pending action items.
              </div>
            ) : (
              visibleItems.map((it) => (
                <div
                  key={it.key}
                  className="gavel-item u-position-relative"
                >
                  <div className="between u-gap-0p4rem u-margin-bottom-0p2rem">
                    <span
                      className="badge"
                      style={
                        it.severity === 'urgent'
                          ? { background: 'var(--c-red-100)', color: 'var(--c-red-800)' }
                          : { background: 'var(--c-blue-50)', color: 'var(--c-blue-700)' }
                      }
                    >
                      {it.badge}
                    </span>
                    {it.created_at && (
                      <span className="muted u-font-size-0p74rem">
                        {formatRelativeTime(it.created_at)}
                      </span>
                    )}
                  </div>
                  <div className="u-font-weight-600 u-font-size-0p86rem u-color-slate-900">
                    <button
                      type="button"
                      className="link-btn stretched-card-trigger u-color-inherit u-font-weight-inherit u-font-size-inherit u-text-decoration-none"
                      onClick={() => handleOpenRoute(it.route)}
                    >
                      {readableDates(it.title)}
                    </button>
                  </div>
                  <div className="muted u-font-size-0p8rem u-margin-0p15rem-0-0p45rem">{readableDates(it.detail)}</div>
                  <div className="actions u-gap-0p35rem u-position-relative u-z-index-1">
                    <button
                      type="button"
                      className="btn sm primary"
                      aria-label={`Open ${readableDates(it.title)}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        handleOpenRoute(it.route);
                      }}
                    >
                      Open &rarr;
                    </button>
                    <BusyButton
                      type="button"
                      className="btn sm"
                      aria-label={`Resolve ${readableDates(it.title)}`}
                      data-resolve=""
                      busy={busyKey === it.key}
                      onClick={(e) => {
                        e.stopPropagation();
                        handleResolveOne(it.key, it.title, e.currentTarget);
                      }}
                    >
                      {busyKey === it.key ? 'Resolving…' : '✓ Resolve'}
                    </BusyButton>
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
