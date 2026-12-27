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
import Tag from '../../core/Tag.jsx';
import StatusBadge from '../../core/StatusBadge.jsx';
import { formatDateOnly } from '../../core/api.js';
import { FilterSelect } from '../../core/FilterChips.jsx';
import { rowsFor } from '../../core/filterChoices.js';
import type { FilterChoice } from '../../core/filterChoices.js';
import type { SlaAlert } from './types.js';

const ALERT_CHOICES: FilterChoice<SlaAlert>[] = [
  { id: 'all', label: 'All Flagged' },
  { id: 'overdue', label: 'Overdue Only', test: (a) => a.severity === 'overdue' },
  { id: 'warning', label: 'Approaching Only', test: (a) => a.severity === 'warning' },
];

interface SlaAlertsCardProps {
  alerts: SlaAlert[];
  filterSeverity: string;
  setFilterSeverity: (severity: string) => void;
  loadError: string;
  onNavigate?: (hash: string) => void;
}

export default function SlaAlertsCard({
  alerts,
  filterSeverity,
  setFilterSeverity,
  loadError,
  onNavigate,
}: SlaAlertsCardProps) {
  const filteredAlerts = rowsFor(alerts, ALERT_CHOICES, filterSeverity);
  return (
    <div className="card">
      <div className="between wraps-head">
        <h2 className="flush">Active Overdue &amp; Approaching Items ({filteredAlerts.length})</h2>
        <FilterSelect
          label="Filter SLA alerts"
          className="fit-width"
          choices={ALERT_CHOICES}
          rows={alerts}
          value={filterSeverity}
          onChange={setFilterSeverity}
        />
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
                <td data-label="Status"><StatusBadge kind={a.status_kind} status={a.status} /></td>
                <td data-label="Due Date">{formatDateOnly(a.due_date)}</td>
                <td data-label="SLA State">
                  {a.severity === 'overdue' ? (
                    <Tag tone="danger">Overdue ({Math.abs(a.days_remaining)}d)</Tag>
                  ) : (
                    <Tag tone="warn">Due in {a.days_remaining}d</Tag>
                  )}
                </td>
                <td data-label="Actions">
                  <button type="button" className="btn sm" aria-label={`Open ${a.title || a.reference || 'overdue item'}`} onClick={() => onNavigate?.(a.link_hash)}>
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
