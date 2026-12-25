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

/* The links that move the sign-in dialog from one step to another. */

import React from 'react';
import type { Dispatch, SetStateAction } from 'react';
import type { AuthMode } from './types.js';

type SetText = Dispatch<SetStateAction<string>>;

export default function AuthStepLinks({
  mode,
  setMode,
  username,
  setUsername,
  email,
  setEmail,
  identifier,
  setIdentifier,
  setError,
  setInfo,
}: {
  mode: AuthMode;
  setMode: Dispatch<SetStateAction<AuthMode>>;
  username: string;
  setUsername: SetText;
  email: string;
  setEmail: SetText;
  identifier: string;
  setIdentifier: SetText;
  setError: (error: string) => void;
  setInfo: (info: string) => void;
}) {
  return (
    <div className="link-list gap-above">
      {mode === 'login' && (
        <button
          type="button"
          className="link-btn"
          onClick={() => {
            // What was typed is carried to the next step, so nobody types it twice.
            setIdentifier((prev) => prev || username.trim());
            setMode('forgot');
            setError('');
            setInfo('');
          }}
        >
          Forgot password?
        </button>
      )}
      {(mode === 'forgot' || mode === 'reset') ? (
        <button
          type="button"
          className="link-btn"
          onClick={() => {
            setUsername((prev) => prev || identifier.trim());
            setMode('login');
            setError('');
            setInfo('');
          }}
        >
          Back to Sign In
        </button>
      ) : (
        <button
          type="button"
          className="link-btn"
          onClick={() => {
            if (mode === 'register') setUsername((prev) => prev || email.trim());
            else if (username.includes('@')) setEmail((prev) => prev || username.trim());
            setMode((v) => (v === 'register' ? 'login' : 'register'));
            setError('');
            setInfo('');
          }}
        >
          {mode === 'register' ? 'Already have an account? Sign in' : 'New here? Create an account'}
        </button>
      )}
    </div>
  );
}
