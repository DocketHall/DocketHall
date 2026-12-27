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
import StatusBadge from '../../../core/StatusBadge.jsx';
import { formatDateOnly } from '../../../core/api.js';
import type { PropertyProfile } from '../detailTypes.js';
import { inWords } from '../../../core/words.js';

export default function ComplianceCard({ profile }: { profile: PropertyProfile }) {
  return (
    <div className="card">
      <h2 className="flush-top">Recurring Compliance Programs ({profile.compliance_programs.length})</h2>
      {!profile.compliance_programs.length ? (
        <EmptyState>No Rental / STR / Fire recurring compliance programs on this property.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Recurring Compliance Programs" className="scroll-x">
        <DataTable aria-label="Recurring Compliance Programs">
          <thead>
            <tr><th scope="col">Program</th><th scope="col">Owner / Agent</th><th scope="col">Next Due</th><th scope="col">Last Result</th><th scope="col">Status</th></tr>
          </thead>
          <tbody>
            {profile.compliance_programs.map((cp) => (
              <tr key={cp.id}>
                <td><strong>{cp.program_type}</strong> ({cp.unit_count} unit{cp.unit_count === 1 ? '' : 's'})</td>
                <td>{cp.owner_name || '—'} {cp.local_agent_name ? `· Agent: ${cp.local_agent_name}` : ''}</td>
                <td>{formatDateOnly(cp.next_inspection_date, '—')}</td>
                <td>{inWords('compliance_result', cp.last_result)}</td>
                <td><StatusBadge kind="compliance_due" status={cp.due_status} /></td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}
