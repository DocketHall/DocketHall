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

/* The fields of the sign-in dialog for its current step: sign in, register, forgot or new password. */

import React from 'react';
import RequiredMark from '../core/RequiredMark.jsx';
import type { RefObject } from 'react';
import type { AuthMode } from './types.js';
import { EMAIL_LENGTH } from '../core/contactLimits.js';

type Field =
  | 'identifier' | 'password' | 'confirmPassword' | 'firstName' | 'lastName' | 'email' | 'username' | 'totpCode';

/** Each field's value and the way to set it, as `password` and `setPassword`. */
type FieldProps = Record<Field, string> & { [F in Field as `set${Capitalize<F>}`]: (value: string) => void };

export default function AuthFields({
  mode,
  minLength,
  identifier,
  setIdentifier,
  password,
  setPassword,
  confirmPassword,
  setConfirmPassword,
  firstName,
  setFirstName,
  lastName,
  setLastName,
  email,
  setEmail,
  username,
  setUsername,
  needsCode,
  totpRef,
  totpCode,
  setTotpCode,
}: FieldProps & {
  mode: AuthMode;
  /** How long a new password must be. */
  minLength: number;
  needsCode: boolean;
  totpRef: RefObject<HTMLInputElement | null>;
}) {
  // The fragment keeps React matching these fields from one step to the next as it did inside the form.
  return (
    <>
      {mode === 'forgot' ? (
        <div className="field">
          <label htmlFor="auth-ident">Username or Email Address<RequiredMark /></label>
          <input
            id="auth-ident"
            required
            autoComplete="username"
            placeholder="you@example.com"
            value={identifier}
            onChange={(e) => setIdentifier(e.target.value)}
          />
        </div>
      ) : mode === 'reset' ? (
        <>
          <div className="field">
            <label htmlFor="auth-new-pw">New Password (at least {minLength} characters)<RequiredMark /></label>
            <input
              id="auth-new-pw"
              type="password"
              required
              minLength={minLength}
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="auth-confirm-pw">Confirm New Password<RequiredMark /></label>
            <input
              id="auth-confirm-pw"
              type="password"
              required
              minLength={minLength}
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
            />
          </div>
        </>
      ) : (
        <>
          {mode === 'register' && (
            <>
              <div className="field">
                <label htmlFor="auth-first-name">First Name<RequiredMark /></label>
                <input
                  id="auth-first-name"
                  required
                  maxLength={100}
                  autoComplete="given-name"
                  value={firstName}
                  onChange={(e) => setFirstName(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="auth-last-name">Last Name</label>
                <input
                  id="auth-last-name"
                  maxLength={100}
                  autoComplete="family-name"
                  aria-describedby="auth-last-name-hint"
                  value={lastName}
                  onChange={(e) => setLastName(e.target.value)}
                />
                <p className="field-hint" id="auth-last-name-hint">Leave this empty if you use one name.</p>
              </div>
            </>
          )}
          {mode === 'register' ? (
            <div className="field">
              <label htmlFor="auth-email">Email Address<RequiredMark /></label>
              <input
                id="auth-email"
                type="email"
                maxLength={EMAIL_LENGTH}
                required
                autoComplete="email"
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
          ) : (
            <div className="field">
              <label htmlFor="auth-username">Email or Username<RequiredMark /></label>
              <input
                id="auth-username"
                required
                autoComplete="username"
                placeholder="you@example.com"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
              />
            </div>
          )}
          <div className="field">
            <label htmlFor="auth-password">
              {mode === 'register' ? 'Password (at least 8 characters)' : 'Password'}<RequiredMark />
            </label>
            <input
              id="auth-password"
              type="password"
              required
              minLength={mode === 'register' ? 8 : 1}
              autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          {mode === 'login' && needsCode && (
            <div className="field">
              <label htmlFor="auth-totp">Authenticator Code<RequiredMark /></label>
              <input
                ref={totpRef}
                id="auth-totp"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                required
                maxLength={16}
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
              />
            </div>
          )}
        </>
      )}
    </>
  );
}
