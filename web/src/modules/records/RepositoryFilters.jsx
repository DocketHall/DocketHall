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

import { CATEGORIES, STATUSES } from './recordFields.js';

/** Renewal alert and the search and filter bar above the repository list. */
export default function RepositoryFilters({ filters }) {
  const {
    expiringCount, q, setQ, categoryFilter, setCategoryFilter,
    statusFilter, setStatusFilter, expiringOnly, setExpiringOnly,
  } = filters;
  return (
    <>
      {expiringCount > 0 && (
        <div
          className="card u-bg-amber-50 u-border-1px-solid-amber-300 u-display-flex u-justify-space-between u-items-center u-gap-12px"
        >
          <div>
            <strong>Renewal / Expiration Alert:</strong> {expiringCount} record
            {expiringCount === 1 ? ' is' : 's are'} expired or approaching expiration.
          </div>
          <button
            type="button"
            className="btn sm"
            onClick={() => setExpiringOnly((v) => !v)}
          >
            {expiringOnly ? 'Show All Records' : 'Filter Expiring / Expired'}
          </button>
        </div>
      )}

      <div
        className="card u-display-flex u-wrap-wrap u-gap-10px u-items-center"
      >
        <input
          className="input u-flex-1-1-220px"
          aria-label="Search records"
          placeholder="Search title, doc #, counterparty, tags..."
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select
          className="input u-w-auto"
          aria-label="Filter records by category"
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
        >
          <option value="">All Categories</option>
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <select
          className="input u-w-auto"
          aria-label="Filter records by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All Statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
        <label className="u-display-flex u-items-center u-gap-6px u-fs-p875rem u-cursor-pointer">
          <input
            type="checkbox"
            className="u-w-auto u-shrink-0"
            checked={expiringOnly}
            onChange={(e) => setExpiringOnly(e.target.checked)}
          />
          <span>Expiring / Expired only</span>
        </label>
      </div>
    </>
  );
}
