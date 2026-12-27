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
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import { formatDateOnly } from '../../../core/api.js';
import type { PropertyProfile } from '../detailTypes.js';
import { inWords } from '../../../core/words.js';

export default function InspectionsCard({ profile }: { profile: PropertyProfile }) {
  return (
    <div className="card">
      <h2 className="flush-top">Field Inspections ({profile.inspections.length})</h2>
      {!profile.inspections.length ? (
        <EmptyState>No permit inspections recorded for this property.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Field Inspections" className="scroll-x">
        <DataTable aria-label="Field Inspections">
          <thead>
            <tr><th scope="col">Permit #</th><th scope="col">Inspection Type</th><th scope="col">Date</th><th scope="col">Inspector</th><th scope="col">Result</th><th scope="col">Notes</th></tr>
          </thead>
          <tbody>
            {profile.inspections.map((ins) => (
              <tr key={ins.id}>
                <td><strong>{ins.permit_number}</strong></td>
                <td>{ins.inspection_type}</td>
                <td>{formatDateOnly(ins.scheduled_date, '—')}</td>
                <td>{ins.inspector || '—'}</td>
                <td><span className={`badge ${ins.result === 'passed' ? 'active' : (ins.result === 'failed' ? 'disabled' : 'draft')}`}>{inWords('inspection_result', ins.result)}</span></td>
                <td className="muted">{ins.notes || '—'}</td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}
