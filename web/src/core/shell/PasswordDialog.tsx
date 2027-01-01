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
import Field from '../Field.jsx';
import { refresh } from '../loaded.js';
import BusyButton from '../BusyButton.jsx';
import type { SessionUser } from '../componentTypes.js';
import ModalDialog from '../ModalDialog.jsx';
import ModalHeader from '../ModalHeader.jsx';
import CloseDialogButton from '../CloseDialogButton.jsx';
import Form from '../Form.jsx';
import RequiredMark from '../RequiredMark.jsx';
import { api } from '../api.js';
import { signOutWithFieldWork } from '../fieldWork.js';
import { useAppForm } from '../form.js';
import type { OkOut } from '../apiTypes/index.js';

interface PasswordDialogProps {
  me?: SessionUser | null;
  isFirst?: boolean;
  onClose?: () => void;
}

const NO_PASSWORDS = { current_password: '', new_password: '', confirm: '' };

/** With `isFirst` it cannot be closed: the server refuses everything until a first or temporary password is replaced. */
export default function PasswordDialog({ me, isFirst, onClose }: PasswordDialogProps) {
  const minLength = me?.min_password_length ?? 8;
  const [updated, setUpdated] = useState(false);
  const form = useAppForm({
    values: NO_PASSWORDS,
    blankAfter: true,
    send: async ({ current_password, new_password, confirm }) => {
      setUpdated(false);
      if (new_password !== confirm) throw new Error('New passwords do not match.');
      return api<OkOut>('/api/change-password', { method: 'POST', body: JSON.stringify({ current_password, new_password }) });
    },
    done: async () => {
      setUpdated(true);
      await refresh('/api/me');
    },
  });

  const signOut = async () => {
    const outcome = await signOutWithFieldWork(me);
    if (outcome === 'signed-out') location.replace('/');
    else if (outcome === 'failed') form.setError('Sign-out failed. You are still signed in. Please try again.');
  };

  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy="pw-dialog-title" onClose={isFirst ? undefined : onClose}>
      <div className="modal-card sm">
      <ModalHeader id="pw-dialog-title">{isFirst ? 'Choose Your Own Password' : 'Change Password'}</ModalHeader>
      {isFirst && <p>The password you signed in with is temporary. Choose your own to continue.</p>}
      <Form of={form}>
        <Field label="Current password" required>
          <input id="cur-pw" type="password" autoComplete="current-password" {...form.register('current_password')} />
        </Field>
        <div className="field">
          <label htmlFor="new-pw">New password (at least {minLength} characters)<RequiredMark /></label>
          <input id="new-pw" type="password" required minLength={minLength} autoComplete="new-password" {...form.register('new_password')} />
        </div>
        <Field label="Confirm new password" required>
          <input id="confirm-pw" type="password" autoComplete="new-password" {...form.register('confirm')} />
        </Field>
        {updated && <div className="ok-msg" role="status">Password updated.</div>}
        <div className="modal-footer">
          <CloseDialogButton />
          {isFirst && <button type="button" className="btn" onClick={signOut}>Sign Out</button>}
          <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Updating…' : 'Update Password'}</BusyButton>
        </div>
      </Form>
      </div>
    </ModalDialog>
  );
}
