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
import BusyButton from '../../../core/BusyButton.jsx';
import ParcelAutocompleteInput from '../ParcelAutocompleteInput.jsx';
import SavedParcels from './SavedParcels.jsx';
import type { ComponentType } from 'react';
import type { Parcel } from '../detailTypes.js';

// The search box is JavaScript, where the default `parcels = null` reads as never a list.
const ParcelSearch = ParcelAutocompleteInput as ComponentType<{
  id: string;
  type?: string;
  placeholder?: string;
  value: string;
  onChange: (value: string) => void;
  onSelect: (parcel: Partial<Parcel>) => void;
  parcels?: Parcel[];
  listboxLabel?: string;
}>;

export default function PropertySearchCard({
  parcelId, setParcelId, address, setAddress, allParcels, loading, parcelsError, loadParcels, loadProfile, openParcel, onAdd,
}: {
  parcelId: string; setParcelId: (value: string) => void; address: string; setAddress: (value: string) => void;
  allParcels: Parcel[]; loading?: boolean; parcelsError?: string; loadParcels: () => void;
  loadProfile: (parcelId: string, address: string) => void; openParcel: (parcelId: string, address: string) => void;
  onAdd: () => void;
}) {
  return (
    <div className="card">
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          loadProfile(parcelId, address);
        }}
      >
        <div className="field field-sm">
          <label htmlFor="prop-pid">Parcel ID</label>
          <ParcelSearch
            id="prop-pid"
            placeholder="e.g. 12-030-21-01"
            value={parcelId}
            onChange={setParcelId}
            parcels={allParcels}
            listboxLabel="Matching parcels by ID"
            onSelect={(pr) => openParcel(pr.parcel_id || '', pr.address || '')}
          />
        </div>
        <div className="field field-main">
          <label htmlFor="prop-addr">Street Address</label>
          <ParcelSearch
            id="prop-addr"
            placeholder="e.g. 312 Cedar Lane"
            value={address}
            onChange={setAddress}
            parcels={allParcels}
            listboxLabel="Matching properties"
            onSelect={(pr) => openParcel(pr.parcel_id || '', pr.address || '')}
          />
        </div>
        <BusyButton type="submit" className="btn primary" busy={loading || (!parcelId.trim() && !address.trim())}>
          {loading ? 'Loading…' : 'Open Property Profile'}
        </BusyButton>
        <button
          type="button"
          className="btn"
          onClick={onAdd}
        >
          + Add Property
        </button>
      </form>

      {parcelsError && (
        <div className="error-msg gap-above-sm" role="alert">
          {parcelsError} <button type="button" className="btn sm" onClick={loadParcels}>Try Again</button>
        </div>
      )}

      <SavedParcels allParcels={allParcels} parcelId={parcelId} address={address} openParcel={openParcel} />
    </div>
  );
}
