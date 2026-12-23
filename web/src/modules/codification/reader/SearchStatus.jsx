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

export default function SearchStatus({ q, viewMode, searchMatchCount, searchFailed, setViewMode }) {
  return (
    <>
      {q.trim() && viewMode !== 'search' && (
        <div className="u-margin-bottom-0p75rem u-padding-0p45rem-0p7rem u-background-slate-50 u-border-1px-solid-slate-200 u-border-radius-6px u-display-flex u-justify-content-space-between u-align-items-center u-gap-8px">
          <span className="muted u-font-size-0p85rem">
            Showing section while filtering for <strong>“{q.trim()}”</strong> ({searchMatchCount} matches)
          </span>
          <button type="button" className="btn sm" onClick={() => setViewMode('search')}>
            <span aria-hidden="true">&larr;</span> Back to Search Results
          </button>
        </div>
      )}

      {searchFailed && (
        <div className="error-msg u-margin-bottom-0p75rem" role="alert">
          The search did not work. Check your connection and change the search to try again.
        </div>
      )}
    </>
  );
}
