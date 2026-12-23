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
        <div style={{ marginBottom: '.75rem', padding: '.45rem .7rem', background: 'var(--cd-slate-50)', border: '1px solid var(--cd-slate-200)', borderRadius: 6, display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
          <span className="muted" style={{ fontSize: '.85rem' }}>
            Showing section while filtering for <strong>“{q.trim()}”</strong> ({searchMatchCount} matches)
          </span>
          <button type="button" className="btn sm" onClick={() => setViewMode('search')}>
            <span aria-hidden="true">&larr;</span> Back to Search Results
          </button>
        </div>
      )}

      {searchFailed && (
        <div className="error-msg" role="alert" style={{ marginBottom: '.75rem' }}>
          The search did not work. Check your connection and change the search to try again.
        </div>
      )}
    </>
  );
}
