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
import type { ViewMode } from '../types.js';

interface SearchStatusProps {
  q: string;
  viewMode: ViewMode;
  searchMatchCount: number;
  searchFailed: boolean;
  setViewMode: (mode: ViewMode) => void;
}

export default function SearchStatus({ q, viewMode, searchMatchCount, searchFailed, setViewMode }: SearchStatusProps) {
  return (
    <>
      {q.trim() && viewMode !== 'search' && (
        <div className="between box-pad-sm surface gap-below">
          <span className="muted small-text">
            Showing section while filtering for <strong>“{q.trim()}”</strong> ({searchMatchCount} matches)
          </span>
          <button type="button" className="btn sm" onClick={() => setViewMode('search')}>
            <span aria-hidden="true">&larr;</span> Back to Search Results
          </button>
        </div>
      )}

      {searchFailed && (
        <div className="error-msg gap-below" role="alert">
          The search did not work. Check your connection and change the search to try again.
        </div>
      )}
    </>
  );
}
