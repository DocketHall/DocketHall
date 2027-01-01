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
import { useWatch } from 'react-hook-form';
import RequiredMark from '../RequiredMark.jsx';
import type { Ref } from 'react';
import type { AddressChecks } from '../componentTypes.js';
import type { SavedAddress } from '../savedAddresses.js';
import BusyButton from '../BusyButton.jsx';
import Field from '../Field.jsx';
import Form from '../Form.jsx';
import { useAppForm } from '../form.js';
import { api } from '../api.js';
import { PROOF_KINDS, addressText } from '../savedAddresses.js';
import FileInput from '../FileInput.jsx';
import type { SavedAddressesOut } from '../apiTypes/index.js';

interface VerifyAddressFormProps {
  address: SavedAddress;
  checks?: AddressChecks | null;
  headingRef?: Ref<HTMLHeadingElement>;
  onSaved: (addresses: SavedAddress[]) => void;
  onCancel: () => void;
}

const BLANK: { proof_kind: string; lives_there: boolean; in_person: boolean; file: File | null } = {
  proof_kind: '', lives_there: false, in_person: false, file: null,
};

/** Asks the city to verify `address`. `onSaved` gets every address of the account. */
export default function VerifyAddressForm({ address, checks, headingRef, onSaved, onCancel }: VerifyAddressFormProps) {
  const form = useAppForm({
    values: BLANK,
    send: ({ proof_kind, lives_there, in_person, file }) => {
      const body = new FormData();
      body.append('proof_kind', proof_kind);
      body.append('lives_there', String(lives_there));
      body.append('in_person', String(in_person));
      if (file && !in_person) body.append('file', file);
      return api<SavedAddressesOut>(`/api/my-account/addresses/${address.id}/verification`, { method: 'POST', body });
    },
    done: (res) => onSaved(res.addresses),
  });
  const inPerson = useWatch({ control: form.control, name: 'in_person' });

  return (
    <Form of={form} className="form-stack">
      <h3 ref={headingRef}>Verify {address.label}</h3>
      <p>{addressText(address)}</p>
      <Field label="What shows that this is your address" hint="It should show your name and this address." required>
        <select {...form.register('proof_kind')}>
          <option value="">Choose one</option>
          {PROOF_KINDS.map(([id, text]) => <option key={id} value={id}>{text}</option>)}
        </select>
      </Field>
      <label className="check">
        <input type="checkbox" {...form.register('in_person')} />
        <span>I will show it at City Hall instead of sending a file</span>
      </label>
      {!inPerson && (
        <Field label="File" hint="You may cover account numbers. We delete it once the city has decided." required>
          <FileInput name="file" kind="address_proof" onChange={(e) => form.set('file', e.target.files?.[0] || null)} />
        </Field>
      )}
      <label className="check">
        <input type="checkbox" {...form.register('lives_there')} required={checks!.must_live_there /* the form is offered only when there are checks */} />
        <span>I live at this address{checks!.must_live_there && <RequiredMark />}</span>
      </label>
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Sending…' : 'Send to the City'}</BusyButton>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </Form>
  );
}
