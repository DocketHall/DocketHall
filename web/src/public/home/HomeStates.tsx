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
import LoadError from '../../core/LoadError.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import type { CatalogState, SelectTab } from '../types.js';

export function CatalogLoading() {
  return (
    <LoadingSkeleton label="Loading public services…" />
  );
}

export function CatalogEmpty({ catalogState, onRetry }: { catalogState: CatalogState; onRetry: () => void }) {
  if (catalogState === 'error') return <LoadError what="City services" onRetry={onRetry} />;
  return (
    <div className="card">
      <p className="muted flush">No public modules are currently enabled. Please sign in to access administration.</p>
    </div>
  );
}

export function PageNotFound({ selectTab, setSearchOpen }: { selectTab: SelectTab; setSearchOpen: (open: boolean) => void }) {
  return (
    <div className="card">
      <h1 className="flush-top">Page not found</h1>
      <p>The page you asked for does not exist, or this service is not offered here. Check the address, or start from the list of city services.</p>
      <div className="actions">
        <button type="button" className="btn primary" onClick={() => selectTab('overview')}>All Public Services</button>
        <button type="button" className="btn" onClick={() => setSearchOpen(true)}>Search</button>
      </div>
    </div>
  );
}
