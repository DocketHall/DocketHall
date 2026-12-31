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

/* What the sign-in dialog sends to the server at each step, and what it does with the answer. */

import { ApiError, clearClientSessionCaches,  } from '../core/api.js';
import { publicFetch } from '../core/publicFetch.js';
import type { AuthMode } from './types.js';
import type {
  PasswordResetCheckOut,
  PasswordResetConfirmOut,
  PasswordResetRequestOut,
} from '../core/apiTypes/index.js';

/** What every account needs. Staff need more, which the server says for the link they opened. */
export const MIN_PASSWORD_LENGTH = 8;

type Setter<T> = (value: T) => void;

/** How a step reports what happened. */
interface Report {
  setError: Setter<string | ApiError>;
  setInfo: Setter<string>;
}

export async function requestPasswordReset(identifier: string, { setInfo }: Pick<Report, 'setInfo'>) {
  const data = await publicFetch<PasswordResetRequestOut>('/api/password-reset/request', {
    body: { identifier: identifier.trim() }, fallback: 'Unable to request password reset.',
  });
  setInfo(data.message || 'If an active account matches, a reset link has been sent.');
}

/**
 * Why an emailed link no longer works, or "", and how long the new password must be. The problem is also "" when the
 * link could not be checked: the server checks it again when a password is sent.
 */
export async function checkResetLink(token: string): Promise<{ problem: string; minLength: number }> {
  try {
    const answer = await publicFetch<PasswordResetCheckOut>('/api/password-reset/check', { body: { token }, saves: false });
    return { problem: answer?.problem || '', minLength: answer?.min_length || MIN_PASSWORD_LENGTH };
  } catch {
    return { problem: '', minLength: MIN_PASSWORD_LENGTH };
  }
}

export async function confirmPasswordReset(
  { password, confirmPassword, resetToken }: { password: string; confirmPassword: string; resetToken: string },
  { setUsername, setPassword, setConfirmPassword, setResetToken, setMode, setError, setInfo }: Report & {
    setUsername: Setter<string>;
    setPassword: Setter<string>;
    setConfirmPassword: Setter<string>;
    setResetToken: Setter<string>;
    setMode: Setter<AuthMode>;
  },
) {
  if (password !== confirmPassword) {
    setError(new ApiError('Passwords do not match.', 400, [{ loc: ['body', 'confirm_password'], msg: 'Passwords do not match.' }]));
    return;
  }
  const data = await publicFetch<PasswordResetConfirmOut>('/api/password-reset/confirm', {
    body: { token: resetToken, new_password: password }, fallback: 'Invalid or expired reset link.',
  });
  setUsername(data.username || '');
  setPassword('');
  setConfirmPassword('');
  setResetToken('');
  setMode('login');
  setInfo('Password updated. You can now sign in with your new password.');
}

export async function signInOrRegister(
  { registerMode, firstName, lastName, email, username, password, needsCode, totpCode, safeNext }: {
    registerMode: boolean;
    firstName: string;
    lastName: string;
    email: string;
    username: string;
    password: string;
    needsCode: boolean;
    totpCode: string;
    safeNext: string;
  },
  { setNeedsCode, setError, setInfo }: Report & { setNeedsCode: Setter<boolean> },
) {
  const endpoint = registerMode ? '/api/register' : '/api/login';
  try {
    await publicFetch(endpoint, {
      body: registerMode
        ? { first_name: firstName.trim(), last_name: lastName.trim(), email: email.trim(), password }
        : { username: username.trim(), password, ...(needsCode ? { totp_code: totpCode.trim() } : {}) },
      fallback: registerMode ? 'Registration failed.' : 'Invalid username or password',
    });
    clearClientSessionCaches({ signingInAs: registerMode ? email : username });
    location.replace(safeNext);
  } catch (err) {
    showRefusal(err as ApiError /* publicFetch throws nothing else */, { registerMode, needsCode, setNeedsCode, setError, setInfo });
  }
}

function showRefusal(
  err: ApiError,
  { registerMode, needsCode, setNeedsCode, setError, setInfo }: Report & {
    registerMode: boolean; needsCode: boolean; setNeedsCode: Setter<boolean>;
  },
) {
  if (err.status === 429) {
    setError('Too many attempts. Please wait a minute.');
  } else if (!registerMode && err.needsCode) {
    setNeedsCode(true);
    setError(needsCode ? 'Enter the code from your authenticator app.' : '');
    setInfo('Enter the 6-digit code from your authenticator app to finish signing in.');
  } else {
    // A rejected sign-in concerns both credentials; other errors name their own field.
    const detail = !registerMode && err.status === 401 && !needsCode
      ? [{ loc: ['body', 'username'] }, { loc: ['body', 'password'] }]
      : err.detail;
    setError(new ApiError(err.message, err.status, detail));
  }
}
