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
import { shownFee } from '../../../core/money.js';
import type { Facility } from '../types.js';

export default function FacilityComparison({ facilities, facId, onSelect: setFacId }: {
  facilities: Facility[]; facId: string; onSelect: (id: string) => void;
}) {
  return (
    <div className="table-scroll gap-below" role="region" tabIndex={0} aria-label="Facility rental comparison">
      <DataTable aria-label="Facility rental comparison">
        <thead>
          <tr>
            <th scope="col">Facility</th>
            <th scope="col">Daily Rate</th>
            <th scope="col">Hourly Rate</th>
            <th scope="col">Action</th>
          </tr>
        </thead>
        <tbody>
          {facilities.map((f) => (
            <tr key={`cmp-${f.id}`}>
              <td><strong>{f.name}</strong>{f.capacity ? <div className="muted small-text">Capacity: {f.capacity}</div> : null}</td>
              <td>{shownFee(f.daily_fee) || 'Free'}</td>
              <td>{f.hourly_fee ? `${shownFee(f.hourly_fee)}/hr` : 'Full day only'}</td>
              <td>
                <button
                  type="button"
                  className={`btn sm${String(facId) === String(f.id) ? ' primary' : ''}`}
                  aria-pressed={String(facId) === String(f.id)}
                  onClick={() => setFacId(String(f.id))}
                >
                  {String(facId) === String(f.id) ? 'Selected' : 'Select'}
                  {' '}<span className="sr-only">{f.name}</span>
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </DataTable>
    </div>
  );
}
