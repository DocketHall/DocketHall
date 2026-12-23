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
import ParcelAutocompleteInput from '../ParcelAutocompleteInput.jsx';

export default function LocationFields({ form, isReq, isAnnualLicense, surveyNotice, children }) {
  const {
    parcelSearch, propertyAddress, buildingName, suiteName,
    setParcelSearch, setPropertyAddress, setBuildingName, setSuiteName, setParcelId, setOwnerName,
  } = form;
  return (
    <>
      {!isAnnualLicense && (
        <div className="row" style={{ marginBottom: '.75rem', alignItems: 'flex-end' }}>
          <div className="field" style={{ flex: 2, minWidth: '220px' }}>
            <label htmlFor="perm-parcel-lookup">Parcel Lookup (optional — search saved parcels)</label>
            <ParcelAutocompleteInput
              id="perm-parcel-lookup"
              type="search"
              placeholder="Search by Parcel ID, Address, or Owner..."
              value={parcelSearch}
              onChange={setParcelSearch}
              listboxLabel="Matching saved parcels"
              onSelect={(pr) => {
                if (pr.address) setPropertyAddress(pr.address);
                if (pr.building_name) setBuildingName(pr.building_name);
                if (pr.suite_name) setSuiteName(pr.suite_name);
                if (pr.parcel_id) setParcelId(pr.parcel_id);
                if (pr.owner_name) setOwnerName(pr.owner_name);
                setParcelSearch(pr.address || pr.parcel_id || '');
              }}
            />
          </div>
        </div>
      )}

      {children}

      <div className="row" style={{ marginBottom: '.75rem' }}>
        <div className="field" style={{ flex: 2, minWidth: '240px' }}>
          <label htmlFor="perm-prop-addr">
            {isAnnualLicense ? 'Location / Rack / Resident Address' : 'Land Address'}{isReq('property_address') ? ' (required)' : ' (optional)'}
          </label>
          <input
            id="perm-prop-addr"
            required={isReq('property_address')}
            placeholder={isAnnualLicense ? 'e.g. Park Rack #4 or 101 Main St' : 'e.g. 101 Main St'}
            value={propertyAddress}
            onChange={(e) => setPropertyAddress(e.target.value)}
          />
        </div>
        <div className="field" style={{ flex: 1, minWidth: '150px' }}>
          <label htmlFor="perm-bldg">{isAnnualLicense ? 'Beach / Zone' : 'Building Name'}{isReq('building_name') ? ' (required)' : ''}</label>
          <input id="perm-bldg" required={isReq('building_name')} value={buildingName} onChange={(e) => setBuildingName(e.target.value)} />
        </div>
        <div className="field" style={{ flex: 1, minWidth: '120px' }}>
          <label htmlFor="perm-suite">{isAnnualLicense ? 'Rack / Slot / Tag #' : 'Suite / Unit ID'}{isReq('suite_name') ? ' (required)' : ''}</label>
          <input id="perm-suite" required={isReq('suite_name')} value={suiteName} onChange={(e) => setSuiteName(e.target.value)} />
        </div>
      </div>

      {surveyNotice && (
        <div
          role="status"
          style={{
            background: 'var(--cd-blue-50)',
            border: '1px solid var(--cd-blue-300)',
            color: 'var(--cd-blue-900)',
            borderRadius: 6,
            padding: '.55rem .75rem',
            fontSize: '.86rem',
            marginBottom: '.75rem',
          }}
        >
          City Hall has a {surveyNotice.year || 'recent'} {(surveyNotice.survey_type || 'property').replace('_', ' ')} survey on file for this property—check with staff before ordering a new one.
        </div>
      )}
    </>
  );
}
