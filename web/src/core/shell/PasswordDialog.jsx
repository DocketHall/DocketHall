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
import ModalDialog from '../ModalDialog.jsx';
import RequiredMark from '../RequiredMark.jsx';
import { api } from '../api.js';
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

function PasswordFields({ me, curPw, setCurPw, newPw, setNewPw, confirmPw, setConfirmPw, pwMsg }) {
  return (
    <>
      <div className="field">
        <label htmlFor="cur-pw">Current password<RequiredMark /></label>
        <input id="cur-pw" type="password" required autoComplete="current-password" aria-invalid={pwMsg.isError || undefined} aria-describedby={pwMsg.isError ? 'pw-dialog-msg' : undefined} value={curPw} onChange={(e) => setCurPw(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="new-pw">New password (at least {PRIVILEGED_ROLES.has(me?.role) ? 12 : 8} characters)<RequiredMark /></label>
        <input id="new-pw" type="password" required minLength={PRIVILEGED_ROLES.has(me?.role) ? 12 : 8} autoComplete="new-password" aria-invalid={pwMsg.isError || undefined} aria-describedby={pwMsg.isError ? 'pw-dialog-msg' : undefined} value={newPw} onChange={(e) => setNewPw(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="confirm-pw">Confirm new password<RequiredMark /></label>
        <input id="confirm-pw" type="password" required autoComplete="new-password" aria-invalid={pwMsg.isError || undefined} aria-describedby={pwMsg.isError ? 'pw-dialog-msg' : undefined} value={confirmPw} onChange={(e) => setConfirmPw(e.target.value)} />
      </div>
    </>
  );
}

export default function PasswordDialog(props) {
  const { setMe, setPwOpen, curPw, setCurPw, newPw, setNewPw, confirmPw, setConfirmPw, pwMsg, setPwMsg } = props;

  const submit = async (e) => {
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
      setMe(prev => (prev ? { ...prev, is_default_password: newPw === 'admin' } : prev));
      setPwMsg({ text: 'Password updated.', isError: false });
    } catch (err) {
      setPwMsg({ text: err.message, isError: true });
    }
  };

  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy="pw-dialog-title" onClose={() => setPwOpen(false)}>
      <div className="modal-card sm">
      <div className="modal-header">
        <h2 id="pw-dialog-title">Change Password</h2>
        <button type="button" className="btn sm" aria-label="Close dialog" onClick={() => setPwOpen(false)}><span aria-hidden="true">✕</span></button>
      </div>
      <form onSubmit={submit}>
        <PasswordFields {...props} />
        {pwMsg.text && <div id="pw-dialog-msg" className={pwMsg.isError ? 'error-msg' : 'ok-msg'} role={pwMsg.isError ? 'alert' : 'status'}>{pwMsg.text}</div>}
        <div className="modal-footer">
          <button type="button" className="btn" onClick={() => setPwOpen(false)}>Cancel</button>
          <button type="submit" className="btn primary">Update Password</button>
        </div>
      </form>
      </div>
    </ModalDialog>
  );
}
