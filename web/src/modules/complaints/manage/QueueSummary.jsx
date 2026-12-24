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
    <div className="u-display-grid u-cols-repeat-auto-fit-minmax-160px-1fr u-gap-10px">
      <div className="card u-m-0 u-p-p75rem-1rem">
        <div className="muted u-fs-75">Total Complaints</div>
        <div className="u-fs-135 u-fw-700">{stats.total}</div>
      </div>
      <div className="card u-m-0 u-p-p75rem-1rem">
        <div className="muted u-fs-75">Open Cases</div>
        <div className="u-fs-135 u-fw-700 u-text-blue-600">{stats.open_count}</div>
      </div>
      <div className="card" style={{ margin: 0, padding: '.75rem 1rem', borderColor: stats.overdue_nov_count > 0 ? 'var(--cd-red-300)' : undefined }}>
        <div className="muted u-fs-75">Overdue NOV Deadlines</div>
        <div style={{ fontSize: '1.35rem', fontWeight: 700, color: stats.overdue_nov_count > 0 ? 'var(--cd-red-600)' : undefined }}>
          {stats.overdue_nov_count}
        </div>
      </div>
      <div className="card u-m-0 u-p-p75rem-1rem">
        <div className="muted u-fs-75">Avg. Resolution</div>
        <div className="u-fs-135 u-fw-700">
          {stats.avg_resolution_days != null ? `${stats.avg_resolution_days}d` : '—'}
        </div>
      </div>
    </div>
  );
}

export function QueueFilters({ q, setQ, statusFilter, setStatusFilter }) {
  return (
    <div className="card u-display-flex u-wrap-wrap u-gap-10px">
      <input aria-label="Search #, property, complainant (staff only), ordinance"
        className="input u-flex-1-1-240px"
        placeholder="Search #, property, complainant (staff only), ordinance..."
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      <select aria-label="Status Filter"
        className="input u-w-auto"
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
