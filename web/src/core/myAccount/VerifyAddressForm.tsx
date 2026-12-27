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

import React, { useState } from 'react';
import type { FormEvent, Ref } from 'react';
import type { AddressChecks } from '../componentTypes.js';
import type { SavedAddress } from '../savedAddresses.js';
import BusyButton from '../BusyButton.jsx';
import Field from '../Field.jsx';
import FormError from '../FormError.jsx';
import { api } from '../api.js';
import { validationError } from '../http.js';
import { PROOF_KINDS, addressText } from '../savedAddresses.js';
import { UPLOAD_TYPES } from '../uploadTypes.js';

const MAX_PROOF_BYTES = 8 * 1024 * 1024; // as in api/app/residency_routes.py

/** Asks the city to verify `address`. `onSaved` gets every address of the account. */
interface VerifyAddressFormProps {
  address: SavedAddress;
  checks?: AddressChecks | null;
  headingRef?: Ref<HTMLHeadingElement>;
  onSaved: (addresses: SavedAddress[]) => void;
  onCancel: () => void;
}

export default function VerifyAddressForm({ address, checks, headingRef, onSaved, onCancel }: VerifyAddressFormProps) {
  const [kind, setKind] = useState('');
  const [livesThere, setLivesThere] = useState(false);
  const [inPerson, setInPerson] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [sending, setSending] = useState(false);

  const send = async (e: FormEvent) => {
    e.preventDefault();
    if (sending) return;
    setError(null);
    if (!inPerson && file && file.size > MAX_PROOF_BYTES) {
      setError(validationError([{ loc: ['body', 'file'], msg: 'The file must be 8 MB or smaller' }]));
      return;
    }
    setSending(true);
    const body = new FormData();
    body.append('proof_kind', kind);
    body.append('lives_there', String(livesThere));
    body.append('in_person', String(inPerson));
    if (file && !inPerson) body.append('file', file);
    try {
      const res = await api(`/api/my-account/addresses/${address.id}/verification`, { method: 'POST', body });
      onSaved(res.addresses);
    } catch (err) {
      setError(err);
      setSending(false);
    }
  };

  return (
    <form className="form-stack" onSubmit={send}>
      <h3 ref={headingRef}>Verify {address.label}</h3>
      <p>{addressText(address)}</p>
      <Field label="What shows that this is your address" hint="It should show your name and this address." required>
        <select name="proof_kind" value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="">Choose one</option>
          {PROOF_KINDS.map(([id, text]) => <option key={id} value={id}>{text}</option>)}
        </select>
      </Field>
      <label className="check">
        <input type="checkbox" name="in_person" checked={inPerson} onChange={(e) => setInPerson(e.target.checked)} />
        <span>I will show it at City Hall instead of sending a file</span>
      </label>
      {!inPerson && (
        <Field label="File" hint="PDF or photo, 8 MB or smaller. You may cover account numbers. We delete it once the city has decided." required>
          <input name="file" type="file" accept={UPLOAD_TYPES.addressProof} onChange={(e) => setFile(e.target.files?.[0] || null)} />
        </Field>
      )}
      <label className="check">
        <input type="checkbox" name="lives_there" checked={livesThere} required={checks!.must_live_there /* the form is offered only when there are checks */} onChange={(e) => setLivesThere(e.target.checked)} />
        <span>I live at this address{checks!.must_live_there ? ' (required)' : ''}</span>
      </label>
      <FormError error={error} />
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={sending}>{sending ? 'Sending…' : 'Send to the City'}</BusyButton>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}
