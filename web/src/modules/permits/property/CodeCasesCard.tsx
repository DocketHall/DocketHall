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

import { formatDateOnly } from '../../../core/api.js';
import Tag from '../../../core/Tag.jsx';
import React from 'react';
import DataTable from '../../../core/DataTable.jsx';
import EmptyState from '../../../core/EmptyState.jsx';
import StatusBadge from '../../../core/StatusBadge.jsx';
import type { PropertyProfile } from '../detailTypes.js';
import { inWords } from '../../../core/words.js';

export default function CodeCasesCard({ profile, onNavigate }: { profile: PropertyProfile; onNavigate: (hash: string) => void }) {
  return (
    <div className="card">
      <h2 className="flush-top">Code Enforcement Cases ({profile.code_enforcement.length})</h2>
      {!profile.code_enforcement.length ? (
        <EmptyState>No code enforcement cases on record for this address.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Code Enforcement Cases" className="scroll-x">
        <DataTable aria-label="Code Enforcement Cases">
          <thead>
            <tr><th scope="col">Case #</th><th scope="col">Ordinance</th><th scope="col">Stage</th><th scope="col">Status</th><th scope="col">Reinspection / NOV</th><th scope="col">Open</th></tr>
          </thead>
          <tbody>
            {profile.code_enforcement.map((ce) => (
              <tr key={ce.id}>
                <td><strong>{ce.complaint_number}</strong></td>
                <td>{ce.ordinance_section || '—'}</td>
                <td><Tag>{inWords('enforcement_stage', ce.enforcement_stage)}</Tag></td>
                <td><StatusBadge kind="complaint_status" status={ce.status} /></td>
                <td className="muted">{formatDateOnly(ce.reinspection_date || ce.nov_compliance_deadline, '—')}</td>
                <td>
                  <button type="button" className="btn sm" aria-label={`Open code enforcement case ${ce.complaint_number || ce.id}`} onClick={() => onNavigate(`#complaints-manage/${ce.id}`)}>Open</button>
                </td>
              </tr>
            ))}
          </tbody>
        </DataTable>
        </div>
      )}
    </div>
  );
}
