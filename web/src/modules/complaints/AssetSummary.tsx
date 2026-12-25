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
import type { AssetSummaryData } from './types.js';

export default function AssetSummary({ summary }: { summary: AssetSummaryData }) {
  return (
    <div className="cluster">
      <div className="panel box-pad field-sm">
        <div className="muted small-text">Total Assets</div>
        <div className="stat-value">{summary.total}</div>
      </div>
      <div className="panel box-pad field-sm">
        <div className="muted small-text">Operational</div>
        <div className="stat-value text-success">{summary.operational}</div>
      </div>
      <div className="panel box-pad field-sm">
        <div className="muted small-text">Needs Attention</div>
        <div className={`stat-value${summary.needs_attention ? ' text-warn' : ''}`}>
          {summary.needs_attention}
        </div>
      </div>
      <div className="panel box-pad field-sm">
        <div className="muted small-text">PM Due / Overdue</div>
        <div className={`stat-value${summary.pm_due ? ' text-error' : ''}`}>
          {summary.pm_due}
        </div>
      </div>
    </div>
  );
}
