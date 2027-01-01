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
import CsvLink from '../../core/CsvLink.jsx';
import { FilterSelect } from '../../core/FilterChips.jsx';
import { queueChoices } from './permitQueueFilter.js';
import type { UserPayload } from '../../core/types.js';
import type { PermitSummary } from './types.js';
import { counted } from '../../core/words.js';
import { SEARCH_LENGTH } from '../../core/searchWords.js';

/** Search, status filter, export link and the fee totals of what is shown. */
interface PermitQueueFiltersProps {
  search: string;
  setSearch: (search: string) => void;
  statusFilter: string;
  setStatusFilter: (status: string) => void;
  me?: UserPayload | null;
  loaded?: boolean;
  /** The permits that the search box leaves. */
  searched: PermitSummary[];
  filtered: PermitSummary[];
  feeTotals: { total: string; parts: string };
  exportUrl: string;
}

export default function PermitQueueFilters({ search, setSearch, statusFilter, setStatusFilter, me, loaded, searched, filtered, feeTotals, exportUrl }: PermitQueueFiltersProps) {
  return (
    <div className="card">
      <div className="row">
        <div className="field field-md">
          <label htmlFor="perm-rev-search">Search Permits</label>
          <input id="perm-rev-search" maxLength={SEARCH_LENGTH} type="search" placeholder="Number, parcel, address, applicant, permit type..." value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="perm-rev-status">Status</label>
          <FilterSelect
            id="perm-rev-status"
            label="Status"
            choices={queueChoices(me)}
            rows={loaded ? searched : undefined}
            value={statusFilter}
            onChange={setStatusFilter}
          />
        </div>
        <CsvLink className="btn" href={exportUrl}>Export CSV</CsvLink>
      </div>
      {loaded && (
        <div className="muted small-text gap-above-sm">
          Showing <strong>{counted(filtered.length, 'permit')}</strong> · Assessed Fees: <strong>{feeTotals.total}</strong> ({feeTotals.parts})
        </div>
      )}
    </div>
  );
}
