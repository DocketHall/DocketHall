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

import React, { type Dispatch, type SetStateAction } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { api, type ApiError } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import type { Parcel, ParcelDraft } from './types.js';

export const EMPTY_PARCEL: ParcelDraft = {
  parcel_id: '', address: '', building_name: '', suite_name: '', owner_name: '', zoning_district: '', latitude: '', longitude: '',
};

interface ParcelDirectoryProps {
  newParcel: ParcelDraft;
  setNewParcel: Dispatch<SetStateAction<ParcelDraft>>;
  busy?: boolean;
  setBusy: (busy: boolean) => void;
  parcelError?: unknown;
  setParcelError: (error: unknown) => void;
  parcels?: Parcel[] | null;
  parcelQuery: string;
  setParcelQuery: (query: string) => void;
  loadParcels: (query: string) => unknown;
}

/** The saved parcels, with a form that adds or updates one. */
export default function ParcelDirectory({
  newParcel, setNewParcel, busy, setBusy, parcelError, setParcelError, parcels, parcelQuery, setParcelQuery, loadParcels,
}: ParcelDirectoryProps) {
  const showToast = useToast();
  return (
    <div className="card">
      <h2>Parcel / Property Directory</h2>
      <form
        className="row row-end"
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          setParcelError(null);
          // Blank fields are left out, so saving a parcel that already exists keeps its values.
          const body: Record<string, unknown> = Object.fromEntries(Object.entries(newParcel).filter(([, v]) => String(v).trim() !== ''));
          for (const k of ['latitude', 'longitude']) if (k in body) body[k] = Number(body[k]);
          setBusy(true);
          try {
            await api('/api/permits/parcels', { method: 'POST', body: JSON.stringify(body) });
          } catch (err) {
            setParcelError(err);
            return;
          } finally {
            setBusy(false);
          }
          setNewParcel(EMPTY_PARCEL);
          showToast('Parcel saved', 'ok');
          await loadParcels(parcelQuery);
        }}
      >
        <FormError error={parcelError} fields={{ parcel_id: 'permitsreviewpage-parcel-id', address: 'permitsreviewpage-address', owner_name: 'permitsreviewpage-owner-name', building_name: 'permitsreviewpage-building', suite_name: 'permitsreviewpage-suite-unit', zoning_district: 'permitsreviewpage-zoning', latitude: 'permitsreviewpage-lat', longitude: 'permitsreviewpage-lon' }} />
        <div className="field field-sm">
          <label htmlFor="permitsreviewpage-parcel-id">Parcel ID (required)</label>
          <input id="permitsreviewpage-parcel-id" required placeholder="e.g. 12-030-21" value={newParcel.parcel_id} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, parcel_id: value })); }} />
        </div>
        <div className="field field-main">
          <label htmlFor="permitsreviewpage-address">Address</label>
          <input id="permitsreviewpage-address" placeholder="101 Main St" value={newParcel.address} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, address: value })); }} />
        </div>
        <div className="field field-sm">
          <label htmlFor="permitsreviewpage-owner-name">Owner Name</label>
          <input id="permitsreviewpage-owner-name" value={newParcel.owner_name} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, owner_name: value })); }} />
        </div>
        <div className="field field-sm">
          <label htmlFor="permitsreviewpage-building">Building</label>
          <input id="permitsreviewpage-building" value={newParcel.building_name} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, building_name: value })); }} />
        </div>
        <div className="field field-sm">
          <label htmlFor="permitsreviewpage-suite-unit">Suite/Unit</label>
          <input id="permitsreviewpage-suite-unit" value={newParcel.suite_name} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, suite_name: value })); }} />
        </div>
        <div className="field field-sm">
          <label htmlFor="permitsreviewpage-zoning">Zoning</label>
          <input id="permitsreviewpage-zoning" placeholder="e.g. R-1" value={newParcel.zoning_district} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, zoning_district: value })); }} />
        </div>
        <div className="field field-short">
          <label htmlFor="permitsreviewpage-lat">Lat</label>
          <input id="permitsreviewpage-lat" type="number" step="any" placeholder="45.0" value={newParcel.latitude} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, latitude: value })); }} />
        </div>
        <div className="field field-short">
          <label htmlFor="permitsreviewpage-lon">Lon</label>
          <input id="permitsreviewpage-lon" type="number" step="any" placeholder="-92.9" value={newParcel.longitude} onChange={(e) => { const { value } = e.target; setNewParcel(p => ({ ...p, longitude: value })); }} />
        </div>
        <BusyButton type="submit" className="btn sm primary" busy={busy}>Save Parcel</BusyButton>
      </form>
      <div className="field narrow gap-below-sm">
        <label htmlFor="perm-parcel-search">Search parcels</label>
        <input id="perm-parcel-search" type="search" placeholder="Parcel ID, address or owner" value={parcelQuery} onChange={(e) => setParcelQuery(e.target.value)} />
      </div>
      {!parcels ? (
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
                      if (!(await confirmAction({ message: `Delete parcel ${pr.parcel_id} from the directory?`, confirmLabel: 'Delete', danger: true }))) return;
                      try {
                        await api(`/api/permits/parcels/${pr.id}`, { method: 'DELETE' });
                      } catch (caught) {
                        const err = caught as ApiError; // what api() rejects with
                        if (err.status !== 409) throw err;
                        if (!(await confirmAction({ message: err.message, confirmLabel: 'Delete Parcel and Surveys', danger: true }))) return;
                        await api(`/api/permits/parcels/${pr.id}?delete_surveys=true`, { method: 'DELETE' });
                      }
                      await loadParcels(parcelQuery);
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
