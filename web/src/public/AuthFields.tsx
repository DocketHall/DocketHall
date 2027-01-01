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
import type { AppForm } from '../core/form.js';
import type { AuthValues } from './authRequests.js';
import type { AuthMode } from './types.js';
import { EMAIL_LENGTH } from '../core/contactLimits.js';

export default function AuthFields({ form, mode, minLength, needsCode }: {
  form: AppForm<AuthValues>;
  mode: AuthMode;
  /** How long a new password must be. */
  minLength: number;
  needsCode: boolean;
}) {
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
            {...form.register('identifier')}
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
              {...form.register('new_password')}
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
              {...form.register('confirm_password')}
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
                  {...form.register('first_name')}
                />
              </div>
              <div className="field">
                <label htmlFor="auth-last-name">Last Name</label>
                <input
                  id="auth-last-name"
                  maxLength={100}
                  autoComplete="family-name"
                  aria-describedby="auth-last-name-hint"
                  {...form.register('last_name')}
                />
                <p className="field-hint" id="auth-last-name-hint">Leave this empty if you use one name.</p>
              </div>
            </>
          )}
          {mode === 'register' ? (
            <div key="email" className="field">
              <label htmlFor="auth-email">Email Address<RequiredMark /></label>
              <input
                id="auth-email"
                type="email"
                maxLength={EMAIL_LENGTH}
                required
                autoComplete="email"
                placeholder="you@example.com"
                {...form.register('email')}
              />
            </div>
          ) : (
            <div key="username" className="field">
              <label htmlFor="auth-username">Email or Username<RequiredMark /></label>
              <input
                id="auth-username"
                required
                autoComplete="username"
                placeholder="you@example.com"
                {...form.register('username')}
              />
            </div>
          )}
          <div key="password" className="field">
            <label htmlFor="auth-password">
              {mode === 'register' ? 'Password (at least 8 characters)' : 'Password'}<RequiredMark />
            </label>
            <input
              id="auth-password"
              type="password"
              required
              minLength={mode === 'register' ? 8 : 1}
              autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
              {...form.register('password')}
            />
          </div>
          {mode === 'login' && needsCode && (
            <div className="field">
              <label htmlFor="auth-totp">Authenticator Code<RequiredMark /></label>
              <input
                id="auth-totp"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                required
                maxLength={16}
                {...form.register('totp_code')}
              />
            </div>
          )}
        </>
      )}
    </>
  );
}
