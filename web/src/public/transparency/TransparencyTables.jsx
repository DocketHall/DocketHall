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
import EmptyState from '../../core/EmptyState.jsx';
import DataTable from '../../core/DataTable.jsx';

export function ResponseTimeTable({ rows: compList }) {
  const maxCompDays = Math.max(1, ...compList.map((c) => Number(c.avg_resolution_days || 0)));

  return (
    <div className="card u-mb-0">
      <h2 className="u-mt-0">311 &amp; Code Response Time by Category</h2>
      {!compList.length ? (
        <EmptyState>No resolved 311/code cases recorded yet.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="311 & Code Response Time by Category" className="u-scroll-x">
        <DataTable aria-label="311 & Code Response Time by Category">
          <thead>
            <tr><th scope="col">Category</th><th scope="col">Total Cases</th><th scope="col">Resolved</th><th scope="col">Avg Resolution Time</th></tr>
          </thead>
          <tbody>
            {compList.map((c) => (
              <tr key={c.category}>
                <td><strong>{c.category}</strong></td>
                <td>{c.total_cases}</td>
                <td>{c.resolved_cases}</td>
                <td className="u-minw-180px">
                  {c.avg_resolution_days != null ? (
                    <div className="u-display-flex u-items-center u-gap-50">
                      <div className="u-grow u-h-8px u-bg-slate-200 u-radius-4px u-overflow-hidden">
                        <div style={{ width: `${Math.min(100, (c.avg_resolution_days / maxCompDays) * 100)}%`, height: '100%', background: 'var(--cd-primary)' }} />
                      </div>
                      <span className="u-fs-85 u-fw-600">{c.avg_resolution_days}d</span>
                    </div>
                  ) : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}

export function PermitTurnaroundTable({ rows: permList }) {
  const maxPermDays = Math.max(1, ...permList.map((p) => Number(p.avg_turnaround_days || 0)));

  return (
    <div className="card u-mb-0">
      <h2 className="u-mt-0">Permit Turnaround Times by Type</h2>
      {!permList.length ? (
        <EmptyState>No permit applications recorded yet.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Permit Turnaround Times by Type" className="u-scroll-x">
        <DataTable aria-label="Permit Turnaround Times by Type">
          <thead>
            <tr><th scope="col">Permit Type</th><th scope="col">Applications</th><th scope="col">Approved / Issued</th><th scope="col">Avg Turnaround</th></tr>
          </thead>
          <tbody>
            {permList.map((p) => (
              <tr key={p.permit_type}>
                <td><strong>{p.permit_type}</strong></td>
                <td>{p.total_applications}</td>
                <td>{p.issued_count}</td>
                <td className="u-minw-180px">
                  {p.avg_turnaround_days != null ? (
                    <div className="u-display-flex u-items-center u-gap-50">
                      <div className="u-grow u-h-8px u-bg-slate-200 u-radius-4px u-overflow-hidden">
                        <div style={{ width: `${Math.min(100, (p.avg_turnaround_days / maxPermDays) * 100)}%`, height: '100%', background: 'var(--cd-primary)' }} />
                      </div>
                      <span className="u-fs-85 u-fw-600">{p.avg_turnaround_days}d</span>
                    </div>
                  ) : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}

export function FoiaComplianceTable({ rows: foiaList }) {
  return (
    <div className="card u-mb-0">
      <h2 className="u-mt-0">FOIA Fulfillment Compliance by Department</h2>
      {!foiaList.length ? (
        <EmptyState>No FOIA requests recorded yet.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="FOIA Fulfillment Compliance by Department" className="u-scroll-x">
        <DataTable aria-label="FOIA Fulfillment Compliance by Department">
          <thead>
            <tr><th scope="col">Department</th><th scope="col">Total Requests</th><th scope="col">Fulfilled</th><th scope="col">On-Time Rate</th><th scope="col">Avg Days</th></tr>
          </thead>
          <tbody>
            {foiaList.map((f) => (
              <tr key={f.department}>
                <td><strong>{f.department}</strong></td>
                <td>{f.total_requests}</td>
                <td>{f.fulfilled_count}</td>
                <td>{f.compliance_rate_pct != null ? <span className="badge final">{f.compliance_rate_pct}%</span> : '—'}</td>
                <td>{f.avg_fulfillment_days != null ? `${f.avg_fulfillment_days}d` : '—'}</td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}
