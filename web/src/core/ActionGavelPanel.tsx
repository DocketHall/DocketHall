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

/* What is inside the header gavel's popover: its buttons, category chips and pending items. */

import React from 'react';
import type { ActionItem } from './componentTypes.js';
import { readableDates } from './api.js';
import { CATEGORY_LABELS, formatRelativeTime } from './actionItemsUtils.js';
import BusyButton from './BusyButton.jsx';

interface ActionGavelItemProps {
  item: ActionItem;
  busyKey: string;
  onOpenRoute: (route: string) => void;
  onResolve: (key: string, title: string, button: HTMLButtonElement) => void;
}

interface ActionGavelPanelProps {
  items: ActionItem[];
  visibleItems: ActionItem[];
  categories: string[];
  filter: string;
  onFilter: (category: string) => void;
  loading: boolean;
  busyKey: string;
  onRefresh: () => void;
  onOpenRoute: (route: string) => void;
  onResolveOne: ActionGavelItemProps['onResolve'];
  onResolveAll: () => void;
}

function ActionGavelItem({ item: it, busyKey, onOpenRoute, onResolve }: ActionGavelItemProps) {
  return (
    <div
      className="surface box-pad anchor"
    >
      <div className="between label-line">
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
        {it.created_at && (
          <span className="muted small-text">
            {formatRelativeTime(it.created_at)}
          </span>
        )}
      </div>
      <div className="item-title">
        <button
          type="button"
          className="link-btn stretched-card-trigger"
          onClick={() => onOpenRoute(it.route)}
        >
          {readableDates(it.title)}
        </button>
      </div>
      <div className="muted subtitle gap-below-sm">{readableDates(it.detail)}</div>
      <div className="actions">
        <button
          type="button"
          className="btn sm primary"
          aria-label={`Open ${readableDates(it.title)}`}
          onClick={(e) => {
            e.stopPropagation();
            onOpenRoute(it.route);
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
            onResolve(it.key, it.title, e.currentTarget);
          }}
        >
          {busyKey === it.key ? 'Resolving…' : '✓ Resolve'}
        </BusyButton>
      </div>
    </div>
  );
}

export default function ActionGavelPanel({
  items,
  visibleItems,
  categories,
  filter,
  onFilter,
  loading,
  busyKey,
  onRefresh,
  onOpenRoute,
  onResolveOne,
  onResolveAll,
}: ActionGavelPanelProps) {
  const count = items.length;
  return (
    <>
      <div className="between ruled gap-below-sm">
        <strong className="item-title">
          Action Items ({count})
        </strong>
        <div className="actions">
          <button
            type="button"
            className="btn sm"
            onClick={() => onOpenRoute('#action-items')}
            title="Open full Action Items page"
          >
            View All ↗
          </button>
          <BusyButton
            type="button"
            className="btn sm"
            busy={loading}
            onClick={onRefresh}
            title="Refresh action items"
          >
            {loading ? '…' : 'Refresh'}
          </BusyButton>
          {items.length > 0 && (
            <BusyButton
              type="button"
              className="btn sm"
              busy={busyKey === '__all__'}
              onClick={onResolveAll}
            >
              {busyKey === '__all__' ? 'Clearing…' : '✓ Resolve All'}
            </BusyButton>
          )}
        </div>
      </div>

      {categories.length > 1 && (
        <div
          className="cluster gap-below-sm"
        >
          <button type="button" className={`category-chip${filter === 'all' ? ' active' : ''}`} aria-pressed={filter === 'all'} onClick={() => onFilter('all')}>
            All ({items.length})
          </button>
          {categories.map((cat) => (
            <button
              key={cat}
              type="button"
              className={`category-chip${filter === cat ? ' active' : ''}`} aria-pressed={filter === cat}
              onClick={() => onFilter(cat)}
            >
              {(CATEGORY_LABELS as Record<string, string>)[cat] || cat}
            </button>
          ))}
        </div>
      )}

      <div className="stack-md">
        {visibleItems.length === 0 ? (
          <div className="muted">
            All caught up! No pending action items.
          </div>
        ) : (
          visibleItems.map((it) => (
            <ActionGavelItem
              key={it.key}
              item={it}
              busyKey={busyKey}
              onOpenRoute={onOpenRoute}
              onResolve={onResolveOne}
            />
          ))
        )}
      </div>
    </>
  );
}
