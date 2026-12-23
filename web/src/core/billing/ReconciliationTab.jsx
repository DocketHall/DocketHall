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
import DataTable from '../DataTable.jsx';
import EmptyState from '../EmptyState.jsx';
import { BILL_STATUS_LABELS } from '../billPayments.js';
import { BILL_TYPE_LABELS } from './constants.js';

export default function ReconciliationTab({ ledger, rec }) {
  const allTypes = ledger.types.join(',');
  const hasTypeChoice = ledger.types.length > 1;
  const {
    recFrom, setRecFrom, recTo, setRecTo, recType, setRecType, recStatus, setRecStatus, recTotalRows, recParams,
  } = rec;
  return (
      <div className="card" style={{ display: 'grid', gap: '.85rem' }}>
        <div className="between" style={{ flexWrap: 'wrap', gap: '.65rem' }}>
          <div>
            <h2 style={{ margin: 0 }}>GL Account Summary &amp; Accounting Export</h2>
            <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.86rem' }}>
              Reconcile billed vs. collected revenue by General Ledger code and export batch CSVs ({recTotalRows} matching records).
            </p>
          </div>
          <div className="actions" style={{ flexWrap: 'wrap' }}>
            {hasTypeChoice && (
              <select aria-label="Reconcile bill type" value={recType} onChange={e => setRecType(e.target.value)} style={{ width: 'auto' }}>
                <option value={allTypes}>All Types</option>
                {ledger.types.map((k) => <option key={k} value={k}>{BILL_TYPE_LABELS[k]}</option>)}
                <option value="permit">Permit Fee</option>
                <option value="">All city billing</option>
              </select>
            )}
            <select aria-label="Reconcile payment status" value={recStatus} onChange={e => setRecStatus(e.target.value)} style={{ width: 'auto' }}>
              <option value="">All Statuses</option>
              {Object.entries(BILL_STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <input type="date" aria-label="From date" value={recFrom} onChange={e => setRecFrom(e.target.value)} style={{ width: 'auto' }} />
            <input type="date" aria-label="To date" value={recTo} onChange={e => setRecTo(e.target.value)} style={{ width: 'auto' }} />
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

function ReconciliationSummary({ rec }) {
  const { recLoading, recError, recSummary, loadReconciliation } = rec;
  return (
    <>
      {recLoading ? (
        <p className="muted" style={{ margin: 0 }}>Calculating GL totals…</p>
      ) : recError ? (
        <div className="error-msg" role="alert">
          {recError} <button type="button" className="btn sm" onClick={loadReconciliation}>Try again</button>
        </div>
      ) : !recSummary.length ? (
        <EmptyState>No billing records match the selected filters.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="GL account reconciliation summary" style={{ overflowX: 'auto' }}>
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
