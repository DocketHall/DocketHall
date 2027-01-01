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
import type { ComponentProps } from 'react';
import BillTable from './BillTable.jsx';
import type { BillFilters } from './useBills.js';
import WordOptions from '../WordOptions.jsx';
import { SEARCH_LENGTH } from '../searchWords.js';

type LedgerTabProps = Omit<ComponentProps<typeof BillTable>, 'isFiltered'> & {
  filters: BillFilters;
  setFilters: (filters: BillFilters) => void;
};

export default function LedgerTab({ ledger, filters, setFilters, bills, pg, rowActions }: LedgerTabProps) {
  const allTypes = ledger.types.join(',');
  const hasTypeChoice = ledger.types.length > 1;
  return (
    <div className="card">
      <div className="row gap-below">
        <input
          maxLength={SEARCH_LENGTH}
          aria-label="Search bills and citations"
          placeholder="Search reference #, account #, payer, address…"
          value={filters.q}
          onChange={e => setFilters({ ...filters, q: e.target.value })}
          className="field-main"
        />
        {hasTypeChoice && (
          <select aria-label="Filter by bill type" value={filters.type} onChange={e => setFilters({ ...filters, type: e.target.value })}>
            <option value={allTypes}>All Types</option>
            <WordOptions kind="bill_type" only={ledger.types} />
          </select>
        )}
        <select aria-label="Filter by payment status" value={filters.status} onChange={e => setFilters({ ...filters, status: e.target.value })}>
          <option value="">All Statuses</option>
          <WordOptions kind="bill_status" />
        </select>
      </div>

      <BillTable ledger={ledger} bills={bills} isFiltered={Boolean(filters.q.trim() || filters.status)} pg={pg} rowActions={rowActions} />
    </div>
  );
}
