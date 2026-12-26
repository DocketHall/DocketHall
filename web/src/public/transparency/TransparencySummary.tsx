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
import { averageDays } from '../../core/averageDays.js';
import type { FoiaSummary, PerformanceSummary } from './types.js';

export default function TransparencySummary({ summary: s, foia }: { summary: Partial<PerformanceSummary>; foia: Partial<FoiaSummary> }) {
  return (
    <div className="card flush-bottom">
      <div className="between gap-below">
        <p className="muted flush">
          Anonymized municipal response times, permitting turnaround, and answers to public records requests. These figures cover every
          record on file; counts on the home page cover this year only.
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

      <div className="cluster">
        <div className="box-pad surface field-sm">
          <div className="muted small-text">311 / Code Avg Resolution</div>
          <div className="text-accent stat-value-lg">
            {averageDays(s.complaints_avg_resolution_days)}
          </div>
        </div>
        <div className="box-pad surface field-sm">
          <div className="muted small-text">Permit Avg Turnaround</div>
          <div className="text-accent stat-value-lg">
            {averageDays(s.permits_avg_turnaround_days)}
          </div>
        </div>
        <div className="box-pad surface field-sm">
          <div className="muted small-text">Records Requests On Time</div>
          <div className="text-accent stat-value-lg">
            {foia.compliance_rate_pct != null ? `${foia.compliance_rate_pct}%` : '—'}
          </div>
          <div className="muted small-text">
            {foia.on_time_count || 0} of {foia.fulfilled_count || 0} fulfilled on time
          </div>
        </div>
        <div className="box-pad surface field-sm">
          <div className="muted small-text">Records Requests Avg Fulfillment</div>
          <div className="text-accent stat-value-lg">
            {averageDays(foia.avg_fulfillment_days)}
          </div>
        </div>
      </div>
    </div>
  );
}
