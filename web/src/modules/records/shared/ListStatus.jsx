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

import React from 'react';
import BusyButton from '../../../core/BusyButton.jsx';

/** A failed load, never to be confused with an empty list. */
export function LoadError({ message, onRetry }) {
  return (
    <div className="error-msg" role="alert" style={{ marginBottom: '.75rem' }}>
      <span>{message}</span>{' '}
      <button type="button" className="btn sm" onClick={onRetry}>Try again</button>
    </div>
  );
}

/** Says that the server cut the list off, and offers the next page. */
export function LoadMore({ list, noun }) {
  if (!list.hasMore) return null;
  return (
    <div className="between" style={{ marginTop: '.75rem', flexWrap: 'wrap', gap: '.5rem' }}>
      <span className="muted" role="status">
        The first {list.items.length} {noun} are loaded. There may be more.
      </span>
      <BusyButton type="button" className="btn sm" busy={list.loading} onClick={list.loadMore}>
        {list.loading ? 'Loading…' : `Load more ${noun}`}
      </BusyButton>
    </div>
  );
}
