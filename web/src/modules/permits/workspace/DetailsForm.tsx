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
import Field from '../../../core/Field.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import FormError from '../../../core/FormError.jsx';
import { api } from '../../../core/api.js';
import type { Dispatch, SetStateAction } from 'react';
import type { PermitDetail, RecordForm, ShowToast, RegisteredContractor } from '../detailTypes.js';
import type { DetailsValues } from './usePermitForms.js';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../../core/contactLimits.js';
import type { PermitDetailOut } from '../../../core/apiTypes/index.js';

const FIELD_IDS = { applicant_name: 'permitdetailworkspace-applicant-name', applicant_email: 'permitdetailworkspace-email', applicant_phone: 'permitdetailworkspace-phone', property_address: 'permitdetailworkspace-permit-permit-kind-annual-li', building_name: 'permitdetailworkspace-permit-permit-kind-annual-li-2', suite_name: 'permitdetailworkspace-permit-permit-kind-annual-li-3', parcel_id: 'permitdetailworkspace-parcel-id', owner_name: 'permitdetailworkspace-owner-name', contractor_id: 'permitdetailworkspace-registered-contractor', contractor_name: 'permitdetailworkspace-contractor-name', contractor_license: 'permitdetailworkspace-contractor-license', estimated_value: 'permitdetailworkspace-estimated-value', project_name: 'permitdetailworkspace-project-name', project_description: 'permitdetailworkspace-permit-permit-kind-annual-li-4' };

interface Values {
  details: DetailsValues; setDetails: Dispatch<SetStateAction<DetailsValues>>;
}

function ApplicantFields({ permit, details, setDetails }: Values & { permit: PermitDetail }) {
  return (
    <>
      <Field label="Applicant Name" required>
        <input id="permitdetailworkspace-applicant-name" value={details.applicant_name} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, applicant_name: value })); }} />
      </Field>
      <div className="row">
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-email">Email</label>
          <input id="permitdetailworkspace-email" type="email" maxLength={EMAIL_LENGTH} autoComplete="email" value={details.applicant_email} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, applicant_email: value })); }} />
        </div>
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-phone">Phone</label>
          <input id="permitdetailworkspace-phone" type="tel" autoComplete="off" maxLength={PHONE_LENGTH} value={details.applicant_phone} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, applicant_phone: value })); }} />
        </div>
      </div>
      <div className="field">
        <label htmlFor="permitdetailworkspace-permit-permit-kind-annual-li">{permit.permit_kind === 'annual_license' ? 'Location / Rack / Resident Address' : 'Land Address'}</label>
        <input id="permitdetailworkspace-permit-permit-kind-annual-li" value={details.property_address} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, property_address: value })); }} />
      </div>
      <div className="row">
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-permit-permit-kind-annual-li-2">{permit.permit_kind === 'annual_license' ? 'Beach / Zone' : 'Building Name'}</label>
          <input id="permitdetailworkspace-permit-permit-kind-annual-li-2" value={details.building_name} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, building_name: value })); }} />
        </div>
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-permit-permit-kind-annual-li-3">{permit.permit_kind === 'annual_license' ? 'Rack / Slot / Tag #' : 'Suite / Unit ID'}</label>
          <input id="permitdetailworkspace-permit-permit-kind-annual-li-3" value={details.suite_name} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, suite_name: value })); }} />
        </div>
      </div>
    </>
  );
}

function ContractorSelect({ registeredContractors, details, setDetails }: Values & { registeredContractors: RegisteredContractor[] }) {
  return (
    <div className="field">
      <label htmlFor="permitdetailworkspace-registered-contractor">Registered Contractor</label>
      <select id="permitdetailworkspace-registered-contractor"
        value={details.contractor_id}
        onChange={(e) => {
          const val = e.target.value;
          const match = registeredContractors.find((c) => String(c.id) === val);
          setDetails((d) => ({
            ...d,
            contractor_id: val,
            contractor_name: match ? (match.business_name || d.contractor_name) : d.contractor_name,
            contractor_license: match ? (match.license_number || d.contractor_license) : d.contractor_license,
          }));
        }}
      >
        <option value="">— Manual / Unlinked —</option>
        {registeredContractors.map((c) => (
          <option key={c.id} value={String(c.id)}>
            {c.business_name} ({c.license_number}){c.insurance_expired ? ' · Insurance expired' : ''}
          </option>
        ))}
      </select>
    </div>
  );
}

function PropertyFields({ details, setDetails, registeredContractors }: Values & { registeredContractors: RegisteredContractor[] }) {
  return (
    <>
      <div className="row">
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-parcel-id">Parcel ID</label>
          <input id="permitdetailworkspace-parcel-id" value={details.parcel_id} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, parcel_id: value })); }} />
        </div>
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-owner-name">Owner Name</label>
          <input id="permitdetailworkspace-owner-name" value={details.owner_name} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, owner_name: value })); }} />
        </div>
      </div>
      {registeredContractors.length > 0 && (
        <ContractorSelect registeredContractors={registeredContractors} details={details} setDetails={setDetails} />
      )}
      <div className="row">
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-contractor-name">Contractor Name</label>
          <input id="permitdetailworkspace-contractor-name" value={details.contractor_name} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, contractor_name: value })); }} />
        </div>
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-contractor-license">Contractor License #</label>
          <input id="permitdetailworkspace-contractor-license" value={details.contractor_license} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, contractor_license: value })); }} />
        </div>
      </div>
      <div className="field">
        <label htmlFor="permitdetailworkspace-estimated-value">Estimated Value</label>
        <input id="permitdetailworkspace-estimated-value" inputMode="decimal" placeholder="e.g. $15,000" value={details.estimated_value} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, estimated_value: value })); }} />
      </div>
    </>
  );
}

interface Details {
  permit: PermitDetail;
  detailsForm: RecordForm<DetailsValues>;
  detailsError: unknown;
  setDetailsError: (error: unknown) => void;
  setEditingDetails: (editing: boolean) => void;
  registeredContractors: RegisteredContractor[];
  busy: boolean;
  setBusy: (busy: boolean) => void;
  onUpdated: (permit: PermitDetail) => void;
  showToast: ShowToast;
}

async function saveDetails({ permit, detailsForm, setDetailsError, setEditingDetails, setBusy, onUpdated, showToast }: Details) {
  setDetailsError(null);
  const changed: Record<string, unknown> = detailsForm.changes();
  if (!Object.keys(changed).length) {
    setEditingDetails(false);
    return;
  }
  if ('contractor_id' in changed) changed.contractor_id = Number(changed.contractor_id) || 0;
  setBusy(true);
  try {
    const updated = await api<PermitDetailOut>(`/api/permits/${permit.id}`, {
      method: 'PATCH',
      body: JSON.stringify(changed),
      opened: detailsForm.opened(),
    });
    detailsForm.markSaved();
    showToast(`Saved details for ${permit.permit_number}`, 'ok');
    setEditingDetails(false);
    onUpdated(updated);
  } catch (err) {
    setDetailsError(err);
  } finally {
    setBusy(false);
  }
}

export default function DetailsForm(props: Details) {
  const { permit, detailsForm, detailsError, registeredContractors, busy } = props;
  const { form: details, setForm: setDetails } = detailsForm;
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        void saveDetails(props);
      }}
    >
      <FormError error={detailsError} fields={FIELD_IDS} />
      <ApplicantFields permit={permit} details={details} setDetails={setDetails} />
      {permit.permit_kind !== 'annual_license' && (
        <PropertyFields details={details} setDetails={setDetails} registeredContractors={registeredContractors} />
      )}
      <div className="field">
        <label htmlFor="permitdetailworkspace-project-name">Project Name</label>
        <input id="permitdetailworkspace-project-name" value={details.project_name} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, project_name: value })); }} />
      </div>
      <div className="field">
        <label htmlFor="permitdetailworkspace-permit-permit-kind-annual-li-4">{permit.permit_kind === 'annual_license' ? 'Vessel / Item Details' : 'Project Description'}</label>
        <textarea id="permitdetailworkspace-permit-permit-kind-annual-li-4" rows={3} value={details.project_description} onChange={(e) => { const { value } = e.target; setDetails(d => ({ ...d, project_description: value })); }} />
      </div>
      <div className="actions">
        <BusyButton type="submit" className="btn sm primary" busy={busy}>Save Details</BusyButton>
      </div>
    </form>
  );
}
