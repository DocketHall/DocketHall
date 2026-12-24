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
import LiveStatus from '../../core/LiveStatus.jsx';

export function CatalogLoading() {
  return (
    <div style={{ display: 'grid', gap: '1rem' }}>
      <LiveStatus className="sr-only">Loading public services…</LiveStatus>
      <div className="skeleton" style={{ height: 180 }} />
      <div className="card-grid-auto">
        <div className="skeleton" style={{ height: 140 }} />
        <div className="skeleton" style={{ height: 140 }} />
        <div className="skeleton" style={{ height: 140 }} />
      </div>
    </div>
  );
}

export function CatalogEmpty({ catalogState }) {
  return (
    <div className="card">
      <p className="muted" role={catalogState === 'error' ? 'alert' : undefined} style={{ margin: 0 }}>
        {catalogState === 'error'
          ? 'City services could not be loaded. Please refresh the page to try again.'
          : 'No public modules are currently enabled. Please sign in to access administration.'}
      </p>
    </div>
  );
}

export function PageNotFound({ selectTab, setSearchOpen }) {
  return (
    <div className="card">
      <h1 style={{ marginTop: 0 }}>Page not found</h1>
      <p>The page you asked for does not exist, or this service is not offered here. Check the address, or start from the list of city services.</p>
      <div className="actions">
        <button type="button" className="btn primary" onClick={() => selectTab('overview')}>All Public Services</button>
        <button type="button" className="btn" onClick={() => setSearchOpen(true)}>Search</button>
      </div>
    </div>
  );
}
