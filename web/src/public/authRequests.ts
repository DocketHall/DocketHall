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

import { ApiError, clearClientSessionCaches } from '../core/api.js';
import { publicFetch } from '../core/publicFetch.js';
import type {
  PasswordResetCheckOut,
  PasswordResetConfirmOut,
  PasswordResetRequestOut,
} from '../core/apiTypes/index.js';
import type { SignedInOut } from '../core/apiTypes/index.js';

/** What every account needs. Staff need more, which the server says for the link they opened. */
export const MIN_PASSWORD_LENGTH = 8;

/** What is typed in any step of the dialog, by the names the server uses. */
export const NOTHING_TYPED = {
  username: '', password: '', totp_code: '', first_name: '', last_name: '', email: '', identifier: '', new_password: '', confirm_password: '',
};
export type AuthValues = typeof NOTHING_TYPED;

/** Answers what to tell the person. */
export async function requestPasswordReset(identifier: string) {
  const data = await publicFetch<PasswordResetRequestOut>('/api/password-reset/request', {
    body: { identifier: identifier.trim() }, fallback: 'Unable to request password reset.',
  });
  return data.message || 'If an active account matches, a reset link has been sent.';
}

/**
 * Why an emailed link no longer works, or "", and how long the new password must be. The problem is also "" when the
 * link could not be checked: the server checks it again when a password is sent.
 */
export async function checkResetLink(token: string): Promise<{ problem: string; minLength: number }> {
  try {
    const answer = await publicFetch<PasswordResetCheckOut>('/api/password-reset/check', { body: { token } });
    return { problem: answer?.problem || '', minLength: answer?.min_length || MIN_PASSWORD_LENGTH };
  } catch {
    return { problem: '', minLength: MIN_PASSWORD_LENGTH };
  }
}

/** Answers the username the new password is for. */
export async function confirmPasswordReset(token: string, { new_password, confirm_password }: Pick<AuthValues, 'new_password' | 'confirm_password'>) {
  if (new_password !== confirm_password) {
    throw new ApiError('Passwords do not match.', 400, [{ loc: ['body', 'confirm_password'], msg: 'Passwords do not match.' }]);
  }
  const data = await publicFetch<PasswordResetConfirmOut>('/api/password-reset/confirm', {
    body: { token, new_password }, fallback: 'Invalid or expired reset link.',
  });
  return data.username || '';
}

export async function register({ first_name, last_name, email, password }: AuthValues) {
  await publicFetch<SignedInOut>('/api/register', {
    body: { first_name: first_name.trim(), last_name: last_name.trim(), email: email.trim(), password }, fallback: 'Registration failed.',
  }).catch((err: ApiError /* publicFetch throws nothing else */) => { throw tooOften(err) ?? err; });
  clearClientSessionCaches({ signingInAs: email });
}

/** Answers false when the server wants a code too. `withCode`: it was asked for already. */
export async function signIn({ username, password, totp_code }: AuthValues, withCode: boolean) {
  try {
    await publicFetch('/api/login', {
      body: { username: username.trim(), password, ...(withCode ? { totp_code: totp_code.trim() } : {}) },
      fallback: 'Invalid username or password',
    });
  } catch (thrown) {
    const err = thrown as ApiError; // publicFetch throws nothing else
    if (err.status !== 429 && err.needsCode) {
      if (withCode) throw new Error('Enter the code from your authenticator app.');
      return false;
    }
    // A rejected sign-in concerns both credentials; other errors name their own field.
    if (err.status === 401 && !withCode) throw new ApiError(err.message, err.status, [{ loc: ['body', 'username'] }, { loc: ['body', 'password'] }]);
    throw tooOften(err) ?? err;
  }
  clearClientSessionCaches({ signingInAs: username });
  return true;
}

const tooOften = (err: ApiError) => (err.status === 429 ? new Error('Too many attempts. Please wait a minute.') : null);
