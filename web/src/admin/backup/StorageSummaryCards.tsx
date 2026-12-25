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
import { formatBytes } from './storageFiles.jsx';
import type { StorageSummary } from './types.js';

export default function StorageSummaryCards({ summary }: { summary: StorageSummary }) {
  return (
    <>
        <div
          className="card-grid gap-below"
        >
          <div className="panel box-pad">
            <div className="muted small-text">Total Stored</div>
            <div className="stat-value">
              {summary.total_count} files · {formatBytes(summary.total_bytes)}
            </div>
          </div>
          <div className="panel box-pad">
            <div className="muted small-text">Referenced</div>
            <div className="stat-value text-success">
              {summary.referenced_count} files · {formatBytes(summary.referenced_bytes)}
            </div>
          </div>
          <div className="panel box-pad">
            <div className="muted small-text">Orphaned</div>
            <div style={{ fontWeight: 700, fontSize: '1.05rem', color: summary.orphaned_count ? 'var(--cd-red-800)' : 'inherit' }}>
              {summary.orphaned_count} files · {formatBytes(summary.orphaned_bytes)}
            </div>
          </div>
          <div className="panel box-pad">
            <div className="muted small-text">Recent Unreferenced</div>
            <div className="stat-value text-info">
              {summary.recent_count} files · {formatBytes(summary.recent_bytes)}
            </div>
          </div>
        </div>
    </>
  );
}
