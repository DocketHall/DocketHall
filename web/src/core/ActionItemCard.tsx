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

/* One pending item on the Action Items page. */

import React from 'react';
import type { ActionItem } from './componentTypes.js';
import { formatDate, readableDates } from './api.js';
import { CATEGORY_LABELS, formatRelativeTime } from './actionItemsUtils.js';
import BusyButton from './BusyButton.jsx';

interface ActionItemCardProps {
  item: ActionItem;
  busyKey: string;
  onOpenRoute: (route: string) => void;
  onResolve: (key: string, title: string, button: HTMLButtonElement) => void;
}

export default function ActionItemCard({ item: it, busyKey, onOpenRoute, onResolve }: ActionItemCardProps) {
  return (
    <div
      style={{
        border: '1px solid var(--cd-slate-200)',
        borderLeft: it.severity === 'urgent' ? '4px solid var(--cd-red-600)' : '4px solid var(--cd-blue-600)',
        borderRadius: '8px',
        padding: '.85rem 1rem',
        background: 'var(--cd-white)',
      }}
    >
      <div className="between label-line">
        <div className="actions wraps">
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
            <span className="badge tone-neutral">
              {(CATEGORY_LABELS as Record<string, string>)[it.category] || it.category}
            </span>
          )}
        </div>
        {it.created_at && (
          <span className="muted small-text" title={formatDate(it.created_at)}>
            {formatRelativeTime(it.created_at)}
          </span>
        )}
      </div>

      <h2 className="plain-heading item-title">{readableDates(it.title)}</h2>
      {it.detail && (
        <div className="muted gap-between">
          {readableDates(it.detail)}
        </div>
      )}

      <div className="actions gap-sm gap-above-sm">
        <button
          type="button"
          className="btn sm primary"
          aria-label={`Open ${it.title}`}
          onClick={() => onOpenRoute(it.route)}
        >
          Open &rarr;
        </button>
        <BusyButton
          type="button"
          className="btn sm"
          busy={busyKey === it.key}
          aria-label={`Resolve ${it.title}`}
          data-resolve=""
          onClick={(e) => onResolve(it.key, it.title, e.currentTarget)}
        >
          {busyKey === it.key ? 'Resolving…' : '✓ Resolve'}
        </BusyButton>
      </div>
    </div>
  );
}
