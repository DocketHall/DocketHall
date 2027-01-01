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
import { usePublicApi } from '../core/usePublicApi.js';
import ModalDialog from '../core/ModalDialog.jsx';
import CloseDialogButton from '../core/CloseDialogButton.jsx';
import ModalHeader from '../core/ModalHeader.jsx';
import { safeAppRedirectPath } from '../core/safeUrl.js';
import BusyButton from '../core/BusyButton.jsx';
import Form from '../core/Form.jsx';
import LiveStatus from '../core/LiveStatus.jsx';
import AuthFields from './AuthFields.jsx';
import AuthStepLinks from './AuthStepLinks.jsx';
import { DemoSignIn, MicrosoftSignIn } from './AuthOtherSignIns.jsx';
import { NOT_SENT, useAppForm } from '../core/form.js';
import {
  MIN_PASSWORD_LENGTH, NOTHING_TYPED, checkResetLink, confirmPasswordReset, register, requestPasswordReset, signIn,
} from './authRequests.js';
import type { AuthMode } from './types.js';
import type { SsoProvidersOut } from '../core/apiTypes/index.js';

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

/** What a step answered. */
interface Answer {
  info?: string;
  resetFor?: string;
}

/** Drawn only while it is open, so that names and passwords go with it. Another way in needs another `key`. */
export default function AuthModal({ initialRegister, initialResetToken = '', nextUrl, reason, demoMode, onClose }: {
  initialRegister?: boolean;
  initialResetToken?: string;
  nextUrl?: string;
  reason?: string;
  demoMode?: boolean;
  onClose: () => void;
}) {
  const [mode, setMode] = useState<AuthMode>(initialResetToken ? 'reset' : (initialRegister ? 'register' : 'login'));
  const [info, setInfo] = useState('');
  const [minLength, setMinLength] = useState(MIN_PASSWORD_LENGTH);
  const [checkingLink, setCheckingLink] = useState(Boolean(initialResetToken));
  const [needsCode, setNeedsCode] = useState(false);
  /** Whose password was just reset. */
  const [resetFor, setResetFor] = useState('');
  const [demoBusy, setDemoBusy] = useState(false);
  // When the city does not answer, the button is simply not offered.
  const o365Enabled = usePublicApi<SsoProvidersOut>('/api/auth/sso-providers').data?.o365_enabled;
  const card = useRef<HTMLDivElement>(null);

  const rawNext = safeAppRedirectPath(nextUrl);
  const safeNext = rawNext.includes('#') ? rawNext : `${rawNext}${location.hash || ''}`;

  const form = useAppForm({
    values: { ...NOTHING_TYPED, username: resetFor },
    guarded: mode === 'register',
    blankAfter: mode === 'reset',
    send: async (values): Promise<Answer | typeof NOT_SENT> => {
      setInfo('');
      if (mode === 'forgot') return { info: await requestPasswordReset(values.identifier) };
      if (mode === 'reset') return { resetFor: await confirmPasswordReset(initialResetToken, values) };
      if (mode === 'register') await register(values);
      else if (!(await signIn(values, needsCode))) {
        setNeedsCode(true);
        setInfo('Enter the 6-digit code from your authenticator app to finish signing in.');
        return NOT_SENT;
      }
      location.replace(safeNext);
      return {};
    },
    done: (answer) => {
      if (answer.info) setInfo(answer.info);
      if (answer.resetFor === undefined) return;
      setResetFor(answer.resetFor);
      setMode('login');
      setInfo('Password updated. You can now sign in with your new password.');
    },
  });
  const busy = form.busy || demoBusy;
  const { setError } = form;

  useEffect(() => {
    if (needsCode) card.current?.querySelector<HTMLInputElement>('#auth-totp')?.focus();
  }, [needsCode]);

  // Each step replaces the fields, and often the link that led to it.
  useEffect(() => {
    card.current?.querySelector<HTMLInputElement>('form input')?.focus();
  }, [mode, checkingLink]);

  useEffect(() => {
    if (!initialResetToken) return undefined;
    let gone = false;
    void checkResetLink(initialResetToken).then(({ problem, minLength }) => {
      if (gone) return;
      setMinLength(minLength);
      setCheckingLink(false);
      if (!problem) return;
      // Straight to where they can ask for another one.
      setMode('forgot');
      setError(`${problem} Ask for a new one below.`);
    });
    return () => { gone = true; };
  }, [initialResetToken, setError]);

  const goTo = (step: AuthMode) => {
    setMode(step);
    setError(null);
    setInfo('');
  };

  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy="auth-modal-title" onClose={onClose} busy={busy}>
      <div ref={card} className="modal-card sm">
      <ModalHeader id="auth-modal-title">{HEADINGS[mode]}</ModalHeader>
      {reason && mode === 'login' && (
        <p className="muted small-text flush-top">{reason}</p>
      )}
      {demoMode && mode === 'login' && (
        <DemoSignIn busy={busy} setBusy={setDemoBusy} setError={setError} setInfo={setInfo} nextUrl={nextUrl} safeNext={safeNext} />
      )}
      {checkingLink && mode === 'reset' ? <p role="status">Checking your link…</p> : <Form of={form}>
        <AuthFields form={form} mode={mode} minLength={minLength} needsCode={needsCode} />
        <LiveStatus className="ok-msg">{info}</LiveStatus>
        <div className="dialog-actions gap-above">
          <CloseDialogButton />
          <BusyButton type="submit" className="btn primary" busy={busy}>
            {busy ? 'Please wait…' : SUBMIT_LABELS[mode]}
          </BusyButton>
        </div>
      </Form>}
      {/* Below the form: it is for city accounts, which most people here do not have. */}
      {o365Enabled && mode === 'login' && <MicrosoftSignIn safeNext={safeNext} />}
      <AuthStepLinks form={form} mode={mode} onStep={goTo} />
      </div>
    </ModalDialog>
  );
}
