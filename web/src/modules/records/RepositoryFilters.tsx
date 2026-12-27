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

import { useContext } from 'react';
import { CategoriesContext } from './recordFields.js';
import type { useRecordLists } from './useRecordLists.js';
import WordOptions from '../../core/WordOptions.jsx';
import { counted } from '../../core/words.js';
import { SEARCH_LENGTH } from '../../core/searchWords.js';

/** Renewal alert and the search and filter bar above the repository list. */
export default function RepositoryFilters({ filters }: { filters: ReturnType<typeof useRecordLists>['filters'] }) {
  const {
    expiringCount, q, setQ, categoryFilter, setCategoryFilter,
    statusFilter, setStatusFilter, expiringOnly, setExpiringOnly,
  } = filters;
  const categories = useContext(CategoriesContext);
  return (
    <>
      {expiringCount > 0 && (
        <div
          className="card box-warn between"
        >
          <div>
            <strong>Renewal / Expiration Alert:</strong> {counted(expiringCount, 'record is', 'records are')} expired or approaching expiration.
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
        className="card cluster-tight"
      >
        <input
          className="input field-md"
          maxLength={SEARCH_LENGTH}
          aria-label="Search records"
          placeholder="Search title, doc #, counterparty, tags..."
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select
          className="input inline-select"
          aria-label="Filter records by category"
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
        >
          <option value="">All Categories</option>
          {categories.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <select
          className="input inline-select"
          aria-label="Filter records by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All Statuses</option>
          <WordOptions kind="record_status" />
        </select>
        <label className="check-label">
          <input
            type="checkbox"
            className="keep-size"
            checked={expiringOnly}
            onChange={(e) => setExpiringOnly(e.target.checked)}
          />
          <span>Expiring / Expired only</span>
        </label>
      </div>
    </>
  );
}
