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

import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import { formatCents, formatMoney } from '../../../core/money.js';
import type { PermitReportSummaryOut } from '../../../core/apiTypes/index.js';

export default function SummaryCards({ data, onNavigate }: { data: PermitReportSummaryOut; onNavigate: (hash: string) => void }) {
  const { permits: p, revenue: rv, inspections: ins, contractors: ct, compliance_programs: cp, code_enforcement: ce } = data;
  const maxMonth = Math.max(1, ...(p.by_month || []).map((m) => m.count));

  return (
    <>
      <div className="figure-grid">
        <div className="card">
          <div className="muted figure-label">Total Permits</div>
          <div className="figure-value">{p.total}</div>
          <div className="muted figure-detail">{p.open} open · {p.issued} issued/closed</div>
        </div>
        <div className="card">
          <div className="muted figure-label">Avg. Review Turnaround</div>
          <div className="figure-value">{p.avg_turnaround_days != null ? `${p.avg_turnaround_days}d` : '—'}</div>
          <div className="muted figure-detail">Est. Value: {formatMoney(p.total_estimated_value)}</div>
        </div>
        <div className="card">
          <div className="muted figure-label">Fees Collected</div>
          <div className="figure-value in-good-standing">{formatCents(rv.payments_cents)}</div>
          <div className="muted figure-detail">Assessed: {formatCents(rv.fees_assessed_cents)}</div>
        </div>
        <div className="card">
          <div className="muted figure-label">Outstanding Balance</div>
          <div className={`figure-value${rv.balance_due_cents > 0 ? ' needs-attention' : ''}`}>
            {formatCents(rv.balance_due_cents)}
          </div>
          <div className="muted figure-detail">Escrow Held: {formatCents(rv.escrow_held_cents)}</div>
          {(rv.escrow_charged_cents || 0) > 0 && <div className="muted figure-detail">Consultant Costs: {formatCents(rv.escrow_charged_cents)}</div>}
          {(rv.not_collected_cents || 0) > 0 && <div className="muted figure-detail">Not Collected: {formatCents(rv.not_collected_cents)}</div>}
        </div>
      </div>

      <div className="chart-grid">
        <div className="card">
          <h2>Monthly Permit Volume</h2>
          {!(p.by_month || []).length ? (
            <EmptyState>No permit applications recorded yet.</EmptyState>
          ) : (
            <div className="volume-bars">
              {p.by_month.map((m) => (
                <div key={m.month} className="volume-row">
                  <span className="volume-period">{m.month}</span>
                  <div className="volume-track">
                    <div className="volume-fill" style={{ width: `${Math.max(6, Math.round((m.count / maxMonth) * 100))}%` }} />
                  </div>
                  <strong className="volume-count">{m.count}</strong>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card">
          <h2>Permits by Type</h2>
          {!(p.by_type || []).length ? (
            <EmptyState>No permits recorded yet.</EmptyState>
          ) : (
            <div role="region" tabIndex={0} aria-label="Permits by Type" className="table-scroll">
            <DataTable aria-label="Permits by Type">
              <thead><tr><th scope="col">Permit Type</th><th scope="col" className="number-column">Count</th></tr></thead>
              <tbody>
                {p.by_type.map((t) => (
                  <tr key={t.type}><td>{t.type}</td><td className="number-column count-column">{t.count}</td></tr>
                ))}
              </tbody>
            </DataTable>
            </div>
          )}
        </div>
      </div>

      <div className="summary-grid">
        <div className="card">
          <h2>Inspections</h2>
          <div className="tally-list">
            <div>Scheduled: <strong>{ins.scheduled}</strong></div>
            <div>Passed: <strong className="in-good-standing">{ins.passed}</strong></div>
            <div>Failed / Partial: <strong className="past-due">{ins.failed + ins.partial}</strong></div>
          </div>
          <button type="button" className="btn sm" onClick={() => onNavigate('#permits-review')}>
            Open Review Queue
          </button>
        </div>

        <div className="card">
          <h2>Contractor Licensing</h2>
          <div className="tally-list">
            <div>Compliant: <strong className="in-good-standing">{ct.compliant}</strong></div>
            <div>Blocked / Expired: <strong className="past-due">{ct.blocked}</strong></div>
            <div>Expiring &le; 30d: <strong>{ct.expiring_soon}</strong></div>
          </div>
          <button type="button" className="btn sm" onClick={() => onNavigate('#contractors')}>
            Manage Contractors
          </button>
        </div>

        <div className="card">
          <h2>Rental &amp; Fire Compliance</h2>
          <div className="tally-list">
            <div>On Schedule: <strong className="in-good-standing">{cp.ok}</strong></div>
            <div>Due &le; 30d: <strong className="needs-attention">{cp.due_soon}</strong></div>
            <div>Overdue: <strong className="past-due">{cp.overdue}</strong></div>
          </div>
          <button type="button" className="btn sm" onClick={() => onNavigate('#compliance-programs')}>
            View Compliance Programs
          </button>
        </div>

        <div className="card">
          <h2>Code Enforcement</h2>
          <div className="tally-list">
            <div>Total Cases: <strong>{ce.total ?? 'Unavailable'}</strong></div>
            <div>Open Cases: <strong>{ce.open ?? 'Unavailable'}</strong></div>
            <div>Overdue Deadlines: <strong className="past-due">{ce.overdue ?? 'Unavailable'}</strong></div>
          </div>
          <button type="button" className="btn sm" onClick={() => onNavigate('#complaints-manage')}>
            Open Code Enforcement
          </button>
        </div>
      </div>
    </>
  );
}
