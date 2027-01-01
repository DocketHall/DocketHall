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
import Field from '../Field.jsx';
import Tag from '../Tag.jsx';
import BusyButton from '../BusyButton.jsx';
import Form from '../Form.jsx';
import { useAppForm } from '../form.js';
import { api } from '../api.js';
import { useToast } from '../toast.jsx';
import { useViewFocus } from '../useViewFocus.js';
import type { TotpSetupOut, TotpStateOut } from '../apiTypes/index.js';

/** `POST /api/auth/totp/setup`. */


interface TwoFactorCardProps {
  enabled: boolean;
  loaded: boolean;
  onChanged: () => Promise<void>;
}

/** Turn two-factor sign-in on or off for the signed-in member of staff. */
export default function TwoFactorCard({ enabled, loaded, onChanged }: TwoFactorCardProps) {
  const [setup, setSetup] = useState<TotpSetupOut | null>(null);
  const [error, setError] = useState('');
  const [starting, setStarting] = useState(false);
  const showToast = useToast();
  const setupRef = useViewFocus(setup ? 'setup' : '');

  const start = async () => {
    setStarting(true);
    setError('');
    try {
      setSetup(await api<TotpSetupOut>('/api/auth/totp/setup', { method: 'POST', skipAuthRedirect: true }));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setStarting(false);
    }
  };

  const form = useAppForm({
    values: { password: '', code: '' },
    blankAfter: true,
    // A wrong password answers 401 here, which must not be mistaken for an expired session.
    send: ({ password, code }) => api<TotpStateOut>(`/api/auth/totp/${enabled ? 'disable' : 'enable'}`, {
      method: 'POST', skipAuthRedirect: true, body: JSON.stringify({ password, code: code.trim() }),
    }),
    done: async () => {
      setSetup(null);
      showToast(enabled ? 'Two-factor sign-in is off.' : 'Two-factor sign-in is on. Other sessions were signed out.', 'ok');
      await onChanged().catch(() => {});
    },
  });

  return (
    <div className="card column-narrow">
      <h2>Two-Factor Sign-In for Your Account</h2>
      <p className="muted">
        Adds a 6-digit code from an authenticator app to your password. Status:{' '}
        <Tag tone={enabled ? 'ok' : 'warn'}>{!loaded ? <span role="status">Loading…</span> : enabled ? 'On' : 'Off'}</Tag>
      </p>
      {!enabled && !setup && (
        <BusyButton
          type="button"
          className="btn primary"
          busy={starting || !loaded}
          onClick={start}
        >
          Set Up Two-Factor Sign-In
        </BusyButton>
      )}
      {!enabled && setup && (
        <div ref={setupRef}>
          <p>1. Scan this code with an authenticator app, or type the key into it.</p>
          {setup.qr_svg && (
            <img
              src={`data:image/svg+xml;utf8,${encodeURIComponent(setup.qr_svg)}`}
              alt="QR code for your authenticator app. The same key is shown as text below."
              width={180}
              height={180}
              className="panel box-pad-sm"
            />
          )}
          <p>Key: <code className="wrap-anywhere">{setup.secret}</code></p>
          <p className="muted">
            Keep a copy of this key somewhere safe. If you lose your phone, you need it to set up the app again.
          </p>
          <p>2. Enter your password and the code the app shows.</p>
        </div>
      )}
      {(enabled || setup) && (
        <Form of={form}>
          <Field label="Password" required>
            <input id="totp-password" type="password" autoComplete="current-password" {...form.register('password')} />
          </Field>
          <Field label="6-digit code" required>
            <input id="totp-code" type="text" inputMode="numeric" autoComplete="one-time-code" maxLength={16} {...form.register('code')} />
          </Field>
          <BusyButton type="submit" className={`btn ${enabled ? 'danger' : 'primary'}`} busy={form.busy}>
            {enabled ? 'Turn Off Two-Factor Sign-In' : 'Turn On Two-Factor Sign-In'}
          </BusyButton>
        </Form>
      )}
      {error && <div className="error-msg" role="alert">{error}</div>}
    </div>
  );
}
