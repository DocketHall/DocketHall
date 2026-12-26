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

import { averageDays } from '../../../core/averageDays.js';
import { COMPLAINT_STATUSES } from '../constants.jsx';
import type { QueueStatsData } from '../types.js';

export function QueueStats({ stats }: { stats: QueueStatsData }) {
  return (
    <div className="cluster">
      <div className="panel box-pad field-sm">
        <div className="muted small-text">Total Complaints</div>
        <div className="stat-value">{stats.total}</div>
      </div>
      <div className="panel box-pad field-sm">
        <div className="muted small-text">Open Cases</div>
        <div className="stat-value text-info">{stats.open_count}</div>
      </div>
      <div className={`${stats.overdue_nov_count > 0 ? 'box-error' : 'panel'} box-pad field-sm`}>
        <div className="muted small-text">Overdue NOV Deadlines</div>
        <div className={`stat-value${stats.overdue_nov_count > 0 ? ' text-error' : ''}`}>
          {stats.overdue_nov_count}
        </div>
      </div>
      <div className="panel box-pad field-sm">
        <div className="muted small-text">Avg. Resolution</div>
        <div className="stat-value">
          {averageDays(stats.avg_resolution_days, 'd')}
        </div>
      </div>
    </div>
  );
}

export function QueueFilters({ q, setQ, statusFilter, setStatusFilter }: {
  q: string;
  setQ: (q: string) => void;
  statusFilter: string;
  setStatusFilter: (status: string) => void;
}) {
  return (
    <div className="card cluster-tight">
      <input aria-label="Search #, property, complainant (staff only), ordinance"
        className="input field-lg"
        placeholder="Search #, property, complainant (staff only), ordinance..."
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      <select aria-label="Status Filter"
        className="input fit-width"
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
