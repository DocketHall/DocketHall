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
import type { ListedParcel } from '../detailTypes.js';

export default function SavedParcelsTable({ rows, openParcel }: { rows: ListedParcel[]; openParcel: (parcelId: string, address: string) => void }) {
  return (
    <div role="region" tabIndex={0} aria-label="Saved parcels" className="scroll-x">
      <DataTable aria-label="Saved parcels" className="flush">
        <thead>
          <tr><th scope="col">Address</th><th scope="col">Parcel ID</th><th scope="col">Owner</th></tr>
        </thead>
        <tbody>
          {rows.map((pr) => (
            <tr
              key={pr.id}
              onClick={() => openParcel(pr.parcel_id || '', pr.address || '')}
              className="clickable"
            >
              <td><button type="button" className="link-btn" onClick={(e) => { e.stopPropagation(); openParcel(pr.parcel_id || '', pr.address || ''); }}><strong>{pr.address || pr.parcel_id || 'View property'}</strong></button></td>
              <td><code>{pr.parcel_id}</code></td>
              <td className="muted">{pr.owner_name || '—'}</td>
            </tr>
          ))}
        </tbody>
      </DataTable>
    </div>
  );
}
