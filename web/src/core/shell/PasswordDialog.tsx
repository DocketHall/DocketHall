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
import type { FormEvent } from 'react';
import type { SessionUser, Setter } from '../componentTypes.js';
import ModalDialog from '../ModalDialog.jsx';
import RequiredMark from '../RequiredMark.jsx';
import { api } from '../api.js';
import { signOutWithFieldWork } from '../fieldWork.js';
import { PRIVILEGED_ROLES } from './constants.js';

/** The change-password dialog's fields. Opening it clears them. */
export function usePasswordDialog() {
  const [pwOpen, setPwOpen] = useState(false);
  const [curPw, setCurPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [confirmPw, setConfirmPw] = useState('');
  const [pwMsg, setPwMsg] = useState({ text: '', isError: false });
  const openPasswordDialog = () => {
    setCurPw(''); setNewPw(''); setConfirmPw(''); setPwMsg({ text: '', isError: false });
    setPwOpen(true);
  };
  return { pwOpen, setPwOpen, curPw, setCurPw, newPw, setNewPw, confirmPw, setConfirmPw, pwMsg, setPwMsg, openPasswordDialog };
}

type Me = SessionUser | null;

type PasswordDialogProps = Omit<ReturnType<typeof usePasswordDialog>, 'pwOpen' | 'openPasswordDialog'> & {
  me?: Me;
  setMe: Setter<Me>;
  onFirstChange?: () => void;
  pwOpen?: boolean;
  openPasswordDialog?: () => void;
};

type PasswordFieldsProps = Pick<PasswordDialogProps,
  'me' | 'curPw' | 'setCurPw' | 'newPw' | 'setNewPw' | 'confirmPw' | 'setConfirmPw' | 'pwMsg'>;

function PasswordFields({ me, curPw, setCurPw, newPw, setNewPw, confirmPw, setConfirmPw, pwMsg }: PasswordFieldsProps) {
  return (
    <>
      <div className="field">
        <label htmlFor="cur-pw">Current password<RequiredMark /></label>
        <input id="cur-pw" type="password" required autoComplete="current-password" aria-invalid={pwMsg.isError || undefined} aria-describedby={pwMsg.isError ? 'pw-dialog-msg' : undefined} value={curPw} onChange={(e) => setCurPw(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="new-pw">New password (at least {PRIVILEGED_ROLES.has(me?.role ?? '') ? 12 : 8} characters)<RequiredMark /></label>
        <input id="new-pw" type="password" required minLength={PRIVILEGED_ROLES.has(me?.role ?? '') ? 12 : 8} autoComplete="new-password" aria-invalid={pwMsg.isError || undefined} aria-describedby={pwMsg.isError ? 'pw-dialog-msg' : undefined} value={newPw} onChange={(e) => setNewPw(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="confirm-pw">Confirm new password<RequiredMark /></label>
        <input id="confirm-pw" type="password" required autoComplete="new-password" aria-invalid={pwMsg.isError || undefined} aria-describedby={pwMsg.isError ? 'pw-dialog-msg' : undefined} value={confirmPw} onChange={(e) => setConfirmPw(e.target.value)} />
      </div>
    </>
  );
}

/** With `onFirstChange` it cannot be closed: the server refuses everything until a first password is replaced. */
export default function PasswordDialog(props: PasswordDialogProps) {
  const { me, onFirstChange, setMe, setPwOpen, curPw, setCurPw, newPw, setNewPw, confirmPw, setConfirmPw, pwMsg, setPwMsg } = props;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setPwMsg({ text: '', isError: true });
    if (newPw !== confirmPw) {
      setPwMsg({ text: 'New passwords do not match.', isError: true });
      return;
    }
    try {
      await api('/api/change-password', {
        method: 'POST',
        body: JSON.stringify({ current_password: curPw, new_password: newPw }),
      });
      setCurPw(''); setNewPw(''); setConfirmPw('');
      setMe(prev => (prev ? { ...prev, is_default_password: newPw === 'admin', must_change_password: false } : prev));
      setPwMsg({ text: 'Password updated.', isError: false });
      onFirstChange?.();
    } catch (err) {
      setPwMsg({ text: (err as Error).message, isError: true }); // api() throws errors
    }
  };

  const close = onFirstChange ? undefined : () => setPwOpen(false);
  const signOut = async () => {
    const outcome = await signOutWithFieldWork(me);
    if (outcome === 'signed-out') location.replace('/');
    else if (outcome === 'failed') setPwMsg({ text: 'Sign-out failed. You are still signed in. Please try again.', isError: true });
  };

  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy="pw-dialog-title" onClose={close}>
      <div className="modal-card sm">
      <div className="modal-header">
        <h2 id="pw-dialog-title">{onFirstChange ? 'Choose Your Own Password' : 'Change Password'}</h2>
        {close && <button type="button" className="btn sm" aria-label="Close dialog" onClick={close}><span aria-hidden="true">✕</span></button>}
      </div>
      {onFirstChange && <p>The password you signed in with was only for the first time. Choose your own to continue.</p>}
      <form onSubmit={submit}>
        <PasswordFields {...props} />
        {pwMsg.text && <div id="pw-dialog-msg" className={pwMsg.isError ? 'error-msg' : 'ok-msg'} role={pwMsg.isError ? 'alert' : 'status'}>{pwMsg.text}</div>}
        <div className="modal-footer">
          {close
            ? <button type="button" className="btn" onClick={close}>Cancel</button>
            : <button type="button" className="btn" onClick={signOut}>Sign Out</button>}
          <button type="submit" className="btn primary">Update Password</button>
        </div>
      </form>
      </div>
    </ModalDialog>
  );
}
