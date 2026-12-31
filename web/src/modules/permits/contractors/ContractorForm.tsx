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

import type { Ref } from 'react';
import { amountError } from '../../../core/amountFields.js';
import BusyButton from '../../../core/BusyButton.jsx';
import Field from '../../../core/Field.jsx';
import Form from '../../../core/Form.jsx';
import { validationError } from '../../../core/http.js';
import { CONTRACTORS, EMPTY_FORM, LICENSE_TYPES } from './constants.js';
import ContractorDocs from './ContractorDocs.jsx';
import { useEntryForm } from '../useRegister.js';
import type { Contractor } from '../detailTypes.js';
import WordOptions from '../../../core/WordOptions.jsx';
import { EMAIL_LENGTH, PHONE_LENGTH } from '../../../core/contactLimits.js';

const FIELD_IDS = {
  license_number: 'ctr-lic',
  business_name: 'ctr-biz',
  license_type: 'ctr-type',
  status: 'ctr-status',
  contact_name: 'ctr-contact',
  email: 'ctr-email',
  phone: 'ctr-phone',
  address: 'ctr-addr',
  license_expires_at: 'ctr-lic-exp',
  insurance_carrier: 'ctr-ins-co',
  insurance_policy_no: 'ctr-ins-pol',
  insurance_expires_at: 'ctr-ins-exp',
  bond_amount: 'ctr-bond-amt',
  bond_expires_at: 'ctr-bond-exp',
  notes: 'ctr-notes',
};

/** "required" lets spaces through, so say what is wrong here. */
function check(form: typeof EMPTY_FORM) {
  const missing = [
    ...(form.license_number.trim() ? [] : [{ loc: ['body', 'license_number'], msg: 'Enter the license number' }]),
    ...(form.business_name.trim() ? [] : [{ loc: ['body', 'business_name'], msg: 'Enter the business name' }]),
  ];
  return missing.length ? validationError(missing) : amountError({ bond_amount: form.bond_amount });
}

interface ContractorFormProps {
  editing: Contractor | null;
  /** The same contractor as last loaded, with the documents uploaded meanwhile. */
  documentsOf?: Contractor;
  headingRef: Ref<HTMLHeadingElement>;
  onSaved: () => void;
  onCancel: () => void;
}

export default function ContractorForm({ editing, documentsOf, headingRef, onSaved, onCancel }: ContractorFormProps) {
  const form = useEntryForm({
    url: CONTRACTORS, editing, emptyForm: EMPTY_FORM, check, onSaved,
    added: 'Contractor license added', updated: 'Contractor license updated',
  });
  return (
    <div className="card">
      <h2 ref={headingRef} tabIndex={-1}>{editing ? 'Edit Contractor / Business License' : 'Register Contractor or Business License'}</h2>
      <Form of={form} fields={FIELD_IDS}>
        <div className="row gap-below">
          <Field label="License Number" className="field-sm" required>
            <input id="ctr-lic" placeholder="e.g. MN-GC-40821" {...form.register('license_number')} />
          </Field>
          <Field label="Business / Contractor Name" className="field-main" required>
            <input id="ctr-biz" placeholder="e.g. Northshore Builders LLC" {...form.register('business_name')} />
          </Field>
          <div className="field field-sm">
            <label htmlFor="ctr-type">License Type</label>
            <select id="ctr-type" {...form.register('license_type')}>
              {LICENSE_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </div>
          <div className="field field-sm">
            <label htmlFor="ctr-status">Status</label>
            <select id="ctr-status" {...form.register('status')}>
              <WordOptions kind="contractor_status" />
            </select>
          </div>
        </div>

        <div className="row gap-below">
          <div className="field field-sm">
            <label htmlFor="ctr-contact">Primary Contact</label>
            <input id="ctr-contact" {...form.register('contact_name')} />
          </div>
          <div className="field field-md">
            <label htmlFor="ctr-email">Email</label>
            <input id="ctr-email" type="email" maxLength={EMAIL_LENGTH} autoComplete="email" {...form.register('email')} />
          </div>
          <div className="field field-sm">
            <label htmlFor="ctr-phone">Phone</label>
            <input id="ctr-phone" type="tel" autoComplete="tel" maxLength={PHONE_LENGTH} {...form.register('phone')} />
          </div>
          <div className="field field-md">
            <label htmlFor="ctr-addr">Address</label>
            <input id="ctr-addr" {...form.register('address')} />
          </div>
        </div>

        <div className="row gap-below">
          <div className="field field-sm">
            <label htmlFor="ctr-lic-exp">License Expiration</label>
            <input id="ctr-lic-exp" type="date" {...form.register('license_expires_at')} />
          </div>
          <div className="field field-md">
            <label htmlFor="ctr-ins-co">Insurance Carrier</label>
            <input id="ctr-ins-co" {...form.register('insurance_carrier')} />
          </div>
          <div className="field field-sm">
            <label htmlFor="ctr-ins-pol">Policy #</label>
            <input id="ctr-ins-pol" {...form.register('insurance_policy_no')} />
          </div>
          <div className="field field-sm">
            <label htmlFor="ctr-ins-exp">COI / Insurance Exp.</label>
            <input id="ctr-ins-exp" type="date" {...form.register('insurance_expires_at')} />
          </div>
        </div>

        <div className="row gap-below">
          <div className="field field-sm">
            <label htmlFor="ctr-bond-amt">Bond Amount</label>
            <input id="ctr-bond-amt" placeholder="e.g. $50,000" {...form.register('bond_amount')} />
          </div>
          <div className="field field-sm">
            <label htmlFor="ctr-bond-exp">Bond Expiration</label>
            <input id="ctr-bond-exp" type="date" {...form.register('bond_expires_at')} />
          </div>
          <div className="field field-main">
            <label htmlFor="ctr-notes">Notes</label>
            <input id="ctr-notes" {...form.register('notes')} />
          </div>
        </div>

        <div className="actions">
          <BusyButton type="submit" className="btn primary" busy={form.busy}>
            {form.busy ? 'Saving…' : (editing ? 'Save License' : 'Add Contractor License')}
          </BusyButton>
          {editing && (
            <button type="button" className="btn" onClick={onCancel}>
              Cancel
            </button>
          )}
        </div>
      </Form>
        {documentsOf && (
          <div className="divided">
            <h3 className="small-text gap-below-sm flush-top">Attached Documents &amp; Certificates</h3>
            {!(documentsOf.documents || []).length && (
              <p className="muted small-text gap-below flush-top">No documents uploaded yet.</p>
            )}
            <ContractorDocs c={documentsOf} inputPrefix="edit-contractor-doc" />
          </div>
        )}
      </div>
  );
}
