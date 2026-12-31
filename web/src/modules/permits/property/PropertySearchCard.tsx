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
import LoadError from '../../../core/LoadError.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import ParcelAutocompleteInput from '../ParcelAutocompleteInput.jsx';
import SavedParcels from './SavedParcels.jsx';
import type { ListedParcel } from '../detailTypes.js';

export default function PropertySearchCard({
  parcelId, setParcelId, address, setAddress, allParcels, loading, parcelsError, retryParcels, loadProfile, openParcel, onAdd,
}: {
  parcelId: string; setParcelId: (value: string) => void; address: string; setAddress: (value: string) => void;
  allParcels: ListedParcel[]; loading?: boolean; parcelsError?: string; retryParcels: () => void;
  loadProfile: (parcelId: string, address: string) => void; openParcel: (parcelId: string, address: string) => void;
  onAdd: () => void;
}) {
  return (
    <div className="card">
      {/* eslint-disable-next-line no-restricted-syntax -- a search changes nothing */}
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          loadProfile(parcelId, address);
        }}
      >
        <div className="field field-sm">
          <label htmlFor="prop-pid">Parcel ID</label>
          <ParcelAutocompleteInput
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
          <ParcelAutocompleteInput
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
        <LoadError message={parcelsError} onRetry={retryParcels} />
      )}

      <SavedParcels allParcels={allParcels} parcelId={parcelId} address={address} openParcel={openParcel} />
    </div>
  );
}
