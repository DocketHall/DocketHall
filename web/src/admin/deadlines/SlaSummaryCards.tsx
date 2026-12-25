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
import type { SlaSummary } from './types.js';

export default function SlaSummaryCards({ summary }: { summary: SlaSummary }) {
  return (
    <div className="card-grid gap-below">
      <div className="card flush">
        <div className="muted small-text">Total Flagged Items</div>
        <div className="stat-value">{summary.total}</div>
      </div>
      <div className="card" style={{ margin: 0, borderColor: summary.overdue > 0 ? 'var(--cd-red-300)' : undefined }}>
        <div className="muted small-text">Overdue</div>
        <div style={{ fontSize: '1.6rem', fontWeight: 700, color: summary.overdue > 0 ? 'var(--cd-red-600)' : undefined }}>
          {summary.overdue}
        </div>
      </div>
      <div className="card" style={{ margin: 0, borderColor: summary.warning > 0 ? 'var(--cd-amber-300)' : undefined }}>
        <div className="muted small-text">Approaching Deadline</div>
        <div style={{ fontSize: '1.6rem', fontWeight: 700, color: summary.warning > 0 ? 'var(--cd-amber-700)' : undefined }}>
          {summary.warning}
        </div>
      </div>
    </div>
  );
}
