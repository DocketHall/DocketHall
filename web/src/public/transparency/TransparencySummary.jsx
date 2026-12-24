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
    <div className="card u-mb-0">
      <div className="between u-wrap-wrap u-gap-65 u-mb-100">
        <p className="muted u-m-0">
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

      <div className="u-display-grid u-cols-repeat-auto-fit-minmax-min-100pct-190px-1fr u-gap-75">
        <div className="u-p-80 u-border-1px-solid-slate-200 u-radius-8px u-bg-slate-50">
          <div className="muted u-fs-80">311 / Code Avg Resolution</div>
          <div className="u-fs-150 u-fw-700 u-text-primary">
            {s.complaints_avg_resolution_days != null ? `${s.complaints_avg_resolution_days} days` : '—'}
          </div>
        </div>
        <div className="u-p-80 u-border-1px-solid-slate-200 u-radius-8px u-bg-slate-50">
          <div className="muted u-fs-80">Permit Avg Turnaround</div>
          <div className="u-fs-150 u-fw-700 u-text-primary">
            {s.permits_avg_turnaround_days != null ? `${s.permits_avg_turnaround_days} days` : '—'}
          </div>
        </div>
        <div className="u-p-80 u-border-1px-solid-slate-200 u-radius-8px u-bg-slate-50">
          <div className="muted u-fs-80">FOIA On-Time Compliance</div>
          <div className="u-fs-150 u-fw-700 u-text-primary">
            {foia.compliance_rate_pct != null ? `${foia.compliance_rate_pct}%` : '—'}
          </div>
          <div className="muted u-fs-78">
            {foia.on_time_count || 0} of {foia.fulfilled_count || 0} fulfilled on time
          </div>
        </div>
        <div className="u-p-80 u-border-1px-solid-slate-200 u-radius-8px u-bg-slate-50">
          <div className="muted u-fs-80">FOIA Avg Fulfillment</div>
          <div className="u-fs-150 u-fw-700 u-text-primary">
            {foia.avg_fulfillment_days != null ? `${foia.avg_fulfillment_days} days` : '—'}
          </div>
        </div>
      </div>
    </div>
  );
}
