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
import { api } from '../api.js';
import { confirmAction } from '../ConfirmDialog.jsx';
import { CONNECTIONS, addressText } from '../savedAddresses.js';
import { useToast } from '../toast.jsx';
import { useKeepFocus } from '../useKeepFocus.js';
import { useViewFocus } from '../useViewFocus.js';
import AddressForm from './AddressForm.jsx';

const LIMIT = 10; // MAX_ADDRESSES in api/app/saved_contact.py
const CONNECTION_LABELS = Object.fromEntries(CONNECTIONS);

function AddressRow({ address, editable, onEdit, onDelete }) {
  return (
    <li>
      <div>
        <strong>{address.label}</strong>
        {address.is_mailing && <>{' '}<span className="badge">Mailing address</span></>}
        <div>{addressText(address)}</div>
        <div className="muted">{CONNECTION_LABELS[address.connection] || address.connection}</div>
      </div>
      {editable && (
        <div className="address-list-actions">
          <button type="button" className="btn sm" data-focus-key={`edit-address-${address.id}`} aria-label={`Edit ${address.label}`} onClick={onEdit}>Edit</button>
          <button type="button" className="btn sm danger" aria-label={`Delete ${address.label}`} onClick={onDelete}>Delete</button>
        </div>
      )}
    </li>
  );
}

/** The addresses that forms offer. `onChange` gets the new list after every change the server accepts. */
export default function AddressesCard({ addresses, onChange }) {
  const showToast = useToast();
  // An address id, "new", or "" while no form is open.
  const [editing, setEditing] = useState('');
  const keepFocus = useKeepFocus();
  const headingRef = useViewFocus(editing);

  const handleSaved = (list) => {
    onChange(list);
    setEditing('');
    showToast('Address saved', 'success');
  };

  const handleDelete = async (address) => {
    const sure = await confirmAction({
      title: `Delete ${address.label}?`,
      message: 'Forms will no longer offer this address. Requests you already sent keep their own copy.',
      confirmLabel: 'Delete',
      danger: true,
    });
    if (!sure) return;
    try {
      const res = await api(`/api/my-account/addresses/${address.id}`, { method: 'DELETE' });
      onChange(res.addresses);
      showToast('Address deleted', 'success');
    } catch (err) {
      showToast(err.message || 'The address could not be deleted', 'error');
    }
  };

  return (
    <div className="card" ref={keepFocus}>
      <h2 style={{ marginTop: 0 }}>My addresses</h2>
      <p className="muted" style={{ marginTop: 0 }}>
        These only save you typing on forms. The city has not checked them, and they do not give you access to bills,
        permits or other records.
      </p>
      {addresses.length > 0 ? (
        <ul className="address-list">
          {addresses.map((address) => (
            <AddressRow
              key={address.id}
              address={address}
              editable={!editing}
              onEdit={() => setEditing(String(address.id))}
              onDelete={() => handleDelete(address)}
            />
          ))}
        </ul>
      ) : !editing && <p>You have no saved addresses.</p>}
      {editing ? (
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
