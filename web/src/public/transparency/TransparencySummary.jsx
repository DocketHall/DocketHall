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

export default function TransparencySummary({ summary: s, foia }) {
  return (
    <div className="card" style={{ marginBottom: 0 }}>
      <div className="between" style={{ flexWrap: 'wrap', gap: '.65rem', marginBottom: '1rem' }}>
        <p className="muted" style={{ margin: 0 }}>
          Anonymized municipal response times, permitting turnaround, and FOIA fulfillment compliance.
        </p>
        <div className="actions">
          <a className="btn sm" href="/api/public/performance?download=1" download="dockethall-performance-metrics.json">
            Export Open Data (JSON)
          </a>
          <a className="btn sm primary" href="/api/public/performance.csv" download="dockethall-performance-metrics.csv">
            Export Open Data (CSV)
          </a>
        </div>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 190px), 1fr))', gap: '.75rem' }}>
        <div style={{ padding: '.8rem', border: '1px solid var(--cd-slate-200)', borderRadius: 8, background: 'var(--cd-slate-50)' }}>
          <div className="muted" style={{ fontSize: '.8rem' }}>311 / Code Avg Resolution</div>
          <div style={{ fontSize: '1.5rem', fontWeight: 700, color: 'var(--cd-primary)' }}>
            {s.complaints_avg_resolution_days != null ? `${s.complaints_avg_resolution_days} days` : '—'}
          </div>
        </div>
        <div style={{ padding: '.8rem', border: '1px solid var(--cd-slate-200)', borderRadius: 8, background: 'var(--cd-slate-50)' }}>
          <div className="muted" style={{ fontSize: '.8rem' }}>Permit Avg Turnaround</div>
          <div style={{ fontSize: '1.5rem', fontWeight: 700, color: 'var(--cd-primary)' }}>
            {s.permits_avg_turnaround_days != null ? `${s.permits_avg_turnaround_days} days` : '—'}
          </div>
        </div>
        <div style={{ padding: '.8rem', border: '1px solid var(--cd-slate-200)', borderRadius: 8, background: 'var(--cd-slate-50)' }}>
          <div className="muted" style={{ fontSize: '.8rem' }}>FOIA On-Time Compliance</div>
          <div style={{ fontSize: '1.5rem', fontWeight: 700, color: 'var(--cd-primary)' }}>
            {foia.compliance_rate_pct != null ? `${foia.compliance_rate_pct}%` : '—'}
          </div>
          <div className="muted" style={{ fontSize: '.78rem' }}>
            {foia.on_time_count || 0} of {foia.fulfilled_count || 0} fulfilled on time
          </div>
        </div>
        <div style={{ padding: '.8rem', border: '1px solid var(--cd-slate-200)', borderRadius: 8, background: 'var(--cd-slate-50)' }}>
          <div className="muted" style={{ fontSize: '.8rem' }}>FOIA Avg Fulfillment</div>
          <div style={{ fontSize: '1.5rem', fontWeight: 700, color: 'var(--cd-primary)' }}>
            {foia.avg_fulfillment_days != null ? `${foia.avg_fulfillment_days} days` : '—'}
          </div>
        </div>
      </div>
    </div>
  );
}
