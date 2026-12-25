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
import type { LedgerFilters, LedgerState } from '../componentTypes.js';
import { BILL_STATUS_LABELS } from '../billPayments.js';
import BillTable from './BillTable.jsx';
import { BILL_TYPE_LABELS } from './constants.js';

type LedgerTabProps = Omit<ComponentProps<typeof BillTable>, 'ledgerState'> & { ledgerState: LedgerState & LedgerFilters };

export default function LedgerTab({ ledger, ledgerState, pg, rowActions }: LedgerTabProps) {
  const allTypes = ledger.types.join(',');
  const hasTypeChoice = ledger.types.length > 1;
  const { q, setQ, typeFilter, setTypeFilter, statusFilter, setStatusFilter } = ledgerState;
  return (
    <div className="card">
      <div className="row gap-below">
        <input
          aria-label="Search bills and citations"
          placeholder="Search reference #, account #, payer, address…"
          value={q}
          onChange={e => setQ(e.target.value)}
          className="field-main"
        />
        {hasTypeChoice && (
          <select aria-label="Filter by bill type" value={typeFilter} onChange={e => setTypeFilter(e.target.value)}>
            <option value={allTypes}>All Types</option>
            {ledger.types.map((k) => <option key={k} value={k}>{(BILL_TYPE_LABELS as Record<string, string>)[k]}</option>)}
          </select>
        )}
        <select aria-label="Filter by payment status" value={statusFilter} onChange={e => setStatusFilter(e.target.value)}>
          <option value="">All Statuses</option>
          {Object.entries(BILL_STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </div>

      <BillTable ledger={ledger} ledgerState={ledgerState} pg={pg} rowActions={rowActions} />
    </div>
  );
}
