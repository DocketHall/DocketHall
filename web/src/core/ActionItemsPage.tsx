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

import React, { useRef, useState } from 'react';
import type { Navigate } from './componentTypes.js';
import { isUrgent, pendingWords, useActionItems } from './actionItems.js';
import PageHeader from './PageHeader.jsx';
import EmptyState from './EmptyState.jsx';
import LoadError from './LoadError.jsx';
import LoadingSkeleton from './LoadingSkeleton.jsx';
import BusyButton from './BusyButton.jsx';
import ActionItemCard from './ActionItemCard.jsx';
import ActionItemsFilters, { filterItems, NO_FILTER } from './ActionItemsFilters.jsx';
import { pluralOf } from './words.js';

export default function ActionItemsPage({ me, onNavigate }: { me?: object | null; onNavigate?: Navigate }) {
  const [filters, setFilters] = useState(NO_FILTER);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);

  const { items, more, loading, loadError, reload, busyKey, resolveOne, resolveAll } = useActionItems(me, () => headingRef.current);

  const urgentCount = items.filter(isUrgent).length;
  const visibleItems = filterItems(items, filters).shown;

  const handleOpenRoute = (route: string) => {
    if (onNavigate) {
      onNavigate(route);
    } else {
      window.location.assign(`/app${route.startsWith('#') ? route : `#${route}`}`);
    }
  };

  return (
    <div>
      <PageHeader
        title="Action Items"
        headingRef={headingRef}
        subtitle={(loading || loadError) && !items.length ? '' : items.length === 0
              ? 'All caught up — no pending items require your attention.'
              : `${pendingWords(items.length, more).replace(/^a/, 'A')} ${pluralOf(items.length, 'action item')}${urgentCount > 0 ? ` (${urgentCount} urgent)` : ''}.`}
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
          items={items}
          filters={filters}
          onChange={setFilters}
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
                setFilters(NO_FILTER);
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
          <BusyButton type="button" className="link-btn" busy={busyKey === '__all__'} onClick={() => resolveAll(visibleItems, () => setFilters({ ...NO_FILTER, search: filters.search }))}>
            {busyKey === '__all__' ? 'Clearing…' : 'Resolve All'}
          </BusyButton>
        </div>
      )}
      </div>
    </div>
  );
}
