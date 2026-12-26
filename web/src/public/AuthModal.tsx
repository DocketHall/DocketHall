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

import React, { useEffect, useState, useRef } from 'react';
import type { FormEvent } from 'react';
import ModalDialog from '../core/ModalDialog.jsx';
import { safeAppRedirectPath } from '../core/safeUrl.js';
import BusyButton from '../core/BusyButton.jsx';
import FormError from '../core/FormError.jsx';
import LiveStatus from '../core/LiveStatus.jsx';
import { publicData } from '../core/publicRequest.js';
import AuthFields from './AuthFields.jsx';
import AuthStepLinks from './AuthStepLinks.jsx';
import { DemoSignIn, MicrosoftSignIn } from './AuthOtherSignIns.jsx';
import { confirmPasswordReset, MIN_PASSWORD_LENGTH, requestPasswordReset, checkResetLink, signInOrRegister } from './authRequests.js';
import type { ApiError } from '../core/api.js';
import type { AuthMode } from './types.js';

const HEADINGS = {
  login: 'Sign In to DocketHall',
  register: 'Create Applicant Account',
  forgot: 'Reset Your Password',
  reset: 'Choose a New Password',
};
const SUBMIT_LABELS = {
  login: 'Sign In',
  register: 'Create Account',
  forgot: 'Send Reset Link',
  reset: 'Save New Password',
};

export default function AuthModal({ open, initialRegister, initialResetToken, nextUrl, reason, demoMode, onClose }: {
  open: boolean;
  initialRegister?: boolean;
  initialResetToken?: string;
  nextUrl?: string;
  reason?: string;
  demoMode?: boolean;
  onClose: () => void;
}) {
  const [mode, setMode] = useState<AuthMode>(initialResetToken ? 'reset' : (initialRegister ? 'register' : 'login'));
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [firstName, setFirstName] = useState('');
  const [lastName, setLastName] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [identifier, setIdentifier] = useState('');
  const [resetToken, setResetToken] = useState(initialResetToken || '');
  const [info, setInfo] = useState('');
  const [error, setError] = useState<string | ApiError>('');
  const [busy, setBusy] = useState(false);
  const [minLength, setMinLength] = useState(MIN_PASSWORD_LENGTH);
  const [checkingLink, setCheckingLink] = useState(Boolean(initialResetToken));
  const [needsCode, setNeedsCode] = useState(false);
  const [totpCode, setTotpCode] = useState('');
  const [o365Enabled, setO365Enabled] = useState(false);
  const totpRef = useRef<HTMLInputElement>(null);
  const formRef = useRef<HTMLFormElement>(null);

  useEffect(() => {
    if (needsCode) totpRef.current?.focus();
  }, [needsCode]);

  // Each step replaces the fields, and often the link that led to it.
  useEffect(() => {
    if (open) formRef.current?.querySelector('input')?.focus();
  }, [open, mode, checkingLink]);

  useEffect(() => {
    if (!open) return;
    publicData('/api/auth/sso-providers', {}, { credentials: 'same-origin' })
      .then((d) => setO365Enabled(Boolean(d?.o365_enabled)))
      .catch(() => setO365Enabled(false));
  }, [open]);

  useEffect(() => {
    if (initialResetToken) {
      setMode('reset');
      setResetToken(initialResetToken);
    } else {
      setMode(initialRegister ? 'register' : 'login');
    }
    setError('');
    setInfo('');
    setCheckingLink(Boolean(open && initialResetToken));
    if (!open || !initialResetToken) return undefined;
    let gone = false;
    checkResetLink(initialResetToken).then(({ problem, minLength }) => {
      if (gone) return;
      setMinLength(minLength);
      setCheckingLink(false);
      if (!problem) return;
      // Straight to where they can ask for another one.
      setMode('forgot');
      setResetToken('');
      setError(`${problem} Ask for a new one below.`);
    });
    return () => { gone = true; };
  }, [initialRegister, initialResetToken, open]);

  if (!open) return null;

  const rawNext = safeAppRedirectPath(nextUrl);
  const safeNext = rawNext.includes('#') ? rawNext : `${rawNext}${location.hash || ''}`;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setError('');
    setInfo('');
    setBusy(true);
    try {
      if (mode === 'forgot') {
        await requestPasswordReset(identifier, { setError, setInfo });
      } else if (mode === 'reset') {
        await confirmPasswordReset(
          { password, confirmPassword, resetToken },
          { setUsername, setPassword, setConfirmPassword, setResetToken, setMode, setError, setInfo },
        );
      } else {
        await signInOrRegister(
          { registerMode: mode === 'register', firstName, lastName, email, username, password, needsCode, totpCode, safeNext },
          { setNeedsCode, setError, setInfo },
        );
      }
    } catch {
      setError('Unable to reach the server.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy="auth-modal-title" onClose={onClose}>
      <div className="modal-card sm">
      <div className="modal-header">
        <h2 id="auth-modal-title">{HEADINGS[mode]}</h2>
        <button type="button" className="btn sm" data-dialog-close="" aria-label="Close dialog" onClick={onClose}><span aria-hidden="true">✕</span></button>
      </div>
      {reason && mode === 'login' && (
        <p className="muted small-text flush-top">{reason}</p>
      )}
      {demoMode && mode === 'login' && (
        <DemoSignIn busy={busy} setBusy={setBusy} setError={setError} setInfo={setInfo} nextUrl={nextUrl} safeNext={safeNext} />
      )}
      {checkingLink && mode === 'reset' ? <p role="status">Checking your link…</p> : <form ref={formRef} onSubmit={handleSubmit}>
        <AuthFields
          mode={mode}
          minLength={minLength}
          identifier={identifier}
          setIdentifier={setIdentifier}
          password={password}
          setPassword={setPassword}
          confirmPassword={confirmPassword}
          setConfirmPassword={setConfirmPassword}
          firstName={firstName}
          setFirstName={setFirstName}
          lastName={lastName}
          setLastName={setLastName}
          email={email}
          setEmail={setEmail}
          username={username}
          setUsername={setUsername}
          needsCode={needsCode}
          totpRef={totpRef}
          totpCode={totpCode}
          setTotpCode={setTotpCode}
        />
        <FormError
          error={error}
          fields={{
            username: 'auth-username',
            identifier: 'auth-ident',
            first_name: 'auth-first-name',
            last_name: 'auth-last-name',
            email: 'auth-email',
            password: 'auth-password',
            new_password: 'auth-new-pw',
            confirm_password: 'auth-confirm-pw',
            totp_code: 'auth-totp',
          }}
        />
        <LiveStatus className="ok-msg">{info}</LiveStatus>
        <div className="dialog-actions gap-above">
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <BusyButton type="submit" className="btn primary" busy={busy}>
            {busy ? 'Please wait…' : SUBMIT_LABELS[mode]}
          </BusyButton>
        </div>
      </form>}
      <div className="muted-small gap-above">
        Fields marked with * are required.
      </div>
      {/* Below the form: it is for city accounts, which most people here do not have. */}
      {o365Enabled && mode === 'login' && <MicrosoftSignIn safeNext={safeNext} />}
      <AuthStepLinks
        mode={mode}
        setMode={setMode}
        username={username}
        setUsername={setUsername}
        email={email}
        setEmail={setEmail}
        identifier={identifier}
        setIdentifier={setIdentifier}
        setError={setError}
        setInfo={setInfo}
      />
      </div>
    </ModalDialog>
  );
}
