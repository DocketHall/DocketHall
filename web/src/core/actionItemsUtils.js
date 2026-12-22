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

import { api } from './api.js';

const RESOLVE_BATCH = 100;

/** Resolve many action items; the API accepts a limited number per request. */
export async function resolveActionItems(keys) {
  for (let i = 0; i < keys.length; i += RESOLVE_BATCH) {
    await api('/api/notifications/resolve-all', {
      method: 'POST',
      body: JSON.stringify({ item_keys: keys.slice(i, i + RESOLVE_BATCH) }),
    });
  }
}

export const CATEGORY_LABELS = {
  permits: 'Permits',
  agendas: 'Agendas',
  complaints: '311 & Code Enforcement',
  calendar: 'Calendar',
  records: 'Records / FOIA',
  forms: 'Forms',
  blog: 'Blog',
  notices: 'Notices',
  citations: 'Citations',
  accessibility: 'Accessibility',
};

export function formatRelativeTime(iso) {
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

export function notifyActionItemsChanged() {
  window.dispatchEvent(new CustomEvent('dockethall:action-items-changed'));
}
