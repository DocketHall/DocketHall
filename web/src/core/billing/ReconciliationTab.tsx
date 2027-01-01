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
import CsvLink from '../CsvLink.jsx';
import type { Ledger } from '../componentTypes.js';
import DataTable from '../DataTable.jsx';
import EmptyState from '../EmptyState.jsx';
import LoadError from '../LoadError.jsx';
import WordOptions from '../WordOptions.jsx';
import { listOf } from '../loaded.js';
import { useApi } from '../useApi.js';
import type { ReconciliationOut } from '../apiTypes/index.js';

export interface ReconciliationFilters {
  from: string;
  to: string;
  type: string;
  status: string;
}

interface ReconciliationTabProps {
  ledger: Ledger;
  filters: ReconciliationFilters;
  setFilters: (filters: ReconciliationFilters) => void;
}

export default function ReconciliationTab({ ledger, filters, setFilters }: ReconciliationTabProps) {
  const allTypes = ledger.types.join(',');
  const hasTypeChoice = ledger.types.length > 1;
  const { from, to, type, status } = filters;
  const params = new URLSearchParams({
    ...(type ? { bill_type: type } : {}),
    ...(status ? { payment_status: status } : {}),
    ...(from ? { date_from: from } : {}),
    ...(to ? { date_to: to } : {}),
  }).toString();
  const totals = useApi<ReconciliationOut>(`/api/payments/reconciliation${params && `?${params}`}`, { fallback: 'Failed to load reconciliation' });
  return (
      <div className="card stack">
        <div className="between">
          <div>
            <h2 className="flush">GL Account Summary &amp; Accounting Export</h2>
            <p className="muted subtitle">
              Reconcile billed vs. collected revenue by General Ledger code and export batch CSVs ({totals.data?.total_rows ?? 0} matching records).
            </p>
          </div>
          <div className="actions">
            {hasTypeChoice && (
              <label className="cluster-center">Bill type <select value={type} onChange={e => setFilters({ ...filters, type: e.target.value })}>
                <option value={allTypes}>All Types</option>
                <WordOptions kind="bill_type" only={ledger.types} />
                <option value="permit">Permit Fee</option>
                <option value="reservation">Rental &amp; Program Fee</option>
                <option value="spot">Spot Reservation</option>
                <option value="">All city billing</option>
              </select></label>
            )}
            <label className="cluster-center">Payment status <select value={status} onChange={e => setFilters({ ...filters, status: e.target.value })}>
              <option value="">All Statuses</option>
              <WordOptions kind="bill_status" />
            </select></label>
            <label className="cluster-center">From date <input type="date" value={from} onChange={e => setFilters({ ...filters, from: e.target.value })} /></label>
            <label className="cluster-center">To date <input type="date" value={to} onChange={e => setFilters({ ...filters, to: e.target.value })} /></label>
            <CsvLink className="btn sm primary" href={`/api/payments/reconciliation.csv?${params}`}>
              Export Reconciliation CSV
            </CsvLink>
          </div>
        </div>
      {totals.loading ? (
        <p className="muted flush">Calculating GL totals…</p>
      ) : totals.error ? (
        <LoadError message={totals.error} onRetry={totals.reload} />
      ) : (
        <SummaryTable summary={listOf(totals.data?.summary)} />
      )}
    </div>
  );
}

function SummaryTable({ summary }: { summary: ReconciliationOut['summary'] }) {
  if (!summary.length) return <EmptyState>No billing records match the selected filters.</EmptyState>;
  return (
    <div role="region" tabIndex={0} aria-label="GL account reconciliation summary" className="scroll-x">
        <DataTable aria-label="GL account reconciliation summary">
          <thead>
            <tr>
              <th scope="col">GL Account Code</th>
              <th scope="col">Bills</th>
              <th scope="col">Total Billed</th>
              <th scope="col">Collected</th>
              <th scope="col">Outstanding</th>
            </tr>
          </thead>
          <tbody>
            {summary.map(row => (
              <tr key={row.gl_account_code}>
                <td><code>{row.gl_account_code}</code></td>
                <td>{row.count}</td>
                <td>{row.billed}</td>
                <td><strong>{row.collected}</strong></td>
                <td>{row.outstanding}</td>
              </tr>
            ))}
          </tbody>
        </DataTable>
    </div>
  );
}
