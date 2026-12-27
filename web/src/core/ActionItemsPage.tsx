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

import React, { useMemo, useRef, useState } from 'react';
import type { Navigate } from './componentTypes.js';
import { isUrgent, pendingWords, useActionItems } from './actionItems.js';
import PageHeader from './PageHeader.jsx';
import EmptyState from './EmptyState.jsx';
import LoadError from './LoadError.jsx';
import LoadingSkeleton from './LoadingSkeleton.jsx';
import { CATEGORY_LABELS } from './actionItemsUtils.js';
import BusyButton from './BusyButton.jsx';
import ActionItemCard from './ActionItemCard.jsx';
import ActionItemsFilters from './ActionItemsFilters.jsx';

export default function ActionItemsPage({ me, onNavigate }: { me?: object | null; onNavigate?: Navigate }) {
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [severityFilter, setSeverityFilter] = useState('all');
  const [search, setSearch] = useState('');
  const headingRef = useRef<HTMLHeadingElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);

  const { items, more, loading, loadError, reload, busyKey, resolveOne, resolveAll } = useActionItems(me, () => headingRef.current);

  const categoryCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const it of items) {
      const cat = it.category || 'other';
      counts[cat] = (counts[cat] || 0) + 1;
    }
    return counts;
  }, [items]);

  const categories = useMemo(() => Object.keys(categoryCounts), [categoryCounts]);
  const urgentCount = useMemo(() => items.filter(isUrgent).length, [items]);

  const visibleItems = useMemo(() => {
    const q = search.trim().toLowerCase();
    return items.filter((it) => {
      if (categoryFilter !== 'all' && it.category !== categoryFilter) return false;
      if (severityFilter !== 'all' && isUrgent(it) !== (severityFilter === 'urgent')) return false;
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

  const showAll = () => {
    setCategoryFilter('all');
    setSeverityFilter('all');
  };

  return (
    <div>
      <PageHeader
        title="Action Items"
        headingRef={headingRef}
        subtitle={(loading || loadError) && !items.length ? '' : items.length === 0
              ? 'All caught up — no pending items require your attention.'
              : `${pendingWords(items.length, more).replace(/^a/, 'A')} action item${items.length === 1 ? '' : 's'}${urgentCount > 0 ? ` (${urgentCount} urgent)` : ''}.`}
        actions={(
          <>
            <BusyButton
              type="button"
              className="btn"
              busy={loading}
              onClick={reload}
            >
              {loading ? 'Refreshing…' : 'Refresh'}
            </BusyButton>
          </>
        )}
      />
      <div className="card">
      {loadError && <LoadError message={loadError} onRetry={reload} />}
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
      ) : loadError && items.length === 0 ? null : visibleItems.length === 0 ? (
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
                showAll();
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
              onResolve={resolveOne}
            />
          ))}
        </div>
      )}
      {/* After the work, and plain: it clears the list without doing any of it. */}
      {visibleItems.length > 0 && (
        <div className="actions">
          <BusyButton type="button" className="link-btn" busy={busyKey === '__all__'} onClick={() => resolveAll(visibleItems, showAll)}>
            {busyKey === '__all__' ? 'Clearing…' : 'Resolve All'}
          </BusyButton>
        </div>
      )}
      </div>
    </div>
  );
}
