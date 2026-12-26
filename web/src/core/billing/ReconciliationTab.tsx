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
import type { Ledger, Reconciliation } from '../componentTypes.js';
import DataTable from '../DataTable.jsx';
import EmptyState from '../EmptyState.jsx';
import { BILL_STATUS_LABELS } from '../billPayments.js';
import { BILL_TYPE_LABELS } from './constants.js';
import LoadError from '../LoadError.jsx';

export default function ReconciliationTab({ ledger, rec }: { ledger: Ledger; rec: Reconciliation }) {
  const allTypes = ledger.types.join(',');
  const hasTypeChoice = ledger.types.length > 1;
  const {
    recFrom, setRecFrom, recTo, setRecTo, recType, setRecType, recStatus, setRecStatus, recTotalRows, recParams,
  } = rec;
  return (
      <div className="card stack">
        <div className="between">
          <div>
            <h2 className="flush">GL Account Summary &amp; Accounting Export</h2>
            <p className="muted subtitle">
              Reconcile billed vs. collected revenue by General Ledger code and export batch CSVs ({recTotalRows} matching records).
            </p>
          </div>
          <div className="actions">
            {hasTypeChoice && (
              <label className="cluster-center">Bill type <select value={recType} onChange={e => setRecType(e.target.value)}>
                <option value={allTypes}>All Types</option>
                {ledger.types.map((k) => <option key={k} value={k}>{(BILL_TYPE_LABELS as Record<string, string>)[k]}</option>)}
                <option value="permit">Permit Fee</option>
                <option value="reservation">Rental &amp; Program Fee</option>
                <option value="spot">Spot Reservation</option>
                <option value="">All city billing</option>
              </select></label>
            )}
            <label className="cluster-center">Payment status <select value={recStatus} onChange={e => setRecStatus(e.target.value)}>
              <option value="">All Statuses</option>
              {Object.entries(BILL_STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select></label>
            <label className="cluster-center">From date <input type="date" value={recFrom} onChange={e => setRecFrom(e.target.value)} /></label>
            <label className="cluster-center">To date <input type="date" value={recTo} onChange={e => setRecTo(e.target.value)} /></label>
            <a
              className="btn sm primary"
              href={`/api/payments/reconciliation.csv?${recParams}`}
              download="dockethall-gl-reconciliation.csv"
            >
              Export Reconciliation CSV
            </a>
          </div>
        </div>
      <ReconciliationSummary rec={rec} />
    </div>
  );
}

function ReconciliationSummary({ rec }: { rec: Reconciliation }) {
  const { recLoading, recError, recSummary, loadReconciliation } = rec;
  return (
    <>
      {recLoading ? (
        <p className="muted flush">Calculating GL totals…</p>
      ) : recError ? (
        <LoadError message={recError} onRetry={loadReconciliation} />
      ) : !recSummary.length ? (
        <EmptyState>No billing records match the selected filters.</EmptyState>
      ) : (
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
            {recSummary.map(row => (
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
      )}
    </>
  );
}
