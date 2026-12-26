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
import type { ActionItem, Failure, Navigate } from './componentTypes.js';
import { api } from './api.js';
import PageHeader from './PageHeader.jsx';
import EmptyState from './EmptyState.jsx';
import LoadingSkeleton from './LoadingSkeleton.jsx';
import { CATEGORY_LABELS, notifyActionItemsChanged, confirmResolving, resolveActionItems } from './actionItemsUtils.js';
import { confirmAction } from './ConfirmDialog.jsx';
import { useToast } from './toast.jsx';
import BusyButton from './BusyButton.jsx';
import { announce } from './announce.js';
import { focusNextAfterRemoval } from './focusNext.js';
import { focusElement } from './useViewFocus.js';
import ActionItemCard from './ActionItemCard.jsx';
import ActionItemsFilters from './ActionItemsFilters.jsx';

export default function ActionItemsPage({ me, onNavigate }: { me?: object | null; onNavigate?: Navigate }) {
  const showToast = useToast();
  const [items, setItems] = useState<ActionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [severityFilter, setSeverityFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [busyKey, setBusyKey] = useState('');
  const headingRef = useRef<HTMLHeadingElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);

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
      showToast((err as Failure)?.message || 'Failed to load action items', 'error');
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
    const counts: Record<string, number> = {};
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
        || String((CATEGORY_LABELS as Record<string, string>)[it.category] || it.category || '').toLowerCase().includes(q)
      );
    });
  }, [items, categoryFilter, severityFilter, search]);

  const handleOpenRoute = (route: string) => {
    if (onNavigate) {
      onNavigate(route);
    } else {
      window.location.assign(`/app${route.startsWith('#') ? route : `#${route}`}`);
    }
  };

  const handleResolveOne = async (key: string, title: string, button: HTMLButtonElement) => {
    if (!(await confirmResolving(title))) return;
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
      showToast((err as Failure)?.message || 'Failed to resolve action item', 'error');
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
      showToast((err as Failure)?.message || 'Failed to resolve these action items', 'error');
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
          </>
        )}
      />
      <div className="card">
      {items.length > 0 && (
        <ActionItemsFilters
          total={items.length}
          urgentCount={urgentCount}
          categories={categories}
          categoryCounts={categoryCounts}
          search={search}
          onSearch={setSearch}
          severityFilter={severityFilter}
          onSeverityFilter={setSeverityFilter}
          categoryFilter={categoryFilter}
          onCategoryFilter={setCategoryFilter}
          searchRef={searchRef}
        />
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
                searchRef.current?.focus();  // the button is about to go
              }}
            >
              Clear Filters
            </button>
          )}
        />
      ) : (
        <div className="stack">
          {visibleItems.map((it) => (
            <ActionItemCard
              key={it.key}
              item={it}
              busyKey={busyKey}
              onOpenRoute={handleOpenRoute}
              onResolve={handleResolveOne}
            />
          ))}
        </div>
      )}
      {/* After the work, and plain: it clears the list without doing any of it. */}
      {visibleItems.length > 0 && (
        <div className="actions">
          <BusyButton type="button" className="link-btn" busy={busyKey === '__all__'} onClick={handleResolveAll}>
            {busyKey === '__all__' ? 'Clearing…' : 'Resolve All'}
          </BusyButton>
        </div>
      )}
      </div>
    </div>
  );
}
