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
import { formatDate } from '../../../core/api.js';
import type { PropertyProfile } from '../detailTypes.js';

export default function PermitsCard({ profile, onNavigate }: { profile: PropertyProfile; onNavigate: (hash: string) => void }) {
  return (
    <div className="card">
      <h2 className="flush-top">Permits ({profile.permits.length})</h2>
      {!profile.permits.length ? (
        <EmptyState>No permits linked to this property.</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Permits" className="scroll-x">
        <DataTable aria-label="Permits">
          <thead>
            <tr><th scope="col">Permit #</th><th scope="col">Type / Use</th><th scope="col">Contractor</th><th scope="col">Status</th><th scope="col">Submitted</th><th scope="col">Open</th></tr>
          </thead>
          <tbody>
            {profile.permits.map((p) => (
              <tr key={p.id}>
                <td><strong>{p.permit_number}</strong></td>
                <td>{p.permit_type_name} — {p.permit_use_name}</td>
                <td>{p.contractor_name || '—'} {p.contractor_license ? `(${p.contractor_license})` : ''}</td>
                <td><StatusBadge kind="permit_status" status={p.status} /></td>
                <td>{formatDate(p.submitted_at)}</td>
                <td>
                  <button type="button" className="btn sm" aria-label={`Open permit ${p.permit_number || p.id}`} onClick={() => onNavigate(`#permits-review/${p.id}`)}>Open</button>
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
