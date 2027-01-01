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
import type { AppForm } from '../core/form.js';
import type { AuthValues } from './authRequests.js';
import type { AuthMode } from './types.js';

export default function AuthStepLinks({ form, mode, onStep }: {
  form: AppForm<AuthValues>;
  mode: AuthMode;
  onStep: (mode: AuthMode) => void;
}) {
  /** What was typed is carried to the next step, so nobody types it twice. */
  const typed = (name: keyof AuthValues) => form.getValues(name).trim();
  return (
    <div className="link-list gap-above">
      {mode === 'login' && (
        <button
          type="button"
          className="link-btn"
          onClick={() => {
            form.prefill({ identifier: typed('username') });
            onStep('forgot');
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
            form.prefill({ username: typed('identifier') });
            onStep('login');
          }}
        >
          Back to Sign In
        </button>
      ) : (
        <button
          type="button"
          className="link-btn"
          onClick={() => {
            if (mode === 'register') form.prefill({ username: typed('email') });
            else if (typed('username').includes('@')) form.prefill({ email: typed('username') });
            onStep(mode === 'register' ? 'login' : 'register');
          }}
        >
          {mode === 'register' ? 'Already have an account? Sign in' : 'New here? Create an account'}
        </button>
      )}
    </div>
  );
}
