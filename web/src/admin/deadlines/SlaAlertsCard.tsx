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
import StatusBadge from '../../core/StatusBadge.jsx';
import { formatDateOnly } from '../../core/api.js';
import type { SlaAlert, SlaSummary } from './types.js';

interface SlaAlertsCardProps {
  filteredAlerts: SlaAlert[];
  filterSeverity: string;
  setFilterSeverity: (severity: string) => void;
  summary: SlaSummary;
  loadError: string;
  onNavigate?: (hash: string) => void;
}

export default function SlaAlertsCard({
  filteredAlerts,
  filterSeverity,
  setFilterSeverity,
  summary,
  loadError,
  onNavigate,
}: SlaAlertsCardProps) {
  return (
    <div className="card">
      <div className="between wraps-head">
        <h2 className="flush">Active Overdue &amp; Approaching Items ({filteredAlerts.length})</h2>
        <select
          aria-label="Filter SLA alerts"
          value={filterSeverity}
          onChange={(e) => setFilterSeverity(e.target.value)}
          className="fit-width"
        >
          <option value="all">All Flagged ({summary.total})</option>
          <option value="overdue">Overdue Only ({summary.overdue})</option>
          <option value="warning">Approaching Only ({summary.warning})</option>
        </select>
      </div>
      {!filteredAlerts.length ? (
        !loadError && <p className="muted flush">All open items are currently within SLA thresholds.</p>
      ) : (
        <div role="region" tabIndex={0} aria-label="Active Overdue & Approaching Items" className="scroll-x">
        <table className="responsive-cards" aria-label="Active Overdue & Approaching Items">
          <thead>
            <tr>
              <th scope="col">Reference</th>
              <th scope="col">Module</th>
              <th scope="col">Subject / Property</th>
              <th scope="col">Status</th>
              <th scope="col">Due Date</th>
              <th scope="col">SLA State</th>
              <th scope="col"><span className="sr-only">Actions</span></th>
            </tr>
          </thead>
          <tbody>
            {filteredAlerts.map((a) => (
              <tr key={`${a.rule_key}-${a.record_id}`}>
                <td data-label="Reference"><strong>{a.reference}</strong></td>
                <td data-label="Module">{a.module_id}</td>
                <td data-label="Subject / Property">
                  <div>{a.title}</div>
                  <div className="muted small-text">{a.detail}</div>
                </td>
                <td data-label="Status"><StatusBadge status={a.status} /></td>
                <td data-label="Due Date">{formatDateOnly(a.due_date)}</td>
                <td data-label="SLA State">
                  {a.severity === 'overdue' ? (
                    <span className="badge disabled">Overdue ({Math.abs(a.days_remaining)}d)</span>
                  ) : (
                    <span className="badge draft">Due in {a.days_remaining}d</span>
                  )}
                </td>
                <td data-label="Actions">
                  <button type="button" className="btn sm" aria-label={`Open ${a.title || a.label || a.reference || 'overdue item'}`} onClick={() => onNavigate?.(a.link_hash)}>
                    Open
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}
    </div>
  );
}
