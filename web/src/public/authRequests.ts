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

import { ApiError, clearClientSessionCaches, formatApiError } from '../core/api.js';
import { publicData, publicRequest } from '../core/publicRequest.js';
import type { AuthMode } from './types.js';

/** What every account needs. Staff need more, which the server says for the link they opened. */
export const MIN_PASSWORD_LENGTH = 8;

type Setter<T> = (value: T) => void;

/** How a step reports what happened. */
interface Report {
  setError: Setter<string | ApiError>;
  setInfo: Setter<string>;
}

export async function requestPasswordReset(identifier: string, { setError, setInfo }: Report) {
  const r = await publicRequest('/api/password-reset/request', {
    method: 'POST',
    credentials: 'same-origin',
    json: { identifier: identifier.trim() },
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    setError(new ApiError(formatApiError(data, 'Unable to request password reset.'), r.status, data?.detail));
  } else {
    setInfo(data.message || 'If an active account matches, a reset link has been sent.');
  }
}

/**
 * Why an emailed link no longer works, or "", and how long the new password must be. The problem is also "" when the
 * link could not be checked: the server checks it again when a password is sent.
 */
export async function checkResetLink(token: string): Promise<{ problem: string; minLength: number }> {
  try {
    const answer = await publicData('/api/password-reset/check', {}, { method: 'POST', credentials: 'same-origin', json: { token } });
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
  const r = await publicRequest('/api/password-reset/confirm', {
    method: 'POST',
    credentials: 'same-origin',
    json: { token: resetToken, new_password: password },
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    setError(new ApiError(formatApiError(data, 'Invalid or expired reset link.'), r.status, data?.detail));
    return;
  }
  setUsername(data.username || '');
  setPassword('');
  setConfirmPassword('');
  setResetToken('');
  setMode('login');
  setInfo('Password updated. You can now sign in with your new password.');
}

function asksForCode(r: Response, data: { detail?: unknown }) {
  return r.headers?.get?.('X-TOTP-Required') || /TOTP verification code required/i.test(String(data.detail || ''));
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
  const r = await publicRequest(endpoint, {
    method: 'POST',
    credentials: 'same-origin',
    json: registerMode
      ? { first_name: firstName.trim(), last_name: lastName.trim(), email: email.trim(), password }
      : { username: username.trim(), password, ...(needsCode ? { totp_code: totpCode.trim() } : {}) },
  });
  if (r.ok) {
    clearClientSessionCaches({ signingInAs: registerMode ? email : username });
    location.replace(safeNext);
    return;
  }
  const data = await r.json().catch(() => ({}));
  if (r.status === 429) {
    setError('Too many attempts. Please wait a minute.');
  } else if (!registerMode && asksForCode(r, data)) {
    setNeedsCode(true);
    setError(needsCode ? 'Enter the code from your authenticator app.' : '');
    setInfo('Enter the 6-digit code from your authenticator app to finish signing in.');
  } else {
    // A rejected sign-in concerns both credentials; other errors name their own field.
    const detail = !registerMode && r.status === 401 && !needsCode
      ? [{ loc: ['body', 'username'] }, { loc: ['body', 'password'] }]
      : data?.detail;
    setError(new ApiError(formatApiError(data, registerMode ? 'Registration failed.' : 'Invalid email or password.'), r.status, detail));
  }
}
