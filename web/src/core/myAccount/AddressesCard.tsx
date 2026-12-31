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
import Tag from '../Tag.jsx';
import type { RefCallback } from 'react';
import type { AddressChecks } from '../componentTypes.js';
import type { SavedAddress } from '../savedAddresses.js';
import { api } from '../api.js';
import { confirmAction } from '../ConfirmDialog.jsx';
import { CONNECTIONS, addressText } from '../savedAddresses.js';
import { useToast } from '../toast.jsx';
import { useEditAddress } from '../useEditAddress.js';
import { useKeepFocus } from '../useKeepFocus.js';
import { useViewFocus } from '../useViewFocus.js';
import AddressForm from './AddressForm.jsx';
import AddressStanding from './AddressStanding.jsx';
import VerifyAddressForm from './VerifyAddressForm.jsx';
import { canAsk } from './addressChecks.js';
import type { SavedAddressesOut } from '../apiTypes/index.js';

const LIMIT = 10; // MAX_ADDRESSES in api/app/saved_contact.py
const CONNECTION_LABELS: Record<string, string> = Object.fromEntries(CONNECTIONS);

interface AddressRowProps {
  address: SavedAddress;
  checks?: AddressChecks | null;
  editable: boolean;
  onEdit: () => void;
  onDelete: () => void;
  onVerify: () => void;
  onWithdraw: () => void;
}

function AddressRow({ address, checks, editable, onEdit, onDelete, onVerify, onWithdraw }: AddressRowProps) {
  return (
    <li>
      <div>
        <strong>{address.label}</strong>
        {address.is_mailing && <>{' '}<Tag>Mailing address</Tag></>}
        <div>{addressText(address)}</div>
        <div className="muted">{CONNECTION_LABELS[address.connection] || address.connection}</div>
        <AddressStanding verification={address.verification} />
      </div>
      {editable && (
        <div className="cluster">
          {canAsk(address, checks) && (
            <button type="button" className="btn sm" data-focus-key={`verify-address-${address.id}`} aria-label={`Verify ${address.label}`} onClick={onVerify}>Verify this address</button>
          )}
          {address.verification?.waiting && (
            <button type="button" className="btn sm" aria-label={`Withdraw the request for ${address.label}`} onClick={onWithdraw}>Withdraw request</button>
          )}
          <button type="button" className="btn sm" data-focus-key={`edit-address-${address.id}`} aria-label={`Edit ${address.label}`} onClick={onEdit}>Edit</button>
          <button type="button" className="btn sm danger" aria-label={`Delete ${address.label}`} onClick={onDelete}>Delete</button>
        </div>
      )}
    </li>
  );
}

/** The addresses that forms offer. `onChange` gets the new list after every change the server accepts. */
interface AddressesCardProps {
  addresses: SavedAddress[];
  checks?: AddressChecks | null;
  onChange: (addresses: SavedAddress[]) => void;
}

export default function AddressesCard({ addresses, checks = null, onChange }: AddressesCardProps) {
  const showToast = useToast();
  // An address id, "new", "verify-" and an address id, or "" while no form is open.
  const [editing, setEditing] = useState('');
  useEditAddress('address', {
    rows: addresses, editingId: Number(editing) || null, open: (a) => setEditing(String(a.id)), close: () => setEditing(''),
  });
  const verifying = addresses.find((a) => `verify-${a.id}` === editing);
  const keepFocus = useKeepFocus() as RefCallback<HTMLDivElement>; // a state setter used as the ref
  const headingRef = useViewFocus(editing);

  const handleSaved = (list: SavedAddress[], done = 'Address saved') => {
    onChange(list);
    setEditing('');
    showToast(done, 'ok');
  };

  const handleWithdraw = async (address: SavedAddress) => {
    const sure = await confirmAction({
      title: `Withdraw the request for ${address.label}?`,
      message: 'The city will not check this address, and any file you sent is deleted. You can ask again later.',
      confirmLabel: 'Withdraw request',
      danger: true,
    });
    if (!sure) return;
    try {
      const res = await api<SavedAddressesOut>(`/api/my-account/addresses/${address.id}/verification`, { method: 'DELETE' });
      onChange(res.addresses);
      showToast('Request withdrawn', 'ok');
    } catch (err) {
      showToast((err as Error).message || 'The request could not be withdrawn', 'error'); // api() throws errors
    }
  };

  const handleDelete = async (address: SavedAddress) => {
    const sure = await confirmAction({
      title: `Delete ${address.label}?`,
      message: `Forms will no longer offer this address. Requests you already sent keep their own copy.${address.verification?.state === 'verified' ? ' It will no longer be verified.' : ''}`,
      confirmLabel: 'Delete',
      danger: true,
    });
    if (!sure) return;
    try {
      const res = await api<SavedAddressesOut>(`/api/my-account/addresses/${address.id}`, { method: 'DELETE' });
      onChange(res.addresses);
      showToast('Address deleted', 'ok');
    } catch (err) {
      showToast((err as Error).message || 'The address could not be deleted', 'error');
    }
  };

  return (
    <div className="card" ref={keepFocus}>
      <h2 className="flush-top">My addresses</h2>
      <p className="muted flush-top">
        These save you typing on forms. They do not give you access to bills, permits or other records.
        {checks?.enabled ? ' For services that are for residents only, ask the city to verify where you live.' : ' The city has not checked them.'}
      </p>
      {addresses.length > 0 ? (
        <ul className="address-list">
          {addresses.map((address) => (
            <AddressRow
              key={address.id}
              address={address}
              editable={!editing}
              checks={checks}
              onVerify={() => setEditing(`verify-${address.id}`)}
              onWithdraw={() => handleWithdraw(address)}
              onEdit={() => setEditing(String(address.id))}
              onDelete={() => handleDelete(address)}
            />
          ))}
        </ul>
      ) : !editing && <p>You have no saved addresses.</p>}
      {verifying ? (
        <VerifyAddressForm
          key={editing}
          address={verifying}
          checks={checks}
          headingRef={headingRef}
          onSaved={(list) => handleSaved(list, 'Sent. The city will check your address.')}
          onCancel={() => setEditing('')}
        />
      ) : editing ? (
        <AddressForm
          key={editing}
          address={addresses.find((a) => String(a.id) === editing)}
          headingRef={headingRef}
          onSaved={handleSaved}
          onCancel={() => setEditing('')}
        />
      ) : addresses.length < LIMIT ? (
        <button type="button" className="btn" data-focus-key="add-address" onClick={() => setEditing('new')}>Add an address</button>
      ) : <p className="muted">You can save up to {LIMIT} addresses. Delete one to add another.</p>}
    </div>
  );
}
