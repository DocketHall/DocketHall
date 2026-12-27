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
import LoadError from '../../core/LoadError.jsx';
import Tag from '../../core/Tag.jsx';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { formatDateOnly, todayIso } from '../../core/api.js';
import type { ScheduledInspection } from './types.js';

/** The scheduled inspections across all permits. */
interface DailyInspectionQueueProps {
  inspQueue?: ScheduledInspection[] | null;
  loadError: string;
  onRetry: () => unknown;
  onOpen: (permitId: number) => void;
}

export default function DailyInspectionQueue({ inspQueue, loadError, onRetry, onOpen }: DailyInspectionQueueProps) {
  return (
    <div className="card">
      <h2>Daily Inspection Queue (Scheduled)</h2>
      {loadError ? (
        <LoadError what="Scheduled inspections" message={loadError} onRetry={onRetry} />
      ) : !inspQueue ? (
        <p role="status" className="muted">Loading scheduled inspections…</p>
      ) : !inspQueue.length ? (
        <EmptyState>No scheduled inspections in the queue.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Daily Inspection Queue (Scheduled)" className="scroll-x">
        <DataTable aria-label="Daily Inspection Queue (Scheduled)">
          <thead>
            <tr>
              <th scope="col">Date &amp; Window</th>
              <th scope="col">Permit # &amp; Address</th>
              <th scope="col">Inspection Type</th>
              <th scope="col">Inspector</th>
              <th scope="col">Checklist</th>
              <th scope="col">Open</th>
            </tr>
          </thead>
          <tbody>
            {inspQueue.map((iq) => {
              const cl = Array.isArray(iq.checklist) ? iq.checklist : [];
              const done = cl.filter((c) => c.status === 'pass' || c.status === 'na').length;
              return (
                <tr key={iq.id}>
                  <td>
                    <strong>{formatDateOnly(iq.scheduled_date, 'TBD')}</strong>
                    {iq.scheduled_date && iq.scheduled_date < todayIso() && <div><Tag tone="danger">Overdue</Tag></div>}
                    {iq.requested_window && <div className="muted small-text">{iq.requested_window}</div>}
                  </td>
                  <td>
                    <strong>{iq.permit_number}</strong>
                    <div className="muted small-text">{iq.property_address || '—'}</div>
                  </td>
                  <td>{iq.inspection_type}</td>
                  <td>{iq.inspector || 'Unassigned'}</td>
                  <td>{done}/{cl.length}</td>
                  <td>
                    <button type="button" className="btn sm" aria-label={`Open permit ${iq.permit_number}`} onClick={() => onOpen(iq.permit_id)}>
                      Open Permit
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}
