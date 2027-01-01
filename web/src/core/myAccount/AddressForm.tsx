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
import type { Ref } from 'react';
import type { SavedAddress } from '../savedAddresses.js';
import BusyButton from '../BusyButton.jsx';
import Field from '../Field.jsx';
import Form from '../Form.jsx';
import { useAppForm } from '../form.js';
import { api } from '../api.js';
import { formPayload } from '../formFields.js';
import { CONNECTIONS } from '../savedAddresses.js';
import { US_STATES } from '../usStates.js';
import type { SavedAddressesOut } from '../apiTypes/index.js';

interface AddressFormProps {
  address?: SavedAddress | null;
  headingRef?: Ref<HTMLHeadingElement>;
  onSaved: (addresses: SavedAddress[]) => void;
  onCancel: () => void;
}

const EMPTY = {
  label: '', line1: '', line2: '', city: '', state: '', zip_code: '', connection: '', is_mailing: false,
};

/** Adds an address, or changes `address`. `onSaved` gets every address of the account. */
export default function AddressForm({ address, headingRef, onSaved, onCancel }: AddressFormProps) {
  const form = useAppForm({
    values: address ? formPayload(EMPTY, address) : EMPTY,
    send: (values) => api<SavedAddressesOut>(address ? `/api/my-account/addresses/${address.id}` : '/api/my-account/addresses', {
      method: address ? 'PUT' : 'POST',
      body: JSON.stringify(formPayload(EMPTY, values)),
    }),
    done: (res) => onSaved(res.addresses),
  });

  return (
    <Form of={form} className="form-stack">
      <h3 ref={headingRef}>{address ? `Change ${address.label}` : 'Add an address'}</h3>
      <div className="field-row">
        <Field label="Name for this address" hint="For example Home or Lake cabin." required>
          <input {...form.register('label')} maxLength={60} autoComplete="off" />
        </Field>
        <Field label="Your connection to it" required>
          <select {...form.register('connection')}>
            <option value="">Choose one</option>
            {CONNECTIONS.map(([id, text]) => <option key={id} value={id}>{text}</option>)}
          </select>
        </Field>
      </div>
      <Field label="Street address" required>
        <input {...form.register('line1')} maxLength={100} autoComplete="address-line1" />
      </Field>
      <Field label="Apartment, unit or PO box (optional)">
        <input {...form.register('line2')} maxLength={60} autoComplete="address-line2" />
      </Field>
      <div className="field-row">
        <Field label="City" required>
          <input {...form.register('city')} maxLength={60} autoComplete="address-level2" />
        </Field>
        <Field label="State" required>
          <select {...form.register('state')} autoComplete="address-level1">
            <option value="">Choose a state</option>
            {US_STATES.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
          </select>
        </Field>
        <Field label="ZIP code" required>
          <input {...form.register('zip_code')} maxLength={10} autoComplete="postal-code" />
        </Field>
      </div>
      <label className="check">
        <input type="checkbox" {...form.register('is_mailing')} />
        <span>This is my mailing address. It may be outside the city.</span>
      </label>
      {(address?.verification?.waiting || address?.verification?.state === 'verified') && (
        <p className="field-hint">
          Changing the address or your connection to it means the city has to verify it again. The name and the mailing choice do not matter.
        </p>
      )}
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Saving…' : 'Save Address'}</BusyButton>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </Form>
  );
}
