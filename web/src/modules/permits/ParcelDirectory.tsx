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

import LoadError from '../../core/LoadError.jsx';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { api } from '../../core/api.js';
import { refresh } from '../../core/loaded.js';
import NewParcelForm from './NewParcelForm.jsx';
import type { Parcel } from './types.js';
import { SEARCH_LENGTH } from '../../core/searchWords.js';

interface ParcelDirectoryProps {
  parcels?: Parcel[] | null;
  parcelQuery: string;
  setParcelQuery: (query: string) => void;
  onRetry: () => unknown;
  loadError: string;
}

/** The saved parcels, with a form that adds one. */
export default function ParcelDirectory({ parcels, parcelQuery, setParcelQuery, onRetry, loadError }: ParcelDirectoryProps) {
  return (
    <div className="card">
      <h2>Parcel / Property Directory</h2>
      <NewParcelForm />
      <div className="field narrow gap-below-sm">
        <label htmlFor="perm-parcel-search">Search parcels</label>
        <input id="perm-parcel-search" maxLength={SEARCH_LENGTH} type="search" placeholder="Parcel ID, address or owner" value={parcelQuery} onChange={(e) => setParcelQuery(e.target.value)} />
      </div>
      {loadError ? (
        <LoadError what="Saved parcels" message={loadError} onRetry={onRetry} />
      ) : !parcels ? (
        <p role="status" className="muted">Loading parcels…</p>
      ) : !parcels.length ? (
        <EmptyState>{parcelQuery.trim() ? 'No saved parcels match.' : 'No saved parcels yet.'}</EmptyState>
      ) : (
        <div role="region" tabIndex={0} aria-label="Parcel Directory" className="scroll-x">
        <DataTable aria-label="Parcel Directory">
          <thead>
            <tr><th scope="col">Parcel ID</th><th scope="col">Address</th><th scope="col">Owner</th><th scope="col">Building / Unit</th><th scope="col">Actions</th></tr>
          </thead>
          <tbody>
            {parcels.map(pr => (
              <tr key={pr.id}>
                <td><strong>{pr.parcel_id}</strong></td>
                <td>{pr.address || '—'}</td>
                <td>{pr.owner_name || '—'}</td>
                <td>{pr.building_name || '—'}{pr.suite_name ? ` / ${pr.suite_name}` : ''}</td>
                <td>
                  <button
                    type="button"
                    className="btn sm danger"
                    aria-label={`Delete parcel ${pr.parcel_id}`}
                    onClick={async () => {
                      await api(`/api/permits/parcels/${pr.id}`, { method: 'DELETE' });
                      await refresh('/api/permits/parcels');
                    }}
                  >
                    Delete
                  </button>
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
