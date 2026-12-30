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
import type { ReactNode } from 'react';
import AddressPicker from '../../../core/AddressPicker.jsx';
import Field from '../../../core/Field.jsx';
import MoreDetails from '../../../core/MoreDetails.jsx';
import ParcelAutocompleteInput from '../ParcelAutocompleteInput.jsx';
import type { Me, Parcel, SurveyLookup } from '../detailTypes.js';
import type { ApplicationForm } from './useApplicationFields.js';
import type { Labels } from './applicationLabels.js';
import { inSentence } from '../../../core/words.js';

function ParcelLookup({ form }: { form: ApplicationForm }) {
  const { parcelSearch, setParcelSearch, setPropertyAddress, setBuildingName, setSuiteName, setParcelId, setOwnerName } = form;
  return (
    <div className="field">
      <label htmlFor="perm-parcel-lookup">Parcel Lookup (optional — search saved parcels)</label>
      <ParcelAutocompleteInput
        id="perm-parcel-lookup"
        type="search"
        placeholder="Search by Parcel ID, Address, or Owner..."
        value={parcelSearch}
        onChange={setParcelSearch}
        listboxLabel="Matching saved parcels"
        onSelect={(pr: Partial<Parcel>) => {
          if (pr.address) setPropertyAddress(pr.address);
          if (pr.building_name) setBuildingName(pr.building_name);
          if (pr.suite_name) setSuiteName(pr.suite_name);
          if (pr.parcel_id) setParcelId(pr.parcel_id);
          if (pr.owner_name) setOwnerName(pr.owner_name);
          setParcelSearch(pr.address || pr.parcel_id || '');
        }}
      />
    </div>
  );
}

/** A building and suite are asked for openly only where the city needs one. */
function UnlessNeeded({ needed, filled, error, children }: { needed: boolean; filled: boolean; error: unknown; children: ReactNode }) {
  if (needed) return children;
  return <MoreDetails label="Add a building or suite" open={filled} error={error} fields={['building_name', 'suite_name']}>{children}</MoreDetails>;
}

export default function LocationFields({ form, isReq, labels, isAnnualLicense, showParcel, surveyNotice, me = null, error }: {
  form: ApplicationForm; isReq: (field: string) => boolean; labels: Labels; isAnnualLicense: boolean; showParcel?: boolean;
  surveyNotice?: SurveyLookup | null; me?: Me | null; error?: unknown;
}) {
  const {
    propertyAddress, buildingName, suiteName, parcelId,
    setPropertyAddress, setBuildingName, setSuiteName, setParcelId,
  } = form;
  const needsAddress = isReq('property_address');
  return (
    <>
      {!isAnnualLicense && <ParcelLookup form={form} />}

      <AddressPicker
        me={me}
        prefill={!isAnnualLicense}
        className=""
        maxLength={500}
        label={needsAddress ? labels.property_address : `${labels.property_address} (optional)`}
        hint={isAnnualLicense ? 'For example: Park Rack #4 or 101 Main St' : 'For example: 101 Main St'}
        required={needsAddress}
        name="property_address"
        value={propertyAddress}
        onChange={setPropertyAddress}
      />
      <UnlessNeeded needed={isReq('building_name') || isReq('suite_name')} filled={Boolean(buildingName || suiteName)} error={error}>
      <div className="field-row">
        <Field label={labels.building_name} required={isReq('building_name')}>
          <input id="perm-bldg" name="building_name" maxLength={500} value={buildingName} onChange={(e) => setBuildingName(e.target.value)} />
        </Field>
        <Field label={labels.suite_name} required={isReq('suite_name')}>
          <input id="perm-suite" name="suite_name" maxLength={500} value={suiteName} onChange={(e) => setSuiteName(e.target.value)} />
        </Field>
      </div>
      </UnlessNeeded>
      {showParcel && (
        <Field label={labels.parcel_id} required={isReq('parcel_id')}>
          <input id="perm-parcel" name="parcel_id" maxLength={500} value={parcelId} onChange={(e) => setParcelId(e.target.value)} />
        </Field>
      )}

      {surveyNotice && (
        <div role="status" className="survey-notice">
          City Hall has a {surveyNotice.year || 'recent'} {surveyNotice.survey_type ? inSentence('survey_type', surveyNotice.survey_type) : 'property'} survey on file for this property—check with staff before ordering a new one.
        </div>
      )}
    </>
  );
}
