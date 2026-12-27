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

import ReportCutShort from './ReportCutShort.jsx';
import CsvLink from '../../../core/CsvLink.jsx';
import { formatDateOnly } from '../../../core/api.js';
import DataTable from '../../../core/DataTable.jsx';
import LoadingSkeleton from '../../../core/LoadingSkeleton.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import { formatStatusLabel } from '../../../core/StatusBadge.jsx';
import type { PermitReports } from './usePermitReports.js';

export default function InspectionSummary({ vm }: { vm: PermitReports }) {
  const { inspectorQs, inspFilter, setInspFilter, inspStatus, setInspStatus, inspStart, setInspStart, inspEnd, setInspEnd, inspLoading, listErrors, loadInspector, inspRows, inspCut } = vm;
  return (
    <div className="card report-card">
      <div className="between card-heading">
        <div>
          <h2>Active Building Inspection Summary</h2>
          <p className="muted">
            Field-ready active permits, pending inspections, As-Built status, and latest staff notes (grouped by status &amp; street in PDF).
          </p>
        </div>
        <div className="actions">
          <a className="btn sm primary" href={`/api/permits/reports/inspector.pdf?${inspectorQs}`} target="_blank" rel="noreferrer">
            Export PDF
          <span className="sr-only"> (opens in new tab)</span></a>
          <CsvLink className="btn sm" href={`/api/permits/reports/inspector.csv?${inspectorQs}`}>Export CSV</CsvLink>
        </div>
      </div>
      <div className="row report-filters">
        <div className="field field-roomy">
          <label htmlFor="permitsreportspage-assigned-inspector">Assigned Inspector</label>
          <input id="permitsreportspage-assigned-inspector" placeholder="All inspectors" value={inspFilter} onChange={(e) => setInspFilter(e.target.value)} />
        </div>
        <div className="field field-roomy">
          <label htmlFor="permitsreportspage-status-filter">Status Filter</label>
          <select id="permitsreportspage-status-filter" value={inspStatus} onChange={(e) => setInspStatus(e.target.value)}>
            <option value="all">All Active</option>
            <option value="issued">Issued</option>
            <option value="inspection_requested">Inspection Requested</option>
            <option value="as_built_pending">As-Built Pending</option>
          </select>
        </div>
        <div className="field">
          <label htmlFor="permitsreportspage-from-optional">From (Optional)</label>
          <input id="permitsreportspage-from-optional" type="date" value={inspStart} onChange={(e) => setInspStart(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="permitsreportspage-to-optional">To (Optional)</label>
          <input id="permitsreportspage-to-optional" type="date" value={inspEnd} onChange={(e) => setInspEnd(e.target.value)} />
        </div>
      </div>
      {inspLoading ? (
        <LoadingSkeleton variant="table" label="Loading inspection summary…" />
      ) : listErrors.inspector ? (
        <div className="error-msg" role="alert">
          {listErrors.inspector} <button type="button" className="btn sm" onClick={loadInspector}>Try Again</button>
        </div>
      ) : !inspRows.length ? (
        <EmptyState>No active permits match the selected inspection filters.</EmptyState>
      ) : (
        <div role="region" aria-label="Active Building Inspection Summary" tabIndex={0} className="table-scroll">
          <DataTable aria-label="Active Building Inspection Summary">
            <thead>
              <tr>
                <th scope="col">Permit #</th><th scope="col">Address</th><th scope="col">Applicant / Contractor</th>
                <th scope="col">Permit Type</th><th scope="col">Issued</th><th scope="col">Pending Inspections</th><th scope="col">As-Built</th>
              </tr>
            </thead>
            <tbody>
              {inspRows.slice(0, 25).map((r) => (
                <tr key={r.permit_number}>
                  <td><strong>{r.permit_number}</strong></td>
                  <td>{r.property_address || '—'}</td>
                  <td>{r.contact || '—'}</td>
                  <td>{r.permit_type || '—'}</td>
                  <td>{formatDateOnly(r.issued_date, '—')}</td>
                  <td>{r.pending_inspections || '—'}</td>
                  <td><span className="badge neutral">{formatStatusLabel(r.as_built_status)}</span></td>
                </tr>
              ))}
            </tbody>
          </DataTable>
          {inspCut && <ReportCutShort count={inspRows.length} />}
          {inspRows.length > 25 && (
            <p className="muted truncated-note">
              Showing first 25 of {inspRows.length} rows — use Export PDF or Export CSV for the full list.
            </p>
          )}
        </div>
      )}
    </div>
  );
}
