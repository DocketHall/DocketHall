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

export default function PropertySearchCard({
  parcelId, setParcelId, address, setAddress, allParcels, loading, parcelsError, loadParcels, loadProfile, openParcel, onAdd,
}) {
  return (
    <div className="card" style={{ overflow: 'visible' }}>
      <form
        className="row"
        style={{ alignItems: 'flex-end' }}
        onSubmit={(e) => {
          e.preventDefault();
          loadProfile(parcelId, address);
        }}
      >
        <div className="field" style={{ flex: 1, minWidth: 160 }}>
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
        <div className="field" style={{ flex: 2, minWidth: 220 }}>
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
        <div className="error-msg" role="alert" style={{ marginTop: '.75rem' }}>
          {parcelsError} <button type="button" className="btn sm" onClick={loadParcels}>Try Again</button>
        </div>
      )}

      <SavedParcels allParcels={allParcels} parcelId={parcelId} address={address} openParcel={openParcel} />
    </div>
  );
}
