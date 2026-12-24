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

export default function RecordFilters({ q, setQ, category, setCategory, year, setYear, yearOptions, features, showFoia, setShowFoia }) {
  return (
    <div className="u-display-flex u-justify-space-between u-items-center u-wrap-wrap u-gap-10px u-mb-100">
      <p className="muted u-m-0">Publicly published municipal contracts, resolutions, ordinances, and agreements.{' '}
        <a href="/api/pdf/public/archive?format=html">Document archive</a>
      </p>
      <div className="u-display-flex u-gap-8px u-maxw-100pct u-minw-0 u-flex-1-1-280px">
        <input aria-label="Search public records" placeholder="Search doc #, title, counterparty…" value={q} onChange={(e) => setQ(e.target.value)} className="u-flex-1-1-180px u-minw-0 u-maxw-100pct" />
        <select aria-label="Filter by Category" value={category} onChange={(e) => setCategory(e.target.value)} className="u-w-auto u-maxw-100pct">
          <option value="">All Categories</option>
          {['Contract', 'Resolution', 'Ordinance', 'Agreement', 'Easement', 'Policy', 'Other'].map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <select aria-label="Filter by Year" value={year} onChange={(e) => setYear(e.target.value)} className="u-w-auto u-maxw-100pct">
          <option value="">All Years</option>
          {yearOptions.map((y) => <option key={y} value={y}>{y}</option>)}
        </select>
        {features.foia_requests !== false && (
          <button type="button" className="btn sm" aria-expanded={showFoia} onClick={() => setShowFoia((v) => !v)}>
            {showFoia ? 'Hide Data Request' : '+ Request Public Record (FOIA)'}
          </button>
        )}
      </div>
    </div>
  );
}
