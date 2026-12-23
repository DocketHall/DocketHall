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

import { COMPLAINT_STATUSES } from '../constants.jsx';

export function QueueStats({ stats }) {
  return (
    <div className="u-display-grid u-grid-template-columns-repeat-auto-fit-minmax-160px-1fr u-gap-10px">
      <div className="card u-margin-0 u-padding-0p75rem-1rem">
        <div className="muted u-font-size-12px">Total Complaints</div>
        <div className="u-font-size-1p35rem u-font-weight-700">{stats.total}</div>
      </div>
      <div className="card u-margin-0 u-padding-0p75rem-1rem">
        <div className="muted u-font-size-12px">Open Cases</div>
        <div className="u-font-size-1p35rem u-font-weight-700 u-color-blue-600">{stats.open_count}</div>
      </div>
      <div className="card u-margin-0 u-padding-0p75rem-1rem" style={{ borderColor: stats.overdue_nov_count > 0 ? 'var(--c-red-300)' : undefined }}>
        <div className="muted u-font-size-12px">Overdue NOV Deadlines</div>
        <div className="u-font-size-1p35rem u-font-weight-700" style={{ color: stats.overdue_nov_count > 0 ? 'var(--c-red-600)' : undefined }}>
          {stats.overdue_nov_count}
        </div>
      </div>
      <div className="card u-margin-0 u-padding-0p75rem-1rem">
        <div className="muted u-font-size-12px">Avg. Resolution</div>
        <div className="u-font-size-1p35rem u-font-weight-700">
          {stats.avg_resolution_days != null ? `${stats.avg_resolution_days}d` : '—'}
        </div>
      </div>
    </div>
  );
}

export function QueueFilters({ q, setQ, statusFilter, setStatusFilter }) {
  return (
    <div className="card u-display-flex u-flex-wrap-wrap u-gap-10px">
      <input aria-label="Search #, property, complainant (staff only), ordinance"
        className="input u-flex-1-1-240px"
        placeholder="Search #, property, complainant (staff only), ordinance..."
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      <select aria-label="Status Filter"
        className="input u-width-auto"
        value={statusFilter}
        onChange={(e) => setStatusFilter(e.target.value)}
      >
        <option value="">All Statuses</option>
        {COMPLAINT_STATUSES.map((s) => (
          <option key={s.value} value={s.value}>{s.label}</option>
        ))}
      </select>
    </div>
  );
}
