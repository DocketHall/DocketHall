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
import type { QueueStatsData } from '../types.js';
import WordOptions from '../../../core/WordOptions.jsx';
import OpenProblem from '../../../core/OpenProblem.jsx';
import type { OpenedByAddress } from '../../../core/useDetailFromUrl.js';
import { SEARCH_LENGTH } from '../../../core/searchWords.js';

export function QueueStats({ stats, opened }: { stats: QueueStatsData; opened: OpenedByAddress }) {
  return (
    <>
    <OpenProblem opened={opened} what="complaint" />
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
    </>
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
      <input maxLength={SEARCH_LENGTH} aria-label="Search #, property, complainant or their email or phone, ordinance"
        className="input field-lg"
        placeholder="Search #, property, complainant, ordinance..."
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      <select aria-label="Status Filter"
        className="input fit-width"
        value={statusFilter}
        onChange={(e) => setStatusFilter(e.target.value)}
      >
        <option value="">All Statuses</option>
        <WordOptions kind="complaint_status" />
      </select>
    </div>
  );
}
