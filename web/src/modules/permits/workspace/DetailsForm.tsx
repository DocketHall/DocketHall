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


import { useWatch } from 'react-hook-form';
import Field from '../../../core/Field.jsx';
import BusyButton from '../../../core/BusyButton.jsx';
import Form from '../../../core/Form.jsx';
import type { AppForm } from '../../../core/form.js';
import type { PermitDetail, RegisteredContractor } from '../detailTypes.js';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../../core/contactLimits.js';

const FIELD_IDS = { applicant_name: 'permitdetailworkspace-applicant-name', applicant_email: 'permitdetailworkspace-email', applicant_phone: 'permitdetailworkspace-phone', property_address: 'permitdetailworkspace-permit-permit-kind-annual-li', building_name: 'permitdetailworkspace-permit-permit-kind-annual-li-2', suite_name: 'permitdetailworkspace-permit-permit-kind-annual-li-3', parcel_id: 'permitdetailworkspace-parcel-id', owner_name: 'permitdetailworkspace-owner-name', contractor_id: 'permitdetailworkspace-registered-contractor', contractor_name: 'permitdetailworkspace-contractor-name', contractor_license: 'permitdetailworkspace-contractor-license', estimated_value: 'permitdetailworkspace-estimated-value', project_name: 'permitdetailworkspace-project-name', project_description: 'permitdetailworkspace-permit-permit-kind-annual-li-4' };

export const detailsOf = (permit: PermitDetail) => ({
  applicant_name: permit.applicant_name || '',
  applicant_email: permit.applicant_email || '',
  applicant_phone: permit.applicant_phone || '',
  property_address: permit.property_address || '',
  building_name: permit.building_name || '',
  suite_name: permit.suite_name || '',
  parcel_id: permit.parcel_id || '',
  owner_name: permit.owner_name || '',
  contractor_id: permit.contractor_id ? String(permit.contractor_id) : '',
  contractor_name: permit.contractor_name || '',
  contractor_license: permit.contractor_license || '',
  performed_by: permit.performed_by || '',
  estimated_value: permit.estimated_value || '',
  project_description: permit.project_description || '',
  project_name: permit.project_name || '',
});

type DetailsValues = ReturnType<typeof detailsOf>;
interface Values { form: AppForm<DetailsValues> }

function ApplicantFields({ permit, form }: Values & { permit: PermitDetail }) {
  return (
    <>
      <Field label="Applicant Name" required>
        <input id="permitdetailworkspace-applicant-name" {...form.register('applicant_name')} />
      </Field>
      <div className="row">
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-email">Email</label>
          <input id="permitdetailworkspace-email" type="email" maxLength={EMAIL_LENGTH} autoComplete="email" {...form.register('applicant_email')} />
        </div>
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-phone">Phone</label>
          <input id="permitdetailworkspace-phone" type="tel" autoComplete="off" maxLength={PHONE_LENGTH} {...form.register('applicant_phone')} />
        </div>
      </div>
      <div className="field">
        <label htmlFor="permitdetailworkspace-permit-permit-kind-annual-li">{permit.permit_kind === 'annual_license' ? 'Location / Rack / Resident Address' : 'Land Address'}</label>
        <input id="permitdetailworkspace-permit-permit-kind-annual-li" {...form.register('property_address')} />
      </div>
      <div className="row">
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-permit-permit-kind-annual-li-2">{permit.permit_kind === 'annual_license' ? 'Beach / Zone' : 'Building Name'}</label>
          <input id="permitdetailworkspace-permit-permit-kind-annual-li-2" {...form.register('building_name')} />
        </div>
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-permit-permit-kind-annual-li-3">{permit.permit_kind === 'annual_license' ? 'Rack / Slot / Tag #' : 'Suite / Unit ID'}</label>
          <input id="permitdetailworkspace-permit-permit-kind-annual-li-3" {...form.register('suite_name')} />
        </div>
      </div>
    </>
  );
}

function ContractorSelect({ registeredContractors, form }: Values & { registeredContractors: RegisteredContractor[] }) {
  return (
    <div className="field">
      <label htmlFor="permitdetailworkspace-registered-contractor">Registered Contractor</label>
      <select id="permitdetailworkspace-registered-contractor"
        {...form.register('contractor_id', {
          onChange: (e) => {
            const match = registeredContractors.find((c) => String(c.id) === e.target.value);
            if (match?.business_name) form.set('contractor_name', match.business_name);
            if (match?.license_number) form.set('contractor_license', match.license_number);
          },
        })}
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

function PropertyFields({ form, registeredContractors }: Values & { registeredContractors: RegisteredContractor[] }) {
  const performedBy = useWatch({ control: form.control, name: 'performed_by' });
  return (
    <>
      <div className="row">
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-parcel-id">Parcel ID</label>
          <input id="permitdetailworkspace-parcel-id" {...form.register('parcel_id')} />
        </div>
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-owner-name">Owner Name</label>
          <input id="permitdetailworkspace-owner-name" {...form.register('owner_name')} />
        </div>
      </div>
      <Field label="Who Does the Work">
        <select {...form.register('performed_by')}>
          {!performedBy && <option value="">Not recorded</option>}
          <option value="contractor">A contractor</option>
          <option value="owner">The owner</option>
        </select>
      </Field>
      {performedBy !== 'owner' && registeredContractors.length > 0 && (
        <ContractorSelect registeredContractors={registeredContractors} form={form} />
      )}
      {performedBy !== 'owner' && <div className="row">
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-contractor-name">Contractor Name</label>
          <input id="permitdetailworkspace-contractor-name" {...form.register('contractor_name')} />
        </div>
        <div className="field field-grow">
          <label htmlFor="permitdetailworkspace-contractor-license">Contractor License #</label>
          <input id="permitdetailworkspace-contractor-license" {...form.register('contractor_license')} />
        </div>
      </div>}
      <div className="field">
        <label htmlFor="permitdetailworkspace-estimated-value">Estimated Value</label>
        <input id="permitdetailworkspace-estimated-value" inputMode="decimal" placeholder="e.g. $15,000" {...form.register('estimated_value')} />
      </div>
    </>
  );
}

export default function DetailsForm({ permit, form, registeredContractors }: Values & { permit: PermitDetail; registeredContractors: RegisteredContractor[] }) {
  return (
    <Form of={form} fields={FIELD_IDS} className="stack">
      <ApplicantFields permit={permit} form={form} />
      {permit.permit_kind !== 'annual_license' && (
        <PropertyFields form={form} registeredContractors={registeredContractors} />
      )}
      <div className="field">
        <label htmlFor="permitdetailworkspace-project-name">Project Name</label>
        <input id="permitdetailworkspace-project-name" {...form.register('project_name')} />
      </div>
      <div className="field">
        <label htmlFor="permitdetailworkspace-permit-permit-kind-annual-li-4">{permit.permit_kind === 'annual_license' ? 'Vessel / Item Details' : 'Project Description'}</label>
        <textarea id="permitdetailworkspace-permit-permit-kind-annual-li-4" rows={3} {...form.register('project_description')} />
      </div>
      <div className="actions">
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>Save Details</BusyButton>
      </div>
    </Form>
  );
}
