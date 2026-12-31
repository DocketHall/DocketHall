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

import { useState } from 'react';
import type { ReactNode } from 'react';
import AddressPicker from '../../../core/AddressPicker.jsx';
import Field from '../../../core/Field.jsx';
import MoreDetails from '../../../core/MoreDetails.jsx';
import ParcelAutocompleteInput from '../ParcelAutocompleteInput.jsx';
import type { Me, SurveyLookup } from '../detailTypes.js';
import type { Application, ApplicationForm } from './application.js';
import type { Labels } from './applicationLabels.js';
import { inSentence } from '../../../core/words.js';

function ParcelLookup({ form }: { form: ApplicationForm }) {
  const [search, setSearch] = useState('');
  return (
    <div className="field">
      <label htmlFor="perm-parcel-lookup">Parcel Lookup (optional — search saved parcels)</label>
      <ParcelAutocompleteInput
        id="perm-parcel-lookup"
        type="search"
        placeholder="Search by Parcel ID, Address, or Owner..."
        value={search}
        onChange={setSearch}
        listboxLabel="Matching saved parcels"
        onSelect={(pr) => {
          for (const name of ['building_name', 'suite_name', 'parcel_id', 'owner_name'] as const) if (pr[name]) form.set(name, pr[name]);
          if (pr.address) form.set('property_address', pr.address);
          setSearch(pr.address || pr.parcel_id || '');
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

export default function LocationFields({ form, answers, isReq, labels, isAnnualLicense, showParcel, surveyNotice, me = null }: {
  form: ApplicationForm; answers: Application; isReq: (field: string) => boolean; labels: Labels; isAnnualLicense: boolean; showParcel?: boolean;
  surveyNotice?: SurveyLookup | null; me?: Me | null;
}) {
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
        value={answers.property_address}
        onChange={(text) => form.set('property_address', text)}
        onPrefill={(text) => form.prefill({ property_address: text })}
      />
      <UnlessNeeded needed={isReq('building_name') || isReq('suite_name')} filled={Boolean(answers.building_name || answers.suite_name)} error={form.error}>
      <div className="field-row">
        <Field label={labels.building_name} required={isReq('building_name')}>
          <input id="perm-bldg" maxLength={500} {...form.register('building_name')} />
        </Field>
        <Field label={labels.suite_name} required={isReq('suite_name')}>
          <input id="perm-suite" maxLength={500} {...form.register('suite_name')} />
        </Field>
      </div>
      </UnlessNeeded>
      {showParcel && (
        <Field label={labels.parcel_id} required={isReq('parcel_id')}>
          <input id="perm-parcel" maxLength={500} {...form.register('parcel_id')} />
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
