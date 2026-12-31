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

import { useState } from 'react';
import ReportCutShort from './ReportCutShort.jsx';
import LoadError from '../../../core/LoadError.jsx';
import CsvLink from '../../../core/CsvLink.jsx';
import { formatDateOnly, formatMoney } from '../../../core/api.js';
import DataTable from '../../../core/DataTable.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import { listOf } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';
import type { AssessorReportOut } from '../../../core/apiTypes/index.js';
import { inWords } from '../../../core/words.js';

export default function AssessorLog() {
  const [dateField, setDateField] = useState('issued');
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [status, setStatus] = useState('all');
  const query = new URLSearchParams({ date_field: dateField, start_date: start, end_date: end, status }).toString();
  const { data, loading, error, reload } = useApi<AssessorReportOut>(`/api/permits/reports/assessor?${query}`);
  const rows = listOf(data?.rows);
  return (
    <div className="card report-card">
      <div className="between card-heading">
        <div>
          <h2>Assessor Permit Log</h2>
          <p className="muted">
            Permit log matching the assessor spreadsheet format with File Date, Status, Closed Date, Permit Type, Permit Date, Owner, Address, Project Value, Proposed Changes, and Assessment Final Date.
          </p>
        </div>
        <div className="actions">
          <CsvLink className="btn sm primary" href={`/api/permits/reports/assessor.csv?${query}`}>Export CSV</CsvLink>
          <a className="btn sm" href={`/api/permits/reports/assessor.pdf?${query}`} target="_blank" rel="noreferrer">
            Export PDF
          <span className="sr-only"> (opens in new tab)</span></a>
        </div>
      </div>
      <div className="row report-filters">
        <div className="field">
          <label htmlFor="permitsreportspage-date-field">Date Field</label>
          <select id="permitsreportspage-date-field" value={dateField} onChange={(e) => setDateField(e.target.value)}>
            <option value="issued">Permit / Issued Date</option>
            <option value="filed">File Date</option>
            <option value="closed">Closed Date</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="permitsreportspage-from">From</label>
          <input id="permitsreportspage-from" type="date" value={start} onChange={(e) => setStart(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="permitsreportspage-to">To</label>
          <input id="permitsreportspage-to" type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
        </div>
        <div className="field field-roomy">
          <label htmlFor="permitsreportspage-permit-status">Permit Status</label>
          <select id="permitsreportspage-permit-status" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="all">Issued &amp; Closed</option>
            <option value="all_statuses">All Statuses (Excl. Draft)</option>
            <option value="issued">Issued Only</option>
            <option value="closed">Closed Only</option>
          </select>
        </div>
      </div>
      {loading ? (
        <LoadingSkeleton variant="table" label="Loading assessor report…" />
      ) : error ? (
        <LoadError message={error} onRetry={reload} />
      ) : !rows.length ? (
        <EmptyState>No permits match the selected assessor filters.</EmptyState>
      ) : (
        <div role="region" aria-label="Assessor Permit Log" tabIndex={0} className="table-scroll">
          <DataTable aria-label="Assessor Permit Log" className="ledger-table">
            <thead>
              <tr>
                <th scope="col">Permit Number</th>
                <th scope="col">File Date</th>
                <th scope="col">Status</th>
                <th scope="col">Closed Date</th>
                <th scope="col">Permit Type</th>
                <th scope="col">Permit Date</th>
                <th scope="col">Owner Name</th>
                <th scope="col">Owner Address</th>
                <th scope="col" className="number-column">Project Value</th>
                <th scope="col">Current Use Proposed Changes</th>
                <th scope="col">Assessment Final Date</th>
              </tr>
            </thead>
            <tbody>
              {rows.slice(0, 25).map((r) => (
                <tr key={r.permit_number}>
                  <td><strong>{r.permit_number}</strong></td>
                  <td>{formatDateOnly(r.file_date, '—')}</td>
                  <td>{r.status ? inWords('permit_status', r.status) : '—'}</td>
                  <td>{formatDateOnly(r.closed_date, '—')}</td>
                  <td>{r.permit_type || r.work_type || '—'}</td>
                  <td>{formatDateOnly(r.permit_date || r.issued_date, '—')}</td>
                  <td>{r.owner_name || '—'}</td>
                  <td>{r.owner_address || r.property_address || '—'}</td>
                  <td className="number-column">{formatMoney(r.project_value || 0)}</td>
                  <td>{r.project_description || '—'}</td>
                  <td>{formatDateOnly(r.assessment_final_date, '—')}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="totals-row">
                <td colSpan={8}>Total Project Value ({rows.length} permits)</td>
                <td className="number-column">{formatMoney(Number(data?.total_project_value) || 0)}</td>
                <td colSpan={2} />
              </tr>
            </tfoot>
          </DataTable>
          {data?.cut_short && <ReportCutShort count={rows.length} />}
          {rows.length > 25 && (
            <p className="muted truncated-note">
              Showing first 25 of {rows.length} rows — use Export CSV or Export PDF for the full list.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
