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
import Field from '../../core/Field.jsx';
import type { AppForm } from '../../core/form.js';
import type { ContractorProfileForm } from './types.js';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../core/contactLimits.js';

const LICENSE_TYPES = [
  'General Contractor',
  'Electrical',
  'Plumbing',
  'Mechanical / HVAC',
  'Excavation / Grading',
  'Roofing / Siding',
  'Tree & Landscaping',
  'Business License',
  'Other Trade',
];

interface FieldsProps {
  form: AppForm<ContractorProfileForm>;
}

function BusinessFields({ form, userEmail }: FieldsProps & { userEmail?: string }) {
  const email = useWatch({ control: form.control, name: 'email' });
  return (
    <>
      <div className="row gap-below">
        <Field label="Business Name" className="field-md" required>
          <input
            id="self-ctr-biz"
            {...form.register('business_name')}
          />
        </Field>
        <Field label="State License #" className="field-md" required>
          <input
            id="self-ctr-lic"
            {...form.register('license_number')}
          />
        </Field>
        <div className="field field-md">
          <label htmlFor="self-ctr-type">Trade / License Type</label>
          <select
            id="self-ctr-type"
            {...form.register('license_type')}
          >
            {LICENSE_TYPES.map((lt) => (
              <option key={lt} value={lt}>{lt}</option>
            ))}
          </select>
        </div>
      </div>

      <div className="row gap-below">
        <div className="field field-md">
          <label htmlFor="self-ctr-contact">Contact Name</label>
          <input
            id="self-ctr-contact"
            autoComplete="name"
            {...form.register('contact_name')}
          />
        </div>
        <div className="field field-md">
          <label htmlFor="self-ctr-email">Business Email</label>
          <input
            id="self-ctr-email"
            type="email"
            maxLength={EMAIL_LENGTH}
            autoComplete="email"
            readOnly
            aria-describedby="self-ctr-email-hint"
            {...form.register('email')}
          />
          <small id="self-ctr-email-hint" className="muted">
            Renewal reminders go here. Only the verified email address of your account can be used{userEmail ? '' : ', so verify yours at the top of this page first'}.
          </small>
          {userEmail && email.toLowerCase() !== userEmail.toLowerCase() && (
            <button type="button" className="btn sm" onClick={() => form.set('email', userEmail)}>Use {userEmail}</button>
          )}
        </div>
        <div className="field field-sm">
          <label htmlFor="self-ctr-phone">Phone</label>
          <input
            id="self-ctr-phone"
            type="tel"
            maxLength={PHONE_LENGTH}
            autoComplete="tel"
            {...form.register('phone')}
          />
        </div>
      </div>

      <div className="field gap-below">
        <label htmlFor="self-ctr-addr">Business Address</label>
        <input
          id="self-ctr-addr"
          autoComplete="street-address"
          {...form.register('address')}
        />
      </div>
    </>
  );
}

function CredentialFields({ form }: FieldsProps) {
  return (
    <>
      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor="self-ctr-lic-exp">License Expires</label>
          <input
            id="self-ctr-lic-exp"
            type="date"
            {...form.register('license_expires_at')}
          />
        </div>
        <div className="field field-md">
          <label htmlFor="self-ctr-ins-carrier">Insurance Carrier</label>
          <input
            id="self-ctr-ins-carrier"
            {...form.register('insurance_carrier')}
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="self-ctr-ins-pol">Policy #</label>
          <input
            id="self-ctr-ins-pol"
            {...form.register('insurance_policy_no')}
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="self-ctr-ins-exp">Insurance (COI) Expires</label>
          <input
            id="self-ctr-ins-exp"
            type="date"
            {...form.register('insurance_expires_at')}
          />
        </div>
      </div>

      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor="self-ctr-bond">Bond Amount</label>
          <input
            id="self-ctr-bond"
            placeholder="e.g. $25,000"
            {...form.register('bond_amount')}
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="self-ctr-bond-exp">Bond Expires</label>
          <input
            id="self-ctr-bond-exp"
            type="date"
            {...form.register('bond_expires_at')}
          />
        </div>
      </div>
      <p className="muted small-text">
        Bond papers cannot be uploaded here. To give them to the city, contact City Hall.
      </p>
    </>
  );
}

/** The inputs of a contractor's registration: the business, its license, insurance and bond. */
export default function ContractorProfileFields({ form, userEmail }: FieldsProps & { userEmail?: string }) {
  return (
    <>
      <BusinessFields form={form} userEmail={userEmail} />
      <CredentialFields form={form} />
    </>
  );
}
