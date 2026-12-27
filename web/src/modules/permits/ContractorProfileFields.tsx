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
  form: ContractorProfileForm;
  setForm: (form: ContractorProfileForm) => void;
}

function BusinessFields({ form, setForm, userEmail }: FieldsProps & { userEmail?: string }) {
  return (
    <>
      <div className="row gap-below">
        <div className="field field-md">
          <label htmlFor="self-ctr-biz">Business Name (required)</label>
          <input
            id="self-ctr-biz"
            required
            value={form.business_name}
            onChange={(e) => setForm({ ...form, business_name: e.target.value })}
          />
        </div>
        <div className="field field-md">
          <label htmlFor="self-ctr-lic">State License # (required)</label>
          <input
            id="self-ctr-lic"
            required
            value={form.license_number}
            onChange={(e) => setForm({ ...form, license_number: e.target.value })}
          />
        </div>
        <div className="field field-md">
          <label htmlFor="self-ctr-type">Trade / License Type</label>
          <select
            id="self-ctr-type"
            value={form.license_type}
            onChange={(e) => setForm({ ...form, license_type: e.target.value })}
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
            value={form.contact_name}
            onChange={(e) => setForm({ ...form, contact_name: e.target.value })}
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
            value={form.email}
          />
          <small id="self-ctr-email-hint" className="muted">
            Renewal reminders go here. Only the verified email address of your account can be used.
          </small>
          {userEmail && form.email.toLowerCase() !== userEmail.toLowerCase() && (
            <button type="button" className="btn sm" onClick={() => setForm({ ...form, email: userEmail })}>Use {userEmail}</button>
          )}
        </div>
        <div className="field field-sm">
          <label htmlFor="self-ctr-phone">Phone</label>
          <input
            id="self-ctr-phone"
            type="tel"
            maxLength={PHONE_LENGTH}
            autoComplete="tel"
            value={form.phone}
            onChange={(e) => setForm({ ...form, phone: e.target.value })}
          />
        </div>
      </div>

      <div className="field gap-below">
        <label htmlFor="self-ctr-addr">Business Address</label>
        <input
          id="self-ctr-addr"
          autoComplete="street-address"
          value={form.address}
          onChange={(e) => setForm({ ...form, address: e.target.value })}
        />
      </div>
    </>
  );
}

function CredentialFields({ form, setForm }: FieldsProps) {
  return (
    <>
      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor="self-ctr-lic-exp">License Expires</label>
          <input
            id="self-ctr-lic-exp"
            type="date"
            value={form.license_expires_at}
            onChange={(e) => setForm({ ...form, license_expires_at: e.target.value })}
          />
        </div>
        <div className="field field-md">
          <label htmlFor="self-ctr-ins-carrier">Insurance Carrier</label>
          <input
            id="self-ctr-ins-carrier"
            value={form.insurance_carrier}
            onChange={(e) => setForm({ ...form, insurance_carrier: e.target.value })}
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="self-ctr-ins-pol">Policy #</label>
          <input
            id="self-ctr-ins-pol"
            value={form.insurance_policy_no}
            onChange={(e) => setForm({ ...form, insurance_policy_no: e.target.value })}
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="self-ctr-ins-exp">Insurance (COI) Expires</label>
          <input
            id="self-ctr-ins-exp"
            type="date"
            value={form.insurance_expires_at}
            onChange={(e) => setForm({ ...form, insurance_expires_at: e.target.value })}
          />
        </div>
      </div>

      <div className="row gap-below">
        <div className="field field-sm">
          <label htmlFor="self-ctr-bond">Bond Amount</label>
          <input
            id="self-ctr-bond"
            placeholder="e.g. $25,000"
            value={form.bond_amount}
            onChange={(e) => setForm({ ...form, bond_amount: e.target.value })}
          />
        </div>
        <div className="field field-sm">
          <label htmlFor="self-ctr-bond-exp">Bond Expires</label>
          <input
            id="self-ctr-bond-exp"
            type="date"
            value={form.bond_expires_at}
            onChange={(e) => setForm({ ...form, bond_expires_at: e.target.value })}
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
export default function ContractorProfileFields({ form, setForm, userEmail }: FieldsProps & { userEmail?: string }) {
  return (
    <>
      <BusinessFields form={form} setForm={setForm} userEmail={userEmail} />
      <CredentialFields form={form} setForm={setForm} />
    </>
  );
}
